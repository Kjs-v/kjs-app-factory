"""People, and where they work from which date."""

import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core import clock
from app.core.errors import bad, conflict, not_found
from app.core.paging import Page, decode, encode
from app.modules.audit import service as audit
from app.modules.employees.models import Assignment, Employee
from app.modules.employees.schemas import EmployeeIn, EmployeeOut, MoveIn, PersonIn, WorkIn
from app.modules.faces.models import FaceEnrolment
from app.modules.identity.access import Me
from app.modules.notify import service as notify
from app.modules.workplace.models import Shift, ShiftVersion, Site

Boss = aliased(Employee)
PAST_LIMIT = timedelta(days=62)


@dataclass(frozen=True)
class Work:
    assignment: Assignment
    site: Site
    shift_name: str
    version: ShiftVersion


async def work_on(db: AsyncSession, employee_id: uuid.UUID, day: date) -> Work | None:
    """Site, shift and supervisor of a person on one date."""
    q = (
        select(Assignment, Site, Shift.name, ShiftVersion)
        .join(Site, Site.id == Assignment.site_id)
        .join(Shift, Shift.id == Assignment.shift_id)
        .join(ShiftVersion, and_(ShiftVersion.shift_id == Shift.id, ShiftVersion.valid.contains(day)))
        .where(Assignment.employee_id == employee_id, Assignment.valid.contains(day))
    )
    row = (await db.execute(q)).one_or_none()
    return Work(*row) if row else None


def _query() -> Select:
    today = clock.today()
    face = (
        select(FaceEnrolment.state)
        .where(FaceEnrolment.employee_id == Employee.id, FaceEnrolment.state.in_(["pending", "approved"]))
        .order_by(FaceEnrolment.state.desc())
        .limit(1)
        .scalar_subquery()
    )  # 'pending' wins: it needs a decision
    # Somebody who joins later has only a future row, and somebody who left has only an old one: show the nearest
    nearest = (
        select(Assignment.id)
        .where(Assignment.employee_id == Employee.id)
        .order_by(Assignment.valid.contains(today).desc(), Assignment.valid.desc())
        .limit(1)
        .correlate(Employee)
        .scalar_subquery()
    )
    return (
        select(
            Employee,
            Assignment.site_id,
            Site.name,
            Assignment.shift_id,
            Shift.name,
            Assignment.supervisor_id,
            Boss.name,
            face,
        )
        .outerjoin(Assignment, Assignment.id == nearest)
        .outerjoin(Site, Site.id == Assignment.site_id)
        .outerjoin(Shift, Shift.id == Assignment.shift_id)
        .outerjoin(Boss, Boss.id == Assignment.supervisor_id)
    )


def _out(row) -> EmployeeOut:
    e, site_id, site, shift_id, shift, boss_id, boss, face = row
    return EmployeeOut(
        id=e.id,
        employee_code=e.employee_code,
        name=e.name,
        phone=e.phone,
        email=e.email,
        department=e.department,
        job_title=e.job_title,
        joined_on=e.joined_on,
        left_on=e.left_on,
        status=e.status,
        site_id=site_id,
        site_name=site,
        shift_id=shift_id,
        shift_name=shift,
        supervisor_id=boss_id,
        supervisor_name=boss,
        face_state=face or "none",
    )


async def list_employees(
    db: AsyncSession,
    me: Me,
    *,
    search: str = "",
    site_id: uuid.UUID | None = None,
    status: str = "",
    department: str = "",
    cursor: str | None = None,
    limit: int = 50,
) -> Page[EmployeeOut]:
    q = _query().where(me.reach("employees.view", Employee.id))
    if search.strip():
        word = search.strip()
        q = q.where(
            or_(
                Employee.name.icontains(word, autoescape=True),
                Employee.employee_code.icontains(word, autoescape=True),
            )
        )
    if site_id:
        q = q.where(Assignment.site_id == site_id)
    q = q.where(Employee.status == status) if status else q.where(Employee.status != "left")
    if department:
        q = q.where(Employee.department == department)
    if cursor:
        name, id_ = decode(cursor, str, uuid.UUID)
        q = q.where(func.row(Employee.name, Employee.id) > func.row(name, id_))
    rows = (await db.execute(q.order_by(Employee.name, Employee.id).limit(limit + 1))).all()
    items = [_out(r) for r in rows[:limit]]
    return Page(items=items, next_cursor=encode(items[-1].name, items[-1].id) if len(rows) > limit else None)


async def get_employee(db: AsyncSession, me: Me, employee_id: uuid.UUID) -> EmployeeOut:
    row = (
        await db.execute(_query().where(Employee.id == employee_id, me.reach("employees.view", Employee.id)))
    ).one_or_none()
    if row is None:
        raise not_found("Employee")
    return _out(row)


async def _check_work(db: AsyncSession, employee_id: uuid.UUID | None, work: WorkIn) -> None:
    site = await db.get(Site, work.site_id)
    shift = await db.get(Shift, work.shift_id)
    if site is None or not site.active:
        raise bad("bad_site", "Choose an active site.")
    if shift is None or not shift.active:
        raise bad("bad_shift", "Choose an active shift.")
    if work.supervisor_id:
        boss = await db.get(Employee, work.supervisor_id)
        if boss is None or boss.status == "left":
            raise bad("bad_supervisor", "Choose a supervisor who works here now.")
        if boss.id == employee_id:
            raise bad("bad_supervisor", "A person can't be their own supervisor.")


