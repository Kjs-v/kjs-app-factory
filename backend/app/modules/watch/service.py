"""Patterns that deserve a second look. They are hints, not proof: every one has an innocent explanation too.

New pattern: write a function that returns hints, and add it to ALL.
"""

import uuid
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.modules.attendance.models import Punch, PunchAttempt, PunchLocation
from app.modules.company import settings
from app.modules.employees.models import Employee
from app.modules.identity.models import Device
from app.modules.watch.schemas import Hint, Hints, Who

MANY = 5  # how often something has to happen before it is shown
TOP = 50
NEAR = 0.05  # this close above the limit is "only just the same face"


async def shared_phone(db: AsyncSession, since: date) -> list[Hint]:
    """Two people whose punches came from one phone."""
    used = (
        select(
            Device.install_id,
            func.max(Punch.work_day),
            func.count(),
            func.array_agg(Punch.employee_id.distinct()),
        )
        .join(Punch, Punch.device_id == Device.id)
        .where(Device.install_id != "", Punch.work_day >= since)
        .group_by(Device.install_id)
        .having(func.count(Punch.employee_id.distinct()) > 1)
        .order_by(func.max(Punch.work_day).desc())
        .limit(TOP)
    )
    return [_hint("shared_phone", people, n, last) for _, last, n, people in (await db.execute(used)).all()]


def _attempts(since: date, codes: list[str]):
    begin = datetime.combine(since, time(0), clock.INDIA)
    return PunchAttempt.created_at >= begin, PunchAttempt.code.in_(codes)


TRY_DAY = cast(func.timezone("Asia/Kolkata", PunchAttempt.created_at), Date)


async def refused_often(db: AsyncSession, since: date) -> list[Hint]:
    """Another face, or a head that never turns."""
    q = (
        select(PunchAttempt.employee_id, func.count(), func.max(TRY_DAY))
        .where(*_attempts(since, ["face_mismatch", "not_turned"]))
        .group_by(PunchAttempt.employee_id)
        .having(func.count() >= MANY)
        .order_by(func.count().desc())
        .limit(TOP)
    )
    return [_hint("refused_often", [p], n, last) for p, n, last in (await db.execute(q)).all()]


async def outside_often(db: AsyncSession, since: date) -> list[Hint]:
    """Counted in days: whoever is a little early presses the button more than once."""
    n_days = func.count(TRY_DAY.distinct())
    q = (
        select(PunchAttempt.employee_id, n_days, func.max(TRY_DAY))
        .where(*_attempts(since, ["outside_site"]))
        .group_by(PunchAttempt.employee_id)
        .having(n_days >= MANY)
        .order_by(n_days.desc())
        .limit(TOP)
    )
    return [_hint("outside_often", [p], n, last) for p, n, last in (await db.execute(q)).all()]


async def _flagged(db: AsyncSession, since: date, flag: str, least: int) -> list[Hint]:
    q = (
        select(Punch.employee_id, func.count(), func.max(Punch.work_day))
        .where(Punch.work_day >= since, Punch.flags.contains([flag]))
        .group_by(Punch.employee_id)
        .having(func.count() >= least)
        .order_by(func.count().desc())
        .limit(TOP)
    )
    return [_hint(flag, [p], n, last) for p, n, last in (await db.execute(q)).all()]


async def fake_location(db: AsyncSession, since: date) -> list[Hint]:
    """Accepted and marked, or refused."""
    found = {h.people[0].id: h for h in await _flagged(db, since, "fake_location", 1)}
    q = (
        select(PunchAttempt.employee_id, func.count(), func.max(TRY_DAY))
        .where(*_attempts(since, ["fake_location"]))
        .group_by(PunchAttempt.employee_id)
        .order_by(func.count().desc())
        .limit(TOP)
    )
    for person, n, last in (await db.execute(q)).all():
        hint = found.setdefault(person, _hint("fake_location", [person], 0, last))
        hint.count, hint.last = hint.count + n, max(hint.last, last)
    return sorted(found.values(), key=lambda h: -h.count)


async def clock_changed(db: AsyncSession, since: date) -> list[Hint]:
    return await _flagged(db, since, "clock_changed", 2)


async def same_spot(db: AsyncSession, since: date) -> list[Hint]:
    """Real GPS is never exactly the same (to 10 cm) on many days. A made-up place is."""
    n_days = func.count(Punch.work_day.distinct())
    spots = (
        select(Punch.employee_id, n_days.label("days"), func.max(Punch.work_day).label("last"))
        .join(PunchLocation, PunchLocation.punch_id == Punch.id)
        .where(Punch.work_day >= since)
        .group_by(Punch.employee_id, PunchLocation.lat, PunchLocation.lng)
        .having(n_days >= MANY)
        .subquery()
    )
    most = func.max(spots.c.days)
    q = (
        select(spots.c.employee_id, most, func.max(spots.c.last))
        .group_by(spots.c.employee_id)
        .order_by(most.desc())
        .limit(TOP)
    )
    return [_hint("same_spot", [p], n, last) for p, n, last in (await db.execute(q)).all()]


async def assisted_often(db: AsyncSession, since: date) -> list[Hint]:
    q = (
        select(Punch.employee_id, Punch.entered_by, func.count(), func.max(Punch.work_day))
        .where(Punch.work_day >= since, Punch.source == "supervisor")
        .group_by(Punch.employee_id, Punch.entered_by)
        .having(func.count() >= MANY)
        .order_by(func.count().desc())
        .limit(TOP)
    )
    return [_hint("assisted_often", [p], n, last, by) for p, by, n, last in (await db.execute(q)).all()]


async def face_close(db: AsyncSession, since: date) -> list[Hint]:
    """Often only just the same face: another person, or an old face photo."""
    limit = (await settings.load(db))["face.match_threshold"]
    q = (
        select(Punch.employee_id, func.count(), func.max(Punch.work_day))
        .where(Punch.work_day >= since, Punch.face_result == "match", Punch.face_score < limit + NEAR)
        .group_by(Punch.employee_id)
        .having(func.count() >= MANY)
        .order_by(func.count().desc())
        .limit(TOP)
    )
    return [_hint("face_close", [p], n, last) for p, n, last in (await db.execute(q)).all()]


ALL = (
    shared_phone,
    fake_location,
    same_spot,
    refused_often,
    outside_often,
    face_close,
    clock_changed,
    assisted_often,
)


def _hint(kind: str, people: Sequence[uuid.UUID], count: int, last: date, by: Any = None) -> Hint:
    """Names are filled in later, for all hints at once."""
    return Hint(
        kind=kind, people=[_id(p) for p in people], count=count, last=last, by=_id(by) if by else None
    )


def _id(id_: uuid.UUID) -> Who:
    return Who(id=id_, employee_code="", name="")


async def hints(db: AsyncSession, days: int) -> Hints:
    since = clock.today() - timedelta(days=days)
    items = [h for pattern in ALL for h in await pattern(db, since)]
    wanted = {w.id for h in items for w in [*h.people, *([h.by] if h.by else [])]}
    names = {
        e.id: Who(id=e.id, employee_code=e.employee_code, name=e.name)
        for e in await db.scalars(select(Employee).where(Employee.id.in_(wanted)))
    }
    for h in items:
        h.people = sorted((names[w.id] for w in h.people), key=lambda w: w.name)
        h.by = names[h.by.id] if h.by else None
    return Hints(since=since, items=items)
