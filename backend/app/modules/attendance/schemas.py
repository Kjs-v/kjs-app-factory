import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class PunchIn(BaseModel):
    client_event_id: uuid.UUID
    employee_id: uuid.UUID | None = None  # who pressed the button, for phones that are shared
    kind: Literal["in", "out"]
    captured_at: AwareDatetime  # the phone's clock when the person pressed the button
    sent_at: AwareDatetime  # the phone's clock when this was sent
    lat: Annotated[float, Field(ge=-90, le=90)] | None = None
    lng: Annotated[float, Field(ge=-180, le=180)] | None = None
    accuracy_m: Annotated[float, Field(ge=0, le=100_000)] | None = None
    fake_location: bool = False
    offline: bool = False  # the phone had no network and told the person that a supervisor will decide
    clock_changed: bool = False  # the phone saw its clock jump between punch and sending


class PunchOut(BaseModel):
    id: uuid.UUID
    kind: str
    at: datetime
    day: date
    source: str
    flags: list[str]
    state: Literal["ok", "waiting", "accepted", "rejected"]
    distance_m: int | None
    face_result: str
    entered_by: str | None = None
    reason: str | None = None
    note: str | None = None


class PunchAnswer(BaseModel):
    result: Literal["stored", "duplicate", "refused"]
    code: str | None = None  # why it was refused; the app has the words in each language
    message: str | None = None
    distance_m: int | None = None
    punch: PunchOut | None = None


class RefusedIn(BaseModel):
    """The phone refused by itself, before the selfie. Only written down; it never makes a punch."""

    client_event_id: uuid.UUID
    kind: Literal["in", "out"]
    code: Literal["outside_site", "fake_location"]
    distance_m: Annotated[int, Field(ge=0, le=30_000_000)] | None = None


class AssistIn(BaseModel):
    client_event_id: uuid.UUID
    employee_id: uuid.UUID
    kind: Literal["in", "out"]
    reason: Reason


class DayOut(BaseModel):
    day: date
    status: str
    worked_minutes: int
    late_minutes: int
    first_in: datetime | None
    last_out: datetime | None
    flags: list[str]
    correction: str | None = None


class DayDetail(BaseModel):
    day: date
    summary: DayOut | None
    punches: list[PunchOut]
    can_correct: bool


class MonthOut(BaseModel):
    month: date
    days: list[DayOut]
    totals: dict[str, int]


class PersonDay(BaseModel):
    employee_id: uuid.UUID
    employee_code: str
    name: str
    department: str
    site_name: str
    shift_name: str
    status: str
    first_in: datetime | None
    last_out: datetime | None
    worked_minutes: int
    late_minutes: int
    flags: list[str]


class Summary(BaseModel):
    day: date
    total: int
    counts: dict[str, int]
    refused: int
    waiting_punches: int
    waiting_corrections: int
    waiting_faces: int
    waiting_leave: int


class ReviewItem(BaseModel):
    punch: PunchOut
    employee_id: uuid.UUID
    employee_code: str
    name: str
    site_name: str | None
    received_at: datetime
    has_photo: bool
    face_score: float | None
    lat: float | None
    lng: float | None
    accuracy_m: int | None
    site_lat: float | None
    site_lng: float | None
    radius_m: int | None


class DecisionIn(BaseModel):
    approve: bool
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


class AttemptOut(BaseModel):
    id: uuid.UUID
    at: datetime
    employee_id: uuid.UUID
    employee_code: str
    name: str
    site_name: str | None
    kind: str
    code: str
    distance_m: int | None
    accuracy_m: int | None
    face_score: float | None


class CorrectionIn(BaseModel):
    day: date
    asked_in: AwareDatetime
    asked_out: AwareDatetime | None = None
    reason: Reason


class CorrectionOut(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    employee_code: str
    name: str
    day: date
    asked_in: datetime
    asked_out: datetime | None
    first_in: datetime | None
    last_out: datetime | None
    reason: str
    state: str
    decided_by: str | None
    decision_note: str | None
    created_at: datetime


class MonthLockIn(BaseModel):
    month: date
    site_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=500)]
    lock: bool
    reason: Reason


class SiteMonth(BaseModel):
    site_id: uuid.UUID
    site_name: str
    locked: bool
    locked_by: str | None
    problems: int  # days that still need a decision or have a missing punch
