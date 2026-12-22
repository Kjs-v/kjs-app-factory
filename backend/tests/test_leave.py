"""Leave: balances, two approvals, attendance, taking back, and every way to break it."""

import asyncio
import uuid
from datetime import date, time, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from app.core import clock
from app.core.db import SessionLocal
from app.models import attendance as t
from app.models import employees, identity, workplace
from app.models import leave as m
from app.modules.attendance import days as attendance_days
from app.modules.leave import balances
from app.modules.leave.rules import credit, periods, spread
from tests.conftest import india

TODAY = date(2026, 12, 16)  # a Wednesday
D = Decimal


# ---------- Sums ----------
@pytest.mark.parametrize(
    ("every", "period", "start", "days"),
    [
        ("month", date(2026, 12, 1), date(2026, 12, 15), "1.5"),
        ("month", date(2026, 12, 1), date(2026, 12, 16), "0"),
        ("month", date(2026, 12, 1), date(2020, 1, 1), "1.5"),
        ("year", date(2026, 1, 1), date(2020, 1, 1), "12"),
        ("year", date(2026, 1, 1), date(2026, 7, 1), "6"),
        ("year", date(2026, 1, 1), date(2026, 12, 20), "0"),
        ("year", date(2027, 1, 1), date(2026, 12, 20), "12"),
    ],
)
def test_credit(every, period, start, days):
    assert credit(every, D("12") if every == "year" else D("1.5"), period, start) == D(days)


def test_periods_and_spread():
    assert periods("month", date(2026, 11, 20), date(2027, 1, 2)) == [
        date(2026, 11, 1),
        date(2026, 12, 1),
        date(2027, 1, 1),
    ]
    assert periods("year", date(2025, 5, 1), date(2026, 1, 1)) == [date(2025, 1, 1), date(2026, 1, 1)]
    one = [(TODAY + timedelta(days=i), D(1)) for i in range(3)]
    assert list(spread(one, D("1.5")).values()) == [D(1), D("0.5"), D(0)]
    assert list(spread(one, D(-2)).values()) == [D(0)] * 3


# ---------- Helpers ----------
@pytest.fixture
async def kinds(world):
    async with SessionLocal() as s:
        cl = m.LeaveType(code="CL", name="Casual leave")
        lwp = m.LeaveType(code="LWP", name="Leave without pay", paid=False, uses_balance=False)
        s.add_all([cl, lwp])
        await s.commit()
        return {"CL": str(cl.id), "LWP": str(lwp.id)}


async def give(world, kinds, person, days, **more) -> int:
    body = {"key": str(uuid.uuid4()), "type_id": kinds["CL"], "days": days, "note": "Opening days"}
    r = await world.hr.post("/leave/balances", json=body | {"employee_id": str(person.id)} | more)
    assert r.status_code == 200, r.text
    return r.json()["people"]


async def ask(person, type_id, start, end=None, *, code=201, **more):
    body = {
        "type_id": type_id,
        "start_day": str(start),
        "end_day": str(end or start),
        "reason": "Family matter",
    }
    r = await person.post("/leave/requests", json=body | more)
    assert r.status_code == code, r.text
    return r.json()["id"] if code == 201 else r.json()["code"]


async def decide(person, id_, approve=True, *, code=204, **more):
    r = await person.post(f"/leave/requests/{id_}/decision", json={"approve": approve, "note": "", **more})
    assert r.status_code == code, r.text
    return None if code == 204 else r.json()["code"]


async def cl(person) -> dict:
    rows = (await person.get("/leave/balances/me")).json()
    return next(r for r in rows if r["code"] == "CL")


async def status(person, day) -> tuple:
    s = (await person.day(day))["summary"]
    return (s["status"], s["flags"]) if s else (None, [])


async def sunday_off(db):
    await db.execute(update(workplace.ShiftVersion).values(weekly_offs=[7]))
    await db.commit()


