import uuid

from sqlalchemy import BigInteger, Identity, Index, SmallInteger, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.columns import Created, Id, Str, Time, ref
from app.core.db import Base


class Outbox(Base):
    """Work to do after a change is saved: emails and reports. Redis can be emptied and nothing is lost."""

    __tablename__ = "outbox"
    __table_args__ = (
        Index(
            "ix_outbox_waiting", "send_after", postgresql_where=text("sent_at IS NULL AND failed_at IS NULL")
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    kind: Mapped[Str]
    payload: Mapped[dict] = mapped_column(JSONB)
    dedupe_key: Mapped[Str] = mapped_column(unique=True)
    send_after: Mapped[Created]
    tries: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    sent_at: Mapped[Time | None]
    failed_at: Mapped[Time | None]
    last_error: Mapped[Str | None]
    created_at: Mapped[Created]


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_person", "employee_id", text("created_at DESC")),)
    id: Mapped[Id]
    employee_id: Mapped[uuid.UUID] = ref("employees")
    kind: Mapped[Str]
    title: Mapped[Str]
    link: Mapped[Str] = mapped_column(server_default="")
    data: Mapped[dict] = mapped_column(JSONB, server_default="{}")  # facts, for other languages
    read_at: Mapped[Time | None]
    created_at: Mapped[Created]
