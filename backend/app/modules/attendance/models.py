import uuid
from datetime import date

from sqlalchemy import (
    REAL,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.columns import Created, Id, Str, Time, ref
from app.core.db import Base


def punch_pk():
    return mapped_column(UUID, ForeignKey("punches.id", ondelete="RESTRICT"), primary_key=True)


class Correction(Base):
    __tablename__ = "corrections"
    __table_args__ = (
        UniqueConstraint("id", "employee_id"),
        Index(
            "uq_corrections_one_pending",
            "employee_id",
            "day",
            unique=True,
            postgresql_where=text("state = 'pending'"),
        ),
        Index("ix_corrections_pending", "created_at", postgresql_where=text("state = 'pending'")),
    )
    id: Mapped[Id]
    employee_id: Mapped[uuid.UUID] = ref("employees")
    day: Mapped[date]
    asked_in: Mapped[Time]
    asked_out: Mapped[Time | None]
    reason: Mapped[Str]
    state: Mapped[Str] = mapped_column(server_default="pending")
    decided_by: Mapped[uuid.UUID | None] = ref("employees")
    decided_at: Mapped[Time | None]
    decision_note: Mapped[Str | None]
    created_at: Mapped[Created]


class Punch(Base):
    """The truth. Rows are only ever added; the database refuses changes."""

    __tablename__ = "punches"
    __table_args__ = (
        ForeignKeyConstraint(["device_id", "employee_id"], ["devices.id", "devices.employee_id"]),
        ForeignKeyConstraint(["correction_id", "employee_id"], ["corrections.id", "corrections.employee_id"]),
        UniqueConstraint("correction_id", "kind"),
        Index("ix_punches_person_day", "employee_id", "work_day"),
        Index("ix_punches_day", "work_day"),
        Index("ix_punches_review", "trusted_time", postgresql_where=text("needs_review")),
    )
    id: Mapped[Id]
    client_event_id: Mapped[uuid.UUID] = mapped_column(UUID, unique=True)
    employee_id: Mapped[uuid.UUID] = ref("employees")
    payload_hash: Mapped[Str]
    kind: Mapped[Str]
    work_day: Mapped[date]
    phone_time: Mapped[Time | None]
    trusted_time: Mapped[Time]
    received_at: Mapped[Created]
    site_id: Mapped[uuid.UUID | None] = ref("sites")
    distance_m: Mapped[int | None] = mapped_column(Integer)
    flags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    needs_review: Mapped[bool] = mapped_column(server_default=text("false"))
    face_result: Mapped[Str] = mapped_column(server_default="not_checked")
    face_score: Mapped[float | None] = mapped_column(REAL)
    source: Mapped[Str]
    device_id: Mapped[uuid.UUID | None] = mapped_column(UUID)
    entered_by: Mapped[uuid.UUID | None] = ref("employees")
    correction_id: Mapped[uuid.UUID | None] = mapped_column(UUID)
    reason: Mapped[Str | None]


class PunchReview(Base):
    __tablename__ = "punch_reviews"
    punch_id: Mapped[uuid.UUID] = punch_pk()
    decision: Mapped[Str]
    decided_by: Mapped[uuid.UUID] = ref("employees")
    note: Mapped[Str | None]
    decided_at: Mapped[Created]


class PunchAttempt(Base):
    """A refused punch: who was stopped, where and why."""

    __tablename__ = "punch_attempts"
    __table_args__ = (
        Index("ix_attempts_time", "created_at", "id"),
        Index("ix_attempts_event", "client_event_id"),
        Index("ix_attempts_person", "employee_id", "created_at"),
    )
    id: Mapped[Id]
    client_event_id: Mapped[uuid.UUID] = mapped_column(UUID)
    employee_id: Mapped[uuid.UUID] = ref("employees")
    site_id: Mapped[uuid.UUID | None] = ref("sites")
    kind: Mapped[Str]
    code: Mapped[Str]
    distance_m: Mapped[int | None] = mapped_column(Integer)
    accuracy_m: Mapped[int | None] = mapped_column(Integer)
    face_score: Mapped[float | None] = mapped_column(REAL)
    created_at: Mapped[Created]


class PunchLocation(Base):
    __tablename__ = "punch_locations"
    __table_args__ = (Index("ix_punch_locations_expiry", "delete_after"),)
    punch_id: Mapped[uuid.UUID] = punch_pk()
    lat: Mapped[float] = mapped_column(Numeric(9, 6, asdecimal=False))
    lng: Mapped[float] = mapped_column(Numeric(9, 6, asdecimal=False))
    accuracy_m: Mapped[int | None] = mapped_column(Integer)
    delete_after: Mapped[date]


class PunchPhoto(Base):
    __tablename__ = "punch_photos"
    __table_args__ = (Index("ix_punch_photos_expiry", "delete_after"),)
    punch_id: Mapped[uuid.UUID] = punch_pk()
    file_key: Mapped[Str] = mapped_column(unique=True)
    uploaded_at: Mapped[Time | None]
    delete_after: Mapped[date]


class AttendanceDay(Base):
    """Worked out from the punches. Can be rebuilt at any time with the same result."""

    __tablename__ = "attendance_days"
    __table_args__ = (Index("ix_days_day_site_status", "day", "site_id", "status"),)
    employee_id: Mapped[uuid.UUID] = ref("employees", primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    status: Mapped[Str]
    worked_minutes: Mapped[int] = mapped_column(Integer, server_default="0")
    late_minutes: Mapped[int] = mapped_column(Integer, server_default="0")
    first_in: Mapped[Time | None]
    last_out: Mapped[Time | None]
    flags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    site_id: Mapped[uuid.UUID | None] = ref("sites")
    shift_version_id: Mapped[uuid.UUID | None] = ref("shift_versions")
    calculated_at: Mapped[Created]


class MonthLock(Base):
    __tablename__ = "month_locks"
    __table_args__ = (UniqueConstraint("month", "site_id"),)
    id: Mapped[Id]
    month: Mapped[date]
    site_id: Mapped[uuid.UUID] = ref("sites")
    locked_by: Mapped[uuid.UUID] = ref("employees")
    locked_at: Mapped[Created]
