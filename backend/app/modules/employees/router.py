import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.errors import bad
from app.core.paging import MAX, Page
from app.modules.employees import importer, leaving, service
from app.modules.employees.schemas import EmployeeIn, EmployeeOut, ImportOut, LastDayIn, MoveIn, PersonIn
from app.modules.identity.access import Me, require

router = APIRouter(prefix="/employees", tags=["employees"])
Db = Annotated[AsyncSession, Depends(get_db)]
Manager = Annotated[Me, Depends(require("employees.manage"))]
Viewer = Annotated[Me, Depends(require("employees.view"))]


@router.get("")
async def list_employees(
    me: Viewer,
    db: Db,
    search: Annotated[str, Query(max_length=60)] = "",
    site_id: uuid.UUID | None = None,
    status: Annotated[str, Query(pattern="^(invited|active|left)?$")] = "",
    department: str = "",
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX)] = 50,
) -> Page[EmployeeOut]:
    return await service.list_employees(
        db,
        me,
        search=search,
        site_id=site_id,
        status=status,
        department=department,
        cursor=cursor,
        limit=limit,
    )


@router.post("", status_code=201)
async def create_employee(body: EmployeeIn, me: Manager, db: Db) -> dict[str, uuid.UUID]:
    return {"id": await service.create(db, me.id, body)}


@router.post("/imports")
async def preview_import(file: UploadFile, me: Manager, db: Db) -> ImportOut:
    data = await file.read(2_000_001)
    if len(data) > 2_000_000:
        raise bad("too_big", "The file is larger than 2 MB.")
    return await importer.preview(db, me, data)


@router.post("/imports/{import_id}/save")
async def save_import(import_id: uuid.UUID, me: Manager, db: Db) -> ImportOut:
    return await importer.save(db, me, import_id)


@router.get("/{employee_id}")
async def get_employee(employee_id: uuid.UUID, me: Viewer, db: Db) -> EmployeeOut:
    return await service.get_employee(db, me, employee_id)


@router.put("/{employee_id}", status_code=204)
async def change_employee(employee_id: uuid.UUID, body: PersonIn, me: Manager, db: Db) -> None:
    await service.change(db, me, employee_id, body)


@router.post("/{employee_id}/move", status_code=204)
async def move_employee(employee_id: uuid.UUID, body: MoveIn, me: Manager, db: Db) -> None:
    await service.move(db, me.id, employee_id, body)


@router.post("/{employee_id}/leave", status_code=204)
async def employee_leaves(employee_id: uuid.UUID, body: LastDayIn, me: Manager, db: Db) -> None:
    await leaving.leave(db, me, employee_id, body.left_on)
