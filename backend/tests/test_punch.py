import asyncio
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.core import clock
from app.models import attendance as t
from app.models import employees, notify
from app.modules.faces import engine as faces_engine
from app.worker import jobs
from tests.conftest import SITE, START, india, later, photo, set_site

TODAY = date(2026, 12, 16)
FAR = SITE[0] + 0.01  # about 1.1 km away


async def test_in_and_out(world):
    assert (await world.worker.punch("in"))["result"] == "stored"
    clock.set_for_tests(india(TODAY, 18))
    assert (await world.worker.punch("out"))["result"] == "stored"
    day = await world.worker.day(TODAY)
    assert day["summary"]["status"] == "present" and day["summary"]["worked_minutes"] == 535
    assert [p["kind"] for p in day["punches"]] == ["in", "out"]


async def test_same_punch_20_times_at_once(world, db):
    id_, now = uuid.uuid4(), clock.now()
    answers = await asyncio.gather(*[world.worker.punch("in", id_=id_, at=now) for _ in range(20)])
    assert sorted(a["result"] for a in answers) == ["duplicate"] * 19 + ["stored"]
    assert await db.scalar(select(func.count()).select_from(t.Punch)) == 1


async def test_same_id_other_content(world, db):
    id_ = uuid.uuid4()
    await world.worker.punch("in", id_=id_)
    assert (await world.worker.punch("out", id_=id_))["code"] == "id_reused"
    assert (await world.boss.punch("in", id_=id_))["code"] == "id_reused"  # somebody else's id
    assert (await db.scalars(select(t.Punch.kind))).all() == ["in"]


async def test_outside_is_refused_and_recorded(world, db):
    a = await world.worker.punch("in", lat=FAR)
    assert (a["result"], a["code"]) == ("refused", "outside_site") and 1000 < a["distance_m"] < 1200
    assert await db.scalar(select(func.count()).select_from(t.Punch)) == 0
    seen = (await world.boss.get("/punches/refused")).json()["items"]
    assert [(x["code"], x["employee_code"]) for x in seen] == [("outside_site", "W1")]
    assert (await world.boss2.get("/punches/refused")).json()["items"] == []


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"lat": None, "lng": None}, "no_location"),
        ({"accuracy": 900}, "weak_gps"),
        ({"fake_location": True}, "fake_location"),
    ],
)
async def test_other_refusals(world, change, code):
    assert (await world.worker.punch("in", **change))["code"] == code


async def test_refused_punch_cannot_sneak_in_later(world, db):
    """The reply was lost and the phone sends it again after the live window: still refused."""
    id_, at = uuid.uuid4(), clock.now()
    await world.worker.punch("in", id_=id_, at=at, lat=FAR)
    later(minutes=10)
    assert (await world.worker.punch("in", id_=id_, at=at, lat=FAR))["code"] == "outside_site"
    assert await db.scalar(select(func.count()).select_from(t.Punch)) == 0


async def test_refusal_that_never_arrived_goes_to_the_supervisor(world, db):
    """The phone got no answer and said that a supervisor decides. So one does, and sees the reason."""
    id_, at = uuid.uuid4(), clock.now()
    assert (await world.worker.punch("in", id_=id_, at=at, lat=FAR))["result"] == "refused"
    later(minutes=10)
    a = await world.worker.punch("in", id_=id_, at=at, lat=FAR, offline=True)
    assert a["result"] == "stored" and a["punch"]["state"] == "waiting"
    b = await world.worker.punch("in", id_=id_, at=at, lat=FAR, offline=True)
    assert b["result"] == "duplicate"
    assert await db.scalar(select(func.count()).select_from(t.Punch)) == 1
    items = (await world.boss.get("/punches/waiting")).json()["items"]
    assert len(items) == 1 and {"refused_before", "outside_site", "offline"} <= set(
        items[0]["punch"]["flags"]
    )
    assert len((await world.boss.get("/punches/refused")).json()["items"]) == 1  # the first try stays visible
    assert (await world.boss2.get("/punches/waiting")).json()["items"] == []
    path = f"/punches/{items[0]['punch']['id']}/decision"
    assert (await world.worker.post(path, json={"approve": True})).status_code == 403
    assert (await world.boss.post(path, json={"approve": True})).status_code == 204


