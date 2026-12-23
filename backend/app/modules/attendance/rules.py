"""The day calculation: data in, result out. No database and no clock, so it is easy to test."""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from app.core.clock import INDIA


@dataclass(frozen=True)
class ShiftTimes:
    start: time
    end: time
    weekly_offs: tuple[int, ...]
    half_day_minutes: int


@dataclass(frozen=True)
class PunchFact:
    kind: str  # in, out
    at: datetime
    source: str = "phone"
    waiting: bool = False  # marked, and nobody has decided yet
    rejected: bool = False
    flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class LeaveFact:
    half: str = ""  # empty = the whole day, else first or second
    unpaid: bool = False
    counted: bool = True  # False: a working day inside the leave that was not charged


@dataclass(frozen=True)
class DayFacts:
    day: date
    now: datetime
    shift: ShiftTimes | None  # empty = not employed on this day
    opens_hours_before: int
    punches: tuple[PunchFact, ...] = ()
    correction: tuple[datetime, datetime | None] | None = None  # the approved one
    holiday: bool = False
    leave: LeaveFact | None = None  # approved
    duplicate_seconds: int = 60
    max_shift_hours: int = 16
    late_after_minutes: int = 10


@dataclass
class DayResult:
    status: str
    worked_minutes: int = 0
    late_minutes: int = 0
    first_in: datetime | None = None
    last_out: datetime | None = None
    flags: list[str] = field(default_factory=list)


def opens_at(day: date, start: time, hours_before: int) -> datetime:
    """A day starts some hours before its shift and lasts 24 hours. So a night shift stays on one day."""
    return datetime.combine(day, start, INDIA) - timedelta(hours=hours_before)


def is_over(f: DayFacts) -> bool:
    start = f.shift.start if f.shift else time(0)
    return f.now >= opens_at(f.day + timedelta(days=1), start, f.opens_hours_before)


def _counting(f: DayFacts) -> list[PunchFact]:
    """Punches that count, in order, without double taps. An approved correction replaces what was
    punched up to its last time; anything punched after that still counts."""
    rows = [p for p in f.punches if not p.rejected and p.source != "correction"]
    if f.correction:
        asked_in, asked_out = f.correction
        rows = sorted((p for p in rows if p.at > (asked_out or asked_in)), key=lambda p: p.at)
        while asked_out and rows and rows[0].kind == "out":
            rows.pop(0)  # the forgotten "out" that the correction was asked for
        if not asked_out and rows and rows[0].kind == "in":
            rows = [p for p in rows if p.kind == "out" or p.at > rows[0].at]
        rows.append(PunchFact("in", asked_in, "correction"))
        if asked_out:
            rows.append(PunchFact("out", asked_out, "correction"))
    rows.sort(key=lambda p: (p.at, p.kind))
    out: list[PunchFact] = []
    for p in rows:
        if out and out[-1].kind == p.kind and (p.at - out[-1].at).total_seconds() <= f.duplicate_seconds:
            continue
        out.append(p)
    return out


def calculate(f: DayFacts) -> DayResult | None:
    """Empty means: nothing to save yet (the day is still open and nobody punched)."""
    if f.shift is None:
        return None
    over = is_over(f)
    rows = _counting(f)
    off = "holiday" if f.holiday else "weekly_off" if f.day.isoweekday() in f.shift.weekly_offs else None
    leave = None if off else f.leave
    paid = ["unpaid_leave"] if leave and leave.unpaid else []
    if leave and not leave.counted:
        paid.append("leave_not_counted")  # the shift or a holiday changed after the approval
    if not rows:
        if leave and not leave.half:
            return DayResult("on_leave", flags=paid)
        if leave and over:
            return DayResult("half_day", flags=["half_leave", *paid])
        if any(p.rejected for p in f.punches) and over and not off:
            return DayResult("absent", flags=["punch_rejected"])
        return DayResult(off or "absent") if over or off else None

    worked, missing, started = 0.0, False, None
    for p in rows:
        if p.kind == "in":
            missing = missing or started is not None
            started = p.at
        elif started is None:
            missing = True
        else:
            length = (p.at - started).total_seconds()
            if length > f.max_shift_hours * 3600:
                missing = True
            else:
                worked += length
            started = None
    too_long = started is not None and f.now - started > timedelta(hours=f.max_shift_hours)
    minutes = min(int(worked // 60), 1440)
    ins = [p.at for p in rows if p.kind == "in"]
    outs = [p.at for p in rows if p.kind == "out" and (not ins or p.at >= ins[0])]
    flags = sorted({x for p in rows for x in p.flags})
    if off:
        flags.append(f"worked_on_{off}")
    if any(p.source == "supervisor" for p in rows):
        flags.append("by_supervisor")
    if f.correction:
        flags.append("corrected")

    if started is not None and not over and not too_long:
        flags.append("inside")
    enough = f.shift.half_day_minutes
    if leave:
        # Somebody who came to work on a leave day: the punches count, and HR sees it
        flags += ["half_leave" if leave.half else "punched_on_leave", *paid]
        enough = enough // 2 if leave.half else enough
    if any(p.waiting for p in rows):
        status = "needs_review"
    elif missing or (started is not None and (over or too_long)):
        status = "punch_missing"
    elif started is not None:
        status = "working"
    elif minutes >= enough or off:
        status = "half_leave" if leave and leave.half else "present"
    elif not over:
        status = "working"  # out for lunch, or gone early: the day decides when it is over
    else:
        status = "half_day"
    late = 0
    if ins and not off and not (leave and leave.half != "second"):  # nobody is late in the free half
        late = int((ins[0] - datetime.combine(f.day, f.shift.start, INDIA)).total_seconds() // 60)
        late = late if late > f.late_after_minutes else 0
    return DayResult(status, minutes, late, ins[0] if ins else None, outs[-1] if outs else None, flags)
