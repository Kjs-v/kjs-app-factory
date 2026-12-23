"""Sites (with their circle), shifts (with dated versions) and holidays."""

import uuid
from collections.abc import Sequence
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import bad, conflict, not_found
from app.modules.audit import service as audit
from app.modules.employees.models import Assignment
from app.modules.notify import service as notify
from app.modules.workplace.models import Holiday, Shift, ShiftVersion, Site
from app.modules.workplace.schemas import HolidayIn, HolidayOut, ShiftIn, ShiftOut, SiteIn, SiteOut

BEGINNING = date(2020, 1, 1)


async def _people(db: AsyncSession, column) -> dict[uuid.UUID, int]:
    q = select(column, func.count()).where(Assignment.valid.contains(clock.today())).group_by(column)
    return {key: n for key, n in (await db.execute(q)).all()}


async def list_sites(db: AsyncSession) -> list[SiteOut]:
    counts = await _people(db, Assignment.site_id)
    sites = (await db.scalars(select(Site).order_by(Site.active.desc(), Site.name))).all()
    return [SiteOut.model_validate(s).model_copy(update={"people": counts.get(s.id, 0)}) for s in sites]


async def save_site(
    db: AsyncSession, actor_id: uuid.UUID, site_id: uuid.UUID | None, body: SiteIn
) -> uuid.UUID:
    if await db.scalar(select(Site.id).where(Site.code == body.code, Site.id != (site_id or uuid.uuid4()))):
        raise conflict("code_taken", f"Another site already uses the code {body.code}.")
    values = body.model_dump()
    if site_id is None:
        site = Site(**values)
        db.add(site)
        await db.flush()
        audit.record(db, actor_id, "site.create", "site", site.id, after=values)
    else:
        found = await db.get(Site, site_id, with_for_update=True)
        if found is None:
            raise not_found("Site")
        site = found
        if site.active and not body.active and (await _people(db, Assignment.site_id)).get(site.id):
            raise conflict("in_use", "People still work at this site. Move them first.")
        audit.record(
            db, actor_id, "site.change", "site", site.id, {k: getattr(site, k) for k in values}, values
        )
        for key, value in values.items():
            setattr(site, key, value)
    await db.commit()
    return site.id


async def shift_rows(db: AsyncSession, day: date) -> Sequence:
    q = (
        select(Shift, ShiftVersion)
        .join(ShiftVersion, ShiftVersion.shift_id == Shift.id)
        .where(ShiftVersion.valid.contains(day))
        .order_by(Shift.active.desc(), Shift.name)
    )
    return (await db.execute(q)).all()


async def list_shifts(db: AsyncSession) -> list[ShiftOut]:
    counts = await _people(db, Assignment.shift_id)
    return [
        ShiftOut(
            id=s.id,
            name=s.name,
            active=s.active,
            start_time=v.start_time,
            end_time=v.end_time,
            crosses_midnight=bool(v.crosses_midnight),
            weekly_offs=v.weekly_offs,
            half_day_minutes=v.half_day_minutes,
            people=counts.get(s.id, 0),
        )
        for s, v in await shift_rows(db, clock.today())
    ]


async def save_shift(
    db: AsyncSession, actor_id: uuid.UUID, shift_id: uuid.UUID | None, body: ShiftIn
) -> uuid.UUID:
    if await db.scalar(
        select(Shift.id).where(
            func.lower(Shift.name) == body.name.lower(), Shift.id != (shift_id or uuid.uuid4())
        )
    ):
        raise conflict("name_taken", "A shift with this name already exists.")
    times = body.model_dump(include={"start_time", "end_time", "weekly_offs", "half_day_minutes"})
    if shift_id is None:
        shift = Shift(name=body.name, active=body.active)
        db.add(shift)
        await db.flush()
        db.add(ShiftVersion(shift_id=shift.id, valid=Range(BEGINNING, None), **times))
        audit.record(db, actor_id, "shift.create", "shift", shift.id, after=body.model_dump())
        await db.commit()
        return shift.id
    found = await db.get(Shift, shift_id, with_for_update=True)
    if found is None:
        raise not_found("Shift")
    if found.active and not body.active and (await _people(db, Assignment.shift_id)).get(found.id):
        raise conflict("in_use", "People still have this shift. Move them first.")
    start = body.from_date or clock.today()
    if start < clock.today():
        raise bad("past_date", "A shift can only change from today or later. Old days keep the old times.")
    old = await db.scalar(
        select(ShiftVersion).where(ShiftVersion.shift_id == shift_id, ShiftVersion.valid.contains(start))
    )
    if old is None:
        raise not_found("Shift version")
    before = {k: getattr(old, k) for k in times}
    if before != times:
        if old.valid.lower == start:
            for key, value in times.items():
                setattr(old, key, value)
        else:
            end = old.valid.upper
            old.valid = Range(old.valid.lower, start)
            await db.flush()
            db.add(ShiftVersion(shift_id=shift_id, valid=Range(start, end), **times))
    audit.record(
        db,
        actor_id,
        "shift.change",
        "shift",
        shift_id,
        {"name": found.name, "active": found.active, **before},
        body.model_dump(),
    )
    found.name, found.active = body.name, body.active
    await db.commit()
    return shift_id


async def list_holidays(db: AsyncSession, year: int) -> list[HolidayOut]:
    q = (
        select(Holiday, Site.name)
        .outerjoin(Site, Site.id == Holiday.site_id)
        .where(Holiday.day.between(date(year, 1, 1), date(year, 12, 31)))
        .order_by(Holiday.day, Holiday.name)
    )
    return [
        HolidayOut(id=h.id, day=h.day, name=h.name, site_id=h.site_id, site_name=site)
        for h, site in (await db.execute(q)).all()
    ]


async def _rebuild(db: AsyncSession, day: date, why: str) -> None:
    if day <= clock.today():
        await notify.enqueue(
            db,
            "days.rebuild",
            {"start": day.isoformat(), "end": day.isoformat()},
            f"rebuild:{why}:{uuid.uuid4()}",
        )


async def add_holiday(db: AsyncSession, actor_id: uuid.UUID, body: HolidayIn) -> uuid.UUID:
    if abs(body.day - clock.today()) > timedelta(days=800):
        raise bad("bad_date", "This date is too far away.")
    if body.site_id and await db.get(Site, body.site_id) is None:
        raise not_found("Site")
    if await db.scalar(
        select(Holiday.id).where(Holiday.day == body.day, Holiday.site_id.is_not_distinct_from(body.site_id))
    ):
        raise conflict("exists", "There is already a holiday on this date.")
    row = Holiday(**body.model_dump())
    db.add(row)
    await db.flush()
    audit.record(db, actor_id, "holiday.add", "holiday", row.id, after=body.model_dump())
    await _rebuild(db, body.day, "holiday")
    await db.commit()
    return row.id


async def remove_holiday(db: AsyncSession, actor_id: uuid.UUID, holiday_id: uuid.UUID) -> None:
    row = await db.get(Holiday, holiday_id)
    if row is None:
        raise not_found("Holiday")
    audit.record(
        db,
        actor_id,
        "holiday.remove",
        "holiday",
        row.id,
        {"day": row.day, "name": row.name, "site_id": row.site_id},
    )
    await _rebuild(db, row.day, "holiday")
    await db.delete(row)
    await db.commit()