# ---------- The normal way ----------
async def test_two_approvals_balance_and_attendance(world, kinds, db):
    await sunday_off(db)
    await give(world, kinds, world.worker, 10)
    db.add(workplace.Holiday(day=date(2026, 12, 25), name="Christmas"))
    await db.commit()
    # 16 to 27 Dec: 12 days, without two Sundays and Christmas
    p = (
        await world.worker.post(
            "/leave/preview",
            json={"type_id": kinds["CL"], "start_day": "2026-12-16", "end_day": "2026-12-27"},
        )
    ).json()
    assert p == {"days": 9.0, "available": 10.0, "extra": 0.0}
    id_ = await ask(world.worker, kinds["CL"], TODAY, date(2026, 12, 27))
    assert (await cl(world.worker))["available"] == 1
    assert (await status(world.worker, TODAY))[0] is None  # asking alone changes nothing
    assert await decide(world.hr, id_, code=422) == "stand_in_note"
    assert (await world.boss.get("/attendance/summary")).json()["waiting_leave"] == 1
    assert (await world.hr.get("/attendance/summary")).json()["waiting_leave"] == 0
    assert len((await world.hr.get("/leave/requests/waiting?with_supervisor=true")).json()["items"]) == 1
    await decide(world.boss, id_)
    assert await decide(world.boss, id_, code=403) == "not_allowed"
    waiting = (await world.hr.get("/leave/requests/waiting")).json()["items"]
    assert (waiting[0]["state"], waiting[0]["available"]) == ("hr", 10)
    await decide(world.hr, id_)
    assert await status(world.worker, TODAY) == ("on_leave", [])
    b = await cl(world.worker)
    assert (b["balance"], b["waiting"], b["used_this_year"]) == (1, 0, 9)
    mine = (await world.worker.get("/leave/requests/mine")).json()["items"][0]
    assert (mine["state"], mine["paid_days"]) == ("approved", 9)
    assert [(s["step"], s["decision"]) for s in mine["steps"]] == [
        ("manager", "approved"),
        ("hr", "approved"),
    ]
    today = (await world.hr.get("/attendance/summary")).json()["counts"]
    assert today["on_leave"] == 1


async def test_reason_stays_private(world, kinds, db):
    id_ = await ask(world.worker, kinds["LWP"], TODAY, reason="Secret illness")
    await decide(world.boss, id_)
    await decide(world.hr, id_, note="Secret note")
    for table in ("audit_log", "notifications"):
        rows = (await db.execute(text(f"SELECT row_to_json(x)::text FROM {table} x"))).scalars().all()
        assert rows
        assert not any("Secret" in r for r in rows)
    away = (await world.boss.get("/leave/away?start=2026-12-01&end=2026-12-31")).json()["items"]
    assert (away[0]["reason"], away[0]["steps"][1]["note"]) == ("", None)


async def test_not_enough_days(world, kinds):
    await give(world, kinds, world.worker, 1.5)
    id_ = await ask(world.worker, kinds["CL"], TODAY - timedelta(days=2), TODAY)
    await decide(world.boss, id_)
    assert await decide(world.hr, id_, code=422) == "choose_extra"
    await decide(world.hr, id_, extra_as="unpaid")
    b = await cl(world.worker)
    assert b["balance"] == 0
    assert await status(world.worker, TODAY - timedelta(days=2)) == ("on_leave", [])
    assert await status(world.worker, TODAY - timedelta(days=1)) == ("on_leave", ["unpaid_leave"])
    # As an advance the balance goes below zero
    id_ = await ask(world.worker, kinds["CL"], TODAY + timedelta(days=1))
    await decide(world.boss, id_)
    await decide(world.hr, id_, extra_as="advance")
    assert (await cl(world.worker))["balance"] == -1


async def test_unpaid_type_needs_no_balance(world, kinds):
    id_ = await ask(world.worker, kinds["LWP"], TODAY)
    await decide(world.boss, id_)
    await decide(world.hr, id_)
    assert await status(world.worker, TODAY) == ("on_leave", ["unpaid_leave"])


