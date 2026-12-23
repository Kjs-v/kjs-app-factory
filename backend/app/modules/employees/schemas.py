import uuid
from datetime import date, datetime
from typing import Annotated, Any

from pydantic import BaseModel, StringConstraints, field_validator, model_validator

EmployeeCode = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_upper=True, min_length=1, max_length=20, pattern=r"^[A-Za-z0-9/_-]+$"
    ),
]
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]


class PersonIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    phone: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=20, pattern=r"^[0-9+ ()-]*$")]
        | None
    ) = None
    email: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=200)] | None = (
        None
    )
    department: Short = ""
    job_title: Short = ""
    joined_on: date

    @field_validator("phone", "email", mode="after")
    @classmethod
    def empty_is_none(cls, v: str | None) -> str | None:
        return v or None

    @field_validator("email", mode="after")
    @classmethod
    def looks_like_email(cls, v: str | None) -> str | None:
        if v is not None:
            name, at, host = v.partition("@")
            if (
                not name
                or not at
                or "." not in host.strip(".")
                or any(c.isspace() or c in ",;<>\r\n" for c in v)
                or "@" in host
            ):
                raise ValueError("this email address is not right")
        return v


class WorkIn(BaseModel):
    site_id: uuid.UUID
    shift_id: uuid.UUID
    supervisor_id: uuid.UUID | None = None


class EmployeeIn(PersonIn, WorkIn):
    employee_code: EmployeeCode


class MoveIn(WorkIn):
    from_date: date


class LastDayIn(BaseModel):
    left_on: date | None  # empty takes a wrong date back


class EmployeeOut(BaseModel):
    id: uuid.UUID
    employee_code: str
    name: str
    phone: str | None
    email: str | None
    department: str
    job_title: str
    joined_on: date
    left_on: date | None
    status: str
    site_id: uuid.UUID | None
    site_name: str | None
    shift_id: uuid.UUID | None
    shift_name: str | None
    supervisor_id: uuid.UUID | None
    supervisor_name: str | None
    face_state: str


class ImportRow(PersonIn):
    employee_code: EmployeeCode
    site_code: str
    shift: str
    supervisor_code: str | None = None
    clears: list[str] = []  # filled by us: what the person has now and the file empties

    @model_validator(mode="after")
    def not_own_supervisor(self) -> "ImportRow":
        self.supervisor_code = (self.supervisor_code or "").strip().upper() or None
        if self.supervisor_code == self.employee_code:
            raise ValueError("a person can't be their own supervisor")
        return self


class ImportOut(BaseModel):
    id: uuid.UUID
    state: str
    counts: dict[str, int]
    rejected: list[dict[str, Any]]
    sample: list[dict[str, Any]]
    created_at: datetime
