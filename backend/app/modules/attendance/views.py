"""Reading attendance: own days, today for a team or a site, and everything that waits for a decision."""

import uuid
from collections import Counter
from datetime import date, datetime, timedelta

from sqlalchemy import String, and_, case, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core import clock
from app.core.paging import Page, decode, encode
from app.modules.attendance.models import (
    AttendanceDay,
    Correction,
    MonthLock,
    Punch,
    PunchAttempt,
    PunchLocation,
    PunchPhoto,
    PunchReview,
)
from app.modules.attendance.punching import view
from app.modules.attendance.schemas import (
    AttemptOut,
    CorrectionOut,
    DayDetail,
    DayOut,
    MonthOut,
    PersonDay,
    ReviewItem,
    SiteMonth,
    Summary,
)
from app.modules.company import settings
from app.modules.employees.models import Assignment, Employee
from app.modules.faces.models import FaceEnrolment
from app.modules.identity.access import Me
from app.modules.leave.views import count_waiting
from app.modules.workplace.models import Shift, Site

Other = aliased(Employee)


def _day(d: AttendanceDay, correction: str | None = None) -> DayOut:
    return DayOut(
        day=d.day,
        status=d.status,
        worked_minutes=d.worked_minutes,
        late_minutes=d.late_minutes,
        first_in=d.first_in,
        last_out=d.last_out,
        flags=d.flags,
        correction=correction,
    )


async def month(db: AsyncSession, employee_id: uuid.UUID, start: date) -> MonthOut:
    end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    asked = dict(
        (
            await db.execute(
                select(Correction.day, Correction.state)
                .where(Correction.employee_id == employee_id, Correction.day.between(start, end))
                .order_by(Correction.created_at)
            )
        ).all()
    )
    rows = (
        await db.scalars(
            select(AttendanceDay)
            .where(AttendanceDay.employee_id == employee_id, AttendanceDay.day.between(start, end))
            .order_by(AttendanceDay.day.desc())
        )
    ).all()
    totals = Counter(r.status for r in rows)
    totals["worked_minutes"] = sum(r.worked_minutes for r in rows)
    return MonthOut(month=start, days=[_day(r, asked.get(r.day)) for r in rows], totals=dict(totals))


async def day(db: AsyncSession, employee_id: uuid.UUID, when: date, own: bool) -> DayDetail:
    row = await db.get(AttendanceDay, (employee_id, when))
    q = (
        select(Punch, PunchReview.decision, PunchReview.note, Other.name)
        .outerjoin(PunchReview, PunchReview.punch_id == Punch.id)
        .outerjoin(Other, Other.id == Punch.entered_by)
        .where(Punch.employee_id == employee_id, Punch.work_day == when)
        .order_by(Punch.trusted_time)
    )
    punches = [view(p, decision, note, by) for p, decision, note, by in (await db.execute(q)).all()]
    asked = await db.scalar(
        select(Correction.state)
        .where(Correction.employee_id == employee_id, Correction.day == when)
        .order_by(Correction.created_at.desc())
        .limit(1)
    )
    site = await db.scalar(
        select(Assignment.site_id).where(
            Assignment.employee_id == employee_id, Assignment.valid.contains(when)
        )
    )
    locked = await db.scalar(
        select(MonthLock.id).where(MonthLock.site_id == site, MonthLock.month == when.replace(day=1))
    )
    limit = (await settings.load(db))["attendance.correction_days"]
    can = (
        own
        and site is not None
        and locked is None
        and asked != "pending"
        and clock.today() - timedelta(days=limit) <= when <= clock.today()
    )
    return DayDetail(day=when, summary=_day(row, asked) if row else None, punches=punches, can_correct=can)


def _people(me: Me, when: date, site_id: uuid.UUID | None):
    """Everybody who should work on a date and whom the caller may see. No saved day yet = 'not_in'."""
    status = func.coalesce(AttendanceDay.status, literal("not_in"), type_=String)
    q = (
        select(Employee, Site.name, Shift.name, AttendanceDay, status)
        .join(Assignment, and_(Assignment.employee_id == Employee.id, Assignment.valid.contains(when)))
        .join(Site, Site.id == Assignment.site_id)
        .join(Shift, Shift.id == Assignment.shift_id)
        .outerjoin(AttendanceDay, and_(AttendanceDay.employee_id == Employee.id, AttendanceDay.day == when))
        .where(
            me.reach("attendance.view", Employee.id),
            or_(Employee.left_on.is_(None), Employee.left_on >= when),
        )
    )
    if site_id:
        q = q.where(Assignment.site_id == site_id)
    return q, status


