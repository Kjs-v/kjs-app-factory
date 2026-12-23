"""Background work as plain functions. Every one of them can run twice without harm."""

import asyncio
import logging
import smtplib
import ssl
import uuid
from collections.abc import Awaitable, Callable
from datetime import date, timedelta
from email.message import EmailMessage

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import Range, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.security import decrypt
from app.core.storage import get_storage
from app.modules.attendance import days
from app.modules.attendance.models import PunchAttempt, PunchLocation, PunchPhoto
from app.modules.company import settings
from app.modules.company.models import JobRun
from app.modules.employees import leaving
from app.modules.employees.models import Assignment
from app.modules.identity.models import LoginCode, RefreshToken
from app.modules.leave import balances as leave
from app.modules.notify.models import Notification, Outbox
from app.modules.reports import service as reports

log = logging.getLogger("app.worker")
MAX_TRIES = 6
WAIT = [5, 30, 120, 600, 3600, 3600]  # seconds before each new try


# ---------- Outbox ----------
def _send(message: EmailMessage) -> None:
    s = get_settings()
    if not s.smtp_host:  # development: a file instead of an email
        folder = s.storage_dir.parent / "mail"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{clock.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}.txt").write_text(
            message.as_string(), encoding="utf8"
        )
        return
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as server:
        server.starttls(context=ssl.create_default_context())  # checks the certificate
        if s.smtp_user:
            server.login(s.smtp_user, s.smtp_password)
        server.send_message(message)


async def _login_code(db: AsyncSession, payload: dict) -> None:
    company = (await settings.load(db))["company.name"]
    await db.commit()
    code = decrypt(payload["secret"].encode()).decode()
    message = EmailMessage()
    message["Subject"] = f"{code} is your {company} code"
    message["From"], message["To"] = get_settings().mail_from, payload["to"]
    message.set_content(
        f"Hello {payload['name']},\n\nYour sign-in code is {code}. It works for 5 minutes.\n"
        "If you didn't ask for it, you can ignore this email. Never give this code to anyone.\n"
    )
    await asyncio.to_thread(_send, message)


async def _rebuild(db: AsyncSession, payload: dict) -> None:
    start, end = date.fromisoformat(payload["start"]), min(date.fromisoformat(payload["end"]), clock.today())
    if start > end:
        return
    if payload.get("employee_id"):
        people = [uuid.UUID(payload["employee_id"])]
    elif payload.get("site_ids"):
        q = (
            select(Assignment.employee_id)
            .where(
                Assignment.site_id.in_([uuid.UUID(s) for s in payload["site_ids"]]),
                Assignment.valid.overlaps(Range(start, end, bounds="[]")),
            )
            .distinct()
        )
        people = list((await db.scalars(q)).all())
    else:
        people = None
    await days.rebuild_all(db, start, end, people)


async def _report(db: AsyncSession, payload: dict) -> None:
    await reports.make(db, uuid.UUID(payload["id"]))


async def _delete_file(_: AsyncSession, payload: dict) -> None:
    await get_storage().delete(payload["key"])


async def _leave_credits(db: AsyncSession, _: dict) -> None:
    await leave.run_credits(db)


HANDLERS: dict[str, Callable[[AsyncSession, dict], Awaitable[None]]] = {
    "email.login_code": _login_code,
    "days.rebuild": _rebuild,
    "report.make": _report,
    "file.delete": _delete_file,
    "leave.credits": _leave_credits,
}
SLOW = ("days.rebuild", "report.make", "leave.credits")
LEASE = timedelta(minutes=15)  # a worker that died in the middle: somebody else tries again after this


