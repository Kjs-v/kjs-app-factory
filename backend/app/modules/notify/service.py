"""In-app messages, and the outbox for work that happens after a change is saved."""

import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.paging import Page, decode, encode
from app.modules.notify.models import Notification, Outbox
from app.modules.notify.schemas import NotificationOut


def notify(
    db: AsyncSession, employee_id: uuid.UUID | None, kind: str, title: str, link: str = "", **data: str
) -> None:
    """`title` is the English text. `data` has its facts (dates as 2026-12-31), so the phone can say it in Hindi or Telugu."""
    if employee_id is not None:
        db.add(Notification(employee_id=employee_id, kind=kind, title=title, link=link, data=data))


async def enqueue(
    db: AsyncSession, kind: str, payload: dict, dedupe_key: str, send_after: datetime | None = None
) -> None:
    values = {
        "kind": kind,
        "payload": payload,
        "dedupe_key": dedupe_key,
        "send_after": send_after or clock.now(),
    }
    await db.execute(insert(Outbox).values(**values).on_conflict_do_nothing(index_elements=["dedupe_key"]))


async def list_mine(
    db: AsyncSession, employee_id: uuid.UUID, cursor: str | None, limit: int
) -> Page[NotificationOut]:
    q = select(Notification).where(Notification.employee_id == employee_id)
    if cursor:
        at, id_ = decode(cursor, datetime.fromisoformat, uuid.UUID)
        q = q.where(func.row(Notification.created_at, Notification.id) < func.row(at, id_))
    rows = (
        await db.scalars(q.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit + 1))
    ).all()
    items = [NotificationOut.model_validate(n) for n in rows[:limit]]
    return Page(
        items=items,
        next_cursor=encode(rows[limit - 1].created_at.isoformat(), rows[limit - 1].id)
        if len(rows) > limit
        else None,
    )


async def unread(db: AsyncSession, employee_id: uuid.UUID) -> int:
    q = select(func.count()).where(Notification.employee_id == employee_id, Notification.read_at.is_(None))
    return await db.scalar(q) or 0


async def read_all(db: AsyncSession, employee_id: uuid.UUID) -> None:
    await db.execute(
        update(Notification)
        .where(Notification.employee_id == employee_id, Notification.read_at.is_(None))
        .values(read_at=clock.now())
    )
    await db.commit()