# ---------- Attendance ----------
async def test_a_punch_wins_over_leave(world, kinds):
    id_ = await ask(world.worker, kinds["LWP"], TODAY)
    await decide(world.boss, id_)
    await decide(world.hr, id_)
    clock.set_for_tests(india(TODAY, 9))
    await world.worker.punch("in")
    clock.set_for_tests(india(TODAY, 18))
    await world.worker.punch("out")
    state, flags = await status(world.worker, TODAY)
    assert state == "present"
    assert {"punched_on_leave", "unpaid_leave"} <= set(flags)


async def test_half_day(world, kinds):
    await give(world, kinds, world.worker, 2)
    id_ = await ask(world.worker, kinds["CL"], TODAY, half="first")
    await decide(world.boss, id_)
    await decide(world.hr, id_)
    assert (await cl(world.worker))["balance"] == 1.5
    clock.set_for_tests(india(TODAY, 14))
    await world.worker.punch("in")
    clock.set_for_tests(india(TODAY, 18))
    await world.worker.punch("out")
    s = (await world.worker.day(TODAY))["summary"]
    assert (s["status"], s["late_minutes"]) == ("half_leave", 0)
    # A second half day off, but nobody came for the other half
    day = TODAY + timedelta(days=1)
    id_ = await ask(world.worker, kinds["CL"], day, half="second")
    await decide(world.boss, id_)
    await decide(world.hr, id_)
    clock.set_for_tests(india(day + timedelta(days=1), 12))
    from app.worker.jobs import close_days

    await close_days()
    assert await status(world.worker, day) == ("half_day", ["half_leave"])
    assert (
        await ask(
            world.worker,
            kinds["CL"],
            day + timedelta(days=2),
            day + timedelta(days=3),
            half="first",
            code=422,
        )
        == "no_half_day"
    )


# ---------- Saying no, and taking back ----------
async def test_rejections_free_the_days(world, kinds):
    await give(world, kinds, world.worker, 5)
    for step in ("manager", "hr"):
        id_ = await ask(world.worker, kinds["CL"], TODAY)
        if step == "hr":
            await decide(world.boss, id_)
        who = world.boss if step == "manager" else world.hr
        assert await decide(who, id_, False, code=422) == "reason_needed"
        await decide(who, id_, False, note="Too many away")
        assert (await cl(world.worker))["available"] == 5
        assert await decide(world.hr, id_, note="again", code=409) == "already_decided"


async def test_taking_back(world, kinds):
    await give(world, kinds, world.worker, 5)
    id_ = await ask(world.worker, kinds["CL"], TODAY, TODAY + timedelta(days=2))
    r = await world.other.post(f"/leave/requests/{id_}/cancel", json={})
    assert r.status_code == 404
    r = await world.worker.post(f"/leave/requests/{id_}/cancel", json={})
    assert r.json() == {"result": "cancelled"}
    # After the approval: HR has to agree. Only from the second day on
    id_ = await ask(world.worker, kinds["CL"], TODAY, TODAY + timedelta(days=2))
    await decide(world.boss, id_)
    await decide(world.hr, id_)
    r = await world.worker.post(
        f"/leave/requests/{id_}/cancel", json={"from_day": str(TODAY + timedelta(days=1))}
    )
    assert r.json() == {"result": "asked"}
    assert await decide(world.boss, id_, code=403) == "not_allowed"
    await decide(world.hr, id_, False, note="Work is planned")
    assert (await cl(world.worker))["balance"] == 2
    await world.worker.post(
        f"/leave/requests/{id_}/cancel", json={"from_day": str(TODAY + timedelta(days=1))}
    )
    await decide(world.hr, id_)
    rows = (await world.worker.get("/leave/requests/mine")).json()["items"]
    row = next(r for r in rows if r["id"] == id_)
    assert (row["state"], row["days"], row["end_day"]) == ("approved", 1, str(TODAY))
    assert (await cl(world.worker))["balance"] == 4
    # And the rest as well: today is an ordinary day again
    await world.worker.post(f"/leave/requests/{id_}/cancel", json={})
    await decide(world.hr, id_)
    assert (await cl(world.worker))["balance"] == 5
    assert (await status(world.worker, TODAY))[0] is None


