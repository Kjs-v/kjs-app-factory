"""Asking for leave, the two approvals (supervisor, then HR) and taking it back."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import Date, and_, cast, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import Range, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import AppError, bad, conflict, not_found
from app.modules.attendance import days as attendance
from app.modules.attendance.models import MonthLock
from app.modules.attendance.punching import supervisor_of
from app.modules.audit import service as audit
from app.modules.company import settings
from app.modules.employees.models import Assignment, Employee
from app.modules.identity.access import Me, reachable
from app.modules.leave.balances import balance, waiting
from app.modules.leave.models import LeaveDay, LeaveDecision, LeaveEntry, LeaveRequest, LeaveType
from app.modules.leave.rules import HALF, spread
from app.modules.leave.schemas import CancelIn, LeaveAskIn, LeaveDecisionIn, LeaveIn, Preview
from app.modules.notify import service as notify
from app.modules.workplace.models import Holiday, ShiftVersion

NIL = Decimal(0)


def dates(row: LeaveRequest) -> dict[str, str]:
    return {"start": row.start_day.isoformat(), "end": row.end_day.isoformat()}


def span(row: LeaveRequest, start: date | None = None) -> str:
    a, b = f"{start or row.start_day:%d %b}", f"{row.end_day:%d %b}"
    return a if a == b else f"{a} to {b}"


async def working_days(db: AsyncSession, employee_id: uuid.UUID, start: date, end: date) -> list[date]:
    """Weekly offs, holidays and days without a work site don't cost leave."""
    whole = Range(start, end, bounds="[]")
    rows = (
        await db.execute(
            select(Assignment.valid, Assignment.site_id, ShiftVersion.valid, ShiftVersion.weekly_offs)
            .join(
                ShiftVersion,
                and_(ShiftVersion.shift_id == Assignment.shift_id, ShiftVersion.valid.overlaps(whole)),
            )
            .where(Assignment.employee_id == employee_id, Assignment.valid.overlaps(whole))
        )
    ).all()
    free = set(
        (await db.execute(select(Holiday.day, Holiday.site_id).where(Holiday.day.between(start, end)))).all()
    )
    out = []
    for day in attendance.days_between(start, end):
        for work, site, version, offs in rows:
            if day in work and day in version:
                if day.isoweekday() not in offs and (day, None) not in free and (day, site) not in free:
                    out.append(day)
                break
    return out


async def _check(db: AsyncSession, body: LeaveIn) -> LeaveType:
    kind = await db.get(LeaveType, body.type_id)
    if kind is None or not kind.active:
        raise bad("no_leave_type", "This kind of leave is not available.")
    if body.end_day < body.start_day:
        raise bad("bad_dates", "The last day must not be before the first day.")
    if body.half and (body.start_day != body.end_day or not kind.half_day):
        raise bad("no_half_day", "A half day is only possible for one single day.")
    rules, today = await settings.load(db), clock.today()
    if body.start_day < today - timedelta(days=rules["leave.past_days"]):
        raise bad("too_old", f"You can ask for leave up to {rules['leave.past_days']} days back.")
    if body.end_day > today + timedelta(days=rules["leave.ahead_days"]):
        raise bad("too_far", f"You can ask for leave up to {rules['leave.ahead_days']} days ahead.")
    return kind


async def preview(db: AsyncSession, me: Me, body: LeaveIn) -> Preview:
    kind = await _check(db, body)
    count = len(await working_days(db, me.id, body.start_day, body.end_day)) * (HALF if body.half else 1)
    count = Decimal(count)
    if not kind.uses_balance:
        return Preview(days=count, available=None, extra=NIL)
    left = await balance(db, me.id, kind.id) - await waiting(db, me.id, kind.id)
    return Preview(days=count, available=left, extra=max(NIL, count - max(NIL, left)))


async def _not_locked(db: AsyncSession, request_id: uuid.UUID, start: date) -> None:
    month = await db.scalar(
        select(MonthLock.month)
        .join(Assignment, Assignment.site_id == MonthLock.site_id)
        .join(
            LeaveDay,
            and_(
                LeaveDay.employee_id == Assignment.employee_id,
                Assignment.valid.contains(LeaveDay.day),
                cast(func.date_trunc("month", LeaveDay.day), Date) == MonthLock.month,
            ),
        )
        .where(LeaveDay.request_id == request_id, LeaveDay.day >= start)
        .limit(1)
    )
    if month:
        raise conflict("month_locked", f"{month:%B %Y} is locked. HR has to unlock it first.")


