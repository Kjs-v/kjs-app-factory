import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class ReportIn(BaseModel):
    kind: Literal["month_register"] = "month_register"
    month: date
    site_id: uuid.UUID | None = None


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    filters: dict[str, Any]
    state: str
    error: str | None
    created_at: datetime
