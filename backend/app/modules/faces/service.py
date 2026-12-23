"""Enrolling a face, approving it, comparing with it and forgetting it."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from cryptography.fernet import InvalidToken
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import bad, conflict, not_found
from app.core.paging import Page, decode, encode
from app.core.security import decrypt, encrypt
from app.core.storage import get_storage
from app.modules.audit import service as audit
from app.modules.employees.models import Assignment, Employee
from app.modules.faces import engine
from app.modules.faces.models import FaceEnrolment
from app.modules.faces.schemas import FaceOut
from app.modules.identity.access import Me, reachable
from app.modules.notify import service as notify

HELP = {
    "no_face": "We couldn't see a face. Look at the camera in good light.",
    "many_faces": "There is more than one face in the photo. Only you should be in it.",
    "too_small": "Hold the phone closer to your face.",
    "blurred": "The photo is blurred. Hold the phone still.",
    "turned": "Look straight at the camera.",
    "bad_image": "This photo can't be read. Please take it again.",
    "unavailable": "The face check is not working right now. Please try again later.",
}


async def _of(db: AsyncSession, employee_id: uuid.UUID, *states: str) -> list[FaceEnrolment]:
    q = select(FaceEnrolment).where(FaceEnrolment.employee_id == employee_id, FaceEnrolment.state.in_(states))
    return list((await db.scalars(q.order_by(FaceEnrolment.state))).all())  # approved before pending


async def state_of(db: AsyncSession, employee_id: uuid.UUID) -> str:
    rows = await _of(db, employee_id, "pending", "approved")
    return rows[0].state if rows else "none"


def _drop(row: FaceEnrolment, state: str) -> str | None:
    """Stop using a face: the template goes at once. Returns the photo to delete."""
    key = row.photo_key
    row.state, row.template, row.photo_key = state, None, None
    return key


async def _delete_photos(db: AsyncSession, keys: list[str | None]) -> None:
    """Through the outbox, saved together with the change: if the store is down, it is tried again."""
    for key in keys:
        if key:
            await notify.enqueue(db, "file.delete", {"key": key}, f"delete:{key}")


async def enrol(db: AsyncSession, me: Me, photo: bytes, consent: bool) -> None:
    if not consent:
        raise bad("consent_needed", "We need your permission before we can use your face for attendance.")
    reading = await engine.read(photo, match=True, strict=True)
    if reading.problem:
        raise bad(f"face_{reading.problem}", HELP[reading.problem])
    id_ = uuid.uuid4()
    key = f"faces/{me.id}/{id_}.jpg"
    await get_storage().put(key, reading.jpeg, "image/jpeg")
    await db.execute(select(Employee.id).where(Employee.id == me.id).with_for_update())
    old = [_drop(row, "removed") for row in await _of(db, me.id, "pending")]
    await _delete_photos(db, old)
    await db.flush()
    db.add(
        FaceEnrolment(
            id=id_,
            employee_id=me.id,
            template=encrypt(reading.vector),
            model=engine.MODEL,
            photo_key=key,
            consent_at=clock.now(),
        )
    )
    boss = await db.scalar(
        select(Assignment.supervisor_id).where(
            Assignment.employee_id == me.id, Assignment.valid.contains(clock.today())
        )
    )
    notify.notify(
        db,
        boss,
        "face.new",
        f"{me.employee.name} added a face photo. Please check it",
        "/approvals",
        name=me.employee.name,
    )
    audit.record(db, me.id, "face.enrol", "employee", me.id)
    try:
        await db.commit()
    except Exception:
        await get_storage().delete(key)  # nothing refers to it
        raise


@dataclass(frozen=True)
class Match:
    result: str  # match, mismatch, no_face, many_faces, too_small, not_enrolled, unavailable
    score: float | None = None
    approved: bool = False


async def templates(db: AsyncSession, employee_id: uuid.UUID) -> list[tuple[bytes, bool]]:
    """The approved face, or the waiting one when nothing is approved yet."""
    rows = [
        r for r in await _of(db, employee_id, "pending", "approved") if r.template and r.model == engine.MODEL
    ]
    out = []
    for row in rows[:1]:
        try:
            out.append((decrypt(row.template or b""), row.state == "approved"))
        except InvalidToken:  # the data key was changed: the person has to enrol again
            continue
    return out


def compare(reading: engine.Reading, known: list[tuple[bytes, bool]], threshold: float) -> Match:
    if reading.problem in ("many_faces", "too_small", "unavailable"):
        return Match(reading.problem)
    if reading.problem:
        return Match("no_face")
    if not known:
        return Match("not_enrolled")
    template, approved = known[0]
    score = engine.likeness(reading.vector, template)
    return Match("match" if score >= threshold else "mismatch", round(score, 4), approved)


def compare_turned(front: engine.Reading, turned: engine.Reading) -> str | None:
    """Is the second selfie the same living head, turned? Empty = yes. See docs/FACE-CHECK.md."""
    if turned.problem == "unavailable" or front.shape is None:
        return "face_unavailable"
    if turned.problem or turned.shape is None:
        return "turn_needed"
    if engine.likeness(front.vector, turned.vector) < engine.SAME_TURNED:
        return "face_mismatch"
    return None if engine.head_turned(front.shape, turned.shape) else "not_turned"


async def waiting(db: AsyncSession, me: Me, cursor: str | None, limit: int) -> Page[FaceOut]:
    q = (
        select(FaceEnrolment, Employee)
        .join(Employee, Employee.id == FaceEnrolment.employee_id)
        .where(
            FaceEnrolment.state == "pending",
            me.reach("faces.review", FaceEnrolment.employee_id),
            FaceEnrolment.employee_id != me.id,
        )
    )
    if cursor:
        at, id_ = decode(cursor, datetime.fromisoformat, uuid.UUID)
        q = q.where(func.row(FaceEnrolment.created_at, FaceEnrolment.id) > func.row(at, id_))
    rows = (await db.execute(q.order_by(FaceEnrolment.created_at, FaceEnrolment.id).limit(limit + 1))).all()
    items = [
        FaceOut(
            id=f.id, employee_id=e.id, employee_code=e.employee_code, name=e.name, created_at=f.created_at
        )
        for f, e in rows[:limit]
    ]
    return Page(
        items=items,
        next_cursor=encode(items[-1].created_at.isoformat(), items[-1].id) if len(rows) > limit else None,
    )


async def _load(db: AsyncSession, me: Me, face_id: uuid.UUID) -> tuple[FaceEnrolment, Employee]:
    owner = await db.scalar(select(FaceEnrolment.employee_id).where(FaceEnrolment.id == face_id))
    if owner is None:
        raise not_found("Face photo")
    person = await reachable(db, me, "faces.review", owner, not_self=True)
    await db.execute(
        select(Employee.id).where(Employee.id == owner).with_for_update()
    )  # the usual lock order
    row = await db.get(FaceEnrolment, face_id, with_for_update=True, populate_existing=True)
    if row is None:
        raise not_found("Face photo")
    return row, person


async def photo(db: AsyncSession, me: Me, face_id: uuid.UUID) -> bytes:
    row, person = await _load(db, me, face_id)
    data = await get_storage().get(row.photo_key) if row.photo_key else None
    if data is None:
        raise not_found("Photo")
    audit.record(db, me.id, "face.photo_view", "employee", person.id)
    await db.commit()
    return data


async def decide(db: AsyncSession, me: Me, face_id: uuid.UUID, approve: bool, note: str) -> None:
    from app.modules.attendance import reviews

    row, person = await _load(db, me, face_id)
    if row.state != "pending":
        raise conflict("already_decided", "Somebody has already decided on this photo.")
    if not approve and len(note.strip()) < 3:
        raise bad("reason_needed", "Please say why, so the person knows what to change.")
    old: list[str | None] = []
    if approve:
        old = [_drop(r, "removed") for r in await _of(db, person.id, "approved")]
        await db.flush()
        row.state = "approved"
    row.decided_by, row.decided_at, row.note = me.id, clock.now(), note.strip() or None
    if not approve:
        old = [_drop(row, "rejected")]
    await db.flush()
    if approve:
        await reviews.face_was_approved(db, me, person.id)
    notify.notify(
        db,
        person.id,
        "face.decided",
        "Your face photo was approved"
        if approve
        else "Your face photo was not accepted. Please take a new one",
        "/face",
        result="approved" if approve else "rejected",
    )
    audit.record(db, me.id, "face.approve" if approve else "face.reject", "employee", person.id)
    await _delete_photos(db, old)
    await db.commit()


async def forget(db: AsyncSession, employee_id: uuid.UUID) -> None:
    """Used when someone leaves. The caller commits; the photos go through the outbox so they can't be forgotten."""
    for row in await _of(db, employee_id, "pending", "approved"):
        await _delete_photos(db, [_drop(row, "removed")])


async def withdraw(db: AsyncSession, me: Me) -> None:
    await db.execute(select(Employee.id).where(Employee.id == me.id).with_for_update())
    await forget(db, me.id)
    audit.record(db, me.id, "face.withdraw", "employee", me.id)
    await db.commit()
