import uuid
from datetime import date, time

from sqlalchemy import Computed, Integer, Numeric, SmallInteger, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import ARRAY, DATERANGE, ExcludeConstraint, Range
from sqlalchemy.orm import Mapped, mapped_column

from app.core.columns import Created, Id, Str, ref
from app.core.db import Base


class Site(Base):
    __tablename__ = "sites"
    id: Mapped[Id]
    code: Mapped[Str] = mapped_column(unique=True)
    name: Mapped[Str]
    address: Mapped[Str] = mapped_column(server_default="")
    lat: Mapped[float] = mapped_column(Numeric(9, 6, asdecimal=False))
    lng: Mapped[float] = mapped_column(Numeric(9, 6, asdecimal=False))
    radius_m: Mapped[int] = mapped_column(Integer, server_default="150")
    outside_policy: Mapped[Str] = mapped_column(server_default="block")
    face_policy: Mapped[Str] = mapped_column(server_default="block")
    head_turn: Mapped[bool] = mapped_column(server_default="false")
    gps_tolerance_m: Mapped[int] = mapped_column(Integer, server_default="30")
    max_accuracy_m: Mapped[int] = mapped_column(Integer, server_default="100")
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[Created]


class Shift(Base):
    __tablename__ = "shifts"
    id: Mapped[Id]
    name: Mapped[Str] = mapped_column(unique=True)
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[Created]


class ShiftVersion(Base):
    __tablename__ = "shift_versions"
    __table_args__ = (
        ExcludeConstraint(
            ("shift_id", "="), ("valid", "&&"), using="gist", name="shift_versions_shift_id_valid_excl"
        ),
    )
    id: Mapped[Id]
    shift_id: Mapped[uuid.UUID] = ref("shifts")
    valid: Mapped[Range[date]] = mapped_column(DATERANGE)
    start_time: Mapped[time]
    end_time: Mapped[time]
    crosses_midnight: Mapped[bool | None] = mapped_column(Computed("end_time < start_time", persisted=True))
    weekly_offs: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger), server_default=text("'{7}'"))
    half_day_minutes: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[Created]


class Holiday(Base):
    __tablename__ = "holidays"
    __table_args__ = (UniqueConstraint("day", "site_id", postgresql_nulls_not_distinct=True),)
    id: Mapped[Id]
    day: Mapped[date]
    name: Mapped[Str]
    site_id: Mapped[uuid.UUID | None] = ref("sites")
    created_at: Mapped[Created]
