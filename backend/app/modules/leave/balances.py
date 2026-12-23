"""Balances and the ledger behind them."""

import logging
import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core import clock
from app.core.errors import bad, conflict, not_found
from app.core.paging import Page, decode, encode
from app.modules.audit import service as audit
from app.modules.employees.models import Assignment, Employee
from app.modules.identity.access import Me, reachable
from app.modules.leave.models import LeaveEntry, LeaveRequest, LeaveType
from app.modules.leave.rules import credit, periods
from app.modules.leave.schemas import Balance, Entry, GiveIn, TypeIn, TypeOut
from app.modules.notify import service as notify

log = logging.getLogger("app.leave")
WAITING = ("manager", "hr")
NIL = Decimal(0)


# ---------- Types ----------
async def types(db: AsyncSession, *, all_: bool) -> list[TypeOut]:
    q = select(LeaveType).order_by(LeaveType.active.desc(), LeaveType.name)
    if not all_:
        q = q.where(LeaveType.active)
    return [TypeOut.model_validate(t) for t in (await db.scalars(q)).all()]


async def save_type(db: AsyncSession, me: Me, type_id: uuid.UUID | None, body: TypeIn) -> uuid.UUID:
    if body.uses_balance and not body.paid:
        raise bad("unpaid_balance", "Unpaid leave needs no balance.")
    if body.credit_every != "never" and not (body.uses_balance and body.credit_days and body.credit_from):
        raise bad("credit_incomplete", "Automatic days need a balance, a number of days and a start date.")
    row = await db.get(LeaveType, type_id, with_for_update=True) if type_id else LeaveType()
    if row is None:
        raise not_found("Leave type")
    if await db.scalar(select(LeaveType.id).where(LeaveType.code == body.code, LeaveType.id != row.id)):
        raise conflict("code_taken", "Another leave type has this code.")
    before = TypeOut.model_validate(row).model_dump(exclude={"id"}) if type_id else None
    if body.credit_every != "never" and body.credit_from != (before or {}).get("credit_from"):
        assert body.credit_from is not None
        if body.credit_from < clock.today().replace(month=1, day=1):
            raise bad("past_date", "Automatic days can start in this year at the earliest.")
    if body.active and body.credit_every != "never":
        same = before and before["active"] and before["credit_every"] == body.credit_every
        earlier = (
            before and before["credit_from"] and body.credit_from and body.credit_from < before["credit_from"]
        )
        if not same or earlier:
            await _no_double_credit(db, row.id, body)
    if before and (before["paid"], before["uses_balance"]) != (body.paid, body.uses_balance):
        used = await db.scalar(select(LeaveRequest.id).where(LeaveRequest.type_id == row.id).limit(1))
        if used or await db.scalar(select(LeaveEntry.id).where(LeaveEntry.type_id == row.id).limit(1)):
            raise conflict("type_in_use", "People already use this type. Switch it off and add a new one.")
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    db.add(row)
    await db.flush()
    audit.record(db, me.id, "leave_type.save", "leave_type", row.id, before, body.model_dump())
    await notify.enqueue(db, "leave.credits", {}, f"leave.credits:{uuid.uuid4()}")
    await db.commit()
    return row.id


async def _no_double_credit(db: AsyncSession, type_id: uuid.UUID | None, body: TypeIn) -> None:
    """Automatic days start again, or in another rhythm: not for a time that was already credited or switched off."""
    key = await db.scalar(
        select(LeaveEntry.dedupe_key)
        .where(LeaveEntry.type_id == type_id, LeaveEntry.kind == "credit")
        .order_by(LeaveEntry.day.desc(), LeaveEntry.id.desc())
        .limit(1)
    )
    if key is None or body.credit_from is None:
        return
    _, _, every, period, _ = key.split(":")
    covered = date.fromisoformat(period)
    if every != body.credit_every:
        covered = (
            covered.replace(year=covered.year + 1)
            if every == "year"
            else (covered + timedelta(days=32)).replace(day=1)
        )
    earliest = max(covered, periods(body.credit_every, clock.today(), clock.today())[0])
    if every != body.credit_every:
        earliest = max(covered, clock.today().replace(day=1))
    if body.credit_from < earliest:
        raise bad(
            "credit_twice",
            f"People already got automatic days of this type. Start on {earliest:%d %b %Y} or later, "
            "so nobody gets them twice.",
        )


