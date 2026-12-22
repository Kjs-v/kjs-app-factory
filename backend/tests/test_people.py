"""Problems the code review found: leaving, moving, importing, roles with a wider reach, and broken helpers."""

import uuid
from datetime import date, timedelta

from sqlalchemy import delete, func, insert, select, update

from app.core import clock, limits
from app.models import attendance as t
from app.models import employees, identity
from app.modules.attendance import days
from app.modules.notify.models import Outbox
from app.worker import jobs
from tests.conftest import india
from tests.test_punch import models  # noqa: F401

TODAY = date(2026, 12, 16)
W = "/employees/{}"


async def statuses(db, who, first: date) -> dict:
    await jobs.run_outbox(slow=True)
    await days.rebuild_all(db, first, clock.today())
    q = select(t.AttendanceDay.day, t.AttendanceDay.status).where(
        t.AttendanceDay.employee_id == who.id, t.AttendanceDay.day >= first
    )
    return dict((await db.execute(q)).all())


async def leave(world, who, on) -> int:
    r = await world.hr.post(f"/employees/{who.id}/leave", json={"left_on": on and str(on)})
    return r.status_code


async def test_nobody_is_absent_after_leaving_and_a_wrong_date_can_be_undone(world, db):
    clock.set_for_tests(india(TODAY, 23))
    first = TODAY - timedelta(days=9)
    assert set(await statuses(db, world.other, first)) >= {TODAY - timedelta(days=2)}
    last = TODAY - timedelta(days=5)
    assert await leave(world, world.other, last) == 204
    assert max(await statuses(db, world.other, first)) <= last
    assert (await world.other.get("/me")).status_code == 401
    assert await leave(world, world.other, last - timedelta(days=200)) == 422
    # A mistake: the person stays, and the days count again
    assert await leave(world, world.other, None) == 204
    person = await db.get(employees.Employee, world.other.id, populate_existing=True)
    assert (person.status, person.left_on) == ("invited", None)
    assert max(await statuses(db, world.other, first)) > last
    assert (await world.hr.post(f"/employees/{world.other.id}/activation-code")).status_code in (200, 201)


async def test_a_site_can_close_when_its_people_have_left(world, db):
    for who in (world.other, world.boss2):
        assert await leave(world, who, TODAY - timedelta(days=1)) == 204
    n = await db.scalar(
        select(func.count())
        .select_from(employees.Assignment)
        .where(
            employees.Assignment.site_id == world.site2.id,
            employees.Assignment.valid.contains(clock.today()),
        )
    )
    assert n == 0


async def test_no_move_into_a_locked_month(world, db):
    clock.set_for_tests(india(TODAY, 12))
    db.add(t.MonthLock(site_id=world.site.id, month=date(2026, 11, 1), locked_by=world.hr.id))
    await db.commit()
    body = {
        "site_id": str(world.site2.id),
        "shift_id": str(world.shift.id),
        "supervisor_id": str(world.boss2.id),
        "from_date": "2026-11-10",
    }
    r = await world.hr.post(f"/employees/{world.worker.id}/move", json=body)
    assert r.status_code == 409 and r.json()["code"] == "month_locked"
    r = await world.hr.post(f"/employees/{world.worker.id}/move", json={**body, "from_date": "2026-12-01"})
    assert r.status_code == 204, r.text


async def test_first_site_for_the_first_admin(world, db):
    await db.execute(delete(employees.Assignment).where(employees.Assignment.employee_id == world.admin.id))
    await db.commit()
    body = {"site_id": str(world.site.id), "shift_id": str(world.shift.id), "supervisor_id": None}
    r = await world.hr.post(f"/employees/{world.admin.id}/move", json={**body, "from_date": str(TODAY)})
    assert r.status_code == 204, r.text
    assert (await world.admin.get("/me")).json()["site"]["name"] == "Head Office"


