"""Tests run on a real PostgreSQL, because many rules live in the database. Each test starts with empty tables.

Set KJS_TEST_DATABASE (default: this computer, port 55432, database kjs_people_test)."""

import os
import uuid
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

HOST = os.environ.get("KJS_TEST_DATABASE", "127.0.0.1:55432/kjs_people_test")
assert HOST.split(":")[0] in ("127.0.0.1", "localhost") and HOST.endswith("_test"), (
    "tests only run on a local *_test database"
)
os.environ.update(
    KJS_ENV="test",
    KJS_REDIS_URL="",
    KJS_DEV_LOGIN_CODE="",
    KJS_CORS_ORIGINS="[]",
    KJS_STORAGE="local",
    KJS_SMTP_HOST="",
    KJS_TRUSTED_PROXIES="0",
    KJS_DATABASE_URL=f"postgresql+asyncpg://kjs_app:dev@{HOST}",
    KJS_MIGRATION_DATABASE_URL=f"postgresql+asyncpg://kjs_owner:dev@{HOST}",
)

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import insert, select, text
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.ext.asyncio import create_async_engine

from app.core import clock, limits, storage
from app.core.config import ROOT, get_settings
from app.core.db import Base, SessionLocal, engine
from app.core.permissions import DEFAULT_ROLES
from app.core.security import access_token
from app.main import app
from app.models import employees, identity, workplace

APPEND_ONLY = ("punches", "audit_log", "leave_decisions", "leave_ledger")
PHOTOS = Path(__file__).parent / "photos"
SITE = (26.8467, 80.9462)
# Wednesday 16 Dec 2026, 09:05 in India
START = datetime(2026, 12, 16, 3, 35, tzinfo=UTC)


def photo(name: str) -> bytes:
    return (PHOTOS / f"{name}.jpg").read_bytes()


def india(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), clock.INDIA)


@pytest.fixture(scope="session", autouse=True)
def _database():
    import asyncio

    async def empty() -> None:
        owner = create_async_engine(get_settings().migration_database_url)
        async with owner.begin() as con:
            await con.execute(text("DROP SCHEMA public CASCADE"))
            await con.execute(text("CREATE SCHEMA public"))
        await owner.dispose()

    asyncio.run(empty())
    command.upgrade(Config(str(ROOT / "alembic.ini"), ini_section="alembic"), "head")


@pytest.fixture(autouse=True)
async def _clean(tmp_path, monkeypatch):
    owner = create_async_engine(get_settings().migration_database_url)
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    async with owner.begin() as con:
        # Only the owner can do this: the app's own login is refused by the database (tested below)
        for t in APPEND_ONLY:
            await con.execute(text(f"ALTER TABLE {t} DISABLE TRIGGER USER"))
        await con.execute(text(f"TRUNCATE {tables}"))
        for t in APPEND_ONLY:
            await con.execute(text(f"ALTER TABLE {t} ENABLE TRIGGER USER"))
    await owner.dispose()
    limits.reset_for_tests()
    clock.set_for_tests(START)
    files = storage.LocalStorage(tmp_path / "files")
    for module in (
        "app.modules.attendance.punching",
        "app.modules.attendance.reviews",
        "app.modules.faces.service",
        "app.modules.reports.service",
        "app.worker.jobs",
    ):
        monkeypatch.setattr(f"{module}.get_storage", lambda: files)
    yield files
    clock.set_for_tests(None)


@pytest.fixture(scope="session", autouse=True)
async def _close():
    yield
    await engine.dispose()


@pytest.fixture
async def api():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.fixture
async def db():
    async with SessionLocal() as session:
        yield session


