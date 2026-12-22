import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints


class FaceOut(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    employee_code: str
    name: str
    created_at: datetime


class DecisionIn(BaseModel):
    approve: bool
    note: Annotated[str, StringConstraints(max_length=300)] = ""