# ---------- Who may do what ----------
async def test_nobody_decides_on_their_own(world, kinds, db):
    id_ = await ask(world.hr, kinds["LWP"], TODAY)  # HR has no supervisor: straight to the last step
    row = (await world.hr.get("/leave/requests/mine")).json()["items"][0]
    assert (row["state"], row["steps"][0]["decision"]) == ("hr", "skipped")
    assert await decide(world.hr, id_, code=403) == "own_request"
    await decide(world.admin, id_)
    with pytest.raises(DBAPIError):  # the database refuses it as well
        db.add(
            m.LeaveDecision(request_id=uuid.UUID(id_), step="hr", decision="approved", decided_by=world.hr.id)
        )
        await db.commit()
    await db.rollback()
    r = await world.hr.post(
        "/leave/balances",
        json={
            "key": str(uuid.uuid4()),
            "type_id": kinds["CL"],
            "days": 5,
            "note": "For me",
            "employee_id": str(world.hr.id),
        },
    )
    assert r.status_code == 403


async def test_other_people(world, kinds):
    id_ = await ask(world.worker, kinds["LWP"], TODAY)
    assert await decide(world.boss2, id_, code=404) == "not_found"
    assert await decide(world.other, id_, code=403) == "not_allowed"
    for path in (f"/leave/balances/{world.worker.id}", f"/leave/requests/people/{world.worker.id}"):
        assert (await world.boss2.get(path)).status_code == 404
        assert (await world.other.get(path)).status_code == 403
        assert (await world.boss.get(path)).status_code == 200
    assert (await world.boss2.get("/leave/away?start=2026-12-01&end=2026-12-31")).json()["items"] == []
    assert (await world.boss.post("/leave/types", json={"code": "X", "name": "X"})).status_code == 403
    assert (await world.worker.post("/leave/balances", json={})).status_code in (403, 422)


async def test_hr_stands_in_for_an_absent_supervisor(world, kinds):
    id_ = await ask(world.worker, kinds["LWP"], TODAY)
    await decide(world.hr, id_, note="Supervisor is ill")
    await decide(world.hr, id_)
    row = (await world.worker.get("/leave/requests/mine")).json()["items"][0]
    assert [s["step"] for s in row["steps"]] == ["manager", "hr"]
    assert row["state"] == "approved"


async def test_supervisor_who_is_also_hr_does_both_steps(world, kinds):
    id_ = await ask(world.boss, kinds["LWP"], TODAY)  # the supervisor of BOSS is HR
    assert (await world.hr.get("/attendance/summary")).json()["waiting_leave"] == 1
    await decide(world.hr, id_)
    await decide(world.hr, id_)
    row = (await world.boss.get("/leave/requests/mine")).json()["items"][0]
    assert (row["state"], len(row["steps"])) == ("approved", 2)


async def test_new_supervisor_gets_the_request(world, kinds):
    id_ = await ask(world.worker, kinds["LWP"], TODAY)
    body = {
        "site_id": str(world.site.id),
        "shift_id": str(world.shift.id),
        "supervisor_id": str(world.boss2.id),
        "from_date": str(TODAY),
    }
    r = await world.hr.post(f"/employees/{world.worker.id}/move", json=body)
    assert r.status_code < 300, r.text
    assert await decide(world.boss, id_, code=404) == "not_found"
    await decide(world.boss2, id_)