async def test_a_wider_reach_protects_the_account(world, db):
    """W1 is in BOSS's team and has the same role, but for everybody: BOSS must not get in as W1."""
    codes = identity.Role(name="Codes", permissions=["employees.codes", "employees.view"])
    db.add(codes)
    await db.flush()
    await db.execute(
        insert(identity.EmployeeRole),
        [
            {"employee_id": world.boss.id, "role_id": codes.id, "scope": "team"},
            {"employee_id": world.worker.id, "role_id": codes.id, "scope": "all"},
        ],
    )
    await db.commit()
    path = f"/employees/{world.worker.id}/activation-code"
    r = await world.boss.post(path)
    assert r.status_code == 403 and r.json()["code"] == "too_strong"
    await db.execute(
        update(identity.EmployeeRole)
        .where(identity.EmployeeRole.employee_id == world.worker.id)
        .values(scope="own")
    )
    await db.commit()
    assert (await world.boss.post(path)).status_code in (200, 201)


async def upload(world, text: str) -> dict:
    r = await world.hr.post("/employees/imports", files={"file": ("p.csv", text.encode())})
    assert r.status_code == 200, r.text
    return r.json()


async def test_a_missing_column_changes_nothing_and_an_empty_cell_is_shown(world, db):
    short = "employee_code,name,joined_on,site_code,shift\nW1,New Name,2026-01-01,HO,Night\n"
    run = await upload(world, short)
    assert run["counts"]["changed"] == 1 and run["sample"][0]["clears"] == []
    assert (await world.hr.post(f"/employees/imports/{run['id']}/save")).status_code == 200
    e = (await world.hr.get(f"/employees/{world.worker.id}")).json()
    assert (e["name"], e["email"], e["supervisor_name"]) == ("New Name", "w1@example.com", "Person BOSS")
    assert e["shift_name"] == "Night"
    run = await upload(world, short.replace("shift\n", "shift,email\n").replace("Night\n", "Night,\n"))
    assert run["sample"][0]["clears"] == ["email"]


async def test_import_corrects_somebody_who_joins_later(world, db):
    head = "employee_code,name,joined_on,site_code,shift\n"
    run = await upload(world, head + "Z1,Later,2027-01-05,HO,General\n")
    await world.hr.post(f"/employees/imports/{run['id']}/save")
    run = await upload(world, head + "Z1,Later,2027-01-05,P2,General\n")
    assert run["counts"]["changed"] == 1
    assert (await world.hr.post(f"/employees/imports/{run['id']}/save")).status_code == 200
    q = (
        select(employees.Assignment)
        .join(employees.Employee, employees.Employee.id == employees.Assignment.employee_id)
        .where(employees.Employee.employee_code == "Z1")
    )
    rows = (await db.scalars(q)).all()
    assert [(a.site_id, a.valid.lower) for a in rows] == [(world.site2.id, date(2027, 1, 5))]


async def test_a_punch_of_another_person_on_a_shared_phone(world):
    import json

    now = clock.now().isoformat()
    data = {
        "client_event_id": str(uuid.uuid4()),
        "employee_id": str(world.worker.id),
        "kind": "in",
        "captured_at": now,
        "sent_at": now,
        "lat": 1,
        "lng": 1,
        "accuracy_m": 1,
    }
    r = await world.other.post("/punches", data={"data": json.dumps(data)})
    assert r.status_code == 409 and r.json()["code"] == "wrong_person"


async def test_redis_down_does_not_stop_punches(world, monkeypatch):
    from redis.asyncio import Redis

    dead = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.3)
    monkeypatch.setattr(limits, "_client", lambda: dead)
    assert (await world.worker.punch("in"))["result"] == "stored"


async def test_errors_never_show_values(db):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    try:
        await db.execute(text("SELECT CAST(:place AS integer)"), {"place": "26.846712"})
    except DBAPIError as e:
        assert "26.846712" not in str(e).split("[SQL")[-1]


async def test_rejected_face_photo_goes_through_the_outbox(world, db, models):  # noqa: F811
    from tests.test_punch import photo

    r = await world.worker.post(
        "/me/face", data={"consent": "true"}, files={"photo": ("a.jpg", photo("a1"), "image/jpeg")}
    )
    assert r.status_code < 300, r.text
    face = (await world.boss.get("/faces/waiting")).json()["items"][0]["id"]
    r = await world.boss.post(f"/faces/{face}/decision", json={"approve": False, "note": "too dark"})
    assert r.status_code < 300
    q = select(func.count()).select_from(Outbox).where(Outbox.kind == "file.delete")
    assert await db.scalar(q) == 1


