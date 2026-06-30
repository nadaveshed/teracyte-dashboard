"""OpenCV CLAHE — decode PNG, enhance contrast, re-encode to base64."""

from __future__ import annotations

import base64
import logging
import time

import cv2
import numpy as np

logger = logging.getLogger(__name__)


def apply_clahe(image_base64: str) -> tuple[str, str]:
    """Run CLAHE on a base64 PNG; return (processed_base64, "clahe")."""
    t0 = time.perf_counter()

    try:
        raw = base64.b64decode(image_base64)
    except Exception as exc:
        logger.error("Base64 decode failed — %s", exc)
        raise ValueError(f"Invalid base64 image data: {exc}") from exc

    arr = np.frombuffer(raw, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)

    if image is None:
        logger.error(
            "OpenCV imdecode returned None — image bytes may be corrupt "
            "(raw_bytes=%d)", len(raw),
        )
        raise ValueError("Unable to decode image bytes — possibly corrupt PNG data")

    h, w = image.shape
    logger.debug("CLAHE input — shape=%dx%d raw_bytes=%d", w, h, len(raw))

    try:
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        processed = clahe.apply(image)
    except cv2.error as exc:
        logger.error("OpenCV CLAHE failed — %s", exc, exc_info=True)
        raise ValueError(f"CLAHE processing error: {exc}") from exc

    ok, buffer = cv2.imencode(".png", processed)
    if not ok:
        logger.error("OpenCV imencode failed after CLAHE")
        raise ValueError("Failed to encode processed image as PNG")

    encoded = base64.b64encode(buffer.tobytes()).decode("ascii")
    elapsed_ms = (time.perf_counter() - t0) * 1000
    logger.debug(
        "CLAHE complete — shape=%dx%d input_bytes=%d output_bytes=%d elapsed=%.1fms",
        w, h, len(raw), len(buffer), elapsed_ms,
    )

    return encoded, "clahe"