async def ask(db: AsyncSession, me: Me, body: LeaveAskIn) -> uuid.UUID:
    kind = await _check(db, body)
    await _lock_person(db, me.id)
    days = await working_days(db, me.id, body.start_day, body.end_day)
    if not days:
        raise bad("no_working_days", "There is no working day in these dates.")
    part = HALF if body.half else Decimal(1)
    boss = await supervisor_of(db, me.id)
    if boss and await db.scalar(select(Employee.status).where(Employee.id == boss)) == "left":
        boss = None
    row = LeaveRequest(
        employee_id=me.id,
        **body.model_dump(),
        days=part * len(days),
        state="manager" if boss else "hr",
    )
    db.add(row)
    await db.flush()
    await _hold(db, row, days, part)
    await _not_locked(db, row.id, row.start_day)
    if boss is None:
        db.add(
            LeaveDecision(
                request_id=row.id, step="manager", decision="skipped", note="There is no supervisor"
            )
        )
    notify.notify(
        db,
        boss,
        "leave.new",
        f"{me.employee.name} asks for leave, {span(row)}",
        "/approvals",
        name=me.employee.name,
        **dates(row),
    )
    # The reason can be private (health), so it is not in the audit log or in any message
    audit.record(
        db, me.id, "leave.ask", "leave", row.id, after={"type": kind.code, "days": row.days, **dates(row)}
    )
    await db.commit()
    return row.id


async def _lock_person(db: AsyncSession, employee_id: uuid.UUID) -> None:
    await db.execute(select(Employee.id).where(Employee.id == employee_id).with_for_update())


async def _hold(db: AsyncSession, row: LeaveRequest, days: list[date], part: Decimal) -> None:
    """Take the days. Somebody who already has leave on one of them is refused by the primary key."""
    got = (
        await db.scalars(
            insert(LeaveDay)
            .values(
                [{"employee_id": row.employee_id, "day": d, "request_id": row.id, "part": part} for d in days]
            )
            .on_conflict_do_nothing()
            .returning(LeaveDay.day)
        )
    ).all()
    if len(got) != len(days):
        taken = min(set(days) - set(got))
        raise conflict("leave_overlap", f"There is already leave on {taken:%d %b %Y}.")


async def _load(db: AsyncSession, request_id: uuid.UUID, employee_id: uuid.UUID) -> LeaveRequest:
    await _lock_person(db, employee_id)
    row = await db.get(LeaveRequest, request_id, with_for_update=True, populate_existing=True)
    if row is None:
        raise not_found("Leave")
    return row


async def cancel(db: AsyncSession, me: Me, request_id: uuid.UUID, body: CancelIn) -> str:
    """Before HR's approval it is simply taken back. Afterwards HR has to agree."""
    owner = await db.scalar(select(LeaveRequest.employee_id).where(LeaveRequest.id == request_id))
    if owner != me.id:
        raise not_found("Leave")
    row = await _load(db, request_id, me.id)
    if row.state in ("manager", "hr"):
        await db.execute(delete(LeaveDay).where(LeaveDay.request_id == row.id))
        row.state = "cancelled"
        audit.record(db, me.id, "leave.cancel", "leave", row.id)
        await db.commit()
        return "cancelled"
    if row.state != "approved":
        raise conflict("already_decided", "Somebody has already decided on this request.")
    start = body.from_day or row.start_day
    if not row.start_day <= start <= row.end_day:
        raise bad("bad_dates", "Choose a day inside the leave.")
    await _not_locked(db, row.id, start)
    row.cancel_from = start
    audit.record(db, me.id, "leave.cancel_ask", "leave", row.id, after={"from": start})
    await db.commit()
    return "asked"


