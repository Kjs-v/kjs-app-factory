"""Prints how many employees the database has. start.ps1 asks it before adding demo people."""

import asyncio
import sys
from pathlib import Path

from sqlalchemy import func, select

sys.path.insert(0, str(Path(__file__).parents[1]))
from app.core.db import SessionLocal
from app.models import employees


async def main() -> None:
    async with SessionLocal() as db:
        print(await db.scalar(select(func.count()).select_from(employees.Employee)))


asyncio.run(main())
