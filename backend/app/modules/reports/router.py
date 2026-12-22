import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import limits
from app.core.db import get_db
from app.modules.identity.access import Me, require
from app.modules.reports import service
from app.modules.reports.schemas import ReportIn, ReportOut

router = APIRouter(prefix="/reports", tags=["reports"])
Db = Annotated[AsyncSession, Depends(get_db)]
Runner = Annotated[Me, Depends(require("reports.run"))]


@router.post("", status_code=202)
async def ask(body: ReportIn, me: Runner, db: Db) -> dict[str, uuid.UUID]:
    await limits.hit("report", str(me.id), 20, 3600)
    return {"id": await service.ask(db, me, body)}


@router.get("")
async def list_mine(me: Runner, db: Db) -> list[ReportOut]:
    return await service.list_mine(db, me)


@router.get("/{report_id}/file", response_class=Response)
async def download(report_id: uuid.UUID, me: Runner, db: Db) -> Response:
    data, name = await service.download(db, me, report_id)
    return Response(
        data, media_type=service.XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )
