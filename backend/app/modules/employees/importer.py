"""Import from CSV: first a preview, then save. The same file twice changes nothing."""

import csv
import hashlib
import io
import uuid
from collections import Counter
from datetime import date

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import bad, conflict, not_found
from app.modules.audit import service as audit
from app.modules.employees.models import Assignment, Employee, EmployeeImport
from app.modules.employees.schemas import ImportOut, ImportRow, WorkIn
from app.modules.employees.service import set_work
from app.modules.identity.access import Me
from app.modules.identity.roles import stronger_than
from app.modules.workplace.models import Shift, Site

COLUMNS = [
    "employee_code",
    "name",
    "phone",
    "email",
    "department",
    "job_title",
    "joined_on",
    "site_code",
    "shift",
    "supervisor_code",
]
NEEDED = {"employee_code", "name", "joined_on", "site_code", "shift"}
PERSON = ["name", "phone", "email", "department", "job_title", "joined_on"]
MAX_ROWS = 5000


def read_csv(data: bytes) -> list[dict[str, str]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")  # what Excel on Windows often writes
    reader = csv.DictReader(io.StringIO(text))
    names = [(n or "").strip().lower() for n in reader.fieldnames or []]
    missing = NEEDED - set(names)
    if missing:
        raise bad("bad_file", f"These columns are missing: {', '.join(sorted(missing))}")
    reader.fieldnames = names
    rows = [
        {k: (v or "").strip() for k, v in r.items() if k in COLUMNS and isinstance(v, str | None)}
        for r in reader
    ]
    rows = [r for r in rows if any(r.values())]
    if not rows or len(rows) > MAX_ROWS:
        raise bad("bad_file", f"The file must have between 1 and {MAX_ROWS} people.")
    return rows


def _fill(row: ImportRow, old: Employee, given: dict[str, str], boss: Employee | None) -> None:
    """A column that is not in the file changes nothing. A column that is there but empty clears the value."""
    for key in PERSON:
        if key not in given:
            setattr(row, key, getattr(old, key))
        elif getattr(old, key) and not getattr(row, key):
            row.clears.append(key)
    if "supervisor_code" not in given:
        row.supervisor_code = boss.employee_code if boss and boss.status != "left" else None
    elif boss and not row.supervisor_code:
        row.clears.append("supervisor")


async def _sort(
    db: AsyncSession, me: Me, raw: list[dict[str, str]]
) -> tuple[list[tuple[str, ImportRow]], list[dict]]:
    """Decide for every row: new, changed, same or rejected (with the reason)."""
    sites = {s.code: s for s in (await db.scalars(select(Site).where(Site.active))).all()}
    shifts = {s.name.lower(): s for s in (await db.scalars(select(Shift).where(Shift.active))).all()}
    people = {p.employee_code: p for p in (await db.scalars(select(Employee))).all()}
    stronger = await stronger_than(db, me)
    today = clock.today()
    works = {
        a.employee_id: a
        for a in (
            await db.scalars(
                select(Assignment)
                .where(func.coalesce(func.upper(Assignment.valid), date.max) > today)
                .order_by(func.lower(Assignment.valid).desc())
            )
        ).all()
    }  # today's, or the first one of somebody who joins later
    ids = {p.id: p for p in people.values()}
    boss_of = {who: ids[a.supervisor_id] for who, a in works.items() if a.supervisor_id}
    seen = Counter(r["employee_code"].upper() for r in raw)
    mails = Counter(r["email"].lower() for r in raw if r.get("email"))
    in_file = {r["employee_code"].upper() for r in raw}
    owner = {p.email: p.employee_code for p in people.values() if p.email and p.status != "left"}
    good: list[tuple[str, ImportRow]] = []
    rejected: list[dict] = []
    for number, r in enumerate(raw, start=2):
        try:
            row = ImportRow.model_validate({k: v for k, v in r.items() if v != "" and k in COLUMNS})
            why = None
        except ValidationError as e:
            err = e.errors()[0]
            row, why = None, f"{'.'.join(map(str, err['loc'])) or 'row'}: {err['msg']}"
        if row is not None:
            row.site_code = row.site_code.upper()
            boss = people.get(row.supervisor_code or "")
            old = people.get(row.employee_code)
            if old is not None:
                _fill(row, old, r, boss_of.get(old.id))
                boss = people.get(row.supervisor_code or "")
            if seen[row.employee_code] > 1:
                why = "this employee ID is in the file more than once"
            elif row.email and mails[row.email] > 1:
                why = "this email is in the file more than once"
            elif row.email and owner.get(row.email, row.employee_code) != row.employee_code:
                why = f"this email belongs to {owner[row.email]}"
            elif row.site_code not in sites:
                why = f"no active site with the code {row.site_code}"
            elif row.shift.lower() not in shifts:
                why = f"no active shift called {row.shift}"
            elif (
                row.supervisor_code
                and row.supervisor_code not in in_file
                and (boss is None or boss.status == "left")
            ):
                why = f"supervisor {row.supervisor_code} not found"
            elif old is not None and (old.status == "left" or (old.left_on and old.left_on < today)):
                why = "this person has left. IDs are never used twice"
            elif old is not None and old.joined_on != row.joined_on:
                why = "the joining date is different. Change it on the person's page"
            elif old is not None and old.email != row.email and old.id in stronger:
                why = "this person has more rights than you, so only an admin can change the email"
            if why is None:
                if old is None:
                    good.append(("new", row))
                else:
                    work = works.get(old.id)
                    same_person = all(getattr(old, k) == getattr(row, k) for k in PERSON)
                    same_work = (
                        work is not None
                        and work.site_id == sites[row.site_code].id
                        and work.shift_id == shifts[row.shift.lower()].id
                        and work.supervisor_id == (boss.id if boss else None)
                        and not (row.supervisor_code and boss is None)
                    )
                    good.append(("same" if same_person and same_work else "changed", row))
        if why is not None:
            rejected.append(
                {
                    "line": number,
                    "employee_code": r["employee_code"],
                    "name": r.get("name", ""),
                    "reason": why,
                }
            )
    # A supervisor who was rejected can't lead anybody
    known = {row.employee_code for _, row in good} | {c for c, p in people.items() if p.status != "left"}
    lines = {r["employee_code"].upper(): n for n, r in enumerate(raw, start=2)}
    orphans = [row for _, row in good if row.supervisor_code and row.supervisor_code not in known]
    rejected += [
        {
            "line": lines[o.employee_code],
            "employee_code": o.employee_code,
            "name": o.name,
            "reason": f"supervisor {o.supervisor_code} was rejected or not found",
        }
        for o in orphans
    ]
    gone = {o.employee_code for o in orphans}
    return [(s, r) for s, r in good if r.employee_code not in gone], sorted(rejected, key=lambda x: x["line"])


def _out(run: EmployeeImport) -> ImportOut:
    return ImportOut(
        id=run.id,
        state=run.state,
        counts=run.counts,
        rejected=run.rejected,
        created_at=run.created_at,
        sample=[r for r in run.rows if r["change"] != "same"][:100],
    )


async def preview(db: AsyncSession, me: Me, data: bytes) -> ImportOut:
    raw = read_csv(data)
    given = [c for c in COLUMNS if c in raw[0]]  # saving must know which columns were not in the file
    good, rejected = await _sort(db, me, raw)
    counts = Counter(state for state, _ in good)
    run = EmployeeImport(
        file_sha256=hashlib.sha256(data).hexdigest(),
        state="preview",
        created_by=me.id,
        rejected=rejected,
        counts={
            "new": counts["new"],
            "changed": counts["changed"],
            "same": counts["same"],
            "rejected": len(rejected),
        },
        rows=[{"change": state, "given": given, **row.model_dump(mode="json")} for state, row in good],
    )
    db.add(run)
    await db.commit()
    return _out(run)


async def save(db: AsyncSession, me: Me, import_id: uuid.UUID) -> ImportOut:
    run = await db.get(EmployeeImport, import_id, with_for_update=True)
    if run is None or run.created_by != me.id:
        raise not_found("Import")
    if run.state != "preview":
        raise conflict("already_done", "This import is already finished.")
    # Things may have changed since the preview, so decide again
    raw = [{k: "" if r.get(k) is None else str(r[k]) for k in r["given"]} for r in run.rows]
    good, rejected = await _sort(db, me, raw) if raw else ([], [])
    if rejected:
        raise conflict(
            "changed_meanwhile", "Something changed since the preview. Please upload the file again."
        )
    sites = {s.code: s.id for s in (await db.scalars(select(Site))).all()}
    shifts = {s.name.lower(): s.id for s in (await db.scalars(select(Shift))).all()}
    todo = [(s, r) for s, r in good if s != "same"]
    codes = [r.employee_code for _, r in todo] + [r.supervisor_code for _, r in todo if r.supervisor_code]
    people = {
        p.employee_code: p
        for p in (
            await db.scalars(
                select(Employee)
                .where(Employee.employee_code.in_(codes))
                .order_by(Employee.id)
                .with_for_update()
            )
        ).all()
    }
    for state, row in todo:
        if state == "new":
            people[row.employee_code] = Employee(
                employee_code=row.employee_code, **{k: getattr(row, k) for k in PERSON}
            )
            db.add(people[row.employee_code])
        else:
            for key in PERSON:
                setattr(people[row.employee_code], key, getattr(row, key))
    await db.flush()
    for state, row in todo:
        person = people[row.employee_code]
        boss = people[row.supervisor_code].id if row.supervisor_code else None
        work = WorkIn(site_id=sites[row.site_code], shift_id=shifts[row.shift.lower()], supervisor_id=boss)
        if state == "new":
            db.add(Assignment(employee_id=person.id, valid=Range(row.joined_on, None), **work.model_dump()))
        else:
            await set_work(db, person, work, max(clock.today(), person.joined_on))
    run.state, run.rows = "saved", []
    audit.record(db, me.id, "employee.import", "import", run.id, after=run.counts)
    await db.commit()
    return _out(run)
