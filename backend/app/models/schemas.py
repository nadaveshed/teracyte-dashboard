"""Pydantic schemas — request validation and response serialisation for all routes."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    """expires_in (seconds) is used by the frontend to schedule proactive refresh."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    username: str
    email: Optional[str] = None


class ImageResponse(BaseModel):
    """image_data_base64 is a base64-encoded PNG."""
    image_id: str
    timestamp: datetime
    image_data_base64: str


class ResultsResponse(BaseModel):
    """histogram from TeraCyte — nominally 256 elements but occasionally shorter."""
    image_id: str
    intensity_average: float
    focus_score: float
    classification_label: str
    histogram: list[int] = Field(..., min_length=1)


class SnapshotResponse(BaseModel):
    """image + results combined. is_new=True when persisted for the first time."""
    is_new: bool
    image: ImageResponse
    results: ResultsResponse


class ProcessedImageResponse(BaseModel):
    image_id: str
    processed_image_base64: str
    processing_method: str


class HistoryEntry(BaseModel):
    """histogram is empty in list view; populated when fetching a specific entry."""
    id: int
    image_id: str
    timestamp: datetime
    intensity_average: float
    focus_score: float
    classification_label: str
    histogram: list[int]


class HistoryPage(BaseModel):
    items: list[HistoryEntry]
    total: int  # total rows in DB, not just this page
    limit: int
    offset: int


class StatsResponse(BaseModel):
    total_images: int
    average_intensity: float
    average_focus_score: float
    classification_counts: dict[str, int]  # label → count


class HistoryImageResponse(BaseModel):
    """Full PNG for a history record, fetched on demand."""
    image_id: str
    timestamp: datetime
    image_data_base64: str
