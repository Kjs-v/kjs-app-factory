"""Speed check on this computer: many people punch at once while supervisors look at their lists.

    python scripts/demo_data.py --people 2000        (on an empty development database)
    python scripts/load_check.py --people 600        (the API must run on port 8000)

Selfies are sent for half of the people, so the face check is part of the measurement."""

import argparse
import asyncio
import json
import random
import sys
import time
import uuid
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import httpx

API = "http://127.0.0.1:8000/v1"
PHOTO = (Path(__file__).parents[1] / "tests" / "photos" / "a1.jpg").read_bytes()


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--people", type=int, default=600)
    p.add_argument("--at-once", type=int, default=50)
    a = p.parse_args()
    times: dict[str, list[float]] = {}
    answers: Counter[str] = Counter()
    gate = asyncio.Semaphore(a.at_once)

    async def call(c: httpx.AsyncClient, name: str, method: str, path: str, **k: object) -> httpx.Response:
        async with gate:
            begin = time.perf_counter()
            r = await c.request(method, API + path, **k)  # type: ignore[arg-type]
            times.setdefault(name, []).append((time.perf_counter() - begin) * 1000)
            answers[f"{name} {r.status_code}"] += 1
            return r

    limits = httpx.Limits(max_connections=a.at_once, max_keepalive_connections=a.at_once)
    async with httpx.AsyncClient(timeout=60, limits=limits) as c:

        async def sign_in(code: str) -> dict[str, str]:
            body = {
                "employee_code": code,
                "code": "000000",
                "device": {"platform": "android", "model": "load", "app_version": "0"},
            }
            r = await call(c, "sign in", "POST", "/auth/verify", json=body)
            r.raise_for_status()
            return {"Authorization": f"Bearer {r.json()['access_token']}"}

        people = await asyncio.gather(*[sign_in(f"E{1001 + i}") for i in range(a.people)])
        bosses = await asyncio.gather(*[sign_in(x) for x in ("SUP1", "SUP2", "SUP3", "HR1", "ADMIN1")])

        async def morning(i: int, me: dict[str, str]) -> None:
            site = (await call(c, "me", "GET", "/me", headers=me)).json()["site"]
            now = datetime.now(UTC).isoformat()
            body = {
                "client_event_id": str(uuid.uuid4()),
                "kind": random.choice(["in", "out"]),
                "captured_at": now,
                "sent_at": now,
                "lat": site["lat"],
                "lng": site["lng"],
                "accuracy_m": 10,
                "fake_location": False,
            }
            files = {"selfie": ("s.jpg", PHOTO, "image/jpeg")} if i % 2 else None
            name = "punch with selfie" if files else "punch"
            r = await call(
                c, name, "POST", "/punches", headers=me, data={"data": json.dumps(body)}, files=files
            )
            if r.status_code == 200:
                answers[f"{name}: {r.json()['result']} {r.json()['code'] or ''}"] += 1
            await call(c, "my month", "GET", f"/attendance/me?month={now[:7]}", headers=me)

        async def boss(me: dict[str, str]) -> None:
            for _ in range(10):
                await call(c, "today, summary", "GET", "/attendance/summary", headers=me)
                await call(c, "today, list", "GET", "/attendance/people?limit=50", headers=me)

        begin = time.perf_counter()
        await asyncio.gather(*[morning(i, m) for i, m in enumerate(people)], *[boss(b) for b in bosses])
        seconds = time.perf_counter() - begin
    for name, t in times.items():
        t.sort()
        print(f"{name:20} {len(t):5}  middle {t[len(t) // 2]:6.0f} ms   95% {t[int(len(t) * 0.95)]:6.0f} ms")
    print(f"{a.people} people in {seconds:.1f} s = {a.people / seconds:.0f} per second")
    print(dict(answers))
    sys.exit(any(k.endswith((" 500", " 503")) for k in answers))


asyncio.run(main())
