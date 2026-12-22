import uuid
from datetime import date
from typing import Any

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.columns import Created, Str, ref
from app.core.db import Base


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[Str] = mapped_column(primary_key=True)
    from_date: Mapped[date] = mapped_column(primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)
    changed_by: Mapped[uuid.UUID | None] = ref("employees")
    created_at: Mapped[Created]


class JobRun(Base):
    __tablename__ = "job_runs"
    name: Mapped[Str] = mapped_column(primary_key=True)
    run_for: Mapped[date] = mapped_column(primary_key=True)
    finished_at: Mapped[Created]
