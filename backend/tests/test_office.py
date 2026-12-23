"""Login, roles, team limits, corrections, month locks, import and reports."""

import asyncio
import io
import re
from datetime import date, timedelta

import openpyxl
import pytest
from sqlalchemy import event, func, select

from app.core import clock
from app.core.config import Settings, get_settings
from app.core.db import engine
from app.main import app
from app.models import attendance as t
from app.models import employees, identity
from app.worker import jobs
from tests.conftest import START, india, later

TODAY = date(2026, 12, 16)
PHONE = {"platform": "ios", "model": "iPhone"}


# ---------- Login ----------
async def mail_code() -> str:
    await jobs.run_outbox(slow=False)
    files = sorted(
        (get_settings().storage_dir.parent / "mail").glob("*.txt"), key=lambda p: p.stat().st_mtime
    )
    text = files[-1].read_text(encoding="utf8")
    files[-1].unlink()
    return re.search(r"code is (\d{6})", text)[1]


async def test_email_login_and_refresh(world, api):
    assert (await api.post("/v1/auth/start", json={"employee_code": " w1 "})).status_code == 202
    code = await mail_code()
    r = await api.post("/v1/auth/verify", json={"employee_code": "W1", "code": code, "device": PHONE})
    assert r.status_code == 200, r.text
    old = r.json()["refresh_token"]
    assert (
        await api.post("/v1/auth/verify", json={"employee_code": "W1", "code": code})
    ).status_code == 401  # used once
    assert (await world.worker.get("/me")).status_code == 401  # the old phone is signed out
    new = (await api.post("/v1/auth/refresh", json={"refresh_token": old})).json()
    later(seconds=30)
    assert (
        await api.post("/v1/auth/refresh", json={"refresh_token": old})
    ).status_code == 200  # the reply was lost: fine
    newest = await api.post("/v1/auth/refresh", json={"refresh_token": new["refresh_token"]})
    assert newest.status_code == 200
    later(minutes=5)
    assert (
        await api.post("/v1/auth/refresh", json={"refresh_token": old})
    ).status_code == 401  # copied token
    assert (
        await api.post("/v1/auth/refresh", json={"refresh_token": newest.json()["refresh_token"]})
    ).status_code == 401  # whole session ended


@pytest.mark.parametrize("wait", [{"minutes": 5}, {"days": 1}])
async def test_lost_refresh_reply_keeps_the_person_signed_in(world, api, wait):
    """The server renewed the login, but the phone never got the answer and tries again much later."""

    async def renew(token: str):
        return await api.post("/v1/auth/refresh", json={"refresh_token": token})

    await api.post("/v1/auth/start", json={"employee_code": "W1"})
    body = {"employee_code": "W1", "code": await mail_code(), "device": PHONE}
    old = (await api.post("/v1/auth/verify", json=body)).json()["refresh_token"]
    await renew(old)
    later(**wait)
    again = await renew(old)
    assert again.status_code == 200, again.text
    later(minutes=5)
    assert (await renew(again.json()["refresh_token"])).status_code == 200  # still signed in
    later(minutes=5)
    assert (await renew(old)).status_code == 401  # now it is a copy


@pytest.mark.parametrize("wait", [{"seconds": 5}, {"hours": 8}])
async def test_copied_token_used_before_the_owner_goes_on(world, api, wait):
    """The owner holds a newer token but didn't use it yet. A thief comes with the old one: both are out."""

    async def renew(token: str):
        return await api.post("/v1/auth/refresh", json={"refresh_token": token})

    await api.post("/v1/auth/start", json={"employee_code": "W1"})
    body = {"employee_code": "W1", "code": await mail_code()}
    copied = (await api.post("/v1/auth/verify", json=body)).json()["refresh_token"]
    owner = (await renew(copied)).json()["refresh_token"]
    later(minutes=5)
    thief = await renew(copied)
    assert thief.status_code == 200, thief.text  # looks like a lost reply
    later(**wait)
    assert (await renew(owner)).status_code == 401
    assert (await renew(thief.json()["refresh_token"])).status_code == 401
    rows = (await world.admin.get("/audit?entity=employee")).json()["items"]
    assert [r["action"] for r in rows].count("session.reuse_detected") == 1