async def people(
    db: AsyncSession,
    me: Me,
    when: date,
    *,
    site_id: uuid.UUID | None,
    status: str,
    search: str,
    cursor: str | None,
    limit: int,
) -> Page[PersonDay]:
    q, column = _people(me, when, site_id)
    if status == "inside":
        q = q.where(AttendanceDay.flags.contains(["inside"]))
    elif status:
        q = q.where(column == status)
    if search.strip():
        word = search.strip()
        q = q.where(
            or_(
                Employee.name.icontains(word, autoescape=True),
                Employee.employee_code.icontains(word, autoescape=True),
            )
        )
    if cursor:
        name, id_ = decode(cursor, str, uuid.UUID)
        q = q.where(func.row(Employee.name, Employee.id) > func.row(name, id_))
    rows = (await db.execute(q.order_by(Employee.name, Employee.id).limit(limit + 1))).all()
    items = [
        PersonDay(
            employee_id=e.id,
            employee_code=e.employee_code,
            name=e.name,
            department=e.department,
            site_name=site,
            shift_name=shift,
            status=state,
            first_in=d.first_in if d else None,
            last_out=d.last_out if d else None,
            worked_minutes=d.worked_minutes if d else 0,
            late_minutes=d.late_minutes if d else 0,
            flags=d.flags if d else [],
        )
        for e, site, shift, d, state in rows[:limit]
    ]
    return Page(
        items=items, next_cursor=encode(items[-1].name, items[-1].employee_id) if len(rows) > limit else None
    )


async def summary(db: AsyncSession, me: Me, when: date, site_id: uuid.UUID | None) -> Summary:
    q, status = _people(me, when, site_id)
    inside = func.sum(case((AttendanceDay.flags.contains(["inside"]), 1), else_=0))
    rows = (await db.execute(q.with_only_columns(status, func.count(), inside).group_by(status))).all()
    counts = {state: n for state, n, _ in rows}
    counts["inside"] = sum(int(i or 0) for _, _, i in rows)
    begin = datetime.combine(when, datetime.min.time(), clock.INDIA)
    refused = select(func.count(func.distinct(PunchAttempt.employee_id))).where(
        PunchAttempt.created_at >= begin,
        PunchAttempt.created_at < begin + timedelta(days=1),
        me.reach("attendance.view", PunchAttempt.employee_id),
    )
    if site_id:
        refused = refused.where(PunchAttempt.site_id == site_id)
    waiting = select(func.count()).select_from(_waiting(me).subquery())
    fixes = select(func.count()).where(
        Correction.state == "pending",
        me.reach("corrections.decide", Correction.employee_id),
        Correction.employee_id != me.id,
    )
    photos = select(func.count()).where(
        FaceEnrolment.state == "pending",
        me.reach("faces.review", FaceEnrolment.employee_id),
        FaceEnrolment.employee_id != me.id,
    )
    return Summary(
        day=when,
        total=sum(n for _, n, _ in rows),
        counts=counts,
        refused=await db.scalar(refused) or 0,
        waiting_punches=await db.scalar(waiting) or 0,
        waiting_corrections=await db.scalar(fixes) or 0,
        waiting_faces=await db.scalar(photos) or 0,
        waiting_leave=await count_waiting(db, me),
    )


def _waiting(me: Me):
    return (
        select(Punch.id)
        .outerjoin(PunchReview, PunchReview.punch_id == Punch.id)
        .where(
            Punch.needs_review,
            PunchReview.punch_id.is_(None),
            me.reach("punches.review", Punch.employee_id),
            Punch.employee_id != me.id,
        )
    )


async def waiting_punches(db: AsyncSession, me: Me, cursor: str | None, limit: int) -> Page[ReviewItem]:
    q = (
        select(Punch, Employee, Site, PunchLocation, PunchPhoto.punch_id)
        .join(Employee, Employee.id == Punch.employee_id)
        .outerjoin(Site, Site.id == Punch.site_id)
        .outerjoin(PunchLocation, PunchLocation.punch_id == Punch.id)
        .outerjoin(PunchPhoto, PunchPhoto.punch_id == Punch.id)
        .where(Punch.id.in_(_waiting(me)))
    )
    if cursor:
        at, id_ = decode(cursor, datetime.fromisoformat, uuid.UUID)
        q = q.where(func.row(Punch.trusted_time, Punch.id) > func.row(at, id_))
    rows = (await db.execute(q.order_by(Punch.trusted_time, Punch.id).limit(limit + 1))).all()
    items = [
        ReviewItem(
            punch=view(p),
            employee_id=e.id,
            employee_code=e.employee_code,
            name=e.name,
            site_name=s.name if s else None,
            received_at=p.received_at,
            has_photo=photo is not None,
            face_score=p.face_score,
            lat=loc.lat if loc else None,
            lng=loc.lng if loc else None,
            accuracy_m=loc.accuracy_m if loc else None,
            site_lat=s.lat if s else None,
            site_lng=s.lng if s else None,
            radius_m=s.radius_m if s else None,
        )
        for p, e, s, loc, photo in rows[:limit]
    ]
    return Page(
        items=items,
        next_cursor=encode(items[-1].punch.at.isoformat(), items[-1].punch.id) if len(rows) > limit else None,
    )


