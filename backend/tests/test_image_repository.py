"""Unit tests for image_repository — SQLite in-memory DB."""
from __future__ import annotations

import json
from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.models.database import Base, ImageRecord
from app.models.schemas import ImageResponse, ResultsResponse
from app.repositories import image_repository


@pytest.fixture(scope="function")
def db() -> Session:
    """Provide a fresh in-memory SQLite session per test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    session = factory()
    yield session
    session.close()
    Base.metadata.drop_all(engine)


def _image(image_id: str = "img_001") -> ImageResponse:
    return ImageResponse(
        image_id=image_id,
        timestamp=datetime(2024, 1, 1, 12, 0, 0),
        image_data_base64="base64data",
    )


def _results(image_id: str = "img_001") -> ResultsResponse:
    return ResultsResponse(
        image_id=image_id,
        intensity_average=120.5,
        focus_score=0.87,
        classification_label="Healthy",
        histogram=list(range(256)),
    )


class TestSaveImageResult:
    def test_inserts_new_record(self, db):
        record = image_repository.save_image_result(db, _image(), _results())
        assert record is not None
        assert record.image_id == "img_001"
        assert record.classification_label == "Healthy"

    def test_idempotent_on_duplicate(self, db):
        image_repository.save_image_result(db, _image(), _results())
        second = image_repository.save_image_result(db, _image(), _results())
        assert second is None  # duplicate silently skipped

    def test_histogram_round_trips(self, db):
        image_repository.save_image_result(db, _image(), _results())
        row = db.query(ImageRecord).first()
        assert json.loads(row.histogram_json) == list(range(256))


class TestSaveProcessed:
    def test_stores_processed_base64(self, db):
        image_repository.save_image_result(db, _image(), _results())
        image_repository.save_processed(db, "img_001", "processed_b64_data")
        row = db.query(ImageRecord).filter_by(image_id="img_001").first()
        assert row.processed_image_base64 == "processed_b64_data"

    def test_noop_for_missing_image_id(self, db):
        # Should not raise — just logs a warning
        image_repository.save_processed(db, "nonexistent", "data")


class TestListHistory:
    def test_empty_db_returns_empty_page(self, db):
        page = image_repository.list_history(db)
        assert page.total == 0
        assert page.items == []

    def test_returns_records_newest_first(self, db):
        for i in range(3):
            img = ImageResponse(
                image_id=f"img_{i:03d}",
                timestamp=datetime(2024, 1, i + 1, 12, 0, 0),
                image_data_base64="base64data",
            )
            res = _results(f"img_{i:03d}")
            image_repository.save_image_result(db, img, res)

        page = image_repository.list_history(db)
        assert page.total == 3
        timestamps = [e.timestamp for e in page.items]
        assert timestamps == sorted(timestamps, reverse=True)

    def test_pagination(self, db):
        for i in range(5):
            img = _image(f"img_{i:03d}")
            res = _results(f"img_{i:03d}")
            image_repository.save_image_result(db, img, res)

        page1 = image_repository.list_history(db, limit=2, offset=0)
        page2 = image_repository.list_history(db, limit=2, offset=2)
        assert len(page1.items) == 2
        assert len(page2.items) == 2
        ids1 = {e.image_id for e in page1.items}
        ids2 = {e.image_id for e in page2.items}
        assert ids1.isdisjoint(ids2)


class TestGetStats:
    def test_stats_on_empty_db(self, db):
        stats = image_repository.get_stats(db)
        assert stats.total_images == 0
        assert stats.average_intensity == 0.0
        assert stats.classification_counts == {}

    def test_stats_aggregates_correctly(self, db):
        data = [
            ("img_000", "Healthy", 10.0),
            ("img_001", "Healthy", 20.0),
            ("img_002", "Unhealthy", 30.0),
        ]
        for image_id, label, intensity in data:
            img = _image(image_id)
            res = ResultsResponse(
                image_id=image_id,
                intensity_average=intensity,
                focus_score=0.5,
                classification_label=label,
                histogram=list(range(256)),
            )
            image_repository.save_image_result(db, img, res)

        stats = image_repository.get_stats(db)
        assert stats.total_images == 3
        assert abs(stats.average_intensity - 20.0) < 0.01
        assert stats.classification_counts["Healthy"] == 2
        assert stats.classification_counts["Unhealthy"] == 1