async def test_lost_refresh_reply_sent_twice_at_once(world, api):
    await api.post("/v1/auth/start", json={"employee_code": "W1"})
    body = {"employee_code": "W1", "code": await mail_code(), "device": PHONE}
    old = (await api.post("/v1/auth/verify", json=body)).json()["refresh_token"]
    await api.post("/v1/auth/refresh", json={"refresh_token": old})
    later(minutes=5)
    answers = await asyncio.gather(
        *[api.post("/v1/auth/refresh", json={"refresh_token": old}) for _ in range(5)]
    )
    assert [a.status_code for a in answers] == [200] * 5
    # Whichever answer the browser keeps, it works
    for a in answers:
        r = await api.post("/v1/auth/refresh", json={"refresh_token": a.json()["refresh_token"]})
        assert r.status_code == 200, r.text


async def test_unknown_id_looks_the_same(world, api):
    a = await api.post("/v1/auth/start", json={"employee_code": "W1"})
    b = await api.post("/v1/auth/start", json={"employee_code": "NOBODY"})
    assert (a.status_code, a.json()) == (b.status_code, b.json())


async def test_five_wrong_codes(world, api):
    await api.post("/v1/auth/start", json={"employee_code": "W1"})
    code = await mail_code()
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert (
            await api.post("/v1/auth/verify", json={"employee_code": "W1", "code": wrong})
        ).status_code == 401
    assert (await api.post("/v1/auth/verify", json={"employee_code": "W1", "code": code})).status_code == 401


async def test_expired_code(world, api):
    await api.post("/v1/auth/start", json={"employee_code": "W1"})
    code = await mail_code()
    later(minutes=6)
    assert (await api.post("/v1/auth/verify", json={"employee_code": "W1", "code": code})).status_code == 401


async def test_activation_code_only_for_own_team(world, api):
    r = await world.boss.post(f"/employees/{world.worker.id}/activation-code")
    assert r.status_code == 200, r.text
    assert (await world.boss.post(f"/employees/{world.other.id}/activation-code")).status_code == 404
    assert (await world.boss.post(f"/employees/{world.boss.id}/activation-code")).status_code == 404
    assert (await world.hr.post(f"/employees/{world.admin.id}/activation-code")).json()[
        "code"
    ] == "too_strong"
    ok = await api.post(
        "/v1/auth/verify", json={"employee_code": "W1", "code": r.json()["code"].lower(), "device": PHONE}
    )
    assert ok.status_code == 200


async def test_hr_cannot_take_over_the_admin(world):
    body = {"name": "Admin", "email": "mine@example.com", "joined_on": "2026-01-01"}
    r = await world.hr.put(f"/employees/{world.admin.id}", json=body)
    assert r.status_code == 403 and r.json()["code"] == "too_strong"
    text = "employee_code,name,email,joined_on,site_code,shift\nADMIN,Admin,mine@example.com,2026-01-01,HO,General\n"
    r = await world.hr.post("/employees/imports", files={"file": ("a.csv", text.encode())})
    assert r.json()["counts"]["rejected"] == 1


async def test_bad_tokens(api, world):
    for header in ({}, {"Authorization": "Bearer x"}, {"Authorization": "Basic abc"}):
        assert (await api.get("/v1/me", headers=header)).status_code == 401


def test_unsafe_production_settings_are_refused():
    with pytest.raises(
        ValueError,
        match="KJS_SECRET_KEY.*KJS_DATA_KEY.*KJS_REDIS_URL.*KJS_STORAGE.*KJS_SMTP_HOST.*KJS_DEV_LOGIN_CODE",
    ):
        Settings(env="production", dev_login_code="1", redis_url="", storage="local", smtp_host="")


