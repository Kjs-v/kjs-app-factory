"""Made-up people for trying the app. Development only: it refuses anything else.

    python scripts/demo_data.py --people 60
    python scripts/demo_data.py --people 2000     (for speed checks)

Sign in with ADMIN1, HR1, SUP1 or E1001 and the code from KJS_DEV_LOGIN_CODE."""

import argparse
import asyncio
import random
import sys
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import insert, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.engine import make_url

sys.path.insert(0, str(Path(__file__).parents[1]))
from app.core import clock
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.core.permissions import PERMISSIONS
from app.models import attendance, employees, identity, leave, workplace
from app.modules.attendance import days
from app.modules.identity.access import Grant, Me
from app.modules.leave import balances, service
from app.modules.leave.schemas import GiveIn, LeaveAskIn, LeaveDecisionIn
from scripts.bootstrap import roles

FIRST = "Aarav Priya Rohan Neha Vikram Anita Suresh Kavita Imran Fatima Joseph Mary Arjun Deepa Manoj Sunita Rahul Pooja Karan Meena".split()
LAST = "Sharma Verma Khan Singh Patel Das Nair Reddy Gupta Yadav Joshi Mehta Fernandes Iyer Chauhan Mishra".split()
SITES = [
    ("HO", "Head Office", "Lucknow", 26.846700, 80.946200, 120, "block", "block"),
    ("PLANT1", "Plant One", "Kanpur", 26.449900, 80.331900, 400, "block", "block"),
    ("YARD", "Storage Yard", "Unnao", 26.547100, 80.487800, 300, "review", "review"),
]
PARTS = ["Production", "Quality", "Stores", "Maintenance", "Office"]


def _me(e: employees.Employee) -> Me:
    grant = Grant(frozenset(PERMISSIONS), "all", None)
    return Me(e.id, e, uuid.uuid4(), None, [grant])


