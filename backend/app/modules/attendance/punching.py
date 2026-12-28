"""One punch, from the phone to the database.

A live punch that breaks a site rule is refused with a clear reason, so the person can fix it and try again.
A punch made offline can't be tried again, so it is stored and waits for a supervisor's decision.
"""

import asyncio
import hashlib
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock, geo
from app.core.errors import AppError, bad, conflict
from app.core.storage import get_storage
from app.modules.attendance import days
from app.modules.attendance.models import MonthLock, Punch, PunchAttempt, PunchLocation, PunchPhoto
from app.modules.attendance.schemas import AssistIn, PunchAnswer, PunchIn, PunchOut, RefusedIn
from app.modules.attendance.workday import work_day
from app.modules.audit import service as audit
from app.modules.company import settings
from app.modules.employees import service as employees
from app.modules.employees.models import Assignment, Employee
from app.modules.faces import engine
from app.modules.faces import service as faces
from app.modules.identity.access import Me, reachable
from app.modules.notify import service as notify
from app.modules.workplace.models import Site

log = logging.getLogger("app.punches")
LIVE = timedelta(minutes=2)
CLOCK_ERROR = timedelta(minutes=5)
VERY_LATE = timedelta(days=7)
MESSAGES = {
    "outside_site": "You are outside your work site. Go inside the marked area and try again.",
    "weak_gps": "Your phone isn't sure where you are. Go near a window or outside and try again.",
    "no_location": "Turn on location for this app and try again.",
    "fake_location": "A fake-location app is on. Turn it off and try again.",
    "no_site": "You have no work site today. Please ask HR.",
    "selfie_needed": "This site needs a selfie with each punch.",
    "face_not_enrolled": "Add your face photo first, then punch.",
    "face_mismatch": "The selfie doesn't match your face photo. Try again in better light.",
    "face_no_face": "We couldn't see your face. Look at the camera in good light.",
    "face_too_small": "Hold the phone closer to your face and try again.",
    "face_many_faces": "There is more than one face in the selfie. Only you should be in it.",
    "turn_needed": "Take a second selfie with your head turned to one side.",
    "not_turned": "Turn your head a little more to one side and try again.",
    "bad_photo": "This photo can't be read. Please take it again.",
    "id_reused": "This punch was already sent with other details.",
}
# These need a person's decision. Other flags are only information
REVIEW = {
    "outside_site",
    "weak_gps",
    "no_location",
    "fake_location",
    "no_site",
    "no_selfie",
    "face_mismatch",
    "face_no_face",
    "face_too_small",
    "face_many_faces",
    "face_not_enrolled",
    "turn_needed",
    "not_turned",
    "face_unapproved",
    "face_unavailable",
    "clock_wrong",
    "clock_changed",
    "very_late",
    "refused_before",
}


@dataclass
class Case:
    """What we know and decide about one punch while it is being checked."""

    live: bool
    at: datetime
    site: Site | None = None
    flags: set[str] = field(default_factory=set)
    refused: str | None = None
    distance: int | None = None
    face: faces.Match = field(default_factory=lambda: faces.Match("not_checked"))
    jpeg: bytes = b""

    def problem(self, code: str, block: bool) -> None:
        if block and self.live:
            self.refused = self.refused or code
        else:
            self.flags.add(code)


def fingerprint(data: PunchIn) -> str:
    # Not sent_at: that changes with every retry
    return hashlib.sha256(
        data.model_dump_json(exclude={"sent_at", "clock_changed", "employee_id", "offline"}).encode()
    ).hexdigest()


def when(data: PunchIn, received: datetime) -> tuple[datetime, bool, set[str]]:
    """The best time we can know. The phone may have a wrong clock, but the time between
    pressing and sending is measured on that same clock, so it can be corrected."""
    error = received - data.sent_at
    at = min(data.captured_at + error, received)
    flags = {"clock_changed"} if data.clock_changed or data.captured_at > data.sent_at else set()
    live = received - at <= LIVE and not flags and not data.offline
    if live:
        return received, True, set()
    if abs(error) > CLOCK_ERROR:
        flags.add("clock_wrong")
    if received - at > VERY_LATE:
        flags.add("very_late")
    return at, False, flags | {"offline"}


def view(
    p: Punch, decision: str | None = None, note: str | None = None, entered_by: str | None = None
) -> PunchOut:
    state = decision or ("waiting" if p.needs_review else "ok")
    return PunchOut(
        id=p.id,
        kind=p.kind,
        at=p.trusted_time,
        day=p.work_day,
        source=p.source,
        flags=p.flags,
        state=state,  # type: ignore[arg-type]
        distance_m=p.distance_m,
        face_result=p.face_result,
        entered_by=entered_by,
        reason=p.reason,
        note=note,
    )


def refusal(code: str, distance: int | None = None) -> PunchAnswer:
    return PunchAnswer(result="refused", code=code, message=MESSAGES[code], distance_m=distance)


