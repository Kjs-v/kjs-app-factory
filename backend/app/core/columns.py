"""Column shortcuts shared by all models."""

import uuid
from datetime import date, datetime
from typing import Annotated

from sqlalchemy import DateTime, ForeignKey, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import mapped_column

from app.core import clock

Id = Annotated[uuid.UUID, mapped_column(UUID, primary_key=True, server_default=text("gen_random_uuid()"))]
Time = Annotated[datetime, mapped_column(DateTime(timezone=True))]
Created = Annotated[
    datetime, mapped_column(DateTime(timezone=True), default=clock.now, server_default=text("now()"))
]
Str = Annotated[str, mapped_column(Text)]
Day = date


def ref(table: str, **kw):
    return mapped_column(UUID, ForeignKey(f"{table}.id", ondelete="RESTRICT"), **kw)
