import uuid

from sqlalchemy import Index, LargeBinary, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.columns import Created, Id, Str, Time, ref
from app.core.db import Base


class FaceEnrolment(Base):
    """The template is encrypted and emptied as soon as the face is no longer used."""

    __tablename__ = "face_enrolments"
    __table_args__ = (
        Index("uq_face_one_pending", "employee_id", unique=True, postgresql_where=text("state = 'pending'")),
        Index(
            "uq_face_one_approved", "employee_id", unique=True, postgresql_where=text("state = 'approved'")
        ),
    )
    id: Mapped[Id]
    employee_id: Mapped[uuid.UUID] = ref("employees")
    template: Mapped[bytes | None] = mapped_column(LargeBinary)
    model: Mapped[Str]
    photo_key: Mapped[Str | None]
    state: Mapped[Str] = mapped_column(server_default="pending")
    consent_at: Mapped[Time]
    decided_by: Mapped[uuid.UUID | None] = ref("employees")
    decided_at: Mapped[Time | None]
    note: Mapped[Str | None]
    created_at: Mapped[Created]