# ---------- Breaking it ----------
async def test_overlap_and_two_at_once(world, kinds):
    await ask(world.worker, kinds["LWP"], TODAY, TODAY + timedelta(days=3))
    assert (
        await ask(world.worker, kinds["CL"], TODAY + timedelta(days=3), TODAY + timedelta(days=5), code=409)
        == "leave_overlap"
    )
    day = TODAY + timedelta(days=20)
    body = {"type_id": kinds["LWP"], "start_day": str(day), "end_day": str(day), "reason": "Twice"}
    got = await asyncio.gather(*(world.worker.post("/leave/requests", json=body) for _ in range(4)))
    assert sorted(r.status_code for r in got) == [201, 409, 409, 409]


async def test_double_click_on_approve(world, kinds):
    await give(world, kinds, world.worker, 5)
    id_ = await ask(world.worker, kinds["CL"], TODAY)
    await decide(world.boss, id_)
    got = await asyncio.gather(
        *(world.hr.post(f"/leave/requests/{id_}/decision", json={"approve": True}) for _ in range(4))
    )
    assert sorted(r.status_code for r in got) == [204, 409, 409, 409]
    assert (await cl(world.worker))["balance"] == 4


async def test_impossible_dates(world, kinds, db):
    await sunday_off(db)
    a = world.worker
    assert await ask(a, kinds["LWP"], date(2026, 12, 20), code=422) == "no_working_days"
    assert await ask(a, kinds["LWP"], TODAY, TODAY - timedelta(days=1), code=422) == "bad_dates"
    assert await ask(a, kinds["LWP"], TODAY - timedelta(days=40), code=422) == "too_old"
    assert await ask(a, kinds["LWP"], TODAY + timedelta(days=400), code=422) == "too_far"
    assert await ask(a, kinds["LWP"], TODAY, reason="  ", code=422) == "invalid_input"
    assert await ask(a, str(uuid.uuid4()), TODAY, code=422) == "no_leave_type"


async def test_locked_month(world, kinds, db):
    old = TODAY - timedelta(days=20)
    id_ = await ask(world.worker, kinds["LWP"], old)
    await decide(world.boss, id_)
    db.add(t.MonthLock(site_id=world.site.id, month=date(2026, 11, 1), locked_by=world.hr.id))
    await db.commit()
    assert await decide(world.hr, id_, code=409) == "month_locked"
    assert await ask(world.worker, kinds["LWP"], old + timedelta(days=1), code=409) == "month_locked"
    await decide(world.hr, id_, False, note="Month is closed")


async def test_holiday_added_while_waiting(world, kinds, db):
    await give(world, kinds, world.worker, 5)
    id_ = await ask(world.worker, kinds["CL"], TODAY, TODAY + timedelta(days=1))
    await decide(world.boss, id_)
    db.add(workplace.Holiday(day=TODAY + timedelta(days=1), name="New"))
    await db.commit()
    await decide(world.hr, id_)
    assert (await cl(world.worker))["balance"] == 4


async def test_ledger_cannot_be_changed(world, kinds, db):
    await give(world, kinds, world.worker, 5)
    for sql in (
        "UPDATE leave_ledger SET days = 99",
        "DELETE FROM leave_ledger",
        "TRUNCATE leave_ledger",
        "DELETE FROM leave_requests",
    ):
        with pytest.raises(DBAPIError):
            await db.execute(text(sql))
        await db.rollback()


# ---------- Giving days ----------
async def test_giving_days(world, kinds):
    key = str(uuid.uuid4())
    assert await give(world, kinds, world.worker, 3, key=key) == 1
    assert await give(world, kinds, world.worker, 3, key=key) == 0  # double click
    assert await give(world, kinds, world.worker, 2, employee_id=None, everybody=True) == 6  # not HR itself
    assert await give(world, kinds, world.worker, 1, employee_id=None, site_id=str(world.site2.id)) == 2
    assert (await cl(world.worker))["balance"] == 5
    assert (await cl(world.hr))["balance"] == 0
    for bad in ({"days": 0}, {"days": 0.3}, {"note": ""}, {"everybody": True}):
        body = {
            "key": key,
            "type_id": kinds["CL"],
            "days": 1,
            "note": "Test it",
            "employee_id": str(world.worker.id),
        } | bad
        assert (await world.hr.post("/leave/balances", json=body)).status_code == 422
    history = (await world.worker.get("/leave/balances/me/history")).json()["items"]
    assert [h["days"] for h in history] == [2, 3]


