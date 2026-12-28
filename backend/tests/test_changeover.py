"""Changing from a night shift to a morning shift: every punch lands on its own day."""

import asyncio
import uuid
from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import IntegrityError

from app.core import clock
from app.core.clock import INDIA
from app.core.db import SessionLocal
from app.models import attendance, workplace
from app.modules.attendance.rules import opens_at
from app.modules.attendance.workday import Earlier, Window, day_now, day_of_in, day_of_out
from tests.conftest import india
from tests.test_schedule import move

D = date(2026, 12, 16)  # Wednesday
NEXT = D + timedelta(days=1)
LONGEST, TAP = timedelta(hours=20), timedelta(seconds=60)


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), INDIA)


def window(day: date, start: time, end: time) -> Window:
    last = day + timedelta(days=1) if end < start else day
    return Window(day, opens_at(day, start, 5), opens_at(day, start, 0), opens_at(last, end, 0))


A = (time(6, 30), time(14, 30))
G = (time(9, 30), time(18))
B = (time(14, 30), time(22))
C = (time(22), time(6, 30))
NIGHT = Earlier(D, "in", at(D, 21, 55))


@pytest.mark.parametrize(
    "today, tomorrow, when, day",
    [
        (C, A, at(D, 21, 55), D),
        (C, A, at(NEXT, 6, 25), NEXT),  # the bug: this was counted on the day before
        (C, G, at(NEXT, 9, 20), NEXT),
        (C, B, at(NEXT, 14, 20), NEXT),
        (B, A, at(NEXT, 6, 25), NEXT),
        (C, A, at(NEXT, 0, 30), D),  # late for the night
        (C, A, at(NEXT, 2, 30), D),  # very late, and nearer to the morning
        (B, A, at(NEXT, 5), NEXT),
        (C, C, at(NEXT, 6, 25), D),
        (A, A, at(NEXT, 6, 25), NEXT),
    ],
)
def test_in_goes_to_the_shift_that_starts_nearest(today, tomorrow, when, day):
    assert day_of_in(when, [window(D, *today), window(NEXT, *tomorrow)]) == day


def test_back_from_a_break_is_not_a_new_day():
    windows = [window(D, *C), window(NEXT, *A)]
    seen = [NIGHT, Earlier(D, "out", at(NEXT, 3, 30))]
    assert day_of_in(at(NEXT, 4), windows, seen) == D
    assert day_of_in(at(NEXT, 6, 33), windows, [*seen, Earlier(D, "out", at(NEXT, 6, 31))]) == NEXT


def test_back_from_a_break_during_overtime():
    windows = [window(D, *B), window(NEXT, *A)]
    seen = [Earlier(D, "in", at(D, 14, 30)), Earlier(D, "out", at(NEXT, 1, 45))]
    assert day_of_in(at(NEXT, 2, 15), windows, seen) == D
    assert day_of_in(at(NEXT, 6, 20), windows, seen) == NEXT


def test_out_closes_the_open_shift():
    windows = [window(D, *C), window(NEXT, *A)]
    assert day_of_out(at(NEXT, 6, 32), windows, [NIGHT], LONGEST, TAP) == D
    assert day_of_out(at(NEXT, 14, 30), windows, [NIGHT], LONGEST, TAP) == D  # 8 hours of overtime
    morning = Earlier(NEXT, "in", at(NEXT, 6, 40))
    assert day_of_out(at(NEXT, 14, 31), windows, [NIGHT, morning], LONGEST, TAP) == NEXT
    late = Earlier(D, "out", at(NEXT, 14, 30))
    assert day_of_out(at(NEXT, 14, 30) + TAP, windows, [NIGHT, late], LONGEST, TAP) == D  # a double tap


def test_out_without_an_in_goes_to_the_shift_that_ends_nearest():
    windows = [window(D, *C), window(NEXT, *A)]
    assert day_of_out(at(NEXT, 6, 32), windows, [], LONGEST, TAP) == D
    assert day_of_out(at(NEXT, 14, 31), windows, [], LONGEST, TAP) == NEXT
    old = Earlier(D, "in", at(D, 6, 30))  # yesterday's out was forgotten: 32 hours is not one shift
    assert day_of_out(at(NEXT, 14, 31), [window(D, *A), window(NEXT, *A)], [old], LONGEST, TAP) == NEXT


def test_the_phone_shows_the_open_shift_until_the_next_one():
    windows = [window(D, *C), window(NEXT, *A)]
    assert day_now(at(NEXT, 5), windows, [NIGHT], LONGEST) == D
    # Still inside: the button must say "out", also when somebody else entered the punch-in
    assert day_now(at(NEXT, 6, 35), windows, [NIGHT], LONGEST) == D
    left = Earlier(D, "out", at(NEXT, 6, 36))
    assert day_now(at(NEXT, 6, 37), windows, [NIGHT, left], LONGEST) == NEXT
    forgotten = Earlier(D, "in", at(D, 14, 30))
    assert day_now(at(NEXT, 6, 20), [window(D, *B), window(NEXT, *A)], [forgotten], LONGEST) == NEXT
    assert day_now(at(NEXT, 12), [window(D, *C), window(NEXT, *C)], [NIGHT], LONGEST) == D


