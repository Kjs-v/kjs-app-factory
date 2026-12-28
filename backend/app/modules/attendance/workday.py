"""Which work day does a punch belong to? Matters when somebody changes shift: at 6:30 in the morning
last night's shift ends and today's begins, and both days could claim the punch."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.modules.attendance.models import Punch, PunchReview
from app.modules.attendance.rules import opens_at
from app.modules.company import settings
from app.modules.workplace import schedule

NEAR = timedelta(hours=1)  # this close to the end or the start of a shift, people are changing over
EARLY = timedelta(hours=2)  # nobody comes earlier than this for the next shift while the last one goes on


@dataclass(frozen=True)
class Window:
    """The 24 hours in which a punch can belong to a day."""

    day: date
    opens: datetime
    start: datetime
    end: datetime

    def holds(self, at: datetime) -> bool:
        return self.opens <= at < self.opens + timedelta(days=1)


@dataclass(frozen=True)
class Earlier:
    """A punch from before the one we are placing."""

    day: date
    kind: str
    at: datetime


def day_of_in(at: datetime, windows: Sequence[Window], earlier: Sequence[Earlier] = ()) -> date | None:
    """The day whose shift starts nearest. Not a new day: coming back from a break, also one during overtime,
    and coming very late to a shift that is still running."""
    fits = [w for w in windows if w.holds(at)]
    if not fits:
        return None
    first, following = fits[0], fits[1:]
    mine = [p.at for p in earlier if p.day == first.day]
    if mine and at < first.end - NEAR:
        return first.day
    if following and at < following[0].start - EARLY:
        if at < first.end or (mine and at - max(mine) <= EARLY):
            return first.day
    return min(fits, key=lambda w: abs(w.start - at)).day


def day_of_out(
    at: datetime,
    windows: Sequence[Window],
    earlier: Sequence[Earlier],
    longest: timedelta,
    double_tap: timedelta,
) -> date | None:
    """Going out closes the shift that was opened, however late it is. Without a punch-in (forgotten, or
    still on the phone) it is the day whose shift ends nearest."""
    last = max(earlier, key=lambda p: p.at, default=None)
    if last and at - last.at <= (longest if last.kind == "in" else double_tap):
        return last.day
    fits = [w for w in windows if w.holds(at)]
    return min(fits, key=lambda w: abs(w.end - at)).day if fits else None


def day_now(
    at: datetime, windows: Sequence[Window], earlier: Sequence[Earlier], longest: timedelta
) -> date | None:
    """The day to show on the phone: the open shift. When its end was forgotten, the next one takes over
    an hour before it starts, but never while people are still leaving the open one."""
    coming = day_of_in(at, windows, earlier)
    last = max(earlier, key=lambda p: p.at, default=None)
    if last is None or last.kind != "in" or at - last.at > longest:
        return coming
    begins = next((w.start for w in windows if w.day == coming), None)
    ends = next((w.end for w in windows if w.day == last.day), None)
    leaving = ends is not None and at < ends + NEAR
    return coming if begins and at >= begins - NEAR and not leaving else last.day


async def _windows(db: AsyncSession, employee_id: uuid.UUID, at: datetime) -> list[Window]:
    local = at.astimezone(clock.INDIA).date()
    around = [local + timedelta(days=i) for i in (-1, 0, 1)]
    planned = await schedule.plans(db, [employee_id], around[0], around[-1])
    before = (await settings.load(db, local))["attendance.day_opens_hours_before"]
    out = []
    for day in around:
        plan = planned.get((employee_id, day))
        if plan and plan.version:
            v = plan.version
            last_day = day + timedelta(days=1) if v.end_time < v.start_time else day
            out.append(
                Window(
                    day,
                    opens_at(day, v.start_time, before),
                    opens_at(day, v.start_time, 0),
                    opens_at(last_day, v.end_time, 0),
                )
            )
    return out


async def _earlier(db: AsyncSession, employee_id: uuid.UUID, at: datetime) -> list[Earlier]:
    local = at.astimezone(clock.INDIA).date()
    q = (
        select(Punch.work_day, Punch.kind, Punch.trusted_time)
        .outerjoin(PunchReview, PunchReview.punch_id == Punch.id)
        .where(
            Punch.employee_id == employee_id,
            Punch.work_day.between(local - timedelta(days=2), local + timedelta(days=1)),
            Punch.trusted_time < at,
            func.coalesce(PunchReview.decision, "") != "rejected",
        )
    )
    return [Earlier(*row) for row in (await db.execute(q)).all()]


async def work_day(db: AsyncSession, employee_id: uuid.UUID, at: datetime, kind: str | None = None) -> date:
    """`kind` is in or out. Without it: the day that is running at that moment."""
    windows = await _windows(db, employee_id, at)
    earlier = await _earlier(db, employee_id, at)
    rules = await settings.load(db, at.astimezone(clock.INDIA).date())
    longest = timedelta(hours=rules["attendance.max_shift_hours"])
    if kind == "in":
        day = day_of_in(at, windows, earlier)
    elif kind == "out":
        double_tap = timedelta(seconds=rules["attendance.duplicate_seconds"])
        day = day_of_out(at, windows, earlier, longest, double_tap)
    else:
        day = day_now(at, windows, earlier, longest)
    return day or at.astimezone(clock.INDIA).date()


async def could_start(db: AsyncSession, employee_id: uuid.UUID, day: date, at: datetime) -> bool:
    """For a correction: the person says which day they mean, so any day that can hold the time is fine."""
    fits = [w.day for w in await _windows(db, employee_id, at) if w.holds(at)]
    return day in fits if fits else day == at.astimezone(clock.INDIA).date()
