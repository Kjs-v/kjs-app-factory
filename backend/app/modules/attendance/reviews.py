"""Decisions: marked punches, corrections and month locks. Nobody decides on their own."""

import uuid
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import AppError, bad, conflict, not_found
from app.core.storage import get_storage
from app.modules.attendance import days
from app.modules.attendance.models import AttendanceDay, Correction, MonthLock, Punch, PunchPhoto, PunchReview
from app.modules.attendance.punching import REVIEW, supervisor_of
from app.modules.attendance.schemas import CorrectionIn, DecisionIn, MonthLockIn
from app.modules.attendance.workday import could_start
from app.modules.audit import service as audit
from app.modules.company import settings
from app.modules.employees import service as employees
from app.modules.employees.models import Employee
from app.modules.identity.access import Me, reachable
from app.modules.notify import service as notify
from app.modules.workplace.models import Site


async def _lock_person(db: AsyncSession, employee_id: uuid.UUID) -> None:
    await db.execute(select(Employee.id).where(Employee.id == employee_id).with_for_update())


async def _month_open(db: AsyncSession, employee_id: uuid.UUID, day: date, *, gone_ok: bool = False) -> None:
    work = await employees.work_on(db, employee_id, day)
    if work is None and gone_ok:
        return  # after the last working day: it changes no day, but it must not wait forever
    if work is None:
        raise bad("not_employed", "This person had no work site on that day.")
    if await db.scalar(
        select(MonthLock.id).where(MonthLock.site_id == work.site.id, MonthLock.month == day.replace(day=1))
    ):
        raise conflict("month_locked", f"{day:%B %Y} is locked. HR has to unlock it first.")


async def _punch(
    db: AsyncSession, me: Me, permission: str, punch_id: uuid.UUID, *, not_self: bool
) -> tuple[Punch, Employee]:
    punch = await db.get(Punch, punch_id)
    if punch is None:
        raise not_found("Punch")
    return punch, await reachable(db, me, permission, punch.employee_id, not_self=not_self)


async def decide_punch(db: AsyncSession, me: Me, punch_id: uuid.UUID, body: DecisionIn) -> None:
    punch, person = await _punch(db, me, "punches.review", punch_id, not_self=True)
    if not punch.needs_review:
        raise conflict("nothing_to_decide", "This punch doesn't need a decision.")
    if not body.approve and len(body.note) < 3:
        raise bad("reason_needed", "Please say why you reject this punch.")
    await _lock_person(db, person.id)
    await _month_open(db, person.id, punch.work_day, gone_ok=True)
    decision = "accepted" if body.approve else "rejected"
    done = await db.scalar(
        insert(PunchReview)
        .values(
            punch_id=punch.id,
            decision=decision,
            decided_by=me.id,
            note=body.note or None,
            decided_at=clock.now(),
        )
        .on_conflict_do_nothing()
        .returning(PunchReview.punch_id)
    )
    if done is None:
        raise conflict("already_decided", "Somebody has already decided on this punch.")
    audit.record(
        db,
        me.id,
        f"punch.{decision}",
        "punch",
        punch.id,
        after={"employee": person.employee_code, "note": body.note},
    )
    notify.notify(
        db,
        person.id,
        "punch.decided",
        f"Your punch on {punch.work_day:%d %b} was {decision}",
        f"/day/{punch.work_day}",
        day=punch.work_day.isoformat(),
        result=decision,
    )
    await days.rebuild(db, punch.work_day, punch.work_day, [person.id])
    await db.commit()


async def face_was_approved(db: AsyncSession, me: Me, employee_id: uuid.UUID) -> None:
    """Punches that waited only because the face photo was new are fine now. The caller commits and holds the lock."""
    q = (
        select(Punch)
        .outerjoin(PunchReview, PunchReview.punch_id == Punch.id)
        .where(
            Punch.employee_id == employee_id,
            Punch.needs_review,
            PunchReview.punch_id.is_(None),
            Punch.flags.contains(["face_unapproved"]),
        )
    )
    touched = set()
    for punch in (await db.scalars(q)).all():
        if (
            set(punch.flags) & REVIEW != {"face_unapproved"}
            or "offline" in punch.flags
            or "locked_month" in punch.flags
        ):
            continue
        db.add(
            PunchReview(
                punch_id=punch.id,
                decision="accepted",
                decided_by=me.id,
                note="Face photo approved",
                decided_at=clock.now(),
            )
        )
        touched.add(punch.work_day)
    await db.flush()
    for day in sorted(touched):
        await days.rebuild(db, day, day, [employee_id])