async def run_outbox(slow: bool, limit: int = 50) -> int:
    """Take one row at a time. The lease means a slow job doesn't hold a database lock while it works."""
    done = 0
    while done < limit:
        async with SessionLocal() as db:
            kind = Outbox.kind.in_(SLOW) if slow else Outbox.kind.not_in(SLOW)
            row = await db.scalar(
                select(Outbox)
                .where(
                    Outbox.sent_at.is_(None),
                    Outbox.failed_at.is_(None),
                    Outbox.send_after <= clock.now(),
                    kind,
                )
                .order_by(Outbox.send_after, Outbox.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if row is None:
                return done
            job, name, payload, tries = row.id, row.kind, row.payload, row.tries + 1
            row.tries, row.send_after = tries, clock.now() + LEASE
            await db.commit()
        problem = None
        try:
            async with SessionLocal() as db:
                await HANDLERS[name](db, payload)
        except Exception as e:
            problem = f"{type(e).__name__}: {e}"[:300]
            log.exception("job %s (%s) failed, try %s", job, name, tries)
        async with SessionLocal() as db:
            saved = await db.get(Outbox, job)
            if saved is not None:
                if problem is None:
                    saved.sent_at, saved.last_error = clock.now(), None
                    if "secret" in payload:
                        saved.payload = {k: v for k, v in payload.items() if k != "secret"}
                elif tries >= MAX_TRIES:
                    saved.failed_at, saved.last_error = clock.now(), problem
                    if name == "report.make":
                        await reports.failed(db, uuid.UUID(payload["id"]), "It could not be made.")
                else:
                    saved.send_after, saved.last_error = (
                        clock.now() + timedelta(seconds=WAIT[tries - 1]),
                        problem,
                    )
            await db.commit()
        done += 1
    return done


# ---------- By the clock ----------
async def close_days() -> int:
    """Every hour: work out the last days again. After an outage it starts from the last day it finished."""
    today = clock.today()
    async with SessionLocal() as db:
        last = await db.scalar(select(func.max(JobRun.run_for)).where(JobRun.name == "close_days"))
        # The very first run looks back a month. "Attendance counts from" keeps it from going too far
        start = (last or today - timedelta(days=29)) - timedelta(days=2)
        start = max(start, today - timedelta(days=60))
        changed = await days.rebuild_all(db, start, today)
        await db.execute(
            insert(JobRun)
            .values(name="close_days", run_for=today, finished_at=clock.now())
            .on_conflict_do_update(index_elements=["name", "run_for"], set_={"finished_at": clock.now()})
        )
        await db.commit()
    log.info("days closed: %s changed since %s", changed, start)
    return changed


async def clean_up() -> dict[str, int]:
    """Every night: people who left, and personal data that is past its date."""
    count: dict[str, int] = {}
    today, now = clock.today(), clock.now()
    async with SessionLocal() as db:
        count["left"] = await leaving.close_leavers(db)
        count["leave"] = await leave.run_credits(db)
        count["photos"] = 0
        while photos := (
            await db.scalars(select(PunchPhoto).where(PunchPhoto.delete_after < today).limit(200))
        ).all():
            for photo in photos:
                await get_storage().delete(photo.file_key)  # the file first: a row without a file is harmless
                await db.delete(photo)
            count["photos"] += len(photos)
            await db.commit()
        for name, query in {
            "locations": delete(PunchLocation).where(PunchLocation.delete_after < today),
            "refused": delete(PunchAttempt).where(PunchAttempt.created_at < now - timedelta(days=90)),
            "codes": delete(LoginCode).where(LoginCode.expires_at < now - timedelta(days=7)),
            "tokens": delete(RefreshToken).where(RefreshToken.expires_at < now - timedelta(days=7)),
            "outbox": delete(Outbox).where(Outbox.sent_at < now - timedelta(days=30)),
            "messages": delete(Notification).where(Notification.created_at < now - timedelta(days=180)),
        }.items():
            count[name] = (await db.execute(query)).rowcount  # type: ignore[attr-defined]
            await db.commit()
        count["reports"] = await reports.expire(db)
        await db.execute(
            insert(JobRun)
            .values(name="clean_up", run_for=today, finished_at=now)
            .on_conflict_do_update(index_elements=["name", "run_for"], set_={"finished_at": now})
        )
        await db.commit()
    log.info("clean up: %s", count)
    return count
