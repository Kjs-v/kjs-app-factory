from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.paging import MAX, Page, decode, encode
from app.modules.audit.models import AuditLog
from app.modules.employees.models import Employee
from app.modules.identity.access import Me, require

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditOut(BaseModel):
    id: int
    at: datetime
    actor: str | None
    action: str
    entity: str
    entity_id: str | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None


@router.get("")
async def list_audit(
    _: Annotated[Me, Depends(require("audit.view"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    entity: str | None = None,
    entity_id: str | None = None,
    action: str | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX)] = 50,
) -> Page[AuditOut]:
    q = (
        select(AuditLog, Employee.name)
        .outerjoin(Employee, Employee.id == AuditLog.actor_id)
        .order_by(AuditLog.id.desc())
    )
    if entity:
        q = q.where(AuditLog.entity == entity)
    if entity_id:
        q = q.where(AuditLog.entity_id == entity_id)
    if action:
        q = q.where(AuditLog.action.startswith(action, autoescape=True))
    if cursor:
        q = q.where(AuditLog.id < decode(cursor, int)[0])
    rows = (await db.execute(q.limit(limit + 1))).all()
    items = [
        AuditOut(
            id=a.id,
            at=a.at,
            actor=name,
            action=a.action,
            entity=a.entity,
            entity_id=a.entity_id,
            before=a.before,
            after=a.after,
        )
        for a, name in rows[:limit]
    ]
    return Page(items=items, next_cursor=encode(items[-1].id) if len(rows) > limit else None)
