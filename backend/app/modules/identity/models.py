import uuid

from sqlalchemy import ForeignKey, ForeignKeyConstraint, Index, SmallInteger, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.columns import Created, Id, Str, Time, ref
from app.core.db import Base


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (
        UniqueConstraint("id", "employee_id"),
        Index("uq_devices_one_active", "employee_id", unique=True, postgresql_where=text("active")),
        Index("ix_devices_install", "install_id", postgresql_where=text("install_id <> ''")),
    )
    id: Mapped[Id]
    employee_id: Mapped[uuid.UUID] = ref("employees")
    platform: Mapped[Str]
    model: Mapped[Str] = mapped_column(server_default="")
    app_version: Mapped[Str] = mapped_column(server_default="")
    install_id: Mapped[Str] = mapped_column(server_default="")
    push_token: Mapped[Str | None]
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[Created]


class LoginCode(Base):
    __tablename__ = "login_codes"
    __table_args__ = (
        Index(
            "uq_login_codes_one_open",
            "employee_id",
            "kind",
            unique=True,
            postgresql_where=text("used_at IS NULL AND replaced_at IS NULL"),
        ),
    )
    id: Mapped[Id]
    employee_id: Mapped[uuid.UUID] = ref("employees")
    kind: Mapped[Str]
    code_hash: Mapped[Str]
    tries: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    expires_at: Mapped[Time]
    used_at: Mapped[Time | None]
    replaced_at: Mapped[Time | None]
    created_at: Mapped[Created]


class Session(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        ForeignKeyConstraint(["device_id", "employee_id"], ["devices.id", "devices.employee_id"]),
        Index("ix_sessions_open", "employee_id", postgresql_where=text("revoked_at IS NULL")),
    )
    id: Mapped[Id]
    employee_id: Mapped[uuid.UUID] = ref("employees")
    device_id: Mapped[uuid.UUID | None] = mapped_column(UUID)
    revoked_at: Mapped[Time | None]
    created_at: Mapped[Created]


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (Index("ix_refresh_tokens_session", "session_id"),)
    id: Mapped[Id]
    session_id: Mapped[uuid.UUID] = mapped_column(UUID, ForeignKey("sessions.id", ondelete="CASCADE"))
    token_hash: Mapped[Str] = mapped_column(unique=True)
    expires_at: Mapped[Time]
    used_at: Mapped[Time | None]
    replaced_at: Mapped[Time | None]  # we took it for lost and sent another one. Used after all = copied
    created_at: Mapped[Created]


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[Id]
    name: Mapped[Str] = mapped_column(unique=True)
    permissions: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    created_at: Mapped[Created]


class EmployeeRole(Base):
    __tablename__ = "employee_roles"
    __table_args__ = (
        UniqueConstraint("employee_id", "role_id", "scope", "site_id", postgresql_nulls_not_distinct=True),
    )
    id: Mapped[Id]
    employee_id: Mapped[uuid.UUID] = ref("employees")
    role_id: Mapped[uuid.UUID] = ref("roles")
    scope: Mapped[Str]
    site_id: Mapped[uuid.UUID | None] = ref("sites")
    created_at: Mapped[Created]
