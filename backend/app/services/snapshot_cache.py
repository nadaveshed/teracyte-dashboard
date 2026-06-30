"""In-memory TTL cache for the latest image + results snapshot."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

from app.models.schemas import ImageResponse, ResultsResponse

logger = logging.getLogger(__name__)

# Slightly under the 5s poll interval — coalesces concurrent tab polls.
_TTL = timedelta(seconds=4)


@dataclass
class CachedSnapshot:
    """One cached upstream fetch (image + results + metadata)."""

    image: ImageResponse
    results: ResultsResponse
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    persisted: bool = False

    def is_fresh(self) -> bool:
        """True while the entry is still within the TTL window."""
        return datetime.now(timezone.utc) - self.fetched_at < _TTL


class SnapshotCache:
    """TTL cache with an asyncio lock for stampede-safe misses."""

    def __init__(self) -> None:
        self._snapshot: Optional[CachedSnapshot] = None
        self._lock = asyncio.Lock()

    def get_if_fresh(self) -> Optional[CachedSnapshot]:
        """Return the cached snapshot or None if missing / expired."""
        s = self._snapshot
        return s if s and s.is_fresh() else None

    def set(self, image: ImageResponse, results: ResultsResponse) -> CachedSnapshot:
        """Store a new snapshot and reset the TTL clock."""
        self._snapshot = CachedSnapshot(image=image, results=results)
        logger.debug("SnapshotCache updated — image_id=%s", image.image_id)
        return self._snapshot

    def invalidate(self) -> None:
        """Clear the cache (e.g. after logout or manual refresh)."""
        self._snapshot = None

    @property
    def lock(self) -> asyncio.Lock:
        """Lock used by data_controller for double-checked fetching."""
        return self._lock


snapshot_cache = SnapshotCache()
