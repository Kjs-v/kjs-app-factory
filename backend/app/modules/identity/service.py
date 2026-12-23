"""Signing in and out. The answers never show whether an employee ID exists."""

import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    ACCESS_MINUTES,
    access_token,
    activation_code,
    email_code,
    encrypt,
    keyed_hash,
    new_refresh_token,
    same,
)
from app.modules.audit import service as audit
from app.modules.employees.models import Assignment, Employee
from app.modules.identity.models import Device, LoginCode, RefreshToken, Session
from app.modules.identity.schemas import DeviceIn, Tokens
from app.modules.notify import service as notify

EMAIL_CODE_LIFE = timedelta(minutes=5)
ACTIVATION_LIFE = timedelta(hours=24)
REFRESH_LIFE = timedelta(days=30)
REUSE_GRACE = timedelta(seconds=60)  # a lost reply on a weak network must not sign people out
MAX_TRIES = 5
WRONG = AppError(401, "wrong_code", "The employee ID or code is not right, or the code has expired.")


def _hash(employee_id: uuid.UUID, kind: str, code: str) -> str:
    return keyed_hash(f"{employee_id}:{kind}:{code}")


async def _by_code(db: AsyncSession, employee_code: str) -> Employee | None:
    person = await db.scalar(
        select(Employee).where(Employee.employee_code == employee_code, Employee.status != "left")
    )
    return person if person and (person.left_on is None or person.left_on >= clock.today()) else None


async def _new_code(
    db: AsyncSession, employee_id: uuid.UUID, kind: str, code: str, life: timedelta
) -> LoginCode:
    """Only the newest code works. The employee row lock makes two requests at once wait for each other."""
    await db.execute(select(Employee.id).where(Employee.id == employee_id).with_for_update())
    await db.execute(
        update(LoginCode)
        .where(
            LoginCode.employee_id == employee_id,
            LoginCode.kind == kind,
            LoginCode.used_at.is_(None),
            LoginCode.replaced_at.is_(None),
        )
        .values(replaced_at=clock.now())
    )
    row = LoginCode(
        employee_id=employee_id,
        kind=kind,
        code_hash=_hash(employee_id, kind, code),
        expires_at=clock.now() + life,
    )
    db.add(row)
    await db.flush()
    return row


async def start(db: AsyncSession, employee_code: str) -> None:
    person = await _by_code(db, employee_code)
    if person is None or not person.email:
        return
    code = email_code()
    row = await _new_code(db, person.id, "email", code, EMAIL_CODE_LIFE)
    # The worker sends it. The code is encrypted, so the outbox table never shows it
    payload = {"to": person.email, "name": person.name, "secret": encrypt(code.encode()).decode()}
    await notify.enqueue(db, "email.login_code", payload, f"login-code:{row.id}")
    await db.commit()


async def make_activation_code(
    db: AsyncSession, actor_id: uuid.UUID | None, person: Employee
) -> tuple[str, LoginCode]:
    code = activation_code()
    row = await _new_code(db, person.id, "activation", code, ACTIVATION_LIFE)
    audit.record(db, actor_id, "activation_code.create", "employee", person.id)
    await db.commit()
    return code, row


async def verify(db: AsyncSession, employee_code: str, code: str, device: DeviceIn | None) -> Tokens:
    person = await _by_code(db, employee_code)
    if person is None:
        raise WRONG
    demo = get_settings().dev_login_code  # empty in production, checked at start-up
    if not (demo and same(code, demo.upper())):
        kind = "email" if len(code) == 6 and code.isdigit() else "activation"
        row = await db.scalar(
            select(LoginCode)
            .where(
                LoginCode.employee_id == person.id,
                LoginCode.kind == kind,
                LoginCode.used_at.is_(None),
                LoginCode.replaced_at.is_(None),
            )
            .with_for_update()
        )
        if row is None or row.expires_at <= clock.now() or row.tries >= MAX_TRIES:
            raise WRONG
        if not same(row.code_hash, _hash(person.id, kind, code)):
            if (
                kind == "email"
            ):  # 10 random letters can't be guessed, so a stranger must not be able to use them up
                row.tries += 1
                await db.commit()  # the wrong try must be counted even though we refuse
            raise WRONG
        row.used_at = clock.now()
    # One lock order everywhere: the employee row first
    await db.execute(select(Employee.id).where(Employee.id == person.id).with_for_update())
    device_id = await _register(db, person, device) if device else None
    session = Session(employee_id=person.id, device_id=device_id)
    db.add(session)
    if person.status == "invited":
        person.status = "active"
    await db.flush()
    audit.record(
        db, person.id, "login", "employee", person.id, after={"on": device.platform if device else "web"}
    )
    tokens = _issue(db, session.id, person.id)
    await db.commit()
    return tokens


