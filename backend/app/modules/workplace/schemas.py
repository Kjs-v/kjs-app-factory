import uuid
from datetime import date, time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Upper = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_upper=True, min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"
    ),
]


class SiteIn(BaseModel):
    code: Upper
    name: Name
    address: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    lat: Annotated[float, Field(ge=-90, le=90)]
    lng: Annotated[float, Field(ge=-180, le=180)]
    radius_m: Annotated[int, Field(ge=20, le=5000)] = 150
    outside_policy: Literal["block", "review"] = "block"
    face_policy: Literal["off", "photo", "review", "block"] = "block"
    head_turn: bool = False  # a second selfie with the head turned, against printed photos
    gps_tolerance_m: Annotated[int, Field(ge=0, le=100)] = 30
    max_accuracy_m: Annotated[int, Field(ge=20, le=500)] = 100
    active: bool = True


class SiteOut(SiteIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    people: int = 0


class ShiftIn(BaseModel):
    name: Name
    start_time: time
    end_time: time
    weekly_offs: list[Annotated[int, Field(ge=1, le=7)]] = [7]  # 1 = Monday, 7 = Sunday
    half_day_minutes: Annotated[int, Field(ge=1, le=960)] = 270
    active: bool = True
    from_date: date | None = None  # when a change starts; empty = today

    @field_validator("start_time", "end_time")
    @classmethod
    def plain_time(cls, v: time) -> time:
        if v.tzinfo is not None:
            raise ValueError("send a plain time such as 09:00")
        return v.replace(second=0, microsecond=0)

    @model_validator(mode="after")
    def makes_sense(self) -> "ShiftIn":
        if self.start_time == self.end_time:
            raise ValueError("start and end can't be the same")
        self.weekly_offs = sorted(set(self.weekly_offs))
        return self


class ShiftOut(BaseModel):
    id: uuid.UUID
    name: str
    active: bool
    start_time: time
    end_time: time
    crosses_midnight: bool
    weekly_offs: list[int]
    half_day_minutes: int
    people: int


class HolidayIn(BaseModel):
    day: date
    name: Name
    site_id: uuid.UUID | None = None


class HolidayOut(HolidayIn):
    id: uuid.UUID
    site_name: str | None