async def test_refused_before_waits_even_when_offline_punches_do_not(world, db):
    """The circle was moved in between and offline punches need no check: a person still decides."""
    r = await world.admin.put(
        "/settings/attendance.offline_needs_review", json={"value": False, "from_date": str(TODAY)}
    )
    assert r.status_code == 204, r.text
    id_, at = uuid.uuid4(), clock.now()
    await world.worker.punch("in", id_=id_, at=at, lat=FAR)
    await set_site(world.site.id, radius_m=2000)
    a = await world.worker.punch("in", id_=id_, at=at, lat=FAR, offline=True)
    assert a["punch"]["state"] == "waiting" and "refused_before" in a["punch"]["flags"]


async def test_review_site_accepts_and_marks(world):
    await set_site(world.site.id, outside_policy="review")
    a = await world.worker.punch("in", lat=FAR)
    assert (
        a["result"] == "stored" and a["punch"]["state"] == "waiting" and "outside_site" in a["punch"]["flags"]
    )
    assert (await world.worker.day(TODAY))["summary"]["status"] == "needs_review"


async def test_admin_moves_the_circle(world):
    assert (await world.worker.punch("in", lat=FAR))["result"] == "refused"
    site = next(s for s in (await world.admin.get("/sites")).json() if s["code"] == "HO")
    r = await world.admin.put(f"/sites/{site['id']}", json={**site, "radius_m": 2000})
    assert r.status_code == 204, r.text
    assert (await world.worker.punch("in", lat=FAR))["result"] == "stored"


async def test_offline_punch_is_kept_and_checked(world):
    at = clock.now()
    later(hours=5)
    a = await world.worker.punch("in", at=at, lat=FAR)
    assert a["result"] == "stored" and a["punch"]["at"].startswith("2026-12-16T03:35")
    assert {"offline", "outside_site"} <= set(a["punch"]["flags"]) and a["punch"]["state"] == "waiting"


async def test_wrong_phone_clock_live(world):
    """The phone is 3 hours ahead. A live punch uses the server's time."""
    wrong = clock.now() + timedelta(hours=3)
    a = await world.worker.punch("in", at=wrong, sent=wrong)
    assert a["result"] == "stored" and a["punch"]["at"].startswith("2026-12-16T03:35")


async def test_wrong_phone_clock_offline(world):
    at = clock.now()
    later(hours=2)
    ahead = timedelta(hours=3)
    a = await world.worker.punch("in", at=at + ahead, sent=clock.now() + ahead)
    assert a["punch"]["at"].startswith("2026-12-16T03:35") and "clock_wrong" in a["punch"]["flags"]


async def test_future_punch_is_impossible(world):
    a = await world.worker.punch("in", at=clock.now() + timedelta(hours=5))
    assert a["punch"]["at"].startswith("2026-12-16T03:35") and a["punch"]["state"] == "waiting"


async def test_night_shift(world):
    clock.set_for_tests(india(TODAY, 20, 50))
    await world.nightly.punch("in")
    clock.set_for_tests(india(TODAY + timedelta(days=1), 2))
    now = (await world.nightly.get("/attendance/me/now")).json()
    assert now["day"] == str(TODAY) and "inside" in now["summary"]["flags"]
    clock.set_for_tests(india(TODAY + timedelta(days=1), 6, 10))
    await world.nightly.punch("out")
    day = await world.nightly.day(TODAY)
    assert (day["summary"]["status"], day["summary"]["worked_minutes"]) == ("present", 560)
    assert (await world.nightly.day(TODAY + timedelta(days=1)))["punches"] == []


async def test_web_cannot_punch(world):
    r = await world.admin.post("/punches", data={"data": "{}"})
    assert r.status_code == 422
    import json

    body = {
        "client_event_id": str(uuid.uuid4()),
        "kind": "in",
        "captured_at": clock.now().isoformat(),
        "sent_at": clock.now().isoformat(),
    }
    r = await world.admin.post("/punches", data={"data": json.dumps(body)})
    assert r.status_code == 403 and r.json()["code"] == "phone_only"


