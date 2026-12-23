import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import limits
from app.core.db import get_db
from app.core.errors import bad
from app.core.paging import MAX, Page
from app.modules.faces import service
from app.modules.faces.schemas import DecisionIn, FaceOut
from app.modules.identity.access import Me, current, require

router = APIRouter(tags=["faces"])
Db = Annotated[AsyncSession, Depends(get_db)]
Reviewer = Annotated[Me, Depends(require("faces.review"))]
MAX_PHOTO = 6_000_000


async def read_photo(file: UploadFile) -> bytes:
    data = await file.read(MAX_PHOTO + 1)
    if len(data) > MAX_PHOTO:
        raise bad("too_big", "The photo is too large.")
    return data


@router.post("/me/face", status_code=204)
async def enrol(
    photo: UploadFile, consent: Annotated[bool, Form()], me: Annotated[Me, Depends(current)], db: Db
) -> None:
    if me.device_id is None:
        raise bad("phone_only", "Add your face from the phone app.")
    await limits.hit("face", str(me.id), 20, 3600)
    await service.enrol(db, me, await read_photo(photo), consent)


@router.delete("/me/face", status_code=204)
async def withdraw(me: Annotated[Me, Depends(current)], db: Db) -> None:
    await service.withdraw(db, me)


@router.get("/faces/waiting")
async def waiting(
    me: Reviewer, db: Db, cursor: str | None = None, limit: Annotated[int, Query(ge=1, le=MAX)] = 30
) -> Page[FaceOut]:
    return await service.waiting(db, me, cursor, limit)


@router.get("/faces/{face_id}/photo", response_class=Response)
async def photo(face_id: uuid.UUID, me: Reviewer, db: Db) -> Response:
    return Response(await service.photo(db, me, face_id), media_type="image/jpeg")


@router.post("/faces/{face_id}/decision", status_code=204)
async def decide(face_id: uuid.UUID, body: DecisionIn, me: Reviewer, db: Db) -> None:
    await service.decide(db, me, face_id, body.approve, body.note)
