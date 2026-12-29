"""The one place that decides a person's site, shift and weekly off on a day."""

import uuid
from datetime import date, time

from sqlalchemy import event, select
from sqlalchemy.dialects.postgresql import Range

from app.core.db import SessionLocal, engine
from app.models import employees, workplace
from app.modules.workplace import schedule

D = date(2026, 12, 16)  # Wednesday


async def move(person, day: date, shift_id: uuid.UUID) -> None:
    """Another shift from a day on."""
    async with SessionLocal() as s:
        old = await s.scalar(
            select(employees.Assignment).where(
                employees.Assignment.employee_id == person.id, employees.Assignment.valid.contains(day)
            )
        )
        site, boss = old.site_id, old.supervisor_id
        old.valid = Range(old.valid.lower, day)
        await s.flush()
        s.add(
            employees.Assignment(
                employee_id=person.id,
                site_id=site,
                shift_id=shift_id,
                supervisor_id=boss,
                valid=Range(day, None),
            )
        )
        await s.commit()


async def test_a_person_changes_shift_from_a_day(world, db):
    await move(world.worker, D, world.night.id)
    got = await schedule.plans(db, [world.worker.id], date(2026, 12, 15), D)
    assert [p.version.start_time for p in got.values()] == [time(9), time(21)]


async def test_new_shift_times_start_on_their_day(world, db):
    async with SessionLocal() as s:
        old = await s.scalar(
            select(workplace.ShiftVersion).where(workplace.ShiftVersion.shift_id == world.shift.id)
        )
        old.valid = Range(old.valid.lower, D)
        await s.flush()
        s.add(
            workplace.ShiftVersion(
                shift_id=world.shift.id,
                valid=Range(D, None),
                start_time=time(10),
                end_time=time(18),
                weekly_offs=[3],
                half_day_minutes=240,
            )
        )
        await s.commit()
    got = await schedule.plans(db, [world.worker.id], date(2026, 12, 13), D)
    assert got[world.worker.id, date(2026, 12, 15)].version.start_time == time(9)
    assert got[world.worker.id, D].version.start_time == time(10)
    # Sunday under the old times, Wednesday under the new ones
    assert [day for (_, day), p in got.items() if p.weekly_off] == [date(2026, 12, 13), D]


async def test_no_plan_before_joining_and_for_strangers(world, db):
    assert await schedule.plan(db, world.worker.id, date(2025, 12, 31)) is None
    assert await schedule.plan(db, uuid.uuid4(), D) is None
    assert await schedule.plans(db, [], D, D) == {}


async def test_two_queries_for_any_number_of_people(world, db):
    seen = []

    def note(*args):
        seen.append(args[2])

    event.listen(engine.sync_engine, "before_cursor_execute", note)
    try:
        people = [world.worker.id, world.other.id, world.nightly.id, world.boss.id]
        got = await schedule.plans(db, people, date(2026, 12, 1), date(2026, 12, 31))
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", note)
    assert len(got) == 4 * 31 and len(seen) == 2
