"""Leaving: the last working day, changing it, taking it back, and what stops afterwards."""

import uuid
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import bad, conflict, not_found
from app.modules.audit import service as audit
from app.modules.employees.models import Assignment, Employee
from app.modules.employees.service import PAST_LIMIT, not_locked, rebuild_from
from app.modules.identity.access import Me
from app.modules.workplace.models import Shift, Site


async def leave(db: AsyncSession, me: Me, employee_id: uuid.UUID, left_on: date | None) -> None:
    """Sets, changes or takes back (None) the last working day."""
    from app.modules.faces import service as faces
    from app.modules.identity import roles
    from app.modules.identity import service as identity
    from app.modules.leave import service as leaves

    if employee_id == me.id:
        raise bad("own_request", "You can't end your own employment here. Ask another person.")
    person = await db.get(Employee, employee_id, with_for_update=True)
    if person is None:
        raise not_found("Employee")
    await roles.not_stronger(db, me, employee_id)
    before, today = person.left_on, clock.today()
    if left_on == before:
        return
    if left_on is not None and left_on < person.joined_on:
        raise bad("bad_date", "The leaving date is before the joining date.")
    if min(d for d in (left_on, before) if d) < today - PAST_LIMIT:
        raise bad("bad_date", f"The date can be at most {PAST_LIMIT.days} days back.")
    team = left_on and await db.scalar(
        select(func.count())
        .select_from(Assignment)
        .join(Employee, Employee.id == Assignment.employee_id)
        .where(
            Assignment.supervisor_id == employee_id,
            Assignment.valid.contains(left_on + timedelta(days=1)),
            Employee.status != "left",
        )
    )
    if team:
        raise conflict(
            "has_team", f"{team} people still report to this person. Give them a new supervisor first."
        )
    back = person.status == "left" and (left_on is None or left_on >= today)
    if person.status == "left" and (left_on is None or left_on >= today):
        # A wrong date is taken back. The person signs in again and adds the face photo again
        if person.email and await db.scalar(
            select(Employee.id).where(
                Employee.email == person.email, Employee.status != "left", Employee.id != person.id
            )
        ):
            raise conflict("email_taken", "Somebody else uses this email now. Change that first.")
        person.status, person.left_on = "invited", left_on
    elif left_on is not None and left_on < today:
        person.status, person.left_on = "left", left_on
        await identity.end_everything(db, person.id)
        await faces.forget(db, person.id)
    else:
        person.left_on = left_on
    ends = [d + timedelta(days=1) for d in (left_on, before) if d]
    removed = await _end_work(
        db,
        person.id,
        left_on + timedelta(days=1) if left_on else None,
        min(ends),
        max(ends) if len(ends) > 1 else None,
    )
    if left_on:
        await leaves.end_with(db, me, person.id, left_on)
    if back:
        await _work_again(db, person.id)
    audit.record(
        db,
        me.id,
        "employee.leave",
        "employee",
        person.id,
        {"left_on": before, "planned_moves_removed": removed},
        {"left_on": left_on},
    )
    await rebuild_from(db, person.id, min(d for d in (left_on, before) if d) + timedelta(days=1))
    await db.commit()


async def _work_again(db: AsyncSession, employee_id: uuid.UUID) -> None:
    """A leaving date was taken back. Meanwhile the site may be closed or the supervisor gone."""
    today = clock.today()
    now = await db.scalar(
        select(Assignment).where(Assignment.employee_id == employee_id, Assignment.valid.contains(today))
    )
    if now is None:
        return
    site, shift = await db.get(Site, now.site_id), await db.get(Shift, now.shift_id)
    if not (site and site.active and shift and shift.active):
        raise conflict("site_closed", "The person's site or shift is closed now. Open it again first.")
    boss = await db.get(Employee, now.supervisor_id) if now.supervisor_id else None
    if boss is not None and boss.status == "left":
        if now.valid.lower == today:
            now.supervisor_id = None
        else:
            end = now.valid.upper
            now.valid = Range(now.valid.lower, today)
            await db.flush()
            db.add(
                Assignment(
                    employee_id=employee_id,
                    site_id=now.site_id,
                    shift_id=now.shift_id,
                    valid=Range(today, end),
                )
            )
        await db.flush()


async def _end_work(
    db: AsyncSession, employee_id: uuid.UUID, end: date | None, changes_from: date, changes_to: date | None
) -> list[str]:
    """The last site and shift end with the last working day, so the person is not absent afterwards.
    Moves planned for later are removed. Returns them for the audit log."""
    rows = (
        await db.scalars(
            select(Assignment)
            .where(Assignment.employee_id == employee_id)
            .order_by(func.lower(Assignment.valid))
        )
    ).all()
    keep = [a for a in rows if end is None or (a.valid.lower and a.valid.lower < end)]
    if rows:
        await not_locked(db, {a.site_id for a in rows[max(len(keep) - 1, 0) :]}, changes_from, changes_to)
    removed = [f"{a.valid.lower}: site {a.site_id}, shift {a.shift_id}" for a in rows[len(keep) :]]
    for a in rows[len(keep) :]:
        await db.delete(a)
    await db.flush()
    if keep:
        keep[-1].valid = Range(keep[-1].valid.lower, end)
        await db.flush()
    return removed


async def close_leavers(db: AsyncSession) -> int:
    """Nightly: people whose last day has passed lose access, and their face template goes."""
    from app.modules.faces import service as faces
    from app.modules.identity import service as identity

    people = (
        await db.scalars(
            select(Employee)
            .where(Employee.status != "left", Employee.left_on < clock.today())
            .with_for_update()
        )
    ).all()
    for person in people:
        person.status = "left"
        await identity.end_everything(db, person.id)
        await faces.forget(db, person.id)
    await db.commit()
    return len(people)
