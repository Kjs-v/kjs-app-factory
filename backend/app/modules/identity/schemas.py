import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

Code = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=20)]


class StartIn(BaseModel):
    employee_code: Code


class DeviceIn(BaseModel):
    platform: Literal["android", "ios"]
    model: Annotated[str, StringConstraints(max_length=80)] = ""
    app_version: Annotated[str, StringConstraints(max_length=20)] = ""
    install_id: Annotated[str, StringConstraints(max_length=64)] = ""  # made by the app when it is installed


class VerifyIn(BaseModel):
    employee_code: Code
    code: Code
    device: DeviceIn | None = None  # empty = web


class RefreshIn(BaseModel):
    refresh_token: Annotated[str, StringConstraints(min_length=20, max_length=200)]


class Tokens(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int


class ActivationOut(BaseModel):
    code: str
    expires_at: datetime


class SiteBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    address: str
    lat: float
    lng: float
    radius_m: int
    gps_tolerance_m: int
    max_accuracy_m: int
    outside_policy: str
    face_policy: str
    head_turn: bool


class ShiftBrief(BaseModel):
    name: str
    start_time: str
    end_time: str


class MeOut(BaseModel):
    id: uuid.UUID
    employee_code: str
    name: str
    department: str
    job_title: str
    company_name: str
    permissions: list[str]
    site: SiteBrief | None
    shift: ShiftBrief | None
    face_state: Literal["none", "pending", "approved"]
    notice_version: str
    notice_accepted: bool
    unread: int
    show_late: bool
    server_time: datetime
    today: date
    min_app_version: str


class NoticeIn(BaseModel):
    version: str
    language: Literal["en", "hi", "te"]


class RoleIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=40)]
    permissions: list[str]


class RoleOut(BaseModel):
    id: uuid.UUID
    name: str
    permissions: list[str]
    people: int


class PermissionOut(BaseModel):
    key: str
    label: str
    all_only: bool


class GrantIn(BaseModel):
    role_id: uuid.UUID
    scope: Literal["own", "team", "site", "all"]
    site_id: uuid.UUID | None = None


class GrantOut(GrantIn):
    role_name: str
    site_name: str | None