# ---------- Every route ----------
OPEN = {"/v1/auth/start", "/v1/auth/verify", "/v1/auth/refresh", "/health/live", "/health/ready"}
EVERYBODY = {
    "/v1/leave/types",
    "/v1/leave/balances/me",
    "/v1/leave/balances/me/history",
    "/v1/leave/preview",
    "/v1/leave/requests",
    "/v1/leave/requests/mine",
    "/v1/leave/requests/{request_id}/cancel",  # only their own, see test_leave.py
    "/v1/auth/logout",
    "/v1/me",
    "/v1/me/notice",
    "/v1/me/face",
    "/v1/notifications",
    "/v1/notifications/read",
    "/v1/punches",
    "/v1/attendance/me",
    "/v1/attendance/me/{day}",
    "/v1/attendance/me/now",
    "/v1/corrections",
    "/v1/corrections/mine",
    "/v1/corrections/{correction_id}/cancel",
    "/v1/holidays",
}


async def test_every_route_is_closed(world, api):
    """A new route without a permission check fails here."""
    sample = {"day": "2026-12-16", "month": "2026-11", "key": "company.name"}
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            url = re.sub(r"\{(\w+)\}", lambda m: sample.get(m[1], str(world.other.id)), path)
            if path in OPEN:
                continue
            assert (await api.request(method, url)).status_code == 401, (
                f"{method} {path} is open to strangers"
            )
            if path in EVERYBODY and not (path in ("/v1/holidays", "/v1/leave/types") and method == "post"):
                continue
            if (method, path) == ("post", "/v1/punches/refused"):  # the phone tells what it refused itself
                continue
            r = await world.worker.call(method.upper(), url.removeprefix("/v1"))
            assert r.status_code == 403, f"{method} {path} is open to every employee: {r.status_code}"
            checked += 1
    assert checked > 35


# ---------- Team limits ----------
async def test_supervisor_sees_only_the_team(world):
    people = (await world.boss.get("/attendance/people")).json()["items"]
    assert {p["employee_code"] for p in people} == {"W1", "N1"}
    assert (await world.boss.get(f"/employees/{world.other.id}")).status_code == 404
    assert (await world.boss.get(f"/attendance/people/{world.other.id}?month=2026-12")).status_code == 404
    assert (await world.boss.get("/attendance/summary")).json()["total"] == 2
    assert (await world.hr.get("/attendance/summary")).json()["total"] == 7


async def test_assisted_punch(world):
    import uuid

    body = {
        "client_event_id": str(uuid.uuid4()),
        "employee_id": str(world.worker.id),
        "kind": "in",
        "reason": "Phone broken",
    }
    assert (await world.boss.post("/punches/assisted", json=body)).json()["result"] == "stored"
    assert (await world.boss.post("/punches/assisted", json=body)).json()["result"] == "duplicate"
    for target in (world.boss, world.other):
        r = await world.boss.post(
            "/punches/assisted",
            json={**body, "client_event_id": str(uuid.uuid4()), "employee_id": str(target.id)},
        )
        assert r.status_code == 404
    day = await world.worker.day(TODAY)
    assert day["punches"][0]["entered_by"] == "Person BOSS" and "by_supervisor" in day["summary"]["flags"]


# ---------- Corrections and locks ----------
def fix(day=TODAY, a=9, b=18):
    return {
        "day": str(day),
        "asked_in": india(day, a).isoformat(),
        "asked_out": india(day, b).isoformat(),
        "reason": "Forgot to punch",
    }


async def test_correction(world):
    await world.worker.punch("in")
    clock.set_for_tests(START + timedelta(days=1))
    assert (await world.worker.post("/corrections", json=fix())).status_code == 201
    assert (await world.worker.post("/corrections", json=fix())).json()["code"] == "already_asked"
    item = (await world.boss.get("/corrections/waiting")).json()["items"][0]
    assert (
        await world.boss2.post(f"/corrections/{item['id']}/decision", json={"approve": True})
    ).status_code == 404
    assert (await world.boss.post(f"/corrections/{item['id']}/decision", json={"approve": False})).json()[
        "code"
    ] == "reason_needed"
    answers = await asyncio.gather(
        *[world.boss.post(f"/corrections/{item['id']}/decision", json={"approve": True}) for _ in range(5)]
    )
    assert sorted(a.status_code for a in answers) == [204, 409, 409, 409, 409]
    day = await world.worker.day(TODAY)
    assert (day["summary"]["status"], day["summary"]["worked_minutes"]) == ("present", 540)
    assert len(day["punches"]) == 3  # the original is still there