async def test_leaving_before_a_planned_move(world, db):
    body = {"site_id": str(world.site2.id), "shift_id": str(world.shift.id), "supervisor_id": None}
    r = await world.hr.post(f"/employees/{world.worker.id}/move", json={**body, "from_date": "2027-02-01"})
    assert r.status_code == 204
    assert await leave(world, world.worker, date(2026, 12, 31)) == 204
    q = select(employees.Assignment.valid).where(employees.Assignment.employee_id == world.worker.id)
    assert [v.upper for v in (await db.scalars(q)).all()] == [date(2027, 1, 1)]
    assert (await world.worker.get("/me")).status_code == 200  # still works here until then


async def test_open_work_of_a_leaver_can_still_be_decided(world, db):
    clock.set_for_tests(india(TODAY, 10))
    ids = []
    for back in (3, 1):  # one before the last day, one after it
        at = clock.now() - timedelta(days=back)
        ids.append((await world.worker.punch("in", at=at))["punch"]["id"])
    assert await leave(world, world.worker, TODAY - timedelta(days=2)) == 204
    waiting = (await world.boss.get("/punches/waiting")).json()["items"]
    assert {x["punch"]["id"] for x in waiting} == set(ids)
    for id_ in ids:
        r = await world.boss.post(f"/punches/{id_}/decision", json={"approve": True, "note": ""})
        assert r.status_code < 300, r.text


async def test_offline_promise_is_kept_when_the_network_returns_quickly(world):
    r = await world.worker.punch("out", lat=20.0, offline=True)
    assert r["result"] == "stored" and r["punch"]["state"] == "waiting"
    assert {"offline", "outside_site"} <= set(r["punch"]["flags"])


async def test_import_keeps_a_change_made_after_the_preview(world, db):
    text = "employee_code,name,joined_on,site_code,shift\nW1,Person W1,2026-01-01,HO,Night\n"
    run = await upload(world, text)
    await db.execute(
        update(employees.Employee)
        .where(employees.Employee.id == world.worker.id)
        .values(email="new@example.com")
    )
    await db.commit()
    assert (await world.hr.post(f"/employees/imports/{run['id']}/save")).status_code == 200
    e = (await world.hr.get(f"/employees/{world.worker.id}")).json()
    assert (e["email"], e["shift_name"]) == ("new@example.com", "Night")


async def test_import_with_somebody_who_left_yesterday(world, db):
    await db.execute(
        update(employees.Employee)
        .where(employees.Employee.id == world.worker.id)
        .values(left_on=TODAY - timedelta(days=1))
    )
    await db.commit()
    clock.set_for_tests(india(TODAY, 1))
    text = (
        "employee_code,name,joined_on,site_code,shift\nW1,X,2026-01-01,HO,Night\nQ1,New,2026-12-01,HO,Night\n"
    )
    run = await upload(world, text)
    assert (run["counts"]["new"], run["counts"]["rejected"]) == (1, 1)
    assert (await world.hr.post(f"/employees/imports/{run['id']}/save")).status_code == 200


async def test_coming_back_when_the_supervisor_is_gone_or_the_site_closed(world, db):
    clock.set_for_tests(india(TODAY, 12))
    day = TODAY - timedelta(days=1)
    assert await leave(world, world.other, day) == 204
    assert await leave(world, world.boss2, day) == 204
    await db.execute(
        update(type(world.site2)).where(type(world.site2).id == world.site2.id).values(active=False)
    )
    await db.commit()
    assert await leave(world, world.other, None) == 409
    await db.execute(
        update(type(world.site2)).where(type(world.site2).id == world.site2.id).values(active=True)
    )
    await db.commit()
    assert await leave(world, world.other, None) == 204
    e = (await world.hr.get(f"/employees/{world.other.id}")).json()
    assert (e["status"], e["supervisor_name"], e["site_name"]) == ("invited", None, "Plant Two")


async def test_locked_months_and_leaving(world, db):
    clock.set_for_tests(india(TODAY, 12))
    db.add(t.MonthLock(site_id=world.site.id, month=date(2026, 11, 1), locked_by=world.hr.id))
    await db.commit()
    assert await leave(world, world.worker, date(2026, 11, 10)) == 409
    assert await leave(world, world.worker, date(2026, 11, 30)) == 204  # changes only December
    assert await leave(world, world.worker, None) == 204