# ---------- Balances ----------
async def balance(db: AsyncSession, employee_id: uuid.UUID, type_id: uuid.UUID) -> Decimal:
    q = select(func.sum(LeaveEntry.days)).where(
        LeaveEntry.employee_id == employee_id, LeaveEntry.type_id == type_id
    )
    return await db.scalar(q) or NIL


async def waiting(
    db: AsyncSession, employee_id: uuid.UUID, type_id: uuid.UUID, without: uuid.UUID | None = None
) -> Decimal:
    q = select(func.sum(LeaveRequest.days)).where(
        LeaveRequest.employee_id == employee_id,
        LeaveRequest.type_id == type_id,
        LeaveRequest.state.in_(WAITING),
    )
    if without:
        q = q.where(LeaveRequest.id != without)
    return await db.scalar(q) or NIL


async def balances(db: AsyncSession, employee_id: uuid.UUID) -> list[Balance]:
    year = clock.today().replace(month=1, day=1)
    used = case(
        (and_(LeaveEntry.kind.in_(("used", "returned")), LeaveEntry.day >= year), -LeaveEntry.days), else_=0
    )
    sums = {
        t: (total, u)
        for t, total, u in (
            await db.execute(
                select(LeaveEntry.type_id, func.sum(LeaveEntry.days), func.sum(used))
                .where(LeaveEntry.employee_id == employee_id)
                .group_by(LeaveEntry.type_id)
            )
        ).all()
    }
    asked = dict(
        (
            await db.execute(
                select(LeaveRequest.type_id, func.sum(LeaveRequest.days))
                .where(LeaveRequest.employee_id == employee_id, LeaveRequest.state.in_(WAITING))
                .group_by(LeaveRequest.type_id)
            )
        ).all()
    )
    rows = (
        await db.scalars(
            select(LeaveType)
            .where(or_(LeaveType.active, LeaveType.id.in_([*sums, *asked])))
            .order_by(LeaveType.uses_balance.desc(), LeaveType.name)
        )
    ).all()
    out = []
    for t in rows:
        total, this_year = sums.get(t.id, (NIL, NIL))
        held = asked.get(t.id, NIL)
        out.append(
            Balance(
                active=t.active,
                type_id=t.id,
                code=t.code,
                name=t.name,
                paid=t.paid,
                half_day=t.half_day,
                uses_balance=t.uses_balance,
                balance=total,
                waiting=held,
                available=total - held,
                used_this_year=this_year,
            )
        )
    return out


async def entries(
    db: AsyncSession, employee_id: uuid.UUID, type_id: uuid.UUID | None, cursor: str | None, limit: int
) -> Page[Entry]:
    by = aliased(Employee)
    q = (
        select(LeaveEntry, LeaveType.name, by.name)
        .join(LeaveType, LeaveType.id == LeaveEntry.type_id)
        .outerjoin(by, by.id == LeaveEntry.created_by)
        .where(LeaveEntry.employee_id == employee_id)
        .order_by(LeaveEntry.id.desc())
        .limit(limit + 1)
    )
    if type_id:
        q = q.where(LeaveEntry.type_id == type_id)
    if cursor:
        q = q.where(LeaveEntry.id < decode(cursor, int)[0])
    rows = (await db.execute(q)).all()
    items = [
        Entry(
            day=e.day, type_name=name, days=e.days, kind=e.kind, note=e.note, by=who, created_at=e.created_at
        )
        for e, name, who in rows[:limit]
    ]
    return Page(items=items, next_cursor=encode(rows[limit - 1][0].id) if len(rows) > limit else None)