async def test_nobody_approves_their_own_correction(world):
    clock.set_for_tests(START + timedelta(days=1))
    for person in (world.hr, world.admin):
        await person.post("/corrections", json=fix())
        mine = (await person.get("/corrections/mine")).json()["items"][0]
        r = await person.post(f"/corrections/{mine['id']}/decision", json={"approve": True})
        assert (r.status_code, r.json()["code"]) == (403, "own_request")


@pytest.mark.parametrize(
    "change",
    [
        {"asked_out": india(TODAY, 8).isoformat()},
        {"asked_in": india(TODAY - timedelta(days=1), 9).isoformat()},
        {"day": "2027-01-05"},
        {"day": "2026-10-01"},
        {"reason": "  "},
        {"asked_in": "2026-12-16T09:00:00"},
    ],
)
async def test_bad_corrections(world, change):
    clock.set_for_tests(START + timedelta(days=1))
    assert (await world.worker.post("/corrections", json={**fix(), **change})).status_code == 422


async def test_night_shift_can_be_corrected(world):
    clock.set_for_tests(START + timedelta(days=2))
    body = {
        **fix(),
        "asked_in": india(TODAY, 21).isoformat(),
        "asked_out": india(TODAY + timedelta(days=1), 6).isoformat(),
    }
    assert (await world.nightly.post("/corrections", json=body)).status_code == 201


async def test_locked_month(world, db):
    day = date(2026, 12, 30)
    clock.set_for_tests(india(day, 9))
    await world.worker.punch("in", id_=None)
    clock.set_for_tests(india(date(2027, 1, 2), 9))
    await jobs.close_days()
    lock = {"month": "2026-12-01", "site_ids": [str(world.site.id)], "lock": True, "reason": "Salary done"}
    assert (await world.hr.post("/months", json={**lock, "month": "2027-01-01"})).json()[
        "code"
    ] == "month_not_over"
    assert (await world.hr.post("/months", json=lock)).status_code == 204
    assert (await world.worker.post("/corrections", json=fix(day))).json()["code"] == "month_locked"
    late = await world.worker.punch("out", at=india(day, 18))
    assert late["result"] == "stored" and "locked_month" in late["punch"]["flags"]
    assert (await world.worker.day(day))["summary"]["last_out"] is None  # the locked day didn't move
    assert (await world.hr.post(f"/punches/{late['punch']['id']}/decision", json={"approve": True})).json()[
        "code"
    ] == "month_locked"
    assert (await world.hr.post("/months", json={**lock, "lock": False})).status_code == 204
    assert (
        await world.hr.post(f"/punches/{late['punch']['id']}/decision", json={"approve": True})
    ).status_code == 204
    assert (await world.worker.day(day))["summary"]["status"] == "present"


# ---------- Roles ----------
async def test_roles(world):
    r = await world.admin.post(
        "/roles", json={"name": "Gate keeper", "permissions": ["attendance.view", "attendance.assist"]}
    )
    assert r.status_code == 201, r.text
    grant = [{"role_id": r.json()["id"], "scope": "site", "site_id": str(world.site2.id)}]
    assert (await world.admin.put(f"/employees/{world.worker.id}/roles", json=grant)).status_code == 204
    people = (await world.worker.get("/attendance/people")).json()["items"]
    assert {p["employee_code"] for p in people} == {"BOSS2", "W2"}  # the site scope, at once
    assert (await world.admin.put(f"/employees/{world.admin.id}/roles", json=[])).status_code == 403
    assert (await world.hr.put(f"/employees/{world.worker.id}/roles", json=[])).status_code == 403
    admin = next(x for x in (await world.admin.get("/roles")).json() if x["name"] == "Admin")
    assert (
        await world.admin.put(f"/roles/{admin['id']}", json={"name": "Admin", "permissions": ["audit.view"]})
    ).status_code == 409
    assert (await world.admin.call("DELETE", f"/roles/{admin['id']}")).status_code == 409


