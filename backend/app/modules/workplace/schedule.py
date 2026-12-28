"""Which site and shift does a person have on a day, and is it their weekly off? The only place that decides it.

Attendance, leave and the profile all ask here, so a new rule about shifts is added once.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.employees.models import Assignment
from app.modules.workplace.models import ShiftVersion


@dataclass(frozen=True)
class Plan:
    day: date
    work: Assignment
    version: ShiftVersion | None  # empty: the shift has no times on this day

    @property
    def weekly_off(self) -> bool:
        return self.version is not None and self.day.isoweekday() in self.version.weekly_offs


async def plans(
    db: AsyncSession, people: Iterable[uuid.UUID], start: date, end: date
) -> dict[tuple[uuid.UUID, date], Plan]:
    """Every day from start to end, both included. A day without a work site is not in the answer.
    Two queries, however many people and days."""
    span = Range(start, end, bounds="[]")
    works = (
        await db.scalars(
            select(Assignment)
            .where(Assignment.employee_id.in_(list(people)), Assignment.valid.overlaps(span))
            .execution_options(populate_existing=True)
        )
    ).all()
    versions: dict[uuid.UUID, list[ShiftVersion]] = defaultdict(list)
    for v in await db.scalars(
        select(ShiftVersion)
        .where(ShiftVersion.shift_id.in_({w.shift_id for w in works}), ShiftVersion.valid.overlaps(span))
        .execution_options(populate_existing=True)
    ):
        versions[v.shift_id].append(v)
    out: dict[tuple[uuid.UUID, date], Plan] = {}
    for i in range((end - start).days + 1):
        day = start + timedelta(days=i)
        for w in works:
            if day in w.valid:
                version = next((v for v in versions[w.shift_id] if day in v.valid), None)
                out[w.employee_id, day] = Plan(day, w, version)
    return out


async def plan(db: AsyncSession, employee_id: uuid.UUID, day: date) -> Plan | None:
    return (await plans(db, [employee_id], day, day)).get((employee_id, day))