class Person:
    """A signed-in person for tests."""

    def __init__(self, api: httpx.AsyncClient, row, session_id: uuid.UUID):
        self.api, self.id, self.code, self.session_id = api, row.id, row.employee_code, session_id

    async def call(self, method: str, path: str, **kw) -> httpx.Response:
        # A new token each time: tests move the clock around
        token = access_token(self.session_id, self.id)
        return await self.api.request(
            method, f"/v1{path}", headers={"Authorization": f"Bearer {token}"}, **kw
        )

    async def get(self, path: str, **kw) -> httpx.Response:
        return await self.call("GET", path, **kw)

    async def post(self, path: str, **kw) -> httpx.Response:
        return await self.call("POST", path, **kw)

    async def put(self, path: str, **kw) -> httpx.Response:
        return await self.call("PUT", path, **kw)

    async def punch(
        self,
        kind: str = "in",
        *,
        at: datetime | None = None,
        sent: datetime | None = None,
        lat: float | None = SITE[0],
        lng: float | None = SITE[1],
        accuracy: float | None = 10,
        selfie: bytes | None = None,
        turned: bytes | None = None,
        id_: uuid.UUID | None = None,
        **more,
    ) -> dict:
        import json

        now = clock.now()
        data = {
            "client_event_id": str(id_ or uuid.uuid4()),
            "kind": kind,
            "captured_at": (at or now).isoformat(),
            "sent_at": (sent or now).isoformat(),
            "lat": lat,
            "lng": lng,
            "accuracy_m": accuracy,
            **more,
        }
        photos = {"selfie": selfie, "turned": turned}
        files = {k: (f"{k}.jpg", v, "image/jpeg") for k, v in photos.items() if v} or None
        r = await self.post("/punches", data={"data": json.dumps(data)}, files=files)
        assert r.status_code == 200, r.text
        return r.json()

    async def day(self, day: date) -> dict:
        r = await self.get(f"/attendance/me/{day}")
        assert r.status_code == 200, r.text
        return r.json()


class World:
    """One company: a site without selfies, a second site, an admin, HR, two supervisors and two employees."""


@pytest.fixture
async def world(api):
    w = World()
    joined = date(2026, 1, 1)
    async with SessionLocal() as s:
        w.site = workplace.Site(
            code="HO", name="Head Office", lat=SITE[0], lng=SITE[1], radius_m=100, face_policy="off"
        )
        w.site2 = workplace.Site(
            code="P2", name="Plant Two", lat=28.61, lng=77.2, radius_m=200, face_policy="off"
        )
        w.shift, w.night = workplace.Shift(name="General"), workplace.Shift(name="Night")
        s.add_all([w.site, w.site2, w.shift, w.night])
        await s.flush()
        for shift, a, b in ((w.shift, 9, 18), (w.night, 21, 6)):
            s.add(
                workplace.ShiftVersion(
                    shift_id=shift.id,
                    valid=Range(date(2020, 1, 1), None),
                    start_time=time(a),
                    end_time=time(b),
                    half_day_minutes=270,
                )
            )
        roles = {n: identity.Role(name=n, permissions=p) for n, p in DEFAULT_ROLES.items()}
        s.add_all(roles.values())
        await s.flush()
        w.roles = {n: r.id for n, r in roles.items()}

        async def add(code: str, boss=None, site=None, shift=None, phone: bool = True) -> Person:
            e = employees.Employee(
                employee_code=code,
                name=f"Person {code}",
                email=f"{code.lower()}@example.com",
                joined_on=joined,
                status="active",
            )
            s.add(e)
            await s.flush()
            s.add(
                employees.Assignment(
                    employee_id=e.id,
                    site_id=(site or w.site).id,
                    shift_id=(shift or w.shift).id,
                    supervisor_id=boss.id if boss else None,
                    valid=Range(joined, None),
                )
            )
            device = None
            if phone:
                device = identity.Device(employee_id=e.id, platform="android")
                s.add(device)
                await s.flush()
            session = identity.Session(employee_id=e.id, device_id=device.id if device else None)
            s.add(session)
            await s.flush()
            return Person(api, e, session.id)

        w.admin = await add("ADMIN", phone=False)
        w.hr = await add("HR", phone=False)
        w.boss = await add("BOSS", w.hr)
        w.boss2 = await add("BOSS2", w.hr, w.site2)
        w.worker = await add("W1", w.boss)
        w.other = await add("W2", w.boss2, w.site2)
        w.nightly = await add("N1", w.boss, None, w.night)
        await s.execute(
            insert(identity.EmployeeRole),
            [
                {"employee_id": w.admin.id, "role_id": w.roles["Admin"], "scope": "all"},
                {"employee_id": w.hr.id, "role_id": w.roles["HR"], "scope": "all"},
                {"employee_id": w.boss.id, "role_id": w.roles["Supervisor"], "scope": "team"},
                {"employee_id": w.boss2.id, "role_id": w.roles["Supervisor"], "scope": "team"},
            ],
        )
        await s.commit()
    return w


async def set_site(site_id: uuid.UUID, **values) -> None:
    async with SessionLocal() as s:
        site = await s.scalar(select(workplace.Site).where(workplace.Site.id == site_id))
        for k, v in values.items():
            setattr(site, k, v)
        await s.commit()


def later(**kw) -> None:
    clock.set_for_tests(clock.now() + timedelta(**kw))
