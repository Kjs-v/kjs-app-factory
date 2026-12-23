import uuid

from sqlalchemy import Index, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.columns import Created, Id, Str, ref
from app.core.db import Base


class ReportRun(Base):
    __tablename__ = "report_runs"
    __table_args__ = (Index("ix_reports_person", "asked_by", text("created_at DESC")),)
    id: Mapped[Id]
    kind: Mapped[Str]
    filters: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    state: Mapped[Str] = mapped_column(server_default="waiting")
    file_key: Mapped[Str | None]
    error: Mapped[Str | None]
    asked_by: Mapped[uuid.UUID] = ref("employees")
    created_at: Mapped[Created]
