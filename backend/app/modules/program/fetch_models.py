"""Download the face models: `uv run python -m app.modules.program.fetch_models`.

YuNet (MIT) and SFace (Apache 2.0) from the OpenCV model zoo. They are not committed
because of their size. Without them face matching is reported as unavailable.
"""

import hashlib
import sys
from pathlib import Path

import httpx

from app.core.config import get_settings

BASE = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models"
MODELS = {
    "face_detection_yunet_2023mar.onnx": ("face_detection_yunet", "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
    "face_recognition_sface_2021dec.onnx": ("face_recognition_sface", "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"),
}


def main() -> None:
    folder = Path(get_settings().face_model_dir)
    folder.mkdir(parents=True, exist_ok=True)
    for name, (directory, expected) in MODELS.items():
        target = folder / name
        if not target.is_file():
            response = httpx.get(f"{BASE}/{directory}/{name}", timeout=120, follow_redirects=True)
            response.raise_for_status()
            target.write_bytes(response.content)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        if digest != expected:
            target.unlink()
            sys.exit(f"{name}: checksum mismatch ({digest})")
        print(f"{name}: ok")


if __name__ == "__main__":
    main()
