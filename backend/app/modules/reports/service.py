"""Excel reports. Started by a person, made by the worker, kept for 7 days."""

import asyncio
import io
import uuid
from datetime import date, datetime, timedelta

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import and_, case, func, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import bad, not_found
from app.core.storage import get_storage
from app.modules.attendance.models import AttendanceDay
from app.modules.audit import service as audit
from app.modules.employees.models import Assignment, Employee
from app.modules.identity.access import Grant, Me
from app.modules.identity.models import EmployeeRole, Role
from app.modules.leave.models import LeaveDay
from app.modules.notify import service as notify
from app.modules.reports.models import ReportRun
from app.modules.reports.schemas import ReportIn, ReportOut
from app.modules.workplace.models import Site

KEEP = timedelta(days=7)
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
LETTER = {
    "present": "P",
    "half_day": "HD",
    "absent": "A",
    "holiday": "H",
    "weekly_off": "WO",
    "punch_missing": "PM",
    "needs_review": "NR",
    "working": "IN",
    "on_leave": "L",
    "half_leave": "HL",
}
COLOUR = {"A": "F8D7DA", "PM": "FFE8B3", "NR": "FFE8B3", "HD": "FFF6D6", "H": "DCE9F7", "WO": "ECEFF3"}
TOTALS = [
    "present",
    "half_day",
    "on_leave",
    "half_leave",
    "unpaid_leave",
    "absent",
    "holiday",
    "weekly_off",
    "punch_missing",
    "needs_review",
]


def safe(value: object) -> object:
    """Text that starts like a formula would run in Excel."""
    return f"'{value}" if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


async def ask(db: AsyncSession, me: Me, body: ReportIn) -> uuid.UUID:
    if body.month > clock.today():
        raise bad("future", "This month hasn't started yet.")
    row = ReportRun(
        kind=body.kind,
        asked_by=me.id,
        filters={
            "month": body.month.replace(day=1).isoformat(),
            "site_id": str(body.site_id) if body.site_id else None,
        },
    )
    db.add(row)
    await db.flush()
    await notify.enqueue(db, "report.make", {"id": str(row.id)}, f"report:{row.id}")
    audit.record(db, me.id, "report.ask", "report", row.id, after={"kind": row.kind, **row.filters})
    await db.commit()
    return row.id


async def list_mine(db: AsyncSession, me: Me) -> list[ReportOut]:
    rows = (
        await db.scalars(
            select(ReportRun)
            .where(ReportRun.asked_by == me.id)
            .order_by(ReportRun.created_at.desc())
            .limit(20)
        )
    ).all()
    return [ReportOut.model_validate(r) for r in rows]


async def download(db: AsyncSession, me: Me, report_id: uuid.UUID) -> tuple[bytes, str]:
    row = await db.scalar(select(ReportRun).where(ReportRun.id == report_id, ReportRun.asked_by == me.id))
    data = await get_storage().get(row.file_key) if row and row.file_key and row.state == "ready" else None
    if row is None or data is None:
        raise not_found("Report")
    audit.record(db, me.id, "report.download", "report", row.id)
    await db.commit()
    return data, f"attendance-{row.filters['month'][:7]}.xlsx"


async def _asker(db: AsyncSession, employee_id: uuid.UUID) -> Me:
    """The rights at the moment the report is made, not when it was asked for."""
    person = await db.get(Employee, employee_id)
    if person is None or person.status == "left":
        raise PermissionError("the person who asked has left")
    grants = (
        await db.execute(
            select(Role.permissions, EmployeeRole.scope, EmployeeRole.site_id)
            .join(Role, Role.id == EmployeeRole.role_id)
            .where(EmployeeRole.employee_id == employee_id)
        )
    ).all()
    return Me(person.id, person, uuid.uuid4(), None, [Grant(frozenset(p), s, site) for p, s, site in grants])