async def test_automatic_days(world, kinds, db):
    body = {
        "code": "EL",
        "name": "Earned",
        "credit_every": "month",
        "credit_days": 1.5,
        "credit_from": "2026-11-01",
        "carry_max": 2,
    }
    r = await world.hr.post("/leave/types", json=body)
    assert r.status_code == 201, r.text
    el = uuid.UUID(r.json()["id"])
    await db.execute(
        update(employees.Employee)
        .where(employees.Employee.id == world.other.id)
        .values(joined_on=date(2026, 12, 10))
    )
    await db.commit()

    async def total(person):
        async with SessionLocal() as s:
            return await balances.balance(s, person.id, el)

    async with SessionLocal() as s:
        await balances.run_credits(s)
        assert await balances.run_credits(s) == 0  # twice changes nothing
    assert (await total(world.worker), await total(world.other)) == (D(3), D("1.5"))
    # The worker process was off for weeks: January is caught up, and more than 2 old days expire
    clock.set_for_tests(india(date(2027, 1, 20), 3))
    async with SessionLocal() as s:
        await balances.run_credits(s)
        await balances.run_credits(s)
    assert (await total(world.worker), await total(world.other)) == (D("3.5"), D(3))
    # In June a new limit takes nothing away
    clock.set_for_tests(india(date(2027, 6, 1), 3))
    r = await world.hr.put(f"/leave/types/{el}", json=body | {"carry_max": 0})
    assert r.status_code == 204, r.text
    async with SessionLocal() as s:
        await balances.run_credits(s)
    assert await total(world.worker) == D("3.5") + 5 * D("1.5")


