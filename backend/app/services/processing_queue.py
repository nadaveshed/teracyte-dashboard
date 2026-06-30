"""Background worker queue — runs CLAHE off the event loop after new snapshots."""

from __future__ import annotations

import asyncio
import logging

from app.models.database import SessionLocal
from app.repositories import image_repository
from app.services.image_processing import apply_clahe

logger = logging.getLogger(__name__)

_QUEUE_MAX = 200


class ImageProcessingQueue:
    """Producer/consumer queue: enqueue image_id → CLAHE in a thread pool."""

    def __init__(self) -> None:
        self._queue: asyncio.Queue[str] = asyncio.Queue(maxsize=_QUEUE_MAX)
        self._seen: set[str] = set()

    async def enqueue(self, image_id: str) -> None:
        """Queue an image for CLAHE (skipped if already pending)."""
        if image_id in self._seen:
            return
        try:
            self._queue.put_nowait(image_id)
            self._seen.add(image_id)
            logger.debug("Enqueued CLAHE for %s (queue size=%d)", image_id, self._queue.qsize())
        except asyncio.QueueFull:
            logger.warning("Processing queue full (%d), dropping %s", _QUEUE_MAX, image_id)

    async def run(self) -> None:
        """Worker loop — started once from app lifespan."""
        logger.info("ImageProcessingQueue worker started")
        while True:
            image_id = await self._queue.get()
            try:
                await asyncio.to_thread(self._process_sync, image_id)
            except Exception as exc:  # noqa: BLE001
                logger.error("CLAHE processing failed for %s: %s", image_id, exc, exc_info=True)
            finally:
                self._queue.task_done()
                self._seen.discard(image_id)

    def _process_sync(self, image_id: str) -> None:
        """Load raw image from DB, apply CLAHE, save processed result."""
        db = SessionLocal()
        try:
            record = image_repository.get_by_image_id(db, image_id)
            if not record or not record.image_data_base64:
                logger.debug("No raw image stored for %s — skipping CLAHE", image_id)
                return
            if record.processed_image_base64:
                logger.debug("CLAHE already done for %s — skipping", image_id)
                return
            processed_b64, _ = apply_clahe(record.image_data_base64)
            image_repository.save_processed(db, image_id, processed_b64)
            logger.info("CLAHE complete for %s", image_id)
        finally:
            db.close()


processing_queue = ImageProcessingQueue()
