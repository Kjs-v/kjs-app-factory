from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.company import settings
from app.modules.identity.access import Me, require

router = APIRouter(prefix="/settings", tags=["settings"])


class SettingOut(BaseModel):
    key: str
    label: str
    help: str
    value: Any
    default: Any


class SettingIn(BaseModel):
    value: Any
    from_date: date


@router.get("")
async def list_settings(
    _: Annotated[Me, Depends(require("settings.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SettingOut]:
    values = await settings.load(db)
    return [
        SettingOut(key=k, label=r.label, help=r.help, value=values[k], default=r.default)
        for k, r in settings.RULES.items()
    ]


@router.put("/{key}", status_code=204)
async def change_setting(
    key: str,
    body: SettingIn,
    me: Annotated[Me, Depends(require("settings.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    await settings.change(db, me.id, key, body.value, body.from_date)
