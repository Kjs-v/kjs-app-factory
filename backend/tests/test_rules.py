"""The day calculation, without a database."""

from datetime import date, datetime, time, timedelta

import pytest

from app.core import geo
from app.core.clock import INDIA
from app.modules.attendance.rules import DayFacts, PunchFact, ShiftTimes, calculate

DAY = date(2026, 12, 16)  # Wednesday
GENERAL = ShiftTimes(time(9), time(18), (7,), 270)
NIGHT = ShiftTimes(time(21), time(6), (7,), 270)


def at(hour: int, minute: int = 0, day: date = DAY) -> datetime:
    return datetime.combine(day, time(hour, minute), INDIA)


def run(*punches, now=None, **kw):
    facts = {
        "day": DAY,
        "now": now or at(12, day=DAY + timedelta(days=2)),
        "shift": GENERAL,
        "opens_hours_before": 5,
    }
    return calculate(DayFacts(**{**facts, **kw}, punches=tuple(punches)))


def i(h, m=0, **kw):
    return PunchFact("in", at(h, m), **kw)


def o(h, m=0, **kw):
    return PunchFact("out", at(h, m), **kw)


def test_full_day():
    r = run(i(9), o(18))
    assert (r.status, r.worked_minutes, r.late_minutes) == ("present", 540, 0)


def test_break_is_not_work():
    assert run(i(9), o(13), i(14), o(18)).worked_minutes == 480


def test_order_of_arrival_does_not_matter():
    assert run(o(18), i(14), o(13), i(9)) == run(i(9), o(13), i(14), o(18))


@pytest.mark.parametrize(("minutes", "status"), [(269, "half_day"), (270, "present")])
def test_half_day_edge(minutes, status):
    assert run(i(9), PunchFact("out", at(9) + timedelta(minutes=minutes))).status == status


def test_double_tap_counts_once():
    assert run(i(9), PunchFact("in", at(9) + timedelta(seconds=40)), o(18)).worked_minutes == 540


def test_missing_out_never_guesses():
    r = run(i(9))
    assert (r.status, r.worked_minutes, r.last_out) == ("punch_missing", 0, None)


def test_out_without_in():
    assert run(o(18)).status == "punch_missing"


def test_two_ins_far_apart():
    assert run(i(9), i(14), o(18)).status == "punch_missing"


def test_longer_than_16_hours():
    assert run(i(5), o(22)).status == "punch_missing"


def test_open_day():
    assert run(now=at(8)) is None
    r = run(i(9), now=at(11))
    assert r.status == "working" and "inside" in r.flags
    r = run(i(9), o(13), now=at(13, 30))
    assert r.status == "working" and "inside" not in r.flags
    assert run(i(9), o(18), now=at(19)).status == "present"


def test_empty_days():
    assert run().status == "absent"
    assert run(holiday=True).status == "holiday"
    assert run(day=date(2026, 12, 20), now=at(12, day=date(2026, 12, 23))).status == "weekly_off"
    assert run(shift=None) is None


def test_work_on_holiday_counts():
    r = run(i(9), o(11), holiday=True)
    assert r.status == "present" and "worked_on_holiday" in r.flags


def test_waiting_and_rejected():
    assert run(i(9, waiting=True), o(18)).status == "needs_review"
    assert run(i(9, rejected=True), o(18)).status == "punch_missing"
    assert run(i(9, rejected=True)).status == "absent"


def test_correction_to_an_earlier_out():
    r = run(i(9), o(20), correction=(at(9), at(18)))
    assert (r.status, r.worked_minutes, r.last_out) == ("present", 540, at(18))


def test_correction_replaces_but_later_punches_count():
    r = run(i(11), correction=(at(9), at(18)))
    assert (r.status, r.worked_minutes, r.first_in) == ("present", 540, at(9))
    assert run(i(11), i(19), o(20), correction=(at(9), at(18))).worked_minutes == 600
    r = run(i(11), o(18), correction=(at(9), None))
    assert (r.status, r.worked_minutes) == ("present", 540)


def test_night_shift_stays_on_one_day():
    r = calculate(
        DayFacts(
            day=DAY,
            now=at(23, day=DAY + timedelta(days=1)),
            shift=NIGHT,
            opens_hours_before=5,
            punches=(PunchFact("in", at(21)), PunchFact("out", at(6, day=DAY + timedelta(days=1)))),
        )
    )
    assert (r.status, r.worked_minutes) == ("present", 540)


def test_late_is_only_information():
    r = run(i(9, 25), o(18))
    assert (r.status, r.late_minutes) == ("present", 25)
    assert run(i(9, 10), o(18)).late_minutes == 0


CIRCLE = geo.Circle(26.8467, 80.9462, 100, 30, 100)


def north(metres: float) -> float:
    return CIRCLE.lat + metres / 111_195


@pytest.mark.parametrize(
    ("metres", "accuracy", "problem"),
    [
        (0, 10, None),
        (99, 5, None),
        (120, 5, "outside_site"),
        (125, 28, None),
        (140, 28, "outside_site"),
        (125, 90, None),  # inside the 30 m tolerance
        (150, 90, "outside_site"),  # a bad reading doesn't widen the gate
        (400, 1000, "weak_gps"),
        (0, 500, "weak_gps"),
        (5000, 1000, "outside_site"),
        (0, None, "weak_gps"),
    ],
)
def test_circle(metres, accuracy, problem):
    assert geo.check(CIRCLE, north(metres), CIRCLE.lng, accuracy)[0] == problem


def test_no_location():
    assert geo.check(CIRCLE, None, None, None) == ("no_location", None)
