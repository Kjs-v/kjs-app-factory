import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, StringConstraints, field_validator


def _halves(v: Decimal) -> Decimal:
    if v * 2 != int(v * 2):
        raise ValueError("Use whole or half days")
    return v


Days = Annotated[Decimal, PlainSerializer(float, return_type=float)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class TypeIn(BaseModel):
    code: Annotated[
        str,
        StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9]+$", max_length=10),
    ]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    paid: bool = True
    half_day: bool = True
    uses_balance: bool = True
    credit_every: Literal["never", "month", "year"] = "never"
    credit_days: Annotated[Days, Field(ge=0, le=366)] = Decimal(0)
    credit_from: date | None = None
    carry_max: Annotated[Days, Field(ge=0, le=999)] | None = None
    active: bool = True

    @field_validator("credit_days", "carry_max")
    @classmethod
    def _half(cls, v: Decimal | None) -> Decimal | None:
        return v if v is None else _halves(v)


class TypeOut(TypeIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    name: str


class LeaveIn(BaseModel):
    type_id: uuid.UUID
    start_day: date
    end_day: date
    half: Literal["", "first", "second"] = ""


class LeaveAskIn(LeaveIn):
    reason: Text


class Preview(BaseModel):
    days: Days
    available: Days | None  # empty: this type needs no balance
    extra: Days  # days above the balance. HR decides what happens with them


class Balance(BaseModel):
    active: bool  # a type that is switched off stays visible while it has days
    type_id: uuid.UUID
    code: str
    name: str
    paid: bool
    half_day: bool
    uses_balance: bool
    balance: Days
    waiting: Days
    available: Days
    used_this_year: Days


class Entry(BaseModel):
    day: date
    type_name: str
    days: Days
    kind: str
    note: str | None
    by: str | None
    created_at: datetime


class GiveIn(BaseModel):
    """Add (or with a minus take away) days by hand: for one person, one site or everybody."""

    key: uuid.UUID  # made by the screen, so a double click counts once
    type_id: uuid.UUID
    days: Annotated[Days, Field(ge=-366, le=366)]
    note: Text
    employee_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    everybody: bool = False

    @field_validator("days")
    @classmethod
    def _half(cls, v: Decimal) -> Decimal:
        if v == 0:
            raise ValueError("Enter at least half a day")
        return _halves(v)


class CancelIn(BaseModel):
    from_day: date | None = None  # empty = the whole leave


class LeaveDecisionIn(BaseModel):
    approve: bool
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    extra_as: Literal["unpaid", "advance"] | None = None
    step: Literal["manager", "hr", "cancel"] | None = (
        None  # what the screen showed. Another step now = refused
    )


class Step(BaseModel):
    step: str
    decision: str
    by: str | None
    note: str | None
    at: datetime


class LeaveOut(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    employee_code: str
    name: str
    site_name: str | None
    supervisor_name: str | None
    type_id: uuid.UUID
    type_name: str
    paid: bool
    uses_balance: bool
    start_day: date
    end_day: date
    half: str
    days: Days
    paid_days: Days | None
    extra_as: str | None
    reason: str
    state: str  # manager, hr, approved, rejected, cancelled
    cancel_from: date | None
    created_at: datetime
    steps: list[Step]
    available: Days | None = None  # for the person who decides: the balance without this request
