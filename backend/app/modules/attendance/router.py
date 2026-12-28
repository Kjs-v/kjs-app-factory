import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock, limits
from app.core.db import get_db
from app.core.errors import bad
from app.core.paging import MAX, Page
from app.modules.attendance import punching, reviews, views
from app.modules.attendance.schemas import (
    AssistIn,
    AttemptOut,
    CorrectionIn,
    CorrectionOut,
    DayDetail,
    DecisionIn,
    MonthLockIn,
    MonthOut,
    PersonDay,
    PunchAnswer,
    PunchIn,
    RefusedIn,
    ReviewItem,
    SiteMonth,
    Summary,
)
from app.modules.attendance.workday import work_day
from app.modules.faces.router import read_photo
from app.modules.identity.access import Me, current, reachable, require

router = APIRouter(tags=["attendance"])
Db = Annotated[AsyncSession, Depends(get_db)]
Anyone = Annotated[Me, Depends(current)]
Viewer = Annotated[Me, Depends(require("attendance.view"))]
Reviewer = Annotated[Me, Depends(require("punches.review"))]
Limit = Annotated[int, Query(ge=1, le=MAX)]
Search = Annotated[str, Query(max_length=60)]
States = Annotated[
    str,
    Query(
        pattern="^(not_in|inside|working|present|half_day|absent|holiday|weekly_off|on_leave|half_leave|punch_missing|needs_review)?$"
    ),
]


@router.post("/punches")
async def punch(
    data: Annotated[str, Form(max_length=2000)],
    me: Anyone,
    db: Db,
    selfie: UploadFile | None = None,
    turned: UploadFile | None = None,
) -> PunchAnswer:
    """`data` is a PunchIn as JSON. The selfie travels with it, because the match decides whether the punch is allowed.
    `turned` is a second selfie with the head turned, for sites that ask for it."""
    try:
        body = PunchIn.model_validate_json(data)
    except ValidationError as e:
        raise bad(
            "invalid_input",
            "Some fields are not right.",
            [{"field": str(x["loc"][0]) if x["loc"] else "data", "problem": x["msg"]} for x in e.errors()],
        ) from None
    await limits.hit("punch", str(me.id), 200, 600)
    photos = [await read_photo(p) if p else None for p in (selfie, turned)]
    return await punching.submit(db, me, body, *photos)


@router.post("/punches/refused", status_code=204)
async def note_refused(body: RefusedIn, me: Anyone, db: Db) -> None:
    await limits.hit("punch-refused", str(me.id), 30, 600)
    await punching.note_refusal(db, me, body)


@router.post("/punches/assisted")
async def assisted(
    body: AssistIn, me: Annotated[Me, Depends(require("attendance.assist"))], db: Db
) -> PunchAnswer:
    return await punching.assist(db, me, body)


@router.get("/punches/waiting")
async def waiting(me: Reviewer, db: Db, cursor: str | None = None, limit: Limit = 30) -> Page[ReviewItem]:
    return await views.waiting_punches(db, me, cursor, limit)


@router.get("/punches/refused")
async def refused(
    me: Viewer,
    db: Db,
    day: date | None = None,
    site_id: uuid.UUID | None = None,
    cursor: str | None = None,
    limit: Limit = 50,
) -> Page[AttemptOut]:
    return await views.attempts(db, me, day or clock.today(), site_id, cursor, limit)


@router.get("/punches/{punch_id}/photo", response_class=Response)
async def punch_photo(punch_id: uuid.UUID, me: Reviewer, db: Db) -> Response:
    return Response(await reviews.photo(db, me, punch_id), media_type="image/jpeg")


@router.post("/punches/{punch_id}/decision", status_code=204)
async def decide_punch(punch_id: uuid.UUID, body: DecisionIn, me: Reviewer, db: Db) -> None:
    await reviews.decide_punch(db, me, punch_id, body)


@router.get("/attendance/me")
async def my_month(me: Anyone, db: Db, month: str) -> MonthOut:
    return await views.month(db, me.id, reviews.month_of(month))


@router.get("/attendance/me/now")
async def my_shift(me: Anyone, db: Db) -> DayDetail:
    """The day that is running now. At 2 in the night that is still yesterday for a night shift."""
    return await views.day(db, me.id, await work_day(db, me.id, clock.now()), own=True)


@router.get("/attendance/me/{day}")
async def my_day(day: date, me: Anyone, db: Db) -> DayDetail:
    return await views.day(db, me.id, day, own=True)


@router.get("/attendance/summary")
async def summary(me: Viewer, db: Db, day: date | None = None, site_id: uuid.UUID | None = None) -> Summary:
    return await views.summary(db, me, day or clock.today(), site_id)


@router.get("/attendance/people")
async def people(
    me: Viewer,
    db: Db,
    day: date | None = None,
    site_id: uuid.UUID | None = None,
    status: States = "",
    search: Search = "",
    cursor: str | None = None,
    limit: Limit = 50,
) -> Page[PersonDay]:
    return await views.people(
        db,
        me,
        day or clock.today(),
        site_id=site_id,
        status=status,
        search=search,
        cursor=cursor,
        limit=limit,
    )


@router.get("/attendance/people/{employee_id}")
async def person_month(employee_id: uuid.UUID, me: Viewer, db: Db, month: str) -> MonthOut:
    person = await reachable(db, me, "attendance.view", employee_id)
    return await views.month(db, person.id, reviews.month_of(month))


@router.get("/attendance/people/{employee_id}/{day}")
async def person_day(employee_id: uuid.UUID, day: date, me: Viewer, db: Db) -> DayDetail:
    person = await reachable(db, me, "attendance.view", employee_id)
    return await views.day(db, person.id, day, own=False)


@router.post("/corrections", status_code=201)
async def ask(body: CorrectionIn, me: Anyone, db: Db) -> dict[str, uuid.UUID]:
    return {"id": await reviews.ask_correction(db, me, body)}


@router.get("/corrections/mine")
async def my_corrections(
    me: Anyone, db: Db, cursor: str | None = None, limit: Limit = 30
) -> Page[CorrectionOut]:
    return await views.corrections(db, me, True, cursor, limit)


@router.get("/corrections/waiting")
async def waiting_corrections(
    me: Annotated[Me, Depends(require("corrections.decide"))],
    db: Db,
    cursor: str | None = None,
    limit: Limit = 30,
) -> Page[CorrectionOut]:
    return await views.corrections(db, me, False, cursor, limit)


@router.post("/corrections/{correction_id}/decision", status_code=204)
async def decide_correction(
    correction_id: uuid.UUID,
    body: DecisionIn,
    me: Annotated[Me, Depends(require("corrections.decide"))],
    db: Db,
) -> None:
    await reviews.decide_correction(db, me, correction_id, body)


@router.post("/corrections/{correction_id}/cancel", status_code=204)
async def cancel_correction(correction_id: uuid.UUID, me: Anyone, db: Db) -> None:
    await reviews.cancel_correction(db, me, correction_id)


@router.get("/months/{month}")
async def months(month: str, _: Annotated[Me, Depends(require("months.lock"))], db: Db) -> list[SiteMonth]:
    return await views.months(db, reviews.month_of(month))


@router.post("/months", status_code=204)
async def lock_month(body: MonthLockIn, me: Annotated[Me, Depends(require("months.lock"))], db: Db) -> None:
    await reviews.set_lock(db, me, body)