async def _leave(db, hr, workers: list[tuple], today: date) -> int:
    """Balances for everybody, and a few requests at each step."""
    kinds = {t.code: t.id for t in (await db.scalars(select(leave.LeaveType))).all()}
    for code, n in (("CL", 8), ("SL", 6), ("EL", 10)):
        give = GiveIn(
            key=uuid.uuid4(), type_id=kinds[code], days=Decimal(n), note="Demo data", everybody=True
        )
        await balances.give(db, _me(hr), give)
    plans = [
        ("CL", 2, 3, "Family wedding", 0),
        ("SL", 1, 1, "Doctor's visit", 0),
        ("EL", 9, 22, "Going to my village", 1),
        ("CL", 5, 5, "House repair", 1),
        ("SL", 0, 1, "Fever", 2),
        ("EL", -2, 2, "Sister's wedding", 2),
        ("LWP", 0, 0, "Private matter", 2),
    ]
    done = 0
    for (person, boss), (code, a, b, reason, steps) in zip(workers, plans, strict=False):
        body = LeaveAskIn(
            type_id=kinds[code],
            start_day=today + timedelta(days=a),
            end_day=today + timedelta(days=b),
            reason=reason,
        )
        try:
            id_ = await service.ask(db, _me(person), body)
        except AppError:  # a Sunday or a holiday
            await db.rollback()
            continue
        for who in (boss, hr)[:steps]:
            await service.decide(db, _me(who), id_, LeaveDecisionIn(approve=True, extra_as="unpaid"))
        done += 1
    return done


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--people", type=int, default=60)
    p.add_argument("--days", type=int, default=30)
    a = p.parse_args()
    s, url = get_settings(), make_url(get_settings().database_url)
    print(f"database: {url.host}:{url.port}/{url.database}")
    if s.env == "production" or url.host not in ("127.0.0.1", "localhost", "db"):
        sys.exit("Refused: demo data is only for a development database on this computer.")
    rnd = random.Random(7)
    today = clock.today()
    joined = today - timedelta(days=400)
    async with SessionLocal() as db:
        if await db.scalar(select(employees.Employee.id).limit(1)):
            sys.exit("Refused: this database already has people.")
        role = await roles(db)
        sites = [
            workplace.Site(
                id=uuid.uuid4(),
                code=c,
                name=n,
                address=ad,
                lat=la,
                lng=lo,
                radius_m=r,
                outside_policy=o,
                face_policy=f,
            )
            for c, n, ad, la, lo, r, o, f in SITES
        ]
        day_shift, night = (
            workplace.Shift(id=uuid.uuid4(), name="General"),
            workplace.Shift(id=uuid.uuid4(), name="Night"),
        )
        db.add_all([*sites, day_shift, night])
        await db.flush()
        begin = Range(date(2020, 1, 1), None)
        db.add_all(
            [
                workplace.ShiftVersion(
                    shift_id=day_shift.id,
                    valid=begin,
                    start_time=time(9),
                    end_time=time(18),
                    weekly_offs=[7],
                    half_day_minutes=270,
                ),
                workplace.ShiftVersion(
                    shift_id=night.id,
                    valid=begin,
                    start_time=time(21),
                    end_time=time(6),
                    weekly_offs=[7],
                    half_day_minutes=270,
                ),
                workplace.Holiday(day=date(today.year, 12, 25), name="Christmas"),
                workplace.Holiday(day=date(today.year + 1, 1, 26), name="Republic Day"),
            ]
        )

        def person(code: str, name: str, title: str, part: str) -> employees.Employee:
            return employees.Employee(
                id=uuid.uuid4(),
                employee_code=code,
                name=name,
                job_title=title,
                department=part,
                joined_on=joined,
                status="active",
                email=f"{code.lower()}@example.com",
                phone=f"9{rnd.randrange(10**9):09d}",
            )

        admin, hr = (
            person("ADMIN1", "Asha Rao", "Administrator", "Office"),
            person("HR1", "Nikhil Jain", "HR manager", "Office"),
        )
        bosses = [
            person(f"SUP{i}", n, "Supervisor", "Production")
            for i, n in enumerate(["Ramesh Tiwari", "Salma Ansari", "Peter D'Souza"], 1)
        ]
        staff = [
            person(f"E{1001 + i}", f"{rnd.choice(FIRST)} {rnd.choice(LAST)}", "Operator", rnd.choice(PARTS))
            for i in range(a.people)
        ]
        db.add_all([admin, hr, *bosses, *staff])
        await db.flush()
        valid = Range(joined, None)
        plan = [
            (admin, 0, None),
            (hr, 0, None),
            *[(b, i, hr) for i, b in enumerate(bosses)],
            *[(e, i % 3, bosses[i % 3]) for i, e in enumerate(staff)],
        ]
        nights = {e.id for i, e in enumerate(staff) if i % 10 == 9}
        db.add_all(
            [
                employees.Assignment(
                    employee_id=e.id,
                    site_id=sites[at].id,
                    shift_id=(night if e.id in nights else day_shift).id,
                    supervisor_id=boss.id if boss else None,
                    valid=valid,
                )
                for e, at, boss in plan
            ]
        )
        db.add_all(
            [
                identity.EmployeeRole(employee_id=admin.id, role_id=role["Admin"].id, scope="all"),
                identity.EmployeeRole(employee_id=hr.id, role_id=role["HR"].id, scope="all"),
                *[
                    identity.EmployeeRole(employee_id=b.id, role_id=role["Supervisor"].id, scope="team")
                    for b in bosses
                ],
            ]
        )
        # The past punches came from phones. These are not active: whoever signs in registers the real one
        phones = {e.id: uuid.uuid4() for e, _, boss in plan if boss}
        # A few odd cases for the page "Look closer": one phone for two people, a wrong face, often outside
        shared = {x.id for x in staff[3:5]}
        db.add_all(
            identity.Device(
                id=p,
                employee_id=e,
                platform="android",
                active=False,
                install_id="demo-shared" if e in shared else "",
            )
            for e, p in phones.items()
        )
        for e, code, hours in ((staff[7], "face_mismatch", 2), (staff[10], "outside_site", 24)):
            db.add_all(
                attendance.PunchAttempt(
                    client_event_id=uuid.uuid4(),
                    employee_id=e.id,
                    kind="in",
                    code=code,
                    distance_m=900 if code == "outside_site" else 40,
                    created_at=clock.now() - timedelta(hours=hours * i),
                )
                for i in range(6)
            )
        await db.flush()
        rows: list[dict] = []
        for e, at, boss in plan:
            if boss is None:
                continue
            for d in days.days_between(today - timedelta(days=a.days), today):
                if d.isoweekday() == 7 or rnd.random() < 0.06:
                    continue
                start = datetime.combine(d, time(21 if e.id in nights else 9), clock.INDIA) + timedelta(
                    minutes=rnd.randint(-20, 25)
                )
                end = start + timedelta(minutes=rnd.randint(470, 560))
                for kind, t in (("in", start), ("out", end)):
                    if t > clock.now() or (kind == "out" and rnd.random() < 0.03):
                        continue
                    rows.append(
                        {
                            "client_event_id": uuid.uuid4(),
                            "employee_id": e.id,
                            "payload_hash": "demo",
                            "kind": kind,
                            "work_day": d,
                            "trusted_time": t,
                            "received_at": t,
                            "site_id": sites[at].id,
                            "distance_m": rnd.randint(2, 80),
                            "phone_time": t,
                            "source": "phone",
                            "device_id": phones[e.id],
                        }
                    )
        for i in range(0, len(rows), 2000):
            await db.execute(insert(attendance.Punch), rows[i : i + 2000])
        await db.commit()
        n = await days.rebuild_all(db, today - timedelta(days=a.days), today)
        asked = await _leave(db, hr, [(e, boss) for e, _, boss in plan if boss is not None], today)
        print(f"{asked} leave requests")
        print(f"{len(plan)} people, {len(rows)} punches, {n} days")


if __name__ == "__main__":
    asyncio.run(main())
