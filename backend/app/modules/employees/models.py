import uuid
from datetime import date

from sqlalchemy import Index, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import DATERANGE, JSONB, ExcludeConstraint, Range
from sqlalchemy.orm import Mapped, mapped_column

from app.core.columns import Created, Id, Str, ref
from app.core.db import Base


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (
        Index(
            "uq_employees_email",
            "email",
            unique=True,
            postgresql_where=text("email IS NOT NULL AND status <> 'left'"),
        ),
    )
    id: Mapped[Id]
    employee_code: Mapped[Str] = mapped_column(unique=True)
    name: Mapped[Str]
    phone: Mapped[Str | None]
    email: Mapped[Str | None]
    department: Mapped[Str] = mapped_column(server_default="")
    job_title: Mapped[Str] = mapped_column(server_default="")
    joined_on: Mapped[date]
    left_on: Mapped[date | None]
    status: Mapped[Str] = mapped_column(server_default="invited")
    created_at: Mapped[Created]


class Assignment(Base):
    """Where, when and under whom a person works, by date. Old days keep the old values."""

    __tablename__ = "employee_assignments"
    __table_args__ = (
        ExcludeConstraint(
            ("employee_id", "="),
            ("valid", "&&"),
            using="gist",
            name="employee_assignments_employee_id_valid_excl",
        ),
        Index("ix_assignments_supervisor", "supervisor_id"),
        Index("ix_assignments_site", "site_id"),
    )
    id: Mapped[Id]
    employee_id: Mapped[uuid.UUID] = ref("employees")
    site_id: Mapped[uuid.UUID] = ref("sites")
    shift_id: Mapped[uuid.UUID] = ref("shifts")
    supervisor_id: Mapped[uuid.UUID | None] = ref("employees")
    valid: Mapped[Range[date]] = mapped_column(DATERANGE)
    created_at: Mapped[Created]


class EmployeeImport(Base):
    __tablename__ = "employee_imports"
    id: Mapped[Id]
    file_sha256: Mapped[Str]
    state: Mapped[Str]
    counts: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    rejected: Mapped[list] = mapped_column(JSONB, server_default="[]")
    rows: Mapped[list] = mapped_column(JSONB, server_default="[]")
    created_by: Mapped[uuid.UUID] = ref("employees")
    created_at: Mapped[Created]


class NoticeAcceptance(Base):
    __tablename__ = "notice_acceptances"
    __table_args__ = (UniqueConstraint("employee_id", "notice_version"),)
    id: Mapped[Id]
    employee_id: Mapped[uuid.UUID] = ref("employees")
    notice_version: Mapped[Str]
    language: Mapped[Str]
    accepted_at: Mapped[Created]
