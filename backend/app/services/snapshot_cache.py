from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

from app.models.schemas import ImageResponse, ResultsResponse

logger = logging.getLogger(__name__)

# Slightly under the 5s poll interval — coalesces concurrent browser-tab polls.
_TTL = timedelta(seconds=4)


@dataclass
class CachedSnapshot:
    image: ImageResponse
    results: ResultsResponse
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    persisted: bool = False  # True once written to the DB for this cache entry

    def is_fresh(self) -> bool:
        return datetime.now(timezone.utc) - self.fetched_at < _TTL


class SnapshotCache:
    """In-process TTL cache with double-checked locking to prevent cache stampede."""

    def __init__(self) -> None:
        self._snapshot: Optional[CachedSnapshot] = None
        self._lock = asyncio.Lock()

    def get_if_fresh(self) -> Optional[CachedSnapshot]:
        s = self._snapshot
        return s if s and s.is_fresh() else None

    def set(self, image: ImageResponse, results: ResultsResponse) -> CachedSnapshot:
        self._snapshot = CachedSnapshot(image=image, results=results)
        logger.debug("SnapshotCache updated — image_id=%s", image.image_id)
        return self._snapshot

    def invalidate(self) -> None:
        self._snapshot = None

    @property
    def lock(self) -> asyncio.Lock:
        return self._lock


snapshot_cache = SnapshotCache()
