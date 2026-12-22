"""The page "Look closer": every pattern is shown when it is there, and normal work shows nothing."""

import uuid

from sqlalchemy import text

from app.core.db import SessionLocal
from tests.conftest import SITE, later, set_site


async def run(sql: str, **values) -> None:
    async with SessionLocal() as s:
        await s.execute(text(sql), values)
        await s.commit()


async def hints(world, days: int = 30) -> list[tuple[str, list[str], int]]:
    r = await world.hr.get(f"/hints?days={days}")
    assert r.status_code == 200, r.text
    return [(h["kind"], [p["employee_code"] for p in h["people"]], h["count"]) for h in r.json()["items"]]


async def work(person, days: int, **kw) -> None:
    """In and out for some days, with GPS that moves a little like a real one."""
    for i in range(days):
        spot = {"lat": SITE[0] + i * 0.00001, "lng": SITE[1], **kw}
        assert (await person.punch("in", **spot))["result"] == "stored"
        later(hours=8)
        assert (await person.punch("out", **{**spot, "lng": spot["lng"] + 0.00002}))["result"] == "stored"
        later(hours=16)


async def test_normal_work_shows_nothing(world):
    await work(world.worker, 7)
    assert await hints(world) == []


async def test_only_who_sees_the_whole_company(world):
    for person in (world.worker, world.boss):
        assert (await person.get("/hints")).status_code == 403
    assert (await world.admin.get("/hints")).status_code == 200
    assert (await world.hr.get("/hints?days=999")).status_code == 422


async def test_one_phone_for_two(world):
    await run(
        "UPDATE devices SET install_id = 'abc' WHERE employee_id IN (:a, :b)",
        a=world.worker.id,
        b=world.nightly.id,
    )
    await world.worker.punch()
    assert await hints(world) == []  # signed in is not enough: both must have punched
    await world.nightly.punch()
    assert await hints(world) == [("shared_phone", ["N1", "W1"], 2)]
    later(days=10)
    assert await hints(world, 7) == []


async def test_phones_without_a_number_are_not_one_phone(world):
    await world.worker.punch()
    await world.nightly.punch()
    assert await hints(world) == []


async def refused(person, code="outside_site", **more) -> int:
    body = {"client_event_id": str(uuid.uuid4()), "kind": "in", "code": code, "distance_m": 900}
    return (await person.post("/punches/refused", json=body | more)).status_code


async def test_outside_is_counted_in_days(world):
    for i in range(5):
        assert await hints(world) == [], i
        for _ in range(4):  # early and impatient is not suspicious
            assert await refused(world.worker) == 204
        later(days=1)
    assert await hints(world) == [("outside_often", ["W1"], 5)]


async def test_refused_by_the_phone_never_makes_a_punch(world):
    assert await refused(world.worker, "fake_location") == 204
    assert await hints(world) == [("fake_location", ["W1"], 1)]
    r = await world.hr.get("/hints")
    assert r.json()["items"][0]["last"] == "2026-12-16"
    assert (await world.worker.get("/attendance/me/now")).json()["punches"] == []
    assert await refused(world.worker, "face_mismatch") == 422
    assert await refused(world.hr) == 403  # signed in on the website
    codes = [await refused(world.worker) for _ in range(31)]
    assert codes[-1] == 429


async def test_wrong_face_often(world):
    for _ in range(5):
        await run(
            "INSERT INTO punch_attempts (client_event_id, employee_id, kind, code, created_at)"
            " VALUES (gen_random_uuid(), :p, 'in', 'face_mismatch', '2026-12-16 03:35+00')",
            p=world.worker.id,
        )
    assert await hints(world) == [("refused_often", ["W1"], 5)]


async def test_weak_gps_is_not_suspicious(world):
    for _ in range(6):
        assert (await world.worker.punch(accuracy=400))["code"] == "weak_gps"
    assert await hints(world) == []


async def test_same_spot(world):
    await work(world.worker, 5, lat=SITE[0])
    assert await hints(world) == [("same_spot", ["W1"], 5)]  # in and out: still one line


async def test_fake_location_and_clock(world):
    await set_site(world.site.id, outside_policy="review")
    await world.worker.punch(fake_location=True)
    assert await hints(world) == [("fake_location", ["W1"], 1)]
    for kind in ("in", "out"):
        await world.nightly.punch(kind, clock_changed=True)
    assert ("clock_changed", ["N1"], 2) in await hints(world)


async def test_face_only_just_the_same(world):
    await work(world.worker, 3)
    await run(
        "INSERT INTO punches (client_event_id, employee_id, payload_hash, kind, work_day, phone_time, trusted_time, received_at, site_id, flags, needs_review, face_result, face_score, source, device_id) SELECT gen_random_uuid(), employee_id, payload_hash, kind, work_day, phone_time, trusted_time, received_at, site_id, flags, needs_review, 'match', 0.42, source, device_id FROM punches"
    )
    assert await hints(world) == [("face_close", ["W1"], 6)]


async def test_supervisor_punches_often(world):
    for i in range(5):
        r = await world.boss.post(
            "/punches/assisted",
            json={
                "client_event_id": str(uuid.uuid4()),
                "employee_id": str(world.worker.id),
                "kind": "in",
                "reason": f"Phone broken {i}",
            },
        )
        assert r.status_code == 200, r.text
        later(days=1)
    r = (await world.hr.get("/hints")).json()["items"]
    assert [(h["kind"], h["by"]["employee_code"], h["count"]) for h in r] == [("assisted_often", "BOSS", 5)]