async def test_moved_site_uses_the_new_circle(world):
    r = await world.hr.post(
        f"/employees/{world.worker.id}/move",
        json={
            "from_date": str(TODAY),
            "site_id": str(world.site2.id),
            "shift_id": str(world.shift.id),
            "supervisor_id": str(world.boss2.id),
        },
    )
    assert r.status_code == 204, r.text
    assert (await world.worker.punch("in"))["code"] == "outside_site"
    assert (await world.worker.punch("in", lat=28.61, lng=77.2))["result"] == "stored"


async def test_nobody_edits_a_punch(world, db):
    await world.worker.punch("in")
    for sql in (
        "UPDATE punches SET kind = 'out'",
        "DELETE FROM punches",
        "TRUNCATE punches CASCADE",
        "DELETE FROM audit_log",
        "ALTER TABLE punches DISABLE TRIGGER USER",
    ):
        with pytest.raises(DBAPIError):
            await db.execute(text(sql))
        await db.rollback()


# ---------- Faces ----------
@pytest.fixture
def models():
    if not faces_engine.ready():
        pytest.fail("Face models are missing. Run: python scripts/get_face_models.py")


async def enrol(person, name="a1", consent="true"):
    return await person.post(
        "/me/face", data={"consent": consent}, files={"photo": ("f.jpg", photo(name), "image/jpeg")}
    )


async def approve(world, **body):
    item = (await world.boss.get("/faces/waiting")).json()["items"][0]
    return await world.boss.post(f"/faces/{item['id']}/decision", json={"approve": True, **body})


async def test_face_from_start_to_end(world, models, db):
    await set_site(world.site.id, face_policy="block")
    assert (await world.worker.punch("in"))["code"] == "selfie_needed"
    assert (await world.worker.punch("in", selfie=photo("a2")))["code"] == "face_not_enrolled"
    assert (await enrol(world.worker, consent="false")).json()["code"] == "consent_needed"
    assert (await enrol(world.worker)).status_code == 204
    first = await world.worker.punch("in", selfie=photo("a2"))
    assert (
        first["result"] == "stored"
        and first["punch"]["state"] == "waiting"
        and first["punch"]["flags"] == ["face_unapproved"]
    )
    assert (await approve(world)).status_code == 204
    assert (await world.worker.day(TODAY))["punches"][0]["state"] == "accepted"
    stranger = await world.worker.punch("out", selfie=photo("b1"))
    assert (stranger["result"], stranger["code"]) == ("refused", "face_mismatch")
    later(hours=8)
    good = await world.worker.punch("out", selfie=photo("a2"))
    assert (
        good["result"] == "stored"
        and good["punch"]["state"] == "ok"
        and good["punch"]["face_result"] == "match"
    )
    raw = await db.scalar(text("SELECT template FROM face_enrolments WHERE state = 'approved'"))
    assert raw.startswith(b"gAAAA")  # encrypted


async def test_no_face_and_two_faces(world, models):
    import cv2
    import numpy as np

    await set_site(world.site.id, face_policy="block")
    await enrol(world.worker)
    grey = cv2.imencode(".jpg", np.full((600, 480, 3), 127, np.uint8))[1].tobytes()
    assert (await world.worker.punch("in", selfie=grey))["code"] == "face_no_face"
    far = np.full((960, 720, 3), 127, np.uint8)
    far[300:500, 280:440] = cv2.resize(cv2.imdecode(np.frombuffer(photo("a1"), np.uint8), 1), (160, 200))
    r = await world.worker.punch("in", selfie=cv2.imencode(".jpg", far)[1].tobytes())
    assert r["code"] == "face_too_small"
    # Where faces are only reviewed, the same photo is stored and marked
    await set_site(world.site.id, face_policy="review")
    r = await world.worker.punch("in", selfie=cv2.imencode(".jpg", far)[1].tobytes())
    assert r["result"] == "stored" and "face_too_small" in r["punch"]["flags"]
    await set_site(world.site.id, face_policy="block")
    a, b = (cv2.resize(cv2.imdecode(np.frombuffer(photo(n), np.uint8), 1), (480, 600)) for n in ("a1", "b1"))
    both = cv2.imencode(".jpg", np.hstack([a, b]))[1].tobytes()
    assert (await world.worker.punch("in", selfie=both))["code"] == "face_many_faces"
    assert (await world.worker.punch("in", selfie=b"not a photo"))["code"] == "bad_photo"


