import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.errors import AppError, bad
from app.core.paging import MAX, Page
from app.modules.identity.access import Me, current, reachable, require
from app.modules.leave import balances, service, views
from app.modules.leave.schemas import (
    Balance,
    CancelIn,
    Entry,
    GiveIn,
    LeaveAskIn,
    LeaveDecisionIn,
    LeaveIn,
    LeaveOut,
    Preview,
    TypeIn,
    TypeOut,
)

router = APIRouter(prefix="/leave", tags=["leave"])
Db = Annotated[AsyncSession, Depends(get_db)]
Anyone = Annotated[Me, Depends(current)]
Manager = Annotated[Me, Depends(require("leave.manage"))]
Limit = Annotated[int, Query(ge=1, le=MAX)]
SEE = ("leave.decide", "leave.approve_hr")


async def decider(me: Anyone) -> Me:
    if not any(me.can(p) for p in SEE):
        raise AppError(403, "not_allowed", "You don't have permission for this.")
    return me


Decider = Annotated[Me, Depends(decider)]


@router.get("/types")
async def list_types(me: Anyone, db: Db) -> list[TypeOut]:
    return await balances.types(db, all_=me.can("leave.manage"))


@router.post("/types", status_code=201)
async def add_type(body: TypeIn, me: Manager, db: Db) -> dict[str, uuid.UUID]:
    return {"id": await balances.save_type(db, me, None, body)}


@router.put("/types/{type_id}", status_code=204)
async def change_type(type_id: uuid.UUID, body: TypeIn, me: Manager, db: Db) -> None:
    await balances.save_type(db, me, type_id, body)


@router.get("/balances/me")
async def my_balances(me: Anyone, db: Db) -> list[Balance]:
    return await balances.balances(db, me.id)


@router.get("/balances/me/history")
async def my_history(
    me: Anyone, db: Db, type_id: uuid.UUID | None = None, cursor: str | None = None, limit: Limit = 30
) -> Page[Entry]:
    return await balances.entries(db, me.id, type_id, cursor, limit)


@router.get("/balances/{employee_id}")
async def their_balances(employee_id: uuid.UUID, me: Decider, db: Db) -> list[Balance]:
    person = await reachable(db, me, SEE, employee_id)
    return await balances.balances(db, person.id)


@router.get("/balances/{employee_id}/history")
async def their_history(
    employee_id: uuid.UUID, me: Decider, db: Db, cursor: str | None = None, limit: Limit = 30
) -> Page[Entry]:
    person = await reachable(db, me, SEE, employee_id)
    return await balances.entries(db, person.id, None, cursor, limit)


@router.post("/balances")
async def give(body: GiveIn, me: Manager, db: Db) -> dict[str, int]:
    return {"people": await balances.give(db, me, body)}


@router.post("/preview")
async def preview(body: LeaveIn, me: Anyone, db: Db) -> Preview:
    return await service.preview(db, me, body)


@router.post("/requests", status_code=201)
async def ask(body: LeaveAskIn, me: Anyone, db: Db) -> dict[str, uuid.UUID]:
    return {"id": await service.ask(db, me, body)}


@router.get("/requests/mine")
async def mine(me: Anyone, db: Db, cursor: str | None = None, limit: Limit = 30) -> Page[LeaveOut]:
    return await views.mine(db, me, cursor, limit)


@router.get("/requests/waiting")
async def waiting(
    me: Decider, db: Db, with_supervisor: bool = False, cursor: str | None = None, limit: Limit = 30
) -> Page[LeaveOut]:
    return await views.waiting(db, me, with_supervisor, cursor, limit)


@router.get("/requests/people/{employee_id}")
async def of_person(
    employee_id: uuid.UUID, me: Decider, db: Db, cursor: str | None = None, limit: Limit = 30
) -> Page[LeaveOut]:
    person = await reachable(db, me, SEE, employee_id)
    return await views.of_person(db, person.id, cursor, limit)


@router.get("/away")
async def away(
    me: Decider,
    db: Db,
    start: date,
    end: date,
    site_id: uuid.UUID | None = None,
    cursor: str | None = None,
    limit: Limit = 50,
) -> Page[LeaveOut]:
    if not 0 <= (end - start).days <= 366:
        raise bad("bad_dates", "Choose at most one year.")
    return await views.away(db, me, start, end, site_id, cursor, limit)


@router.post("/requests/{request_id}/cancel")
async def cancel(request_id: uuid.UUID, body: CancelIn, me: Anyone, db: Db) -> dict[str, str]:
    return {"result": await service.cancel(db, me, request_id, body)}


@router.post("/requests/{request_id}/decision", status_code=204)
async def decide(request_id: uuid.UUID, body: LeaveDecisionIn, me: Decider, db: Db) -> None:
    await service.decide(db, me, request_id, body)
