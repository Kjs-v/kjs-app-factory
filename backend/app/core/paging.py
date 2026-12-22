"""Cursor paging: never 'return everything'."""

import base64
import json
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from app.core.errors import bad

MAX = 100


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None


def encode(*values: Any) -> str:
    return base64.urlsafe_b64encode(json.dumps([str(v) for v in values]).encode()).decode()


def decode(cursor: str, *casts: Callable[[str], Any]) -> list[Any]:
    try:
        values = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        return [cast(v) for cast, v in zip(casts, values, strict=True)]
    except (ValueError, TypeError):
        raise bad("bad_cursor", "This page link is not valid. Start from the first page.") from None