async def test_company_wide_right_needs_company_scope(world):
    grant = [{"role_id": str(world.roles["HR"]), "scope": "team"}]
    assert (await world.admin.put(f"/employees/{world.worker.id}/roles", json=grant)).status_code == 204
    me = (await world.worker.get("/me")).json()
    assert "employees.view" in me["permissions"] and "employees.manage" not in me["permissions"]
    assert (await world.worker.post("/sites", json={})).status_code == 403


# ---------- Import, lists, reports, settings ----------
HEAD = "Employee_Code,Name,Phone,Email,Department,Job_Title,Joined_On,Site_Code,Shift,Supervisor_Code\n"


async def upload(who, text: str):
    r = await who.post("/employees/imports", files={"file": ("p.csv", text.encode("utf-8-sig"))})
    assert r.status_code == 200, r.text
    return r.json()


async def test_import_2000_twice(world, db):
    text = (
        HEAD
        + "".join(
            f"X{i},Name {i},,x{i}@example.com,Stores,Helper,2026-12-01,HO,general,{'BOSS' if i % 2 else 'X1'}\n"
            for i in range(2, 2002)
        )
        + "X1,First,,,,,2026-12-01,ho,General,HR\n"
    )
    first = await upload(world.hr, text)
    assert first["counts"] == {"new": 2001, "changed": 0, "same": 0, "rejected": 0}
    assert (await world.hr.post(f"/employees/imports/{first['id']}/save")).status_code == 200
    assert (await world.hr.post(f"/employees/imports/{first['id']}/save")).status_code == 409
    assert await db.scalar(select(func.count()).select_from(employees.Employee)) == 2008
    assert (await upload(world.hr, text))["counts"] == {"new": 0, "changed": 0, "same": 2001, "rejected": 0}


async def test_import_tells_why(world):
    text = (
        HEAD
        + "A1,,,,,,2026-12-01,HO,General,\nA2,B,,,,,2026-12-01,XX,General,\nA3,C,,w1@example.com,,,2026-12-01,HO,General,\nA4,D,,,,,2026-12-01,HO,General,A2\nA5,E,,,,,2026-12-01,HO,General,\nA5,E,,,,,2026-12-01,HO,General,\n"
    )
    r = await upload(world.hr, text)
    assert r["counts"]["rejected"] == 6 and [x["line"] for x in r["rejected"]] == [2, 3, 4, 5, 6, 7]


async def test_lists_page_without_gaps_and_without_a_query_per_row(world):
    text = HEAD + "".join(f"X{i},Same Name,,,,,2026-12-01,HO,General,BOSS\n" for i in range(150))
    await world.hr.post(f"/employees/imports/{(await upload(world.hr, text))['id']}/save")
    seen, cursor, pages = [], None, 0
    while True:
        r = (
            await world.hr.get("/employees", params={"limit": 40, **({"cursor": cursor} if cursor else {})})
        ).json()
        seen += [e["employee_code"] for e in r["items"]]
        pages, cursor = pages + 1, r["next_cursor"]
        if not cursor:
            break
    assert len(seen) == len(set(seen)) == 157 and pages == 4
    count = []
    event.listen(engine.sync_engine, "before_cursor_execute", lambda *a: count.append(a[2]))
    for path in ("/employees?limit=100", "/attendance/people?limit=100"):
        count.clear()
        assert len((await world.hr.get(path)).json()["items"]) == 100
        assert len(count) <= 4, count
    assert (await world.hr.get("/employees?cursor=rubbish")).status_code == 422