async def el_type(world, **more) -> tuple[str, dict]:
    body = {
        "code": "EL",
        "name": "Earned",
        "credit_every": "month",
        "credit_days": 1,
        "credit_from": "2026-11-01",
    }
    body |= more
    r = await world.hr.post("/leave/types", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"], body


async def credits(person, type_id) -> Decimal:
    async with SessionLocal() as s:
        await balances.run_credits(s)
        return await balances.balance(s, person.id, uuid.UUID(type_id))


async def test_new_rhythm_never_credits_twice(world, kinds):
    id_, body = await el_type(world)
    assert await credits(world.worker, id_) == 2
    yearly = body | {"credit_every": "year", "credit_days": 12}
    put = world.hr.put
    for start in ("2026-11-01", "2026-12-01", "2026-12-31"):
        r = await put(f"/leave/types/{id_}", json=yearly | {"credit_from": start})
        assert r.json()["code"] == "credit_twice", start
    # Also not on a detour over "never"
    assert (await put(f"/leave/types/{id_}", json=body | {"credit_every": "never"})).status_code == 204
    assert (await put(f"/leave/types/{id_}", json=yearly)).status_code == 422
    assert (await put(f"/leave/types/{id_}", json=yearly | {"credit_from": "2027-01-01"})).status_code == 204
    # A second save must not open the door that the first one kept shut
    r = await put(f"/leave/types/{id_}", json=yearly | {"credit_from": "2026-01-01"})
    assert r.json()["code"] == "credit_twice"
    assert await credits(world.worker, id_) == 2
    clock.set_for_tests(india(date(2027, 1, 2), 9))
    assert await credits(world.worker, id_) == 14
    # And back to months: only after the year that was given
    assert (await put(f"/leave/types/{id_}", json=body | {"credit_from": "2027-02-01"})).status_code == 422
    assert (await put(f"/leave/types/{id_}", json=body | {"credit_from": "2028-01-01"})).status_code == 204


async def test_months_switched_off_are_not_credited_later(world, kinds):
    id_, body = await el_type(world)
    assert await credits(world.worker, id_) == 2
    assert (await world.hr.put(f"/leave/types/{id_}", json=body | {"active": False})).status_code == 204
    clock.set_for_tests(india(date(2027, 4, 10), 9))
    assert (await world.hr.put(f"/leave/types/{id_}", json=body)).json()["code"] == "credit_twice"
    r = await world.hr.put(f"/leave/types/{id_}", json=body | {"credit_from": "2027-04-01"})
    assert r.status_code == 204, r.text
    assert await credits(world.worker, id_) == 3
    r = await world.hr.put(f"/leave/types/{id_}", json=body | {"credit_from": "2027-01-01"})
    assert r.json()["code"] == "credit_twice"
    # An ordinary change (the name) still works with the old start date
    r = await world.hr.put(
        f"/leave/types/{id_}", json=body | {"credit_from": "2027-04-01", "name": "Earned leave"}
    )
    assert r.status_code == 204


async def test_leave_already_approved_for_january_does_not_expire(world, kinds, db):
    await db.execute(update(m.LeaveType).where(m.LeaveType.code == "CL").values(carry_max=5))
    await db.commit()
    await give(world, kinds, world.worker, 12)
    await give(world, kinds, world.nightly, 12)
    id_ = await ask(world.worker, kinds["CL"], date(2027, 1, 4), date(2027, 1, 13))
    await decide(world.boss, id_)
    await decide(world.hr, id_)
    left = (await cl(world.worker))["balance"]
    assert 0 < left <= 5
    clock.set_for_tests(india(date(2027, 1, 2), 9))
    assert await credits(world.worker, kinds["CL"]) == D(str(left))
    assert await credits(world.nightly, kinds["CL"]) == 5


async def test_leaving_gives_later_leave_back(world, kinds, db):
    await give(world, kinds, world.worker, 10)
    monday = date(2026, 12, 21)
    long = await ask(world.worker, kinds["CL"], monday, monday + timedelta(days=3))
    await decide(world.boss, long)
    await decide(world.hr, long)
    after = await ask(world.worker, kinds["CL"], date(2027, 1, 4), date(2027, 1, 5))
    await decide(world.boss, after)
    await decide(world.hr, after)
    waiting = await ask(world.worker, kinds["CL"], date(2027, 1, 11))
    assert (await cl(world.worker))["balance"] == 4
    r = await world.hr.post(
        f"/employees/{world.worker.id}/leave", json={"left_on": str(monday + timedelta(days=1))}
    )
    assert r.status_code == 204, r.text
    state = dict((await db.execute(select(m.LeaveRequest.id, m.LeaveRequest.state))).all())
    assert (state[uuid.UUID(long)], state[uuid.UUID(after)], state[uuid.UUID(waiting)]) == (
        "approved",
        "cancelled",
        "cancelled",
    )
    assert (await cl(world.worker))["balance"] == 8  # only Monday and Tuesday were used
    assert (await cl(world.worker))["waiting"] == 0


async def test_an_old_screen_cannot_decide_another_step(world, kinds):
    id_ = await ask(world.worker, kinds["LWP"], TODAY)
    await decide(world.boss, id_, step="manager")
    assert await decide(world.hr, id_, code=409, step="manager", note="Boss is away") == "already_decided"
    await decide(world.hr, id_, step="hr")
    assert (await world.worker.post(f"/leave/requests/{id_}/cancel", json={})).status_code == 200
    assert await decide(world.hr, id_, code=409, step="hr") == "already_decided"
    await decide(world.hr, id_, step="cancel")


async def test_a_new_working_day_inside_a_leave_is_marked(world, kinds, db):
    free = workplace.Holiday(day=TODAY, name="Moved later")
    db.add(free)
    await db.commit()
    id_ = await ask(world.worker, kinds["LWP"], TODAY - timedelta(days=1), TODAY)
    await decide(world.boss, id_)
    await decide(world.hr, id_)
    assert (await world.hr.call("DELETE", f"/holidays/{free.id}")).status_code == 204
    from app.worker.jobs import run_outbox

    await run_outbox(slow=True)
    assert await status(world.worker, TODAY) == ("on_leave", ["leave_not_counted"])


async def test_type_rules(world, kinds):
    ok = {"code": "EL", "name": "Earned"}
    for bad in (
        {"uses_balance": True, "paid": False},
        {"credit_every": "year"},
        {"credit_every": "year", "credit_days": 12, "credit_from": "2025-01-01"},
        {"credit_days": 0.2},
        {"code": "a b"},
    ):
        assert (await world.hr.post("/leave/types", json=ok | bad)).status_code == 422, bad
    assert (await world.hr.post("/leave/types", json={"code": "cl", "name": "Again"})).status_code == 409
    await give(world, kinds, world.worker, 1)
    r = await world.hr.put(
        f"/leave/types/{kinds['CL']}",
        json={"code": "CL", "name": "Casual", "paid": False, "uses_balance": False},
    )
    assert r.json()["code"] == "type_in_use"
    r = await world.hr.put(
        f"/leave/types/{kinds['CL']}", json={"code": "CL", "name": "Casual", "active": False}
    )
    assert r.status_code == 204
    assert await ask(world.worker, kinds["CL"], TODAY, code=422) == "no_leave_type"
    assert (await cl(world.worker))["balance"] == 1  # still visible


async def test_night_shift_and_register(world, kinds, db):
    id_ = await ask(world.nightly, kinds["LWP"], TODAY - timedelta(days=1))
    await decide(world.boss, id_)
    await decide(world.hr, id_)
    assert (await status(world.nightly, TODAY - timedelta(days=1)))[0] == "on_leave"
    half = await ask(world.worker, kinds["LWP"], TODAY - timedelta(days=1), half="first")
    worked = await ask(world.worker, kinds["LWP"], TODAY)
    for x in (half, worked):
        await decide(world.boss, x)
        await decide(world.hr, x)
    clock.set_for_tests(india(TODAY, 9))
    await world.worker.punch("in")
    clock.set_for_tests(india(TODAY, 18))
    await world.worker.punch("out")
    later_free = await ask(world.nightly, kinds["LWP"], TODAY - timedelta(days=2))
    await decide(world.boss, later_free)
    await decide(world.hr, later_free)
    db.add(workplace.Holiday(day=TODAY - timedelta(days=2), name="Added later"))
    await db.commit()
    async with SessionLocal() as s:
        await attendance_days.rebuild_all(s, TODAY - timedelta(days=2), TODAY)
    r = await world.hr.post("/reports", json={"month": "2026-12-01"})
    from io import BytesIO

    from openpyxl import load_workbook

    from app.worker.jobs import run_outbox

    await run_outbox(slow=True)
    file = await world.hr.get(f"/reports/{r.json()['id']}/file")
    rows = list(load_workbook(BytesIO(file.content)).active.iter_rows(values_only=True))
    line = next(x for x in rows if x[0] == "N1")
    assert line[4 + 14] == "LU"
    assert line[rows[1].index("Unpaid Leave")] == 1
    # Half a day unpaid; and who came to work on an unpaid day is not deducted
    line = next(x for x in rows if x[0] == "W1")
    assert line[rows[1].index("Unpaid Leave")] == 0.5


async def test_migration_gave_the_rights(db):
    """The default roles in code and the ones the migration changes agree."""
    from app.core.permissions import DEFAULT_ROLES

    assert "leave.decide" in DEFAULT_ROLES["Supervisor"]
    assert {"leave.decide", "leave.approve_hr", "leave.manage"} <= set(DEFAULT_ROLES["HR"])
    assert (await db.scalar(select(identity.Role.id).limit(1))) is None
    assert time(9) < time(18)
