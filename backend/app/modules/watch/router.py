from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.identity.access import Me, require
from app.modules.watch import service
from app.modules.watch.schemas import Hints

router = APIRouter(prefix="/hints", tags=["hints"])


@router.get("")
async def hints(
    _: Annotated[Me, Depends(require("audit.view"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    days: Annotated[int, Query(ge=1, le=62)] = 30,
) -> Hints:
    """Only for people who see the whole company: some hints are about supervisors."""
    return await service.hints(db, days)
