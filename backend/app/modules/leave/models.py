import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Numeric,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.columns import Created, Id, Str, ref
from app.core.db import Base


class LeaveType(Base):
    __tablename__ = "leave_types"
    id: Mapped[Id]
    code: Mapped[Str] = mapped_column(unique=True)
    name: Mapped[Str]
    paid: Mapped[bool] = mapped_column(server_default="true")
    half_day: Mapped[bool] = mapped_column(server_default="true")
    uses_balance: Mapped[bool] = mapped_column(server_default="true")
    credit_every: Mapped[Str] = mapped_column(server_default="never")
    credit_days: Mapped[Decimal] = mapped_column(Numeric(4, 1), server_default="0")
    credit_from: Mapped[date | None]
    carry_max: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    active: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[Created]


class LeaveRequest(Base):
    __tablename__ = "leave_requests"
    __table_args__ = (
        UniqueConstraint("id", "employee_id"),
        Index("ix_leave_requests_person", "employee_id", text("start_day DESC")),
        Index(
            "ix_leave_requests_waiting",
            "created_at",
            "id",
            postgresql_where=text("state IN ('manager','hr') OR cancel_from IS NOT NULL"),
        ),
        Index("ix_leave_requests_dates", "start_day", "end_day", postgresql_where=text("state = 'approved'")),
    )
    id: Mapped[Id]
    employee_id: Mapped[uuid.UUID] = ref("employees")
    type_id: Mapped[uuid.UUID] = ref("leave_types")
    start_day: Mapped[date]
    end_day: Mapped[date]
    half: Mapped[Str] = mapped_column(server_default="")
    days: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    paid_days: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    extra_as: Mapped[Str | None]
    reason: Mapped[Str]
    state: Mapped[Str] = mapped_column(server_default="manager")
    cancel_from: Mapped[date | None]
    created_at: Mapped[Created]


class LeaveDay(Base):
    """One day of a waiting or approved leave. Two leaves on one day are impossible."""

    __tablename__ = "leave_days"
    __table_args__ = (
        ForeignKeyConstraint(
            ["request_id", "employee_id"],
            ["leave_requests.id", "leave_requests.employee_id"],
            ondelete="RESTRICT",
        ),
        Index("ix_leave_days_request", "request_id"),
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    request_id: Mapped[uuid.UUID] = mapped_column(UUID)
    part: Mapped[Decimal] = mapped_column(Numeric(2, 1))
    paid: Mapped[Decimal | None] = mapped_column(Numeric(2, 1))


class LeaveDecision(Base):
    """Rows are only ever added; the database refuses changes."""

    __tablename__ = "leave_decisions"
    __table_args__ = (Index("ix_leave_decisions_request", "request_id", "id"),)
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    request_id: Mapped[uuid.UUID] = mapped_column(UUID, ForeignKey("leave_requests.id", ondelete="RESTRICT"))
    step: Mapped[Str]
    decision: Mapped[Str]
    decided_by: Mapped[uuid.UUID | None] = ref("employees")
    note: Mapped[Str | None]
    decided_at: Mapped[Created]


class LeaveEntry(Base):
    """The ledger. A balance is the sum of its rows; a mistake is corrected with a new row."""

    __tablename__ = "leave_ledger"
    __table_args__ = (Index("ix_leave_ledger_person", "employee_id", "type_id", "day"),)
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    employee_id: Mapped[uuid.UUID] = ref("employees")
    type_id: Mapped[uuid.UUID] = ref("leave_types")
    days: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    kind: Mapped[Str]
    day: Mapped[date]
    request_id: Mapped[uuid.UUID | None] = ref("leave_requests")
    note: Mapped[Str | None]
    created_by: Mapped[uuid.UUID | None] = ref("employees")
    dedupe_key: Mapped[Str] = mapped_column(unique=True)
    created_at: Mapped[Created]