async def decide(db: AsyncSession, me: Me, request_id: uuid.UUID, body: LeaveDecisionIn) -> None:
    owner = await db.scalar(select(LeaveRequest.employee_id).where(LeaveRequest.id == request_id))
    if owner is None:
        raise not_found("Leave")
    person = await reachable(db, me, ("leave.decide", "leave.approve_hr"), owner, not_self=True)
    row = await _load(db, request_id, person.id)
    kind = await db.get_one(LeaveType, row.type_id)
    step = "cancel" if row.cancel_from else row.state
    if step not in ("manager", "hr", "cancel") or (body.step and body.step != step):
        raise conflict("already_decided", "Somebody has already decided on this request.")
    if not body.approve and len(body.note) < 3:
        raise bad("reason_needed", "Please say why you reject this request.")
    if step == "manager":
        await _may_stand_in(db, me, person.id, body.note)
    elif not await _reaches(db, me, "leave.approve_hr", person.id):
        raise AppError(403, "not_allowed", "Only HR can decide on this now.")

    decision = "approved" if body.approve else "rejected"
    db.add(
        LeaveDecision(
            request_id=row.id,
            step=step,
            decision=decision,
            decided_by=me.id,
            note=body.note or None,
            decided_at=clock.now(),
        )
    )
    # Read before it changes: a shortened leave has another last day
    text, facts, result = span(row), dates(row), decision
    if row.cancel_from:
        text, facts = span(row, row.cancel_from), {**facts, "start": row.cancel_from.isoformat()}
    if step == "cancel":
        result = "cancelled" if body.approve else "kept"
        if body.approve:
            await _take_back(db, me, row, kind)
        else:
            row.cancel_from = None
    elif not body.approve:
        row.state = "rejected"
        await db.execute(delete(LeaveDay).where(LeaveDay.request_id == row.id))
    elif step == "manager":
        row.state, result = "hr", "to_hr"
    else:
        await _approve(db, me, row, kind, body.extra_as)
    audit.record(
        db,
        me.id,
        f"leave.{step}_{decision}",
        "leave",
        row.id,
        after={
            "employee": person.employee_code,
            "days": row.days,
            "paid": row.paid_days,
            "extra": row.extra_as,
        },
    )
    words = {
        "approved": f"Your leave {text} is approved",
        "rejected": f"Your leave {text} was rejected",
        "to_hr": f"Your supervisor agreed to your leave {text}. HR decides next",
        "cancelled": f"Your leave {text} was taken back",
        "kept": f"Your leave {text} was not taken back",
    }
    notify.notify(db, person.id, "leave.decided", words[result], "/leave", result=result, **facts)
    await db.commit()


async def _reaches(db: AsyncSession, me: Me, permission: str, employee_id: uuid.UUID) -> bool:
    q = select(Employee.id).where(Employee.id == employee_id, me.reach(permission, Employee.id))
    return await db.scalar(q) is not None


async def _may_stand_in(db: AsyncSession, me: Me, employee_id: uuid.UUID, note: str) -> None:
    """The first step belongs to the supervisor. HR can decide for one who is away, but has to say why."""
    if await supervisor_of(db, employee_id) == me.id:
        return
    if not await _reaches(db, me, "leave.approve_hr", employee_id):
        return  # another manager of this team or site
    if len(note) < 3:
        raise bad("stand_in_note", "The supervisor normally decides first. Write why you decide instead.")


async def _approve(
    db: AsyncSession, me: Me, row: LeaveRequest, kind: LeaveType, extra_as: str | None
) -> None:
    """HR said yes: count again (a holiday may be new), charge the balance and fill the attendance."""
    part = HALF if row.half else Decimal(1)
    await db.execute(delete(LeaveDay).where(LeaveDay.request_id == row.id))
    days = await working_days(db, row.employee_id, row.start_day, row.end_day)
    if not days:
        raise bad("no_working_days", "There is no working day in these dates any more. Reject the request.")
    await _hold(db, row, days, part)
    await _not_locked(db, row.id, row.start_day)
    row.days = part * len(days)
    paid = row.days if kind.paid else NIL
    if kind.uses_balance:
        left = max(NIL, await balance(db, row.employee_id, kind.id))
        if row.days > left:
            if extra_as is None:
                raise bad(
                    "choose_extra",
                    f"Only {left:g} of {row.days:g} days are in the balance. Choose what happens with the rest.",
                )
            row.extra_as = extra_as
            paid = row.days if extra_as == "advance" else left
        if paid:
            db.add(
                LeaveEntry(
                    employee_id=row.employee_id,
                    type_id=kind.id,
                    days=-paid,
                    kind="used",
                    day=row.start_day,
                    request_id=row.id,
                    created_by=me.id,
                    dedupe_key=f"used:{row.id}",
                )
            )
    row.paid_days, row.state = paid, "approved"
    for day, amount in spread([(d, part) for d in days], paid).items():
        await db.execute(
            update(LeaveDay).where(LeaveDay.request_id == row.id, LeaveDay.day == day).values(paid=amount)
        )
    await _refresh(db, row.employee_id, row.start_day, row.end_day)