async def photo(db: AsyncSession, me: Me, punch_id: uuid.UUID) -> bytes:
    _, person = await _punch(db, me, "punches.review", punch_id, not_self=False)
    key = await db.scalar(select(PunchPhoto.file_key).where(PunchPhoto.punch_id == punch_id))
    data = await get_storage().get(key) if key else None
    if data is None:
        raise not_found("Photo")
    audit.record(db, me.id, "punch.photo_view", "punch", punch_id, after={"employee": person.employee_code})
    await db.commit()
    return data


async def _no_overlap(
    db: AsyncSession, employee_id: uuid.UUID, day: date, start: datetime, end: datetime | None
) -> None:
    """The same hours must not count on two days."""
    near = [day - timedelta(days=1), day + timedelta(days=1)]
    q = select(AttendanceDay.day).where(
        AttendanceDay.employee_id == employee_id,
        AttendanceDay.day.in_(near),
        AttendanceDay.first_in < (end or start),
        AttendanceDay.last_out > start,
    )
    if other := await db.scalar(q.limit(1)):
        raise bad("wrong_day", f"These times overlap the work on {other:%d %b}. Correct that day first.")


async def ask_correction(db: AsyncSession, me: Me, body: CorrectionIn) -> uuid.UUID:
    today = clock.today()
    limit = (await settings.load(db))["attendance.correction_days"]
    longest = (await settings.load(db, body.day))["attendance.max_shift_hours"]
    if body.day > today:
        raise bad("future", "This day hasn't happened yet.")
    if body.day < today - timedelta(days=limit):
        raise bad("too_old", f"You can only correct the last {limit} days. Please ask HR.")
    now = clock.now()
    if body.asked_in > now or (body.asked_out and body.asked_out > now):
        raise bad("future", "The times can't be in the future.")
    if body.asked_out and not body.asked_in < body.asked_out <= body.asked_in + timedelta(hours=longest):
        raise bad("bad_times", f"Out must be after in, and at most {longest} hours later.")
    if not await could_start(db, me.id, body.day, body.asked_in):
        raise bad("wrong_day", "The time in doesn't belong to this day's shift.")
    await _lock_person(db, me.id)
    await _month_open(db, me.id, body.day)
    await _no_overlap(db, me.id, body.day, body.asked_in, body.asked_out)
    if await db.scalar(
        select(Correction.id).where(
            Correction.employee_id == me.id, Correction.day == body.day, Correction.state == "pending"
        )
    ):
        raise conflict("already_asked", "You already asked for a correction of this day.")
    row = Correction(employee_id=me.id, **body.model_dump())
    db.add(row)
    await db.flush()
    notify.notify(
        db,
        await supervisor_of(db, me.id),
        "correction.new",
        f"{me.employee.name} asks for a correction",
        "/approvals",
        name=me.employee.name,
    )
    audit.record(db, me.id, "correction.ask", "correction", row.id, after=body.model_dump())
    await db.commit()
    return row.id


