"""Leave sums: data in, result out. No database and no clock, so they are easy to test."""

from collections.abc import Iterable
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

HALF = Decimal("0.5")
JOINED_BY = 15  # whoever starts by this day of the month gets that month


def halves(value: Decimal) -> Decimal:
    """To the nearest half day."""
    return (value * 2).quantize(Decimal(1), ROUND_HALF_UP) / 2


def periods(every: str, start: date, today: date) -> list[date]:
    """First day of each month or year from `start` until today."""
    step = 12 if every == "year" else 1
    n = start.year * 12 if every == "year" else start.year * 12 + start.month - 1
    last = today.year * 12 + today.month - 1
    return [date(m // 12, m % 12 + 1, 1) for m in range(n, last + 1, step)]


def credit(every: str, days: Decimal, period: date, start: date) -> Decimal:
    """Days for one period. `start`: joining date, or the day automatic credits began, whichever is later."""
    first = start.year * 12 + start.month - 1 + (1 if start.day > JOINED_BY else 0)
    here = period.year * 12 + period.month - 1
    if every == "month":
        return days if first <= here else Decimal(0)
    months = 12 - max(0, first - here)
    return halves(days * months / 12) if months > 0 else Decimal(0)


def spread(parts: Iterable[tuple[date, Decimal]], paid: Decimal) -> dict[date, Decimal]:
    """The first days are the paid ones."""
    out = {}
    for day, part in sorted(parts):
        out[day] = min(part, max(paid, Decimal(0)))
        paid -= out[day]
    return out
