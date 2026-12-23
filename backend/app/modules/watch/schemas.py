import uuid
from datetime import date

from pydantic import BaseModel


class Who(BaseModel):
    id: uuid.UUID
    employee_code: str
    name: str


class Hint(BaseModel):
    kind: str  # shared_phone, refused_often, outside_often, fake_location, clock_changed, same_spot, assisted_often, face_close
    people: list[Who]
    count: int
    last: date
    by: Who | None = None  # who punched for them


class Hints(BaseModel):
    since: date
    items: list[Hint]