async def _seen(db: AsyncSession, me: Me, data: PunchIn) -> PunchAnswer | None:
    """A retry gets the first answer again, also when that was a refusal. Not when the phone never got the refusal
    and told the person that a supervisor decides: that comes as `offline`, and submit() marks it."""
    old = await db.scalar(select(Punch).where(Punch.client_event_id == data.client_event_id))
    if old is not None:
        same = old.employee_id == me.id and old.payload_hash == fingerprint(data)
        return PunchAnswer(result="duplicate", punch=view(old)) if same else refusal("id_reused")
    attempt = None if data.offline else await _refused(db, me, data)
    return refusal(attempt.code, attempt.distance_m) if attempt else None


async def _refused(db: AsyncSession, me: Me, data: PunchIn) -> PunchAttempt | None:
    q = select(PunchAttempt).where(
        PunchAttempt.client_event_id == data.client_event_id, PunchAttempt.employee_id == me.id
    )
    return await db.scalar(q.limit(1))


def _place(case: Case, data: PunchIn) -> None:
    site = case.site
    if site is None:
        case.problem("no_site", True)
        return
    block = site.outside_policy == "block"
    circle = geo.Circle(site.lat, site.lng, site.radius_m, site.gps_tolerance_m, site.max_accuracy_m)
    problem, case.distance = geo.check(circle, data.lat, data.lng, data.accuracy_m)
    if data.fake_location:
        case.problem("fake_location", block)
    if problem:
        case.problem(problem, block)


async def _face(
    db: AsyncSession, me: Me, case: Case, selfie: bytes | None, turned: bytes | None, threshold: float
) -> None:
    policy = case.site.face_policy if case.site else "off"
    if policy == "off" or case.refused:
        return
    block = policy == "block"
    match = policy in ("review", "block")
    if not selfie:
        case.problem("selfie_needed" if case.live else "no_selfie", True)
        return
    known = await faces.templates(db, me.id) if match else []
    if match and not known and block and case.live:
        case.problem("face_not_enrolled", True)
        return
    await db.commit()  # give the connection back while the face is checked
    reading = await engine.read(selfie, match=match)
    case.jpeg = reading.jpeg
    if reading.problem == "bad_image":
        case.problem("bad_photo" if case.live else "no_selfie", True)
        return
    if not match:
        return
    case.face = faces.compare(reading, known, threshold)
    result = case.face.result
    if result == "unavailable":
        case.flags.add("face_unavailable")  # our fault, so never refuse for it
    elif result != "match":
        case.problem("face_not_enrolled" if result == "not_enrolled" else f"face_{result}", block)
    elif not case.face.approved:
        case.flags.add("face_unapproved")
    if result == "match" and case.site and case.site.head_turn:
        await _turn(case, reading, turned, block)


async def _turn(case: Case, front: engine.Reading, turned: bytes | None, block: bool) -> None:
    """The second selfie is only looked at. It is never stored."""
    if not turned:
        case.problem("turn_needed", block)
        return
    problem = faces.compare_turned(front, await engine.read(turned, match=True))
    if problem == "face_unavailable":
        case.flags.add(problem)
    elif problem:
        case.problem(problem, block)


async def note_refusal(db: AsyncSession, me: Me, data: RefusedIn) -> None:
    if me.device_id is None:
        raise AppError(403, "phone_only", "Punch from your registered phone.")
    work = await employees.work_on(db, me.id, await work_day(db, me.id, clock.now(), data.kind))
    db.add(PunchAttempt(**data.model_dump(), employee_id=me.id, site_id=work.site.id if work else None))
    await db.commit()


