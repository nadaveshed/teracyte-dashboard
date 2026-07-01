"""Local stand-in for the hosted TeraCyte assignment API.

Use when the Cloud Run assignment server is offline:

    cd backend
    .venv\\Scripts\\python mock_teracyte_server.py

Then set TERACYTE_BASE_URL=http://127.0.0.1:9000 in .env and restart the dashboard backend.
"""

from __future__ import annotations

import base64
import math
import time
from datetime import datetime, timezone
from typing import Optional

import numpy as np
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

# 64×64 grayscale PNG — enough for CLAHE / dashboard display.
_y, _x = np.indices((64, 64))
_GRAY = (128 + 40 * np.sin(_x / 8) * np.cos(_y / 8)).astype(np.uint8)
_PNG_B64 = base64.b64encode(__import__("cv2").imencode(".png", _GRAY)[1].tobytes()).decode()

app = FastAPI(title="TeraCyte Mock API", version="1.0.0")

# Rotates every ~8s so /api/snapshot picks up "new" images while polling.
def _tick() -> int:
    return int(time.time()) // 8


class LoginRequest(BaseModel):
    username: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


def _require_bearer(authorization: Optional[str]) -> None:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    if not authorization[7:].strip():
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")


def _extract_bearer(authorization: Optional[str]) -> str:
    _require_bearer(authorization)
    return authorization[7:].strip()  # type: ignore[union-attr]


def _current_image_id() -> str:
    return f"img_mock_{_tick()}"


def _histogram(intensity: float) -> list[int]:
    bins = np.zeros(256, dtype=int)
    peak = int(max(0, min(255, intensity)))
    for i in range(256):
        bins[i] = int(800 * math.exp(-((i - peak) ** 2) / 900)) + 5
    return bins.tolist()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "mock": True}


@app.post("/api/auth/login")
def login(payload: LoginRequest) -> dict:
    if not payload.username or not payload.password:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return {
        "access_token": f"mock-access-{payload.username}",
        "refresh_token": f"mock-refresh-{payload.username}",
        "token_type": "bearer",
        "expires_in": 3600,
    }


@app.post("/api/auth/refresh")
def refresh(payload: RefreshRequest) -> dict:
    if not payload.refresh_token.startswith("mock-refresh-"):
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    user = payload.refresh_token.removeprefix("mock-refresh-")
    return {
        "access_token": f"mock-access-{user}",
        "refresh_token": payload.refresh_token,
        "token_type": "bearer",
        "expires_in": 3600,
    }


@app.get("/api/auth/me")
def me(authorization: Optional[str] = Header(default=None)) -> dict:
    token = _extract_bearer(authorization)
    user = token.removeprefix("mock-access-")
    return {"username": user or "mock-user", "email": f"{user or 'mock'}@example.com"}


@app.get("/api/image")
def image(authorization: Optional[str] = Header(default=None)) -> dict:
    _require_bearer(authorization)
    return {
        "image_id": _current_image_id(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "image_data_base64": _PNG_B64,
    }


@app.get("/api/results")
def results(authorization: Optional[str] = Header(default=None)) -> dict:
    _require_bearer(authorization)
    tick = _tick()
    intensity = 120.0 + (tick % 10) * 3.5
    return {
        "image_id": _current_image_id(),
        "intensity_average": intensity,
        "focus_score": 0.72 + (tick % 5) * 0.02,
        "classification_label": ["healthy", "stressed", "apoptotic"][tick % 3],
        "histogram": _histogram(intensity),
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("mock_teracyte_server:app", host="127.0.0.1", port=9000, reload=False)
