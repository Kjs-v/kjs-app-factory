"""First set-up of a new system: the three starting roles and the first admin.

    python scripts/bootstrap.py --code E0001 --name "Asha Rao" --email asha@example.com

Prints a one-time activation code. Running it again changes nothing, and it refuses once an admin exists."""

import argparse
import asyncio
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import make_url

sys.path.insert(0, str(Path(__file__).parents[1]))
from app.core import clock
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.permissions import DEFAULT_ROLES
from app.models import company, employees, identity
from app.modules.identity import service


async def roles(db) -> dict[str, identity.Role]:
    for name, permissions in DEFAULT_ROLES.items():
        await db.execute(
            insert(identity.Role).values(name=name, permissions=permissions).on_conflict_do_nothing()
        )
    return {r.name: r for r in (await db.scalars(select(identity.Role))).all()}


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--code", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--email")
    p.add_argument("--production", action="store_true", help="needed when KJS_ENV=production")
    a = p.parse_args()
    url = make_url(get_settings().database_url)
    print(f"database: {url.host}:{url.port}/{url.database}")
    if get_settings().production and not a.production:
        sys.exit("This is the production database. Add --production if that is what you want.")
    async with SessionLocal() as db:
        found = await roles(db)
        q = (
            select(identity.EmployeeRole.id)
            .join(identity.Role)
            .where(identity.Role.permissions.contains(["roles.manage"]))
        )
        if await db.scalar(q.limit(1)):
            await db.commit()
            sys.exit("There is already an admin. Give new roles on the web.")
        person = employees.Employee(
            employee_code=a.code.strip().upper(),
            name=a.name,
            email=a.email.lower() if a.email else None,
            joined_on=clock.today(),
        )
        db.add(person)
        await db.flush()
        db.add(identity.EmployeeRole(employee_id=person.id, role_id=found["Admin"].id, scope="all"))
        await db.execute(
            insert(company.Setting)
            .values(key="attendance.starts_on", from_date=clock.today(), value=clock.today().isoformat())
            .on_conflict_do_nothing()
        )
        code, row = await service.make_activation_code(db, None, person)
        print(
            f"Employee ID {person.employee_code}, activation code {code}, valid until {row.expires_at.astimezone(clock.INDIA):%d %b %H:%M}"
        )


if __name__ == "__main__":
    asyncio.run(main())