async def submit(
    db: AsyncSession, me: Me, data: PunchIn, selfie: bytes | None, turned: bytes | None = None
) -> PunchAnswer:
    if me.device_id is None:
        raise AppError(403, "phone_only", "Punch from your registered phone.")
    if data.employee_id not in (None, me.id):
        # Two people share a phone. The app keeps it until the right person signs in
        raise conflict("wrong_person", "This punch belongs to another person.")
    seen = await _seen(db, me, data)
    if seen:
        return seen
    received = clock.now()
    at, live, flags = when(data, received)
    if data.offline and (first := await _refused(db, me, data)):
        flags |= {"refused_before", first.code}  # the supervisor sees that it was refused, and why
    rules = await settings.load(db)
    day = await work_day(db, me.id, at, data.kind)
    work = await employees.work_on(db, me.id, day)
    case = Case(live=live, at=at, site=work.site if work else None, flags=flags)
    _place(case, data)
    await _face(db, me, case, selfie, turned, rules["face.match_threshold"])
    accuracy = None if data.accuracy_m is None else round(data.accuracy_m)
    if case.refused:
        db.add(
            PunchAttempt(
                client_event_id=data.client_event_id,
                employee_id=me.id,
                site_id=case.site.id if case.site else None,
                kind=data.kind,
                code=case.refused,
                distance_m=case.distance,
                accuracy_m=accuracy,
                face_score=case.face.score,
            )
        )
        await db.commit()
        return refusal(case.refused, case.distance)

    key = f"punches/{day:%Y-%m-%d}/{me.id}/{data.client_event_id}.jpg"
    if case.jpeg:
        try:
            await asyncio.wait_for(get_storage().put(key, case.jpeg, "image/jpeg"), 6)
        except Exception:
            # The face was already compared. A broken photo store must not stop people from working
            log.exception("selfie not stored")
            case.jpeg = b""
            case.flags.add("photo_lost")
            # A slow upload can still arrive later, and then nobody would know about the file
            await notify.enqueue(
                db, "file.delete", {"key": key}, f"delete:{key}", clock.now() + timedelta(hours=1)
            )
    # One lock order everywhere: the person, then the day. Two punches at once wait for each other here
    await db.execute(select(Employee.id).where(Employee.id == me.id).with_for_update())
    # Again, now that nobody else can add a punch: the day depends on the punches before this one
    day = await work_day(db, me.id, at, data.kind)
    if case.site and await db.scalar(
        select(MonthLock.id).where(MonthLock.site_id == case.site.id, MonthLock.month == day.replace(day=1))
    ):
        case.flags.add("locked_month")
    review = bool(case.flags & REVIEW) or (
        "offline" in case.flags and rules["attendance.offline_needs_review"]
    )
    new_id = await db.scalar(
        insert(Punch)
        .values(
            client_event_id=data.client_event_id,
            employee_id=me.id,
            payload_hash=fingerprint(data),
            kind=data.kind,
            work_day=day,
            phone_time=data.captured_at,
            trusted_time=at,
            received_at=received,
            site_id=case.site.id if case.site else None,
            distance_m=case.distance,
            flags=sorted(case.flags),
            needs_review=review,
            face_result=case.face.result,
            face_score=case.face.score,
            source="phone",
            device_id=me.device_id,
        )
        .on_conflict_do_nothing(index_elements=["client_event_id"])
        .returning(Punch.id)
    )
    if new_id is None:  # the same punch arrived twice at the same moment
        await db.rollback()
        return await _seen(db, me, data) or refusal("id_reused")
    if data.lat is not None and data.lng is not None:
        db.add(
            PunchLocation(
                punch_id=new_id,
                lat=data.lat,
                lng=data.lng,
                accuracy_m=accuracy,
                delete_after=clock.today() + timedelta(days=rules["privacy.location_days"]),
            )
        )
    if case.jpeg:
        db.add(
            PunchPhoto(
                punch_id=new_id,
                file_key=key,
                uploaded_at=received,
                delete_after=clock.today() + timedelta(days=rules["privacy.photo_days"]),
            )
        )
    if review and case.flags - {"face_unapproved"} and work:
        notify.notify(
            db,
            work.assignment.supervisor_id,
            "punch.review",
            f"{me.employee.name}'s punch needs a check",
            "/approvals",
            name=me.employee.name,
        )
    await db.flush()
    await days.rebuild(db, day, day, [me.id])
    await db.commit()
    punch = await db.get(Punch, new_id)
    if punch is None:
        raise RuntimeError("the punch was saved but can't be read")
    return PunchAnswer(result="stored", punch=view(punch))


async def assist(db: AsyncSession, me: Me, data: AssistIn) -> PunchAnswer:
    """A supervisor punches for somebody without a working phone. Always visible as such."""
    person = await reachable(db, me, "attendance.assist", data.employee_id, not_self=True)
    if person.status == "left":
        raise bad("left", "This person has left.")
    now = clock.now()
    await db.execute(select(Employee.id).where(Employee.id == person.id).with_for_update())
    day = await work_day(db, person.id, now, data.kind)
    work = await employees.work_on(db, person.id, day)
    if work is None:
        raise bad("no_site", "This person has no work site today.")
    digest = hashlib.sha256(data.model_dump_json().encode()).hexdigest()
    new_id: uuid.UUID | None = await db.scalar(
        insert(Punch)
        .values(
            client_event_id=data.client_event_id,
            employee_id=person.id,
            payload_hash=digest,
            kind=data.kind,
            work_day=day,
            trusted_time=now,
            received_at=now,
            site_id=work.site.id,
            source="supervisor",
            entered_by=me.id,
            reason=data.reason,
        )
        .on_conflict_do_nothing(index_elements=["client_event_id"])
        .returning(Punch.id)
    )
    if new_id is None:
        await db.rollback()
        old = await db.scalar(select(Punch).where(Punch.client_event_id == data.client_event_id))
        return (
            PunchAnswer(result="duplicate", punch=view(old))
            if old and old.payload_hash == digest
            else refusal("id_reused")
        )
    audit.record(
        db,
        me.id,
        "punch.assist",
        "employee",
        person.id,
        after={"kind": data.kind, "reason": data.reason, "day": day},
    )
    notify.notify(
        db,
        person.id,
        "punch.assisted",
        f"{me.employee.name} punched you {data.kind}",
        f"/day/{day}",
        name=me.employee.name,
        punch=data.kind,
    )
    await days.rebuild(db, day, day, [person.id])
    await db.commit()
    punch = await db.get(Punch, new_id)
    return PunchAnswer(result="stored", punch=view(punch) if punch else None)


async def supervisor_of(db: AsyncSession, employee_id: uuid.UUID) -> uuid.UUID | None:
    return await db.scalar(
        select(Assignment.supervisor_id).where(
            Assignment.employee_id == employee_id, Assignment.valid.contains(clock.today())
        )
    )