async def _free_email(db: AsyncSession, email: str | None, employee_id: uuid.UUID | None) -> None:
    if email and await db.scalar(
        select(Employee.id).where(
            Employee.email == email, Employee.status != "left", Employee.id != (employee_id or uuid.uuid4())
        )
    ):
        raise conflict("email_taken", "Another employee already uses this email.")


async def create(db: AsyncSession, actor_id: uuid.UUID | None, body: EmployeeIn) -> uuid.UUID:
    if await db.scalar(select(Employee.id).where(Employee.employee_code == body.employee_code)):
        raise conflict(
            "code_taken", f"The employee ID {body.employee_code} is already used. IDs are never used twice."
        )
    await _free_email(db, body.email, None)
    await _check_work(db, None, body)
    person = Employee(**body.model_dump(exclude={"site_id", "shift_id", "supervisor_id"}))
    db.add(person)
    await db.flush()
    db.add(
        Assignment(
            employee_id=person.id,
            site_id=body.site_id,
            shift_id=body.shift_id,
            supervisor_id=body.supervisor_id,
            valid=Range(body.joined_on, None),
        )
    )
    audit.record(db, actor_id, "employee.create", "employee", person.id, after=body.model_dump())
    await db.commit()
    return person.id


async def change(db: AsyncSession, me: Me, employee_id: uuid.UUID, body: PersonIn) -> None:
    person = await db.get(Employee, employee_id, with_for_update=True)
    if person is None:
        raise not_found("Employee")
    await _free_email(db, body.email, employee_id)
    if body.email != person.email:
        from app.modules.identity import roles

        await roles.not_stronger(db, me, employee_id)
    values = body.model_dump()
    if body.joined_on != person.joined_on:
        await _move_start(db, person, body.joined_on)
    audit.record(
        db, me.id, "employee.change", "employee", person.id, {k: getattr(person, k) for k in values}, values
    )
    for key, value in values.items():
        setattr(person, key, value)
    await db.commit()


async def _move_start(db: AsyncSession, person: Employee, joined_on: date) -> None:
    """The first assignment always starts on the joining date."""
    first = await db.scalar(
        select(Assignment)
        .where(Assignment.employee_id == person.id)
        .order_by(func.lower(Assignment.valid))
        .limit(1)
    )
    if person.left_on and joined_on > person.left_on:
        raise bad("bad_date", "The joining date is after the leaving date.")
    if first is None:
        return
    if first.valid.upper is not None and joined_on >= first.valid.upper:
        raise bad("bad_date", "The person already moved to another site or shift before this date.")
    first.valid = Range(joined_on, first.valid.upper)
    await _rebuild(db, person.id, min(joined_on, person.joined_on))


async def _rebuild(db: AsyncSession, employee_id: uuid.UUID, start: date) -> None:
    today = clock.today()
    if start <= today:
        payload = {
            "start": max(start, today - PAST_LIMIT).isoformat(),
            "end": today.isoformat(),
            "employee_id": str(employee_id),
        }
        await notify.enqueue(db, "days.rebuild", payload, f"rebuild:person:{uuid.uuid4()}")


async def set_work(db: AsyncSession, person: Employee, work: WorkIn, start: date) -> bool:
    """New site, shift or supervisor from a date. Older days keep the old values. The caller commits."""
    now = await db.scalar(
        select(Assignment).where(Assignment.employee_id == person.id, Assignment.valid.contains(start))
    )
    values = work.model_dump(include={"site_id", "shift_id", "supervisor_id"})
    if now is None:
        raise bad("bad_date", "The date is before the person joined.")
    if all(getattr(now, k) == v for k, v in values.items()):
        return False
    if now.valid.lower == start:
        for key, value in values.items():
            setattr(now, key, value)
    else:
        end = now.valid.upper
        now.valid = Range(now.valid.lower, start)
        await db.flush()
        db.add(Assignment(employee_id=person.id, valid=Range(start, end), **values))
    await db.flush()
    await _rebuild(db, person.id, start)
    return True


async def move(db: AsyncSession, actor_id: uuid.UUID, employee_id: uuid.UUID, body: MoveIn) -> None:
    person = await db.get(Employee, employee_id, with_for_update=True)
    if person is None:
        raise not_found("Employee")
    if body.from_date < clock.today() - PAST_LIMIT:
        raise bad("bad_date", "The date is too far back.")
    await _check_work(db, employee_id, body)
    if await set_work(db, person, body, body.from_date):
        audit.record(db, actor_id, "employee.move", "employee", person.id, after=body.model_dump())
    await db.commit()


async def leave(db: AsyncSession, me: Me, employee_id: uuid.UUID, left_on: date) -> None:
    from app.modules.faces import service as faces
    from app.modules.identity import roles
    from app.modules.identity import service as identity

    if employee_id == me.id:
        raise bad("own_request", "You can't end your own employment here. Ask another person.")
    person = await db.get(Employee, employee_id, with_for_update=True)
    if person is None:
        raise not_found("Employee")
    await roles.not_stronger(db, me, employee_id)
    if left_on < person.joined_on:
        raise bad("bad_date", "The leaving date is before the joining date.")
    team = await db.scalar(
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
    audit.record(
        db, me.id, "employee.leave", "employee", person.id, {"left_on": person.left_on}, {"left_on": left_on}
    )
    person.left_on = left_on
    if left_on < clock.today():
        person.status = "left"
        await identity.end_everything(db, person.id)
        await faces.forget(db, person.id)
    await _rebuild(db, person.id, left_on + timedelta(days=1))
    await db.commit()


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