async def test_report(world, db):
    await world.hr.put(f"/employees/{world.worker.id}", json={"name": "=1+1", "joined_on": "2026-01-01"})
    await world.worker.punch("in")
    clock.set_for_tests(india(TODAY, 18))
    await world.worker.punch("out")
    id_ = (await world.hr.post("/reports", json={"month": "2026-12-01"})).json()["id"]
    await jobs.run_outbox(slow=True)
    r = await world.hr.get(f"/reports/{id_}/file")
    assert r.status_code == 200
    assert (await world.admin.get(f"/reports/{id_}/file")).status_code == 404  # only for the person who asked
    rows = list(openpyxl.load_workbook(io.BytesIO(r.content)).active.iter_rows(values_only=True))
    mine = next(x for x in rows if x[0] == "W1")
    assert mine[1] == "'=1+1" and mine[4 + 15] == "P" and mine[-1] == pytest.approx(8.92)
    clock.set_for_tests(clock.now() + timedelta(days=8))
    await jobs.clean_up()
    assert (await world.hr.get(f"/reports/{id_}/file")).status_code == 404


async def test_settings(world):
    ok = {"value": 0.5, "from_date": str(TODAY)}
    assert (await world.admin.put("/settings/face.match_threshold", json=ok)).status_code == 204
    for value in (0, 5, "x", None):
        assert (
            await world.admin.put("/settings/face.match_threshold", json={**ok, "value": value})
        ).status_code == 422
    assert (
        await world.admin.put("/settings/face.match_threshold", json={**ok, "from_date": "2026-01-01"})
    ).json()["code"] == "past_date"
    assert (await world.hr.put("/settings/face.match_threshold", json=ok)).status_code == 403
    values = {s["key"]: s["value"] for s in (await world.admin.get("/settings")).json()}
    assert values["face.match_threshold"] == 0.5
    assert (await world.admin.get("/audit?entity=setting")).json()["items"][0]["after"]["value"] == 0.5


async def test_shift_change_keeps_old_days(world):
    await world.worker.punch("in")
    clock.set_for_tests(india(TODAY, 14))
    await world.worker.punch("out")
    assert (await world.worker.day(TODAY))["summary"]["status"] == "present"
    clock.set_for_tests(START + timedelta(days=1))
    body = {"name": "General", "start_time": "09:00", "end_time": "18:00", "half_day_minutes": 480}
    assert (await world.hr.put(f"/shifts/{world.shift.id}", json=body)).status_code == 204
    await jobs.close_days()
    assert (await world.worker.day(TODAY))["summary"]["status"] == "present"


async def test_holiday_added_later_rebuilds_the_day(world):
    clock.set_for_tests(START + timedelta(days=1))
    await jobs.close_days()
    assert (await world.worker.day(TODAY))["summary"]["status"] == "absent"
    assert (await world.hr.post("/holidays", json={"day": str(TODAY), "name": "Bandh"})).status_code == 201
    await jobs.run_outbox(slow=True)
    assert (await world.worker.day(TODAY))["summary"]["status"] == "holiday"


async def test_supervisor_with_a_team_cannot_leave(world):
    r = await world.hr.post(f"/employees/{world.boss.id}/leave", json={"left_on": str(TODAY)})
    assert r.json()["code"] == "has_team"


async def test_job_that_fails_is_tried_again(world, db, monkeypatch):
    async def broken(*_):
        raise OSError("mail server is down")

    monkeypatch.setitem(jobs.HANDLERS, "email.login_code", broken)
    await world.worker.api.post("/v1/auth/start", json={"employee_code": "W1"})
    from app.models import notify

    for _ in range(8):
        await jobs.run_outbox(slow=False)
        later(hours=2)
    row = await db.scalar(select(notify.Outbox))
    assert row.tries == 6 and row.failed_at is not None and "mail server" in row.last_error


async def test_audit_never_holds_secrets(world, db):
    await world.boss.post(f"/employees/{world.worker.id}/activation-code")
    row = (await world.admin.get("/audit?action=activation_code")).json()["items"][0]
    assert row["after"] is None
    assert await db.scalar(select(func.count()).select_from(identity.LoginCode)) == 1
    assert await db.scalar(select(func.count()).select_from(t.Punch)) == 0


@pytest.mark.parametrize("language", ["en", "hi", "te"])
async def test_notice_in_every_language_of_the_app(world, language):
    version = (await world.worker.get("/me")).json()["notice_version"]
    r = await world.worker.post("/me/notice", json={"version": version, "language": language})
    assert r.status_code < 300, r.text
