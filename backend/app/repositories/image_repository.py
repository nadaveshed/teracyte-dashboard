from __future__ import annotations

import json
import logging

from sqlalchemy import func
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.database import ImageRecord
from app.models.schemas import HistoryEntry, HistoryPage, ImageResponse, ResultsResponse, StatsResponse

logger = logging.getLogger(__name__)


def save_image_result(
    db: Session,
    image: ImageResponse,
    results: ResultsResponse,
) -> ImageRecord | None:
    """INSERT OR IGNORE — atomic, single round-trip. Returns None if image_id already exists."""
    stmt = (
        sqlite_insert(ImageRecord)
        .values(
            image_id=image.image_id,
            timestamp=image.timestamp,
            intensity_average=results.intensity_average,
            focus_score=results.focus_score,
            classification_label=results.classification_label,
            histogram_json=json.dumps(results.histogram),
            image_data_base64=image.image_data_base64,
        )
        .on_conflict_do_nothing(index_elements=["image_id"])
    )
    try:
        result = db.execute(stmt)
        db.commit()
        if result.rowcount == 0:
            logger.debug("Duplicate insert skipped — image_id=%s", image.image_id)
            return None
        logger.debug("Saved new record — image_id=%s", image.image_id)
        return True  # type: ignore[return-value]  # caller only checks is not None
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("DB commit failed — image_id=%s error=%s", image.image_id, exc, exc_info=True)
        raise


def save_processed(db: Session, image_id: str, processed_b64: str) -> None:
    """Persist the CLAHE-processed base64 for a previously saved record."""
    try:
        updated = db.query(ImageRecord).filter(ImageRecord.image_id == image_id).update(
            {"processed_image_base64": processed_b64}
        )
        db.commit()
        if updated == 0:
            logger.warning("save_processed: no row found for image_id=%s", image_id)
        else:
            logger.debug("Processed image saved — image_id=%s", image_id)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to save processed image — image_id=%s error=%s", image_id, exc, exc_info=True)
        raise


def list_history(db: Session, limit: int = 50, offset: int = 0) -> HistoryPage:
    """Return paginated records newest-first. histogram excluded from list view to save bandwidth."""
    total: int = db.query(func.count(ImageRecord.id)).scalar() or 0
    rows = (
        db.query(
            ImageRecord.id,
            ImageRecord.image_id,
            ImageRecord.timestamp,
            ImageRecord.intensity_average,
            ImageRecord.focus_score,
            ImageRecord.classification_label,
        )
        .order_by(ImageRecord.timestamp.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    items = [
        HistoryEntry(
            id=row.id,
            image_id=row.image_id,
            timestamp=row.timestamp,
            intensity_average=row.intensity_average,
            focus_score=row.focus_score,
            classification_label=row.classification_label,
            histogram=[],  # not needed in the list view
        )
        for row in rows
    ]
    return HistoryPage(items=items, total=total, limit=limit, offset=offset)


def get_stats(db: Session) -> StatsResponse:
    """Compute aggregated statistics using SQL aggregates (O(1) memory)."""
    total: int = db.query(func.count(ImageRecord.id)).scalar() or 0
    if total == 0:
        return StatsResponse(
            total_images=0,
            average_intensity=0.0,
            average_focus_score=0.0,
            classification_counts={},
        )

    avg_intensity, avg_focus = db.query(
        func.avg(ImageRecord.intensity_average),
        func.avg(ImageRecord.focus_score),
    ).one()

    label_rows = (
        db.query(ImageRecord.classification_label, func.count(ImageRecord.id))
        .group_by(ImageRecord.classification_label)
        .all()
    )

    return StatsResponse(
        total_images=total,
        average_intensity=float(avg_intensity or 0.0),
        average_focus_score=float(avg_focus or 0.0),
        classification_counts={label: count for label, count in label_rows},
    )


def get_by_image_id(db: Session, image_id: str) -> ImageRecord | None:
    """Fetch a single record by its image_id (uses index)."""
    return db.query(ImageRecord).filter(ImageRecord.image_id == image_id).first()