async def make(db: AsyncSession, report_id: uuid.UUID) -> None:
    row = await db.get(ReportRun, report_id, with_for_update=True)
    if row is None or row.state in ("ready", "expired"):
        return
    row.state = "running"
    await db.commit()
    me = await _asker(db, row.asked_by)
    start = date.fromisoformat(row.filters["month"])
    end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    where = [me.reach("reports.run", Employee.id)]
    if row.filters.get("site_id"):
        where.append(Assignment.site_id == uuid.UUID(row.filters["site_id"]))
    # One line for each person and site: somebody who moved in the month appears at both
    q = (
        select(Employee.id, Employee.employee_code, Employee.name, Employee.department, Site.id, Site.name)
        .join(
            Assignment,
            and_(
                Assignment.employee_id == Employee.id,
                Assignment.valid.overlaps(Range(start, end, bounds="[]")),
            ),
        )
        .join(Site, Site.id == Assignment.site_id)
        .where(*where)
        .distinct()
        .order_by(Site.name, Employee.name, Employee.id)
    )
    people = [tuple(p) for p in (await db.execute(q)).all()]
    q2 = (
        select(
            AttendanceDay.employee_id,
            AttendanceDay.site_id,
            AttendanceDay.day,
            AttendanceDay.status,
            AttendanceDay.worked_minutes,
            case(
                (
                    # Not on a holiday that was added later, and not for somebody who came to work
                    and_(
                        AttendanceDay.flags.contains(["unpaid_leave"]),
                        ~AttendanceDay.flags.contains(["punched_on_leave"]),
                    ),
                    func.coalesce(LeaveDay.part - LeaveDay.paid, 0),
                ),
                else_=0,
            ),
        )
        .outerjoin(
            LeaveDay,
            and_(LeaveDay.employee_id == AttendanceDay.employee_id, LeaveDay.day == AttendanceDay.day),
        )
        .join(Employee, Employee.id == AttendanceDay.employee_id)
        .where(AttendanceDay.day.between(start, end), me.reach("reports.run", Employee.id))
    )
    marks: dict = {}
    for person, site, day, status, minutes, unpaid in (await db.execute(q2)).all():
        marks.setdefault((person, site), {})[day] = (status, minutes, unpaid)
    await db.commit()
    data = await asyncio.to_thread(_workbook, start, end, people, marks, clock.now())
    key = f"reports/{row.id}.xlsx"
    await get_storage().put(key, data, XLSX)
    row.state, row.file_key, row.error = "ready", key, None
    notify.notify(db, row.asked_by, "report.ready", f"Your report for {start:%B %Y} is ready", "/reports")
    await db.commit()


def _workbook(start: date, end: date, people: list[tuple], marks: dict, made: datetime) -> bytes:
    book = Workbook(write_only=True)
    sheet = book.create_sheet("Register")
    sheet.freeze_panes = "E3"
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    for i, width in enumerate([13, 26, 18, 20] + [5] * len(days) + [9] * (len(TOTALS) + 1), start=1):
        sheet.column_dimensions[get_column_letter(i)].width = width
    fills = {k: PatternFill("solid", fgColor=v) for k, v in COLOUR.items()}

    def bold(value: object) -> WriteOnlyCell:
        cell = WriteOnlyCell(sheet, value=value)
        cell.font = Font(bold=True)
        return cell

    legend = ", ".join(f"{v} = {k.replace('_', ' ')}" for k, v in LETTER.items())
    legend += ", LU = unpaid leave"
    sheet.append(
        [
            bold(f"Attendance {start:%B %Y}"),
            None,
            None,
            f"Made {made.astimezone(clock.INDIA):%d %b %Y %H:%M}. {legend}",
        ]
    )
    sheet.append(
        [
            bold(x)
            for x in [
                "Employee ID",
                "Name",
                "Department",
                "Site",
                *[d.day for d in days],
                *[t.replace("_", " ").title() for t in TOTALS],
                "Hours",
            ]
        ]
    )
    for person, code, name, department, site_id, site in people:
        mine = marks.get((person, site_id), {})
        cells = []
        for d in days:
            letter = LETTER[mine[d][0]] if d in mine else ""
            if letter == "L" and mine[d][2]:
                letter = "LU"
            cell = WriteOnlyCell(sheet, value=letter)
            if letter in fills:
                cell.fill = fills[letter]
            cells.append(cell)
        count = [
            float(sum(unpaid for _, _, unpaid in mine.values()))
            if t == "unpaid_leave"
            else sum(1 for s, _, _ in mine.values() if s == t)
            for t in TOTALS
        ]
        hours = round(sum(m for _, m, _ in mine.values()) / 60, 2)
        sheet.append([safe(code), safe(name), safe(department), safe(site), *cells, *count, hours])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


async def failed(db: AsyncSession, report_id: uuid.UUID, message: str) -> None:
    row = await db.get(ReportRun, report_id)
    if row:
        row.state, row.error = "failed", message[:200]
        notify.notify(
            db, row.asked_by, "report.failed", "Your report could not be made. Please try again", "/reports"
        )


async def expire(db: AsyncSession) -> int:
    rows = (
        await db.scalars(
            select(ReportRun).where(ReportRun.state == "ready", ReportRun.created_at < clock.now() - KEEP)
        )
    ).all()
    for row in rows:
        if row.file_key:
            await get_storage().delete(row.file_key)
        row.state, row.file_key = "expired", None
    await db.commit()
    return len(rows)
