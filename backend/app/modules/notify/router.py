from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.paging import MAX, Page
from app.modules.identity.access import Me, current
from app.modules.notify import service
from app.modules.notify.schemas import NotificationOut

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
async def list_notifications(
    me: Annotated[Me, Depends(current)],
    db: Annotated[AsyncSession, Depends(get_db)],
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX)] = 30,
) -> Page[NotificationOut]:
    return await service.list_mine(db, me.id, cursor, limit)


@router.post("/read", status_code=204)
async def read_all(me: Annotated[Me, Depends(current)], db: Annotated[AsyncSession, Depends(get_db)]) -> None:
    await service.read_all(db, me.id)
