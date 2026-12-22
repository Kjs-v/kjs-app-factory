"""Finds the face in a photo and turns it into numbers that can be compared. Runs on our own server.

Models: YuNet (MIT licence) finds the face, SFace (Apache 2.0) describes it. See scripts/get_face_models.py.
It does not prove that a living person stands there: a good printed photo can pass. See docs/FACE-CHECK.md.
"""

import asyncio
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", str(40_000_000))  # before cv2: refuses "bomb" images
import cv2
import numpy as np

from app.core.config import get_settings

log = logging.getLogger("app.faces")
MODEL = "sface-2021dec"
SIDE = 640
MIN_FACE = 70  # pixels, in a picture whose long side is 640
CROWD = 0.35  # a second face this large (area) compared with the first: whose punch is it?
TIMEOUT = 15
SAME_TURNED = 0.30  # likeness of the two selfies of one punch. Lower than for the face photo: one is turned
TURN = 0.20
NARROW = 0.9
FURTHER = 0.05

cv2.setNumThreads(1)
_local = threading.local()
_pool = ThreadPoolExecutor(max_workers=get_settings().face_threads, thread_name_prefix="face")


@dataclass(frozen=True)
class Reading:
    problem: str | None  # no_face, many_faces, too_small, blurred, turned, unavailable, bad_image
    jpeg: bytes = b""
    vector: bytes = b""
    shape: tuple[float, float] | None = None  # see _shape


def _shape(face: np.ndarray) -> tuple[float, float] | None:
    """Where the nose is, measured with the eyes and the mouth as the ruler, and how wide the face looks.
    Tilting a flat print moves all points together, so the nose stays at the same place on this ruler.
    A real nose stands out: when the head turns, it moves."""
    right_eye, left_eye, nose, mouth_a, mouth_b = (
        face[4 + 2 * i : 6 + 2 * i].astype(float) for i in range(5)
    )
    middle, across = (right_eye + left_eye) / 2, left_eye - right_eye
    down = (mouth_a + mouth_b) / 2 - middle
    ruler = np.stack([across, down], axis=1)
    if abs(np.linalg.det(ruler)) < 1:
        return None
    return float(np.linalg.solve(ruler, nose - middle)[0]), float(
        np.linalg.norm(across) / np.linalg.norm(down)
    )


def head_turned(front: tuple[float, float], turned: tuple[float, float]) -> bool:
    moved, width = abs(turned[0] - front[0]), turned[1] / front[1]
    # One half-turned photo and its mirror image also move the nose, but both are turned equally far
    further = abs(turned[0]) - abs(front[0]) >= FURTHER
    return further and moved >= TURN and width > 1 - NARROW * moved


def ready() -> bool:
    folder = get_settings().face_models_dir
    return (folder / "yunet.onnx").is_file() and (folder / "sface.onnx").is_file()


def _models():
    if not hasattr(_local, "models"):
        folder = get_settings().face_models_dir
        _local.models = (
            cv2.FaceDetectorYN.create(str(folder / "yunet.onnx"), "", (SIDE, SIDE), 0.8, 0.3, 50),
            cv2.FaceRecognizerSF.create(str(folder / "sface.onnx"), ""),
        )
    return _local.models


def _open(data: bytes) -> np.ndarray | None:
    if not (data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n" or data[8:12] == b"WEBP"):
        return None
    try:
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)  # also turns it upright
    except cv2.error:
        return None
    if image is None or min(image.shape[:2]) < 100:
        return None
    scale = SIDE / max(image.shape[:2])
    return cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else image


def _jpeg(image: np.ndarray) -> bytes:
    """Written again by us, so hidden data such as the GPS position in the photo is gone."""
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()


def _read(data: bytes, match: bool, strict: bool) -> Reading:
    image = _open(data)
    if image is None:
        return Reading("bad_image")
    jpeg = _jpeg(image)
    if not match:
        return Reading(None, jpeg)
    if not ready():
        return Reading("unavailable", jpeg)
    detector, recogniser = _models()
    detector.setInputSize((image.shape[1], image.shape[0]))
    _, faces = detector.detect(image)
    if faces is None or len(faces) == 0:
        return Reading("no_face", jpeg)
    faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
    face = faces[0]
    if len(faces) > 1 and faces[1][2] * faces[1][3] > CROWD * face[2] * face[3]:
        return Reading("many_faces", jpeg)
    if min(face[2], face[3]) < MIN_FACE:
        return Reading("too_small", jpeg)
    crop = recogniser.alignCrop(image, face)
    if strict:
        if cv2.Laplacian(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var() < 25:
            return Reading("blurred", jpeg)
        right_eye, left_eye, nose = face[4], face[6], face[8]
        if left_eye <= right_eye or not 0.2 < (nose - right_eye) / (left_eye - right_eye) < 0.8:
            return Reading("turned", jpeg)
    vector = recogniser.feature(crop).flatten().astype(np.float32)
    return Reading(None, jpeg, (vector / np.linalg.norm(vector)).tobytes(), _shape(face))


async def read(data: bytes, *, match: bool, strict: bool = False) -> Reading:
    """Off the event loop, so other requests go on. A broken engine never stops the whole company from punching."""
    try:
        job = asyncio.get_running_loop().run_in_executor(_pool, _read, data, match, strict)
        return await asyncio.wait_for(job, TIMEOUT)
    except (cv2.error, TimeoutError, OSError):
        log.exception("face check failed")
        return Reading("unavailable")


def likeness(a: bytes, b: bytes) -> float:
    """1 = the same, around 0 = strangers."""
    return float(np.dot(np.frombuffer(a, np.float32), np.frombuffer(b, np.float32)))