async def _register(db: AsyncSession, person: Employee, device: DeviceIn) -> uuid.UUID:
    """One phone per person. The new one replaces the old one, and the supervisor is told."""
    old = await db.scalar(select(Device).where(Device.employee_id == person.id, Device.active))
    if old is not None:
        old.active = False
        await db.execute(
            update(Session)
            .where(Session.device_id == old.id, Session.revoked_at.is_(None))
            .values(revoked_at=clock.now())
        )
        await db.flush()
        supervisor = await db.scalar(
            select(Assignment.supervisor_id).where(
                Assignment.employee_id == person.id, Assignment.valid.contains(clock.today())
            )
        )
        notify.notify(
            db,
            supervisor,
            "device.new",
            f"{person.name} signed in on another phone",
            f"/employees/{person.id}",
            name=person.name,
        )
    row = Device(employee_id=person.id, **device.model_dump())
    db.add(row)
    await db.flush()
    return row.id


def _issue(db: AsyncSession, session_id: uuid.UUID, employee_id: uuid.UUID) -> Tokens:
    token = new_refresh_token()
    db.add(
        RefreshToken(
            session_id=session_id, token_hash=keyed_hash(token), expires_at=clock.now() + REFRESH_LIFE
        )
    )
    return Tokens(
        access_token=access_token(session_id, employee_id),
        refresh_token=token,
        expires_in=ACCESS_MINUTES * 60,
    )


async def refresh(db: AsyncSession, token: str) -> Tokens:
    gone = AppError(401, "signed_out", "Please sign in again.")
    this_one = RefreshToken.token_hash == keyed_hash(token)
    # The session first: two tokens of one session at once wait for each other here
    session = await db.scalar(
        select(Session)
        .join(RefreshToken, RefreshToken.session_id == Session.id)
        .where(this_one)
        .with_for_update(of=Session)
    )
    row = await db.scalar(select(RefreshToken).where(this_one)) if session else None
    if session is None or row is None:
        raise gone
    person = await db.get_one(Employee, session.employee_id)
    now = clock.now()
    if (
        session.revoked_at
        or row.expires_at <= now
        or person.status == "left"
        or (person.left_on and person.left_on < clock.today())
    ):
        raise gone
    copied = row.replaced_at is not None  # we took it for lost, but somebody has it
    if not copied and row.used_at is not None and now - row.used_at > REUSE_GRACE:
        newer = (
            RefreshToken.session_id == session.id,
            RefreshToken.id != row.id,
            RefreshToken.created_at >= row.used_at,
        )
        went_on = await db.scalar(
            select(RefreshToken.id).where(*newer, RefreshToken.used_at.is_not(None)).limit(1)
        )
        copied = went_on is not None
        # Nobody used what we sent back then: the reply was lost, however long ago. Those tokens are replaced
        await db.execute(
            update(RefreshToken).where(*newer, RefreshToken.used_at.is_(None)).values(replaced_at=now)
        )
        row.used_at = now  # the grace starts again, for requests that arrive together
    if copied:
        # Two people hold this login, and we can't tell who is the owner. End the whole session
        session.revoked_at = now
        audit.record(db, person.id, "session.reuse_detected", "employee", person.id)
        await db.commit()
        raise gone
    row.used_at = row.used_at or now
    tokens = _issue(db, session.id, person.id)
    await db.commit()
    return tokens


async def sign_out(db: AsyncSession, session_id: uuid.UUID) -> None:
    await db.execute(
        update(Session)
        .where(Session.id == session_id, Session.revoked_at.is_(None))
        .values(revoked_at=clock.now())
    )
    await db.commit()


async def end_everything(db: AsyncSession, employee_id: uuid.UUID) -> None:
    """Used when someone leaves. The caller commits."""
    await db.execute(
        update(Session)
        .where(Session.employee_id == employee_id, Session.revoked_at.is_(None))
        .values(revoked_at=clock.now())
    )
    await db.execute(
        update(Device).where(Device.employee_id == employee_id, Device.active).values(active=False)
    )
    await db.execute(
        update(LoginCode)
        .where(
            LoginCode.employee_id == employee_id, LoginCode.used_at.is_(None), LoginCode.replaced_at.is_(None)
        )
        .values(replaced_at=clock.now())
    )
