import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.identity.access import Me, current, require
from app.modules.workplace import service
from app.modules.workplace.schemas import HolidayIn, HolidayOut, ShiftIn, ShiftOut, SiteIn, SiteOut

router = APIRouter(tags=["workplace"])
Db = Annotated[AsyncSession, Depends(get_db)]
Sites = Annotated[Me, Depends(require("sites.manage"))]
Shifts = Annotated[Me, Depends(require("shifts.manage"))]
Anyone = Annotated[Me, Depends(require("employees.view"))]  # needed to fill filters and forms


@router.get("/sites")
async def list_sites(_: Anyone, db: Db) -> list[SiteOut]:
    return await service.list_sites(db)


@router.post("/sites", status_code=201)
async def create_site(body: SiteIn, me: Sites, db: Db) -> dict[str, uuid.UUID]:
    return {"id": await service.save_site(db, me.id, None, body)}


@router.put("/sites/{site_id}", status_code=204)
async def change_site(site_id: uuid.UUID, body: SiteIn, me: Sites, db: Db) -> None:
    await service.save_site(db, me.id, site_id, body)


@router.get("/shifts")
async def list_shifts(_: Anyone, db: Db) -> list[ShiftOut]:
    return await service.list_shifts(db)


@router.post("/shifts", status_code=201)
async def create_shift(body: ShiftIn, me: Shifts, db: Db) -> dict[str, uuid.UUID]:
    return {"id": await service.save_shift(db, me.id, None, body)}


@router.put("/shifts/{shift_id}", status_code=204)
async def change_shift(shift_id: uuid.UUID, body: ShiftIn, me: Shifts, db: Db) -> None:
    await service.save_shift(db, me.id, shift_id, body)


@router.get("/holidays")
async def list_holidays(
    _: Annotated[Me, Depends(current)], db: Db, year: Annotated[int, Query(ge=2020, le=2100)]
) -> list[HolidayOut]:
    return await service.list_holidays(db, year)


@router.post("/holidays", status_code=201)
async def add_holiday(body: HolidayIn, me: Shifts, db: Db) -> dict[str, uuid.UUID]:
    return {"id": await service.add_holiday(db, me.id, body)}


@router.delete("/holidays/{holiday_id}", status_code=204)
async def remove_holiday(holiday_id: uuid.UUID, me: Shifts, db: Db) -> None:
    await service.remove_holiday(db, me.id, holiday_id)
