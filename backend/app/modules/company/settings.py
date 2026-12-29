"""Company rules. Each has a default, limits and a start date, so old days keep the old rule.

New rule: add one line to RULES. The web settings page shows it by itself.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Any

from pydantic import Field, StrictBool, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import bad, not_found
from app.modules.audit import service as audit
from app.modules.company.models import Setting


@dataclass(frozen=True)
class Rule:
    type: Any
    default: Any
    label: str
    help: str


def whole(low: int, high: int) -> Any:
    return Annotated[int, Field(strict=True, ge=low, le=high)]


RULES: dict[str, Rule] = {
    "company.name": Rule(
        Annotated[str, Field(strict=True, min_length=1, max_length=60)],
        "KJS People",
        "Company name",
        "Shown at the top of the app and in emails.",
    ),
    "attendance.starts_on": Rule(
        date,
        date(2020, 1, 1),
        "Attendance counts from",
        "Days before this date stay empty, so nobody is marked absent before the app was in use.",
    ),
    "attendance.duplicate_seconds": Rule(
        whole(0, 600),
        60,
        "Double-tap time (seconds)",
        "Two punches of the same kind this close together count as one.",
    ),
    "attendance.max_shift_hours": Rule(
        whole(8, 24),
        20,
        "Longest shift (hours)",
        "Shift and overtime together. A longer time between in and out becomes 'punch missing'.",
    ),
    "attendance.day_opens_hours_before": Rule(
        whole(1, 10),
        5,
        "Early punch-in (hours before the shift)",
        "A punch this long before the shift still belongs to that shift's day.",
    ),
    "attendance.show_late": Rule(
        StrictBool, False, "Show late minutes", "Information only. It never changes the day's status."
    ),
    "attendance.late_after_minutes": Rule(
        whole(0, 120), 10, "Late after (minutes)", "Used only when late minutes are shown."
    ),
    "attendance.correction_days": Rule(
        whole(1, 62), 31, "Correction limit (days)", "How far back a person can ask for a correction."
    ),
    "attendance.offline_needs_review": Rule(
        StrictBool,
        True,
        "Check offline punches",
        "A punch sent later than it was made waits for a supervisor's yes. The time and place come only from the phone.",
    ),
    "leave.past_days": Rule(
        whole(0, 62),
        31,
        "Leave for past days (days back)",
        "For example sick leave that is asked for afterwards.",
    ),
    "leave.ahead_days": Rule(
        whole(30, 366), 366, "Leave in advance (days ahead)", "How early a person can ask for leave."
    ),
    "face.match_threshold": Rule(
        Annotated[float, Field(ge=0.30, le=0.80)],
        0.40,
        "Face match strictness",
        "Higher is stricter. Test with your own staff photos before changing it.",
    ),
    "privacy.photo_days": Rule(whole(7, 365), 90, "Keep selfies (days)", "Deleted automatically afterwards."),
    "privacy.location_days": Rule(
        whole(7, 730), 180, "Keep exact locations (days)", "Deleted automatically afterwards."
    ),
}


async def load(db: AsyncSession, day: date | None = None) -> dict[str, Any]:
    """All rules as they are on a date. A saved value that no longer fits is ignored, so the default stays in force."""
    q = (
        select(Setting.key, Setting.value)
        .where(Setting.from_date <= (day or clock.today()))
        .ext(distinct_on(Setting.key))
        .order_by(Setting.key, Setting.from_date.desc())
    )
    values = {key: rule.default for key, rule in RULES.items()}
    for key, value in (await db.execute(q)).all():
        if key in RULES:
            try:
                values[key] = TypeAdapter(RULES[key].type).validate_python(value)
            except ValidationError:
                continue
    return values


async def change(db: AsyncSession, actor_id: uuid.UUID, key: str, value: Any, from_date: date) -> None:
    rule = RULES.get(key)
    if rule is None:
        raise not_found("Setting")
    if from_date < clock.today():
        raise bad("past_date", "A rule can only change from today or later. Old days keep the old rule.")
    try:
        clean = TypeAdapter(rule.type).validate_python(value)
    except ValidationError as e:
        raise bad("bad_value", f"{rule.label}: {e.errors()[0]['msg']}") from None
    clean = TypeAdapter(rule.type).dump_python(clean, mode="json")
    before = (await load(db, from_date))[key]
    row = {"key": key, "from_date": from_date, "value": clean, "changed_by": actor_id}
    await db.execute(
        insert(Setting)
        .values(**row)
        .on_conflict_do_update(
            index_elements=["key", "from_date"], set_={"value": clean, "changed_by": actor_id}
        )
    )
    audit.record(
        db,
        actor_id,
        "setting.change",
        "setting",
        key,
        {"value": before},
        {"value": clean, "from_date": from_date},
    )
    await db.commit()