async def decide_correction(db: AsyncSession, me: Me, correction_id: uuid.UUID, body: DecisionIn) -> None:
    owner = await db.scalar(select(Correction.employee_id).where(Correction.id == correction_id))
    if owner is None:
        raise not_found("Correction")
    person = await reachable(db, me, "corrections.decide", owner, not_self=True)
    await _lock_person(db, person.id)
    row = await db.get(Correction, correction_id, with_for_update=True, populate_existing=True)
    if row is None or row.state != "pending":
        raise conflict("already_decided", "Somebody has already decided on this request.")
    if not body.approve and len(body.note) < 3:
        raise bad("reason_needed", "Please say why you reject this request.")
    if body.approve:
        await _month_open(db, person.id, row.day, gone_ok=True)
        await _no_overlap(db, person.id, row.day, row.asked_in, row.asked_out)
        for kind, at in (("in", row.asked_in), ("out", row.asked_out)):
            if at is not None:
                db.add(
                    Punch(
                        client_event_id=uuid.uuid4(),
                        employee_id=person.id,
                        payload_hash="correction",
                        kind=kind,
                        work_day=row.day,
                        trusted_time=at,
                        received_at=clock.now(),
                        source="correction",
                        correction_id=row.id,
                        entered_by=me.id,
                        reason=row.reason,
                    )
                )
    row.state, row.decided_by, row.decided_at, row.decision_note = (
        "approved" if body.approve else "rejected",
        me.id,
        clock.now(),
        body.note or None,
    )
    audit.record(
        db,
        me.id,
        f"correction.{row.state}",
        "correction",
        row.id,
        after={"employee": person.employee_code, "day": row.day, "note": body.note},
    )
    notify.notify(
        db,
        person.id,
        "correction.decided",
        f"Your correction for {row.day:%d %b} was {row.state}",
        f"/day/{row.day}",
        day=row.day.isoformat(),
        result=row.state,
    )
    await db.flush()
    await days.rebuild(db, row.day, row.day, [person.id])
    await db.commit()


async def cancel_correction(db: AsyncSession, me: Me, correction_id: uuid.UUID) -> None:
    row = await db.scalar(
        select(Correction)
        .where(Correction.id == correction_id, Correction.employee_id == me.id)
        .with_for_update()
    )
    if row is None:
        raise not_found("Correction")
    if row.state != "pending":
        raise conflict("already_decided", "Somebody has already decided on this request.")
    row.state = "cancelled"
    audit.record(db, me.id, "correction.cancel", "correction", row.id)
    await db.commit()


async def set_lock(db: AsyncSession, me: Me, body: MonthLockIn) -> None:
    month = body.month.replace(day=1)
    if month >= clock.today().replace(day=1):
        raise bad("month_not_over", "Only a month that is over can be locked.")
    sites = (
        await db.scalars(select(Site).where(Site.id.in_(body.site_ids)).order_by(Site.id).with_for_update())
    ).all()
    if len(sites) != len(set(body.site_ids)):
        raise not_found("Site")
    after = (month + timedelta(days=32)).replace(day=1)
    if body.lock:
        open_days = await db.scalar(
            select(func.count())
            .select_from(AttendanceDay)
            .where(
                AttendanceDay.site_id.in_(body.site_ids),
                AttendanceDay.day >= month,
                AttendanceDay.day < after,
                AttendanceDay.status.in_(["needs_review", "working"]),
            )
        )
        if open_days:
            raise conflict("open_days", f"{open_days} days still wait for a decision. Decide on them first.")
        await db.execute(
            insert(MonthLock)
            .values(
                [
                    {"month": month, "site_id": s.id, "locked_by": me.id, "locked_at": clock.now()}
                    for s in sites
                ]
            )
            .on_conflict_do_nothing()
        )
    else:
        for lock in (
            await db.scalars(
                select(MonthLock).where(MonthLock.month == month, MonthLock.site_id.in_(body.site_ids))
            )
        ).all():
            await db.delete(lock)
        payload = {
            "start": month.isoformat(),
            "end": (after - timedelta(days=1)).isoformat(),
            "site_ids": [str(s.id) for s in sites],
        }
        await notify.enqueue(db, "days.rebuild", payload, f"rebuild:unlock:{uuid.uuid4()}")
    audit.record(
        db,
        me.id,
        "month.lock" if body.lock else "month.unlock",
        "month",
        month,
        after={"sites": [s.name for s in sites], "reason": body.reason},
    )
    await db.commit()


def month_of(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m").date()  # noqa: DTZ007
    except ValueError:
        raise AppError(422, "bad_month", "Send the month like 2026-12.") from None
