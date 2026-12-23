"""Reading leave requests."""

import uuid
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import ColumnElement, and_, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core import clock
from app.core.paging import Page, decode, encode
from app.modules.employees.models import Assignment, Employee
from app.modules.identity.access import Me
from app.modules.leave.models import LeaveDecision, LeaveEntry, LeaveRequest, LeaveType
from app.modules.leave.schemas import LeaveOut, Step
from app.modules.leave.service import visible
from app.modules.workplace.models import Site

Boss = aliased(Employee)


def _query():
    return (
        select(LeaveRequest, LeaveType, Employee, Site.name, Boss.name)
        .join(LeaveType, LeaveType.id == LeaveRequest.type_id)
        .join(Employee, Employee.id == LeaveRequest.employee_id)
        .outerjoin(
            Assignment,
            and_(Assignment.employee_id == Employee.id, Assignment.valid.contains(clock.today())),
        )
        .outerjoin(Site, Site.id == Assignment.site_id)
        .outerjoin(Boss, Boss.id == Assignment.supervisor_id)
    )


def my_turn(me: Me) -> ColumnElement[bool]:
    """Requests that wait for the caller."""
    hr = me.reach("leave.approve_hr", Employee.id)
    return and_(
        Employee.id != me.id,
        or_(
            and_(
                LeaveRequest.state == "manager",
                or_(
                    and_(me.reach("leave.decide", Employee.id), not_(hr)),
                    and_(hr, func.coalesce(Assignment.supervisor_id == me.id, False)),
                ),
            ),
            and_(LeaveRequest.state == "hr", hr),
            and_(LeaveRequest.cancel_from.is_not(None), hr),
        ),
    )


async def count_waiting(db: AsyncSession, me: Me) -> int:
    if not (me.can("leave.decide") or me.can("leave.approve_hr")):
        return 0
    q = _query().where(my_turn(me)).with_only_columns(func.count())
    return await db.scalar(q) or 0


async def _out(db: AsyncSession, rows, *, for_decider: bool, reasons: bool) -> list[LeaveOut]:
    ids = [r[0].id for r in rows]
    who = aliased(Employee)
    steps: dict[uuid.UUID, list[Step]] = defaultdict(list)
    for d, name in (
        await db.execute(
            select(LeaveDecision, who.name)
            .outerjoin(who, who.id == LeaveDecision.decided_by)
            .where(LeaveDecision.request_id.in_(ids))
            .order_by(LeaveDecision.id)
        )
    ).all():
        steps[d.request_id].append(
            Step(step=d.step, decision=d.decision, by=name, note=d.note if reasons else None, at=d.decided_at)
        )
    left: dict[tuple[uuid.UUID, uuid.UUID], Decimal] = {}
    if for_decider and rows:
        q = (
            select(LeaveEntry.employee_id, LeaveEntry.type_id, func.sum(LeaveEntry.days))
            .where(LeaveEntry.employee_id.in_({r[0].employee_id for r in rows}))
            .group_by(LeaveEntry.employee_id, LeaveEntry.type_id)
        )
        left = {(p, t): n for p, t, n in (await db.execute(q)).all()}
    return [
        LeaveOut(
            id=r.id,
            employee_id=e.id,
            employee_code=e.employee_code,
            name=e.name,
            site_name=site,
            supervisor_name=boss,
            type_id=t.id,
            type_name=t.name,
            paid=t.paid,
            uses_balance=t.uses_balance,
            start_day=r.start_day,
            end_day=r.end_day,
            half=r.half,
            days=r.days,
            paid_days=r.paid_days,
            extra_as=r.extra_as,
            reason=r.reason if reasons else "",
            state=r.state,
            cancel_from=r.cancel_from,
            created_at=r.created_at,
            steps=steps[r.id],
            available=left.get((e.id, t.id), Decimal(0)) if for_decider and t.uses_balance else None,
        )
        for r, t, e, site, boss in rows
    ]


async def mine(db: AsyncSession, me: Me, cursor: str | None, limit: int) -> Page[LeaveOut]:
    return await _newest(db, _query().where(LeaveRequest.employee_id == me.id), cursor, limit)


async def of_person(
    db: AsyncSession, employee_id: uuid.UUID, cursor: str | None, limit: int
) -> Page[LeaveOut]:
    return await _newest(db, _query().where(LeaveRequest.employee_id == employee_id), cursor, limit)


async def _newest(db: AsyncSession, q, cursor: str | None, limit: int) -> Page[LeaveOut]:
    if cursor:
        day, id_ = decode(cursor, date.fromisoformat, uuid.UUID)
        q = q.where(func.row(LeaveRequest.start_day, LeaveRequest.id) < func.row(day, id_))
    rows = (
        await db.execute(q.order_by(LeaveRequest.start_day.desc(), LeaveRequest.id.desc()).limit(limit + 1))
    ).all()
    items = await _out(db, rows[:limit], for_decider=False, reasons=True)
    return Page(
        items=items, next_cursor=encode(items[-1].start_day, items[-1].id) if len(rows) > limit else None
    )


async def waiting(
    db: AsyncSession, me: Me, with_supervisor: bool, cursor: str | None, limit: int
) -> Page[LeaveOut]:
    """`with_supervisor`: what HR sees of requests that still wait for somebody else's first approval."""
    q = _query()
    if with_supervisor:
        q = q.where(
            LeaveRequest.state == "manager",
            Employee.id != me.id,
            me.reach("leave.approve_hr", Employee.id),
            not_(my_turn(me)),
        )
    else:
        q = q.where(my_turn(me))
    if cursor:
        at, id_ = decode(cursor, datetime.fromisoformat, uuid.UUID)
        q = q.where(func.row(LeaveRequest.created_at, LeaveRequest.id) > func.row(at, id_))
    rows = (await db.execute(q.order_by(LeaveRequest.created_at, LeaveRequest.id).limit(limit + 1))).all()
    items = await _out(db, rows[:limit], for_decider=True, reasons=True)
    return Page(
        items=items,
        next_cursor=encode(items[-1].created_at.isoformat(), items[-1].id) if len(rows) > limit else None,
    )


async def away(
    db: AsyncSession,
    me: Me,
    start: date,
    end: date,
    site_id: uuid.UUID | None,
    cursor: str | None,
    limit: int,
) -> Page[LeaveOut]:
    """Approved leave in these dates, without the reasons."""
    q = _query().where(
        LeaveRequest.state == "approved",
        LeaveRequest.start_day <= end,
        LeaveRequest.end_day >= start,
        visible(me),
    )
    if site_id:
        q = q.where(Assignment.site_id == site_id)
    if cursor:
        day, id_ = decode(cursor, date.fromisoformat, uuid.UUID)
        q = q.where(func.row(LeaveRequest.start_day, LeaveRequest.id) > func.row(day, id_))
    rows = (await db.execute(q.order_by(LeaveRequest.start_day, LeaveRequest.id).limit(limit + 1))).all()
    items = await _out(db, rows[:limit], for_decider=False, reasons=False)
    return Page(
        items=items, next_cursor=encode(items[-1].start_day, items[-1].id) if len(rows) > limit else None
    )
