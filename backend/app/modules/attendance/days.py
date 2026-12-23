"""Saves the worked-out days. One function for one person or for everybody, so both give the same result."""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import Range, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.modules.attendance.models import AttendanceDay, Correction, MonthLock, Punch, PunchReview
from app.modules.attendance.rules import (
    DayFacts,
    LeaveFact,
    PunchFact,
    ShiftTimes,
    calculate,
    is_over,
    opens_at,
)
from app.modules.company import settings
from app.modules.employees.models import Assignment, Employee
from app.modules.leave.models import LeaveDay, LeaveRequest
from app.modules.notify import service as notify
from app.modules.workplace.models import Holiday, ShiftVersion

CHUNK = 200
MAX_DAYS = 70
SAVED = (
    "status",
    "worked_minutes",
    "late_minutes",
    "first_in",
    "last_out",
    "flags",
    "site_id",
    "shift_version_id",
)


def days_between(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


async def work_day(db: AsyncSession, employee_id: uuid.UUID, at: datetime) -> date:
    """Which day a punch belongs to: the day whose shift it falls in."""
    local = at.astimezone(clock.INDIA).date()
    q = (
        select(Assignment.valid, ShiftVersion.valid, ShiftVersion.start_time)
        .join(ShiftVersion, ShiftVersion.shift_id == Assignment.shift_id)
        .where(
            Assignment.employee_id == employee_id,
            Assignment.valid.overlaps(Range(local - timedelta(days=1), local + timedelta(days=2))),
        )
    )
    rows = (await db.execute(q)).all()
    before = (await settings.load(db, local))["attendance.day_opens_hours_before"]
    for day in (local - timedelta(days=1), local, local + timedelta(days=1)):
        for work, version, start in rows:
            if day in work and day in version:
                begins = opens_at(day, start, before)
                if begins <= at < begins + timedelta(days=1):
                    return day
    return local


async def everyone(db: AsyncSession, start: date, end: date) -> Sequence[uuid.UUID]:
    q = (
        select(Assignment.employee_id)
        .where(Assignment.valid.overlaps(Range(start, end, bounds="[]")))
        .distinct()
        .order_by(Assignment.employee_id)
    )
    return (await db.scalars(q)).all()


async def rebuild(
    db: AsyncSession, start: date, end: date, people: Iterable[uuid.UUID]
) -> list[tuple[uuid.UUID, date, str, str]]:
    """Work out the days again and save only what changed: (person, day, old status, new status).
    Locks the people first. The caller commits. Days in a locked month are left alone."""
    ids = sorted(set(people))
    days = days_between(start, end)
    if not ids or not days:
        return []
    if len(days) > MAX_DAYS:
        raise ValueError("too many days at once")
    await db.execute(select(Employee.id).where(Employee.id.in_(ids)).order_by(Employee.id).with_for_update())
    now = clock.now()
    span = Range(start, end, bounds="[]")

    works: dict[uuid.UUID, list[Assignment]] = defaultdict(list)
    for a in await db.scalars(
        select(Assignment)
        .where(Assignment.employee_id.in_(ids), Assignment.valid.overlaps(span))
        .execution_options(populate_existing=True)
    ):
        works[a.employee_id].append(a)
    shifts: dict[uuid.UUID, list[ShiftVersion]] = defaultdict(list)
    for v in await db.scalars(
        select(ShiftVersion)
        .where(ShiftVersion.valid.overlaps(span))
        .execution_options(populate_existing=True)
    ):
        shifts[v.shift_id].append(v)
    holidays = set(
        (await db.execute(select(Holiday.day, Holiday.site_id).where(Holiday.day.between(start, end)))).all()
    )
    locks = set(
        (
            await db.execute(
                select(MonthLock.month, MonthLock.site_id).where(
                    MonthLock.month.between(start.replace(day=1), end)
                )
            )
        ).all()
    )
    punches: dict[tuple[uuid.UUID, date], list[PunchFact]] = defaultdict(list)
    q = (
        select(
            Punch.employee_id,
            Punch.work_day,
            Punch.kind,
            Punch.trusted_time,
            Punch.source,
            Punch.needs_review,
            Punch.flags,
            PunchReview.decision,
        )
        .outerjoin(PunchReview, PunchReview.punch_id == Punch.id)
        .where(Punch.employee_id.in_(ids), Punch.work_day.between(start, end))
    )
    for person, day, kind, at, source, marked, flags, decision in (await db.execute(q)).all():
        punches[person, day].append(
            PunchFact(
                kind, at, source, bool(marked and decision is None), decision == "rejected", tuple(flags)
            )
        )
    corrections: dict[tuple[uuid.UUID, date], tuple[datetime, datetime | None]] = {}
    q2 = (
        select(Correction.employee_id, Correction.day, Correction.asked_in, Correction.asked_out)
        .where(
            Correction.employee_id.in_(ids),
            Correction.day.between(start, end),
            Correction.state == "approved",
        )
        .order_by(Correction.decided_at)
    )
    for person, day, asked_in, asked_out in (await db.execute(q2)).all():
        corrections[person, day] = (asked_in, asked_out)  # the newest wins
    leaves: dict[uuid.UUID, list[LeaveRequest]] = defaultdict(list)
    for r in await db.scalars(
        select(LeaveRequest).where(
            LeaveRequest.employee_id.in_(ids),
            LeaveRequest.state == "approved",
            LeaveRequest.start_day <= end,
            LeaveRequest.end_day >= start,
        )
    ):
        leaves[r.employee_id].append(r)
    counted = {
        (person, day): (paid or 0) < part
        for person, day, paid, part in (
            await db.execute(
                select(LeaveDay.employee_id, LeaveDay.day, LeaveDay.paid, LeaveDay.part).where(
                    LeaveDay.employee_id.in_(ids),
                    LeaveDay.day.between(start, end),
                    LeaveDay.paid.is_not(None),
                )
            )
        ).all()
    }
    saved = {
        (d.employee_id, d.day): d
        for d in await db.scalars(
            select(AttendanceDay)
            .where(AttendanceDay.employee_id.in_(ids), AttendanceDay.day.between(start, end))
            .execution_options(populate_existing=True)
        )
    }
    begins = (await settings.load(db))["attendance.starts_on"]
    days = [day for day in days if day >= begins]  # nobody is absent before the app was in use
    rules = {day: await settings.load(db, day) for day in days}

    changed: list[tuple[uuid.UUID, date, str, str]] = []
    rows: list[dict] = []
    for person in ids:
        for day in days:
            work = next((a for a in works[person] if day in a.valid), None)
            version = next((v for v in shifts[work.shift_id] if day in v.valid), None) if work else None
            old = saved.get((person, day))
            month = day.replace(day=1)
            if (work and (month, work.site_id) in locks) or (old and (month, old.site_id) in locks):
                continue
            rule = rules[day]
            leave = next((r for r in leaves[person] if r.start_day <= day <= r.end_day), None)
            facts = DayFacts(
                day=day,
                now=now,
                shift=ShiftTimes(
                    version.start_time, version.end_time, tuple(version.weekly_offs), version.half_day_minutes
                )
                if version
                else None,
                opens_hours_before=rule["attendance.day_opens_hours_before"],
                punches=tuple(punches[person, day]),
                correction=corrections.get((person, day)),
                duplicate_seconds=rule["attendance.duplicate_seconds"],
                holiday=(day, None) in holidays or (work is not None and (day, work.site_id) in holidays),
                leave=LeaveFact(leave.half, counted.get((person, day), False), (person, day) in counted)
                if leave
                else None,
                max_shift_hours=rule["attendance.max_shift_hours"],
                late_after_minutes=rule["attendance.late_after_minutes"],
            )
            result = calculate(facts)
            if result is None or work is None or version is None:
                if old is not None:
                    await db.execute(
                        delete(AttendanceDay).where(
                            AttendanceDay.employee_id == person, AttendanceDay.day == day
                        )
                    )
                    changed.append((person, day, old.status, ""))
                continue
            row = {
                "employee_id": person,
                "day": day,
                "site_id": work.site_id,
                "shift_version_id": version.id,
                "calculated_at": now,
                **vars(result),
            }
            if old is None or any(getattr(old, k) != row[k] for k in SAVED):
                rows.append(row)
                before = old.status if old else ""
                changed.append((person, day, before, result.status))
                recent = day >= clock.today() - timedelta(days=2)
                if (
                    result.status == "punch_missing"
                    and before != "punch_missing"
                    and is_over(facts)
                    and recent
                ):
                    notify.notify(
                        db,
                        person,
                        "punch.missing",
                        f"A punch is missing on {day:%d %b}. Tap to correct it",
                        f"/day/{day}",
                        day=day.isoformat(),
                    )
    for i in range(0, len(rows), 500):
        q3 = insert(AttendanceDay).values(rows[i : i + 500])
        await db.execute(
            q3.on_conflict_do_update(
                index_elements=["employee_id", "day"],
                set_={k: q3.excluded[k] for k in (*SAVED, "calculated_at")},
            )
        )
    return changed


async def rebuild_all(
    db: AsyncSession, start: date, end: date, people: Sequence[uuid.UUID] | None = None
) -> int:
    """Everybody, in groups with a commit after each, so nobody waits long for a lock."""
    ids = people if people is not None else await everyone(db, start, end)
    count = 0
    for first in range(0, len(days_between(start, end)), 31):
        a = start + timedelta(days=first)
        b = min(end, a + timedelta(days=30))
        for i in range(0, len(ids), CHUNK):
            count += len(await rebuild(db, a, b, ids[i : i + CHUNK]))
            await db.commit()
            db.expunge_all()
    return count