async def test_nobody_approves_their_own_face(world, models):
    assert (await enrol(world.boss)).status_code == 204
    assert (await world.boss.get("/faces/waiting")).json()["items"] == []
    item = (await world.hr.get("/faces/waiting")).json()["items"][0]
    r = await world.boss.post(f"/faces/{item['id']}/decision", json={"approve": True})
    assert r.status_code == 404  # not even in their team
    assert (await world.boss2.get(f"/faces/{item['id']}/photo")).status_code == 404
    assert (await world.hr.get(f"/faces/{item['id']}/photo")).headers["content-type"] == "image/jpeg"


async def test_broken_face_engine_never_stops_the_company(world, models, monkeypatch):
    await set_site(world.site.id, face_policy="block")
    await enrol(world.worker)
    await approve(world)
    monkeypatch.setattr(faces_engine, "ready", lambda: False)
    a = await world.worker.punch("in", selfie=photo("a2"))
    assert (
        a["result"] == "stored"
        and "face_unavailable" in a["punch"]["flags"]
        and a["punch"]["state"] == "waiting"
    )


def tilted_print(name: str) -> bytes:
    """A flat photo held at a slant in front of the camera."""
    import cv2
    import numpy as np

    img = cv2.imdecode(np.frombuffer(photo(name), np.uint8), 1)
    h, w = img.shape[:2]
    corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    slant = np.float32([[w * 0.12, h * 0.10], [w * 0.88, 0], [w * 0.88, h], [w * 0.12, h * 0.90]])
    out = cv2.warpPerspective(
        img, cv2.getPerspectiveTransform(corners, slant), (w, h), borderValue=(127,) * 3
    )
    return cv2.imencode(".jpg", out)[1].tobytes()


async def test_head_turn(world, models, _clean):
    await set_site(world.site.id, face_policy="block", head_turn=True)
    await enrol(world.worker)
    await approve(world)
    punch, front = world.worker.punch, photo("a1")
    before = len(list(_clean.folder.rglob("*.jpg")))
    assert (await punch(selfie=front))["code"] == "turn_needed"  # an old app
    assert (await punch(selfie=front, turned=b"broken"))["code"] == "turn_needed"
    assert (await punch(selfie=front, turned=front))["code"] == "not_turned"
    assert (await punch(selfie=front, turned=tilted_print("a1")))["code"] == "not_turned"
    assert (await punch(selfie=front, turned=photo("b1")))["code"] == "face_mismatch"
    assert (await punch(selfie=photo("b1"), turned=photo("a2")))["code"] == "face_mismatch"
    good = await punch(selfie=front, turned=photo("a2"))
    assert good["result"] == "stored" and good["punch"]["state"] == "ok"
    assert len(list(_clean.folder.rglob("*.jpg"))) == before + 1  # the second photo is never kept


async def test_one_photo_and_its_mirror_image_are_not_a_turned_head(world, models):
    import cv2
    import numpy as np

    await set_site(world.site.id, face_policy="block", head_turn=True)
    await enrol(world.worker)
    await approve(world)
    flipped = cv2.imdecode(np.frombuffer(photo("a2"), np.uint8), 1)[:, ::-1]
    r = await world.worker.punch(selfie=photo("a2"), turned=cv2.imencode(".jpg", flipped)[1].tobytes())
    assert r["code"] == "not_turned"


async def test_head_turn_offline_or_review_is_kept_and_marked(world, models):
    await set_site(world.site.id, face_policy="block", head_turn=True)
    await enrol(world.worker)
    await approve(world)
    at = clock.now() - timedelta(hours=1)
    late = await world.worker.punch(at=at, selfie=photo("a1"), turned=photo("a1"))
    assert late["result"] == "stored" and "not_turned" in late["punch"]["flags"]
    assert late["punch"]["state"] == "waiting"
    await set_site(world.site.id, face_policy="review")
    live = await world.worker.punch("out", selfie=photo("a1"))
    assert live["result"] == "stored" and "turn_needed" in live["punch"]["flags"]
    await set_site(world.site.id, face_policy="photo")  # nothing is compared, so nothing to turn
    assert "turn_needed" not in (await world.worker.punch("out", selfie=photo("a1")))["punch"]["flags"]