async def morning_from(world, person, day: date) -> None:
    async with SessionLocal() as s:
        shift = workplace.Shift(name="Morning")
        s.add(shift)
        await s.flush()
        s.add(
            workplace.ShiftVersion(
                shift_id=shift.id,
                valid=Range(date(2020, 1, 1), None),
                start_time=time(6),
                end_time=time(14),
                half_day_minutes=240,
            )
        )
        await s.commit()
        id_ = shift.id
    await move(person, day, id_)


async def test_night_then_morning(world):
    await morning_from(world, world.nightly, NEXT)
    for kind, day, hour, minute in (
        ("in", D, 20, 55),
        ("out", NEXT, 6, 2),
        ("in", NEXT, 6, 4),
        ("out", NEXT, 14, 1),
    ):
        clock.set_for_tests(india(day, hour, minute))
        await world.nightly.punch(kind)
    first, second = await world.nightly.day(D), await world.nightly.day(NEXT)
    assert (first["summary"]["status"], first["summary"]["worked_minutes"]) == ("present", 547)
    assert (second["summary"]["status"], second["summary"]["worked_minutes"]) == ("present", 477)


async def test_offline_out_that_arrives_before_the_in(world):
    await morning_from(world, world.nightly, NEXT)
    clock.set_for_tests(india(NEXT, 6, 30))
    await world.nightly.punch("out", at=india(NEXT, 6, 2), offline=True)
    await world.nightly.punch("in", at=india(D, 20, 55), offline=True)
    assert [p["kind"] for p in (await world.nightly.day(D))["punches"]] == ["in", "out"]
    assert (await world.nightly.day(NEXT))["punches"] == []


async def test_a_double_shift_keeps_all_its_hours(world):
    clock.set_for_tests(india(D, 9))
    await world.worker.punch("in")
    clock.set_for_tests(india(NEXT, 4, 30))  # after the next day has opened
    await world.worker.punch("out")
    clock.set_for_tests(india(NEXT, 5))
    day = await world.worker.day(D)
    assert (day["summary"]["status"], day["summary"]["worked_minutes"]) == ("present", 1170)


async def test_a_correction_may_be_longer_than_16_hours(world):
    clock.set_for_tests(india(NEXT, 8))

    async def ask(out: datetime):
        body = {
            "day": str(D),
            "asked_in": india(D, 9).isoformat(),
            "asked_out": out.isoformat(),
            "reason": "Forgot to punch",
        }
        return await world.worker.post("/corrections", json=body)

    assert (await ask(india(NEXT, 5, 30))).json()["code"] == "bad_times"
    assert (await ask(india(NEXT, 3))).status_code < 300


async def test_the_database_refuses_a_correction_over_24_hours(world, db):
    db.add(
        attendance.Correction(
            employee_id=world.worker.id,
            day=D,
            asked_in=india(D, 9),
            asked_out=india(NEXT, 9, 1),
            reason="Too long",
        )
    )
    with pytest.raises(IntegrityError):
        await db.flush()


async def test_the_same_hours_are_not_corrected_onto_two_days(world):
    await morning_from(world, world.nightly, NEXT)
    clock.set_for_tests(india(D, 20, 55))
    await world.nightly.punch("in")
    clock.set_for_tests(india(NEXT, 6, 2))
    await world.nightly.punch("out")
    clock.set_for_tests(india(NEXT, 15))

    async def ask(hour: int, minute: int):
        body = {
            "day": str(NEXT),
            "asked_in": india(NEXT, hour, minute).isoformat(),
            "asked_out": india(NEXT, 14).isoformat(),
            "reason": "Forgot to punch",
        }
        return await world.nightly.post("/corrections", json=body)

    assert (await ask(1, 35)).json()["code"] == "wrong_day"
    assert (await ask(6, 3)).status_code == 201


async def test_in_and_out_at_the_same_moment_stay_on_one_day(world):
    """The phone sends the waiting punch-in while the supervisor enters the punch-out."""
    await morning_from(world, world.nightly, NEXT)
    clock.set_for_tests(india(NEXT, 6, 5))
    body = {
        "client_event_id": str(uuid.uuid4()),
        "employee_id": str(world.nightly.id),
        "kind": "out",
        "reason": "Phone is broken",
    }
    await asyncio.gather(
        world.nightly.punch("in", at=india(D, 20, 55), offline=True),
        world.boss.post("/punches/assisted", json=body),
    )
    assert [p["kind"] for p in (await world.nightly.day(D))["punches"]] == ["in", "out"]
