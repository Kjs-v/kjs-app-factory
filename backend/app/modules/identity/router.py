import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock, limits
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import bad
from app.core.permissions import ALL_ONLY, PERMISSIONS
from app.modules.company import settings
from app.modules.employees import service as employees
from app.modules.employees.models import NoticeAcceptance
from app.modules.faces import service as faces
from app.modules.identity import roles, service
from app.modules.identity.access import Me, current, reachable, require
from app.modules.identity.schemas import (
    ActivationOut,
    GrantIn,
    GrantOut,
    MeOut,
    NoticeIn,
    PermissionOut,
    RefreshIn,
    RoleIn,
    RoleOut,
    ShiftBrief,
    SiteBrief,
    StartIn,
    Tokens,
    VerifyIn,
)
from app.modules.notify import service as notify

router = APIRouter()
Db = Annotated[AsyncSession, Depends(get_db)]
NOTICE_VERSION = "2026-12"  # raise it when the privacy text changes, and everybody is asked again
MIN_APP_VERSION = "0.1.0"  # raise it only for a security or data-loss bug


def address(request: Request) -> str:
    """The caller's address. Trust the forwarded header only as far as our own proxies wrote it."""
    hops = get_settings().trusted_proxies
    chain = [x.strip() for x in request.headers.get("X-Forwarded-For", "").split(",") if x.strip()]
    if hops and len(chain) >= hops:
        return chain[-hops]
    return request.client.host if request.client else "?"


@router.post("/auth/start", status_code=202, tags=["auth"])
async def start(body: StartIn, request: Request, db: Db) -> dict[str, str]:
    # Limited per person and address together, so a stranger elsewhere can't lock somebody out
    await limits.hit("start", f"{body.employee_code}|{address(request)}", 5, 900)
    await limits.hit("start-person", body.employee_code, 30, 3600)
    await limits.hit("start-address", address(request), 600, 900)
    await service.start(db, body.employee_code)
    return {"message": "If this employee ID has an email, a code is on its way."}


@router.post("/auth/verify", tags=["auth"])
async def verify(body: VerifyIn, request: Request, db: Db) -> Tokens:
    await limits.hit("verify", f"{body.employee_code}|{address(request)}", 15, 900)
    await limits.hit("verify-address", address(request), 1500, 900)
    return await service.verify(db, body.employee_code, body.code, body.device)


@router.post("/auth/refresh", tags=["auth"])
async def refresh(body: RefreshIn, db: Db) -> Tokens:
    return await service.refresh(db, body.refresh_token)


@router.post("/auth/logout", status_code=204, tags=["auth"])
async def logout(me: Annotated[Me, Depends(current)], db: Db) -> None:
    await service.sign_out(db, me.session_id)


@router.get("/me", tags=["me"])
async def get_me(me: Annotated[Me, Depends(current)], db: Db) -> MeOut:
    e = me.employee
    rules = await settings.load(db)
    work = await employees.work_on(db, e.id, clock.today())
    accepted = await db.scalar(
        select(NoticeAcceptance.id).where(
            NoticeAcceptance.employee_id == e.id, NoticeAcceptance.notice_version == NOTICE_VERSION
        )
    )
    shift = None
    if work:
        shift = ShiftBrief(
            name=work.shift_name,
            start_time=f"{work.version.start_time:%H:%M}",
            end_time=f"{work.version.end_time:%H:%M}",
        )
    return MeOut(
        id=e.id,
        employee_code=e.employee_code,
        name=e.name,
        department=e.department,
        job_title=e.job_title,
        company_name=rules["company.name"],
        permissions=me.permissions,
        site=SiteBrief.model_validate(work.site) if work else None,
        shift=shift,
        face_state=await faces.state_of(db, e.id),
        notice_version=NOTICE_VERSION,
        notice_accepted=accepted is not None,
        unread=await notify.unread(db, e.id),
        show_late=rules["attendance.show_late"],
        server_time=clock.now(),
        today=clock.today(),
        min_app_version=MIN_APP_VERSION,
    )


@router.post("/me/notice", status_code=204, tags=["me"])
async def accept_notice(body: NoticeIn, me: Annotated[Me, Depends(current)], db: Db) -> None:
    if body.version != NOTICE_VERSION:
        raise bad("old_notice", "The privacy notice has changed. Please read the new one.")
    await db.execute(
        insert(NoticeAcceptance)
        .values(employee_id=me.id, notice_version=body.version, language=body.language)
        .on_conflict_do_nothing()
    )
    await db.commit()


@router.post("/employees/{employee_id}/activation-code", tags=["employees"])
async def activation_code(
    employee_id: uuid.UUID, me: Annotated[Me, Depends(require("employees.codes"))], db: Db
) -> ActivationOut:
    person = await reachable(db, me, "employees.codes", employee_id, not_self=True)
    if person.status == "left":
        raise bad("left", "This person has left.")
    # A code is as good as the person's login, so a supervisor can't make one for somebody with more rights
    await roles.not_stronger(db, me, person.id)
    code, row = await service.make_activation_code(db, me.id, person)
    return ActivationOut(code=code, expires_at=row.expires_at)


@router.get("/permissions", tags=["roles"])
async def permissions(_: Annotated[Me, Depends(require("roles.manage"))]) -> list[PermissionOut]:
    return [PermissionOut(key=k, label=v, all_only=k in ALL_ONLY) for k, v in PERMISSIONS.items()]


@router.get("/roles", tags=["roles"])
async def list_roles(_: Annotated[Me, Depends(require("roles.manage"))], db: Db) -> list[RoleOut]:
    return await roles.list_roles(db)


@router.post("/roles", status_code=201, tags=["roles"])
async def create_role(
    body: RoleIn, me: Annotated[Me, Depends(require("roles.manage"))], db: Db
) -> dict[str, uuid.UUID]:
    return {"id": await roles.save_role(db, me, None, body)}


@router.put("/roles/{role_id}", status_code=204, tags=["roles"])
async def change_role(
    role_id: uuid.UUID, body: RoleIn, me: Annotated[Me, Depends(require("roles.manage"))], db: Db
) -> None:
    await roles.save_role(db, me, role_id, body)


@router.delete("/roles/{role_id}", status_code=204, tags=["roles"])
async def delete_role(
    role_id: uuid.UUID, me: Annotated[Me, Depends(require("roles.manage"))], db: Db
) -> None:
    await roles.delete_role(db, me, role_id)


@router.get("/employees/{employee_id}/roles", tags=["roles"])
async def grants(
    employee_id: uuid.UUID, _: Annotated[Me, Depends(require("roles.manage"))], db: Db
) -> list[GrantOut]:
    return await roles.grants_of(db, employee_id)


@router.put("/employees/{employee_id}/roles", status_code=204, tags=["roles"])
async def set_grants(
    employee_id: uuid.UUID, body: list[GrantIn], me: Annotated[Me, Depends(require("roles.manage"))], db: Db
) -> None:
    await roles.set_grants(db, me, employee_id, body)