async def attempts(
    db: AsyncSession, me: Me, when: date, site_id: uuid.UUID | None, cursor: str | None, limit: int
) -> Page[AttemptOut]:
    begin = datetime.combine(when, datetime.min.time(), clock.INDIA)
    q = (
        select(PunchAttempt, Employee, Site.name)
        .join(Employee, Employee.id == PunchAttempt.employee_id)
        .outerjoin(Site, Site.id == PunchAttempt.site_id)
        .where(
            PunchAttempt.created_at >= begin,
            PunchAttempt.created_at < begin + timedelta(days=1),
            me.reach("attendance.view", PunchAttempt.employee_id),
        )
    )
    if site_id:
        q = q.where(PunchAttempt.site_id == site_id)
    if cursor:
        at, id_ = decode(cursor, datetime.fromisoformat, uuid.UUID)
        q = q.where(func.row(PunchAttempt.created_at, PunchAttempt.id) < func.row(at, id_))
    rows = (
        await db.execute(q.order_by(PunchAttempt.created_at.desc(), PunchAttempt.id.desc()).limit(limit + 1))
    ).all()
    items = [
        AttemptOut(
            id=a.id,
            at=a.created_at,
            employee_id=e.id,
            employee_code=e.employee_code,
            name=e.name,
            site_name=site,
            kind=a.kind,
            code=a.code,
            distance_m=a.distance_m,
            accuracy_m=a.accuracy_m,
            face_score=a.face_score,
        )
        for a, e, site in rows[:limit]
    ]
    return Page(
        items=items, next_cursor=encode(items[-1].at.isoformat(), items[-1].id) if len(rows) > limit else None
    )


async def corrections(
    db: AsyncSession, me: Me, mine: bool, cursor: str | None, limit: int
) -> Page[CorrectionOut]:
    q = (
        select(Correction, Employee, AttendanceDay, Other.name)
        .join(Employee, Employee.id == Correction.employee_id)
        .outerjoin(
            AttendanceDay,
            and_(AttendanceDay.employee_id == Correction.employee_id, AttendanceDay.day == Correction.day),
        )
        .outerjoin(Other, Other.id == Correction.decided_by)
    )
    if mine:
        q = q.where(Correction.employee_id == me.id)
    else:
        q = q.where(
            Correction.state == "pending",
            me.reach("corrections.decide", Correction.employee_id),
            Correction.employee_id != me.id,
        )
    if cursor:
        at, id_ = decode(cursor, datetime.fromisoformat, uuid.UUID)
        q = q.where(func.row(Correction.created_at, Correction.id) < func.row(at, id_))
    rows = (
        await db.execute(q.order_by(Correction.created_at.desc(), Correction.id.desc()).limit(limit + 1))
    ).all()
    items = [
        CorrectionOut(
            id=c.id,
            employee_id=e.id,
            employee_code=e.employee_code,
            name=e.name,
            day=c.day,
            asked_in=c.asked_in,
            asked_out=c.asked_out,
            first_in=d.first_in if d else None,
            last_out=d.last_out if d else None,
            reason=c.reason,
            state=c.state,
            decided_by=by,
            decision_note=c.decision_note,
            created_at=c.created_at,
        )
        for c, e, d, by in rows[:limit]
    ]
    return Page(
        items=items,
        next_cursor=encode(items[-1].created_at.isoformat(), items[-1].id) if len(rows) > limit else None,
    )


async def months(db: AsyncSession, start: date) -> list[SiteMonth]:
    end = (start + timedelta(days=32)).replace(day=1)
    problems = (
        select(AttendanceDay.site_id, func.count().label("n"))
        .where(
            AttendanceDay.day >= start,
            AttendanceDay.day < end,
            AttendanceDay.status.in_(["needs_review", "punch_missing", "working"]),
        )
        .group_by(AttendanceDay.site_id)
        .subquery()
    )
    q = (
        select(Site.id, Site.name, Other.name, MonthLock.id, problems.c.n)
        .outerjoin(MonthLock, and_(MonthLock.site_id == Site.id, MonthLock.month == start))
        .outerjoin(Other, Other.id == MonthLock.locked_by)
        .outerjoin(problems, problems.c.site_id == Site.id)
        .order_by(Site.name)
    )
    return [
        SiteMonth(site_id=i, site_name=n, locked=lock is not None, locked_by=by, problems=p or 0)
        for i, n, by, lock, p in (await db.execute(q)).all()
    ]
