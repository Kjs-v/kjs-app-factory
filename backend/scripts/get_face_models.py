"""Downloads the two face models and checks that they are exactly the ones we tested.

    python scripts/get_face_models.py            (into KJS_FACE_MODELS_DIR)

YuNet: MIT licence. SFace: Apache 2.0. Both from github.com/opencv/opencv_zoo."""

import hashlib
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parents[1]))
from app.core.config import get_settings

BASE = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models"
FILES = {
    "yunet.onnx": (
        "face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    "sface.onnx": (
        "face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    ),
}


def main() -> None:
    folder = get_settings().face_models_dir
    folder.mkdir(parents=True, exist_ok=True)
    for name, (path, expected) in FILES.items():
        target = folder / name
        if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
            print(f"{name}: already there")
            continue
        data = httpx.get(f"{BASE}/{path}", follow_redirects=True, timeout=120).raise_for_status().content
        if hashlib.sha256(data).hexdigest() != expected:
            sys.exit(f"{name}: wrong checksum, not saved")
        target.write_bytes(data)
        print(f"{name}: downloaded, {len(data) // 1024} KB")


if __name__ == "__main__":
    main()