async def _take_back(db: AsyncSession, me: Me, row: LeaveRequest, kind: LeaveType) -> None:
    """All days from `cancel_from` on. Attendance is worked out again, so punches on those days count."""
    assert row.cancel_from is not None
    start, end = row.cancel_from, row.end_day
    await _not_locked(db, row.id, start)
    gone = (
        await db.scalars(
            delete(LeaveDay)
            .where(LeaveDay.request_id == row.id, LeaveDay.day >= start)
            .returning(LeaveDay.paid)
        )
    ).all()
    back = sum((p or NIL for p in gone), NIL)
    if back and kind.uses_balance:
        db.add(
            LeaveEntry(
                employee_id=row.employee_id,
                type_id=kind.id,
                days=back,
                kind="returned",
                day=row.start_day,  # the same year as the days it gives back
                request_id=row.id,
                created_by=me.id,
                dedupe_key=f"returned:{row.id}:{start}",
            )
        )
    kept = (
        await db.execute(
            select(LeaveDay.day, LeaveDay.part, LeaveDay.paid).where(LeaveDay.request_id == row.id)
        )
    ).all()
    row.cancel_from = None
    if kept:
        row.end_day = max(d for d, _, _ in kept)
        row.days = sum((p for _, p, _ in kept), NIL)
        row.paid_days = sum((p or NIL for _, _, p in kept), NIL)
    else:
        row.state, row.paid_days = "cancelled", None
    await _refresh(db, row.employee_id, start, end)


async def end_with(db: AsyncSession, me: Me, employee_id: uuid.UUID, last: date) -> None:
    """The person leaves the company: leave after the last working day is taken back and its days return."""
    rows = await db.scalars(
        select(LeaveRequest)
        .where(
            LeaveRequest.employee_id == employee_id,
            LeaveRequest.state.in_(("manager", "hr", "approved")),
            LeaveRequest.end_day > last,
        )
        .order_by(LeaveRequest.id)
        .with_for_update()
    )
    for row in rows.all():
        after = last + timedelta(days=1)
        before = dates(row)
        if row.state == "approved":
            asked = row.cancel_from
            row.cancel_from = max(row.start_day, after)
            await _take_back(db, me, row, await db.get_one(LeaveType, row.type_id))
            if asked and row.state == "approved" and asked <= row.end_day:
                row.cancel_from = asked  # the earlier part still waits for HR
        else:
            await db.execute(delete(LeaveDay).where(LeaveDay.request_id == row.id, LeaveDay.day >= after))
            left = await db.scalar(select(func.sum(LeaveDay.part)).where(LeaveDay.request_id == row.id))
            if left:
                row.end_day, row.days = last, left
            else:
                row.state = "cancelled"
        audit.record(
            db, me.id, "leave.end_with_job", "leave", row.id, before, {**dates(row), "state": row.state}
        )


async def _refresh(db: AsyncSession, employee_id: uuid.UUID, start: date, end: date) -> None:
    await db.flush()
    end = min(end, clock.today())
    while start <= end:
        stop = min(end, start + timedelta(days=59))
        await attendance.rebuild(db, start, stop, [employee_id])
        start = stop + timedelta(days=1)


def visible(me: Me):
    """Whose leave the caller may see as a supervisor or HR."""
    return or_(me.reach("leave.decide", Employee.id), me.reach("leave.approve_hr", Employee.id))