async def give(db: AsyncSession, me: Me, body: GiveIn) -> int:
    """Days added or taken by hand. Nobody changes their own balance, also not through 'everybody'."""
    if sum((body.employee_id is not None, body.site_id is not None, body.everybody)) != 1:
        raise bad("choose_who", "Choose one person, one site or everybody.")
    kind = await db.get(LeaveType, body.type_id)
    if kind is None or not kind.active or not kind.uses_balance:
        raise bad("no_balance_type", "This leave type has no balance.")
    today = clock.today()
    if body.employee_id:
        person = await reachable(db, me, "leave.manage", body.employee_id, not_self=True)
        people = [person.id]
    else:
        q = select(Employee.id).where(Employee.status != "left", Employee.id != me.id).order_by(Employee.id)
        if body.site_id:
            q = q.join(Assignment, Assignment.employee_id == Employee.id).where(
                Assignment.site_id == body.site_id, Assignment.valid.contains(today)
            )
        people = list((await db.scalars(q)).all())
    if not people:
        raise bad("nobody", "Nobody matches.")
    done = 0
    for i in range(0, len(people), 1000):
        done += len(
            (
                await db.scalars(
                    insert(LeaveEntry)
                    .values(
                        [
                            {
                                "employee_id": p,
                                "type_id": kind.id,
                                "days": body.days,
                                "kind": "manual",
                                "day": today,
                                "note": body.note,
                                "created_by": me.id,
                                "dedupe_key": f"manual:{body.key}:{p}",
                            }
                            for p in people[i : i + 1000]
                        ]
                    )
                    .on_conflict_do_nothing(index_elements=["dedupe_key"])
                    .returning(LeaveEntry.id)
                )
            ).all()
        )
    if done:
        audit.record(
            db,
            me.id,
            "leave.give",
            "employee" if body.employee_id else "site" if body.site_id else "everybody",
            body.employee_id or body.site_id,
            after={"type": kind.code, "days": body.days, "note": body.note, "people": done},
        )
    await db.commit()
    return done


# ---------- By the clock ----------
async def run_credits(db: AsyncSession) -> int:
    """Gives every monthly or yearly credit that is due and missing, then lets old days expire in January.
    Safe to run any number of times: each credit has its own key in the ledger."""
    today, count = clock.today(), 0
    people = (
        await db.execute(
            select(Employee.id, Employee.joined_on, Employee.left_on)
            .where(Employee.status != "left", Employee.joined_on <= today)
            .order_by(Employee.id)  # one lock order everywhere
        )
    ).all()
    kinds = (await db.scalars(select(LeaveType).where(LeaveType.active, LeaveType.uses_balance))).all()
    for t in kinds:
        if today.month == 1 and t.carry_max is not None:
            count += await _expire(db, t, today.replace(day=1), t.carry_max)
        if t.credit_every == "never" or t.credit_from is None or t.credit_from > today:
            continue
        for period in periods(t.credit_every, t.credit_from, today):
            rows = []
            for id_, joined, left in people:
                start = max(joined, t.credit_from)
                days = credit(t.credit_every, t.credit_days, period, start)
                if days > 0 and start <= today and not (left and left < period):
                    rows.append(
                        {
                            "employee_id": id_,
                            "type_id": t.id,
                            "days": days,
                            "kind": "credit",
                            "day": max(period, start),
                            "dedupe_key": f"credit:{t.id}:{t.credit_every}:{period}:{id_}",
                        }
                    )
            count += await _add(db, rows)
    log.info("leave credits: %s rows", count)
    return count


async def _add(db: AsyncSession, rows: list[dict]) -> int:
    count = 0
    for i in range(0, len(rows), 1000):
        done = await db.scalars(
            insert(LeaveEntry)
            .values(rows[i : i + 1000])
            .on_conflict_do_nothing(index_elements=["dedupe_key"])
            .returning(LeaveEntry.id)
        )
        count += len(done.all())
        await db.commit()
    return count


async def _expire(db: AsyncSession, t: LeaveType, new_year: date, keep: Decimal) -> int:
    """Leave in the new year that was approved before counts as taken from the old days."""
    old_days = LeaveEntry.day < new_year
    q = (
        select(LeaveEntry.employee_id, func.sum(LeaveEntry.days))
        .where(LeaveEntry.type_id == t.id, or_(old_days, LeaveEntry.kind.in_(("used", "returned"))))
        .group_by(LeaveEntry.employee_id)
        .having(func.sum(LeaveEntry.days) > keep)
        .order_by(LeaveEntry.employee_id)
    )
    old = (await db.execute(q)).all()
    return await _add(
        db,
        [
            {
                "employee_id": person,
                "type_id": t.id,
                "days": keep - total,
                "kind": "expired",
                "day": new_year.replace(year=new_year.year - 1, month=12, day=31),
                "dedupe_key": f"expired:{t.id}:{new_year.year}:{person}",
            }
            for person, total in old
        ],
    )