async def test_head_turn_never_blocks_when_the_check_breaks(world, models, monkeypatch):
    await set_site(world.site.id, face_policy="block", head_turn=True)
    await enrol(world.worker)
    await approve(world)
    real, calls = faces_engine.read, []

    async def second_fails(*a, **kw):
        calls.append(1)
        return faces_engine.Reading("unavailable") if len(calls) == 2 else await real(*a, **kw)

    monkeypatch.setattr(faces_engine, "read", second_fails)
    r = await world.worker.punch(selfie=photo("a1"), turned=photo("a2"))
    assert r["result"] == "stored" and "face_unavailable" in r["punch"]["flags"]


async def test_withdraw_consent_deletes_template_and_photo(world, models, db, _clean):
    await enrol(world.worker)
    assert list(_clean.folder.rglob("*.jpg"))
    assert (await world.worker.call("DELETE", "/me/face")).status_code == 204
    await jobs.run_outbox(slow=False)
    assert not list(_clean.folder.rglob("*.jpg"))
    assert await db.scalar(text("SELECT count(*) FROM face_enrolments WHERE template IS NOT NULL")) == 0


# ---------- Jobs ----------
async def test_missed_nights_are_caught_up(world, db):
    await jobs.close_days()
    clock.set_for_tests(START + timedelta(days=6))
    await jobs.close_days()
    states = dict(
        (
            await db.execute(
                select(t.AttendanceDay.day, t.AttendanceDay.status).where(
                    t.AttendanceDay.employee_id == world.worker.id
                )
            )
        ).all()
    )
    assert all(
        states[TODAY + timedelta(days=i)] == ("weekly_off" if i == 4 else "absent") for i in range(6)
    ), states
    assert await jobs.close_days() == 0  # again changes nothing


async def test_missing_punch_is_reported_once(world, db):
    await world.worker.punch("in")
    clock.set_for_tests(START + timedelta(days=1))
    await jobs.close_days()
    await jobs.close_days()
    assert (await world.worker.day(TODAY))["summary"]["status"] == "punch_missing"
    q = select(func.count()).where(
        notify.Notification.employee_id == world.worker.id,
        notify.Notification.kind == "punch.missing",
        notify.Notification.link == f"/day/{TODAY}",
    )
    assert await db.scalar(q) == 1


async def test_old_personal_data_is_deleted(world, db, _clean):
    await set_site(world.site.id, face_policy="photo")
    await world.worker.punch("in", selfie=photo("a1"))
    clock.set_for_tests(START + timedelta(days=91))
    await jobs.clean_up()
    assert await db.scalar(select(func.count()).select_from(t.PunchPhoto)) == 0 and not list(
        _clean.folder.rglob("*.jpg")
    )
    assert await db.scalar(select(func.count()).select_from(t.PunchLocation)) == 1  # these stay 180 days
    clock.set_for_tests(START + timedelta(days=181))
    await jobs.clean_up()
    assert await db.scalar(select(func.count()).select_from(t.PunchLocation)) == 0
    assert await db.scalar(select(func.count()).select_from(t.Punch)) == 1


async def test_leaver_loses_access(world, db):
    r = await world.hr.post(f"/employees/{world.worker.id}/leave", json={"left_on": str(TODAY)})
    assert r.status_code == 204, r.text
    assert (await world.worker.get("/me")).status_code == 200  # still the last day
    clock.set_for_tests(START + timedelta(days=1))
    assert (await world.worker.get("/me")).status_code == 401
    await jobs.clean_up()
    assert (
        await db.scalar(select(employees.Employee.status).where(employees.Employee.id == world.worker.id))
        == "left"
    )


async def test_photo_store_down_does_not_stop_work(world, models, monkeypatch):
    class Broken:
        async def put(self, *_):
            raise ConnectionError("store is down")

    await enrol(world.worker)
    await set_site(world.site.id, face_policy="block")
    monkeypatch.setattr("app.modules.attendance.punching.get_storage", lambda: Broken())
    r = await world.worker.punch("in", selfie=photo("a2"))
    assert r["result"] == "stored" and "photo_lost" in r["punch"]["flags"]
    assert r["punch"]["face_result"] == "match"
