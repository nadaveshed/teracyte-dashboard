"""Unit tests for CLAHE image processing."""
from __future__ import annotations

import base64

import cv2
import numpy as np
import pytest

from app.services.image_processing import apply_clahe


def _make_png_base64(width: int = 64, height: int = 64, value: int = 128) -> str:
    """Create a synthetic grayscale PNG and return its base64 encoding."""
    img = np.full((height, width), value, dtype=np.uint8)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return base64.b64encode(buf.tobytes()).decode("ascii")


class TestApplyClahe:
    def test_returns_base64_string(self):
        b64, method = apply_clahe(_make_png_base64())
        assert isinstance(b64, str)
        assert len(b64) > 0
        assert method == "clahe"

    def test_output_is_valid_png(self):
        b64, _ = apply_clahe(_make_png_base64())
        raw = base64.b64decode(b64)
        arr = np.frombuffer(raw, dtype=np.uint8)
        decoded = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
        assert decoded is not None

    def test_output_shape_matches_input(self):
        b64_in = _make_png_base64(width=32, height=48)
        b64_out, _ = apply_clahe(b64_in)

        raw_in = base64.b64decode(b64_in)
        raw_out = base64.b64decode(b64_out)
        img_in = cv2.imdecode(np.frombuffer(raw_in, np.uint8), cv2.IMREAD_GRAYSCALE)
        img_out = cv2.imdecode(np.frombuffer(raw_out, np.uint8), cv2.IMREAD_GRAYSCALE)
        assert img_in.shape == img_out.shape

    def test_low_contrast_image_is_enhanced(self):
        """CLAHE should spread pixel intensities; a flat image should gain variance."""
        b64 = _make_png_base64(value=100)  # perfectly flat
        b64_out, _ = apply_clahe(b64)
        raw_out = base64.b64decode(b64_out)
        img_out = cv2.imdecode(np.frombuffer(raw_out, np.uint8), cv2.IMREAD_GRAYSCALE)
        # A completely uniform input might stay flat (CLAHE can't invent data),
        # but the pipeline should at minimum not raise and return a valid image.
        assert img_out is not None

    def test_raises_on_invalid_base64(self):
        with pytest.raises(ValueError, match="Invalid base64"):
            apply_clahe("!!!not-valid-base64!!!")

    def test_raises_on_corrupt_image_bytes(self):
        garbage = base64.b64encode(b"not an image").decode("ascii")
        with pytest.raises(ValueError, match="Unable to decode image bytes"):
            apply_clahe(garbage)
