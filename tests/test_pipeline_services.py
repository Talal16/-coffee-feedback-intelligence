from datetime import timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cfi.db.base import Base
from cfi.db.models import Feedback
from cfi.services.analysis import analyze_validated_feedback
from cfi.services.collection import collect_feedback_batch
from cfi.services.quality import validate_pending_feedback


def make_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_collection_quality_analysis_are_separate():
    db = make_db()
    run, accepted, failed = collect_feedback_batch(
        db, "tenant-a", "qr",
        [{"rating": 1, "text": "slow service", "external_id": "x"}], True,
    )
    assert accepted == 1 and failed == 0
    assert run.manifest["analysis_status"] == "pending"
    assert db.query(Feedback).first().quality_status == "pending"
    quality = validate_pending_feedback(db, "tenant-a")
    assert quality["accepted_count"] == 1
    result = analyze_validated_feedback(db, "tenant-a")
    assert result["records_covered"] == 1


def test_collection_requires_verified_permissions():
    db = make_db()
    with pytest.raises(PermissionError):
        collect_feedback_batch(db, "tenant-b", "csv", [{"text": "hello"}], False)


def test_tenant_scoped_analysis_does_not_mix_data():
    db = make_db()
    collect_feedback_batch(db, "tenant-a", "qr", [{"text": "great coffee"}], True)
    collect_feedback_batch(db, "tenant-b", "qr", [{"text": "bad service"}], True)
    validate_pending_feedback(db, "tenant-a")
    result = analyze_validated_feedback(db, "tenant-a")
    assert result["records_covered"] == 1


def test_collection_deduplicates_stable_source_ids_across_batches():
    db = make_db()
    first, accepted, failed = collect_feedback_batch(
        db, "tenant-dedupe", "csv",
        [{"external_id": "source-123", "rating": 5, "text": "Great"}], True,
    )
    second, accepted_again, failed_again = collect_feedback_batch(
        db, "tenant-dedupe", "csv",
        [{"external_id": "source-123", "rating": 1, "text": "Changed payload"}], True,
    )
    assert accepted == 1 and failed == 0
    assert accepted_again == 0 and failed_again == 0
    assert second.manifest["records_duplicate"] == 1
    assert db.query(Feedback).filter_by(tenant_id="tenant-dedupe").count() == 1


def test_collection_deduplicates_repeated_ids_within_same_batch():
    db = make_db()
    run, accepted, failed = collect_feedback_batch(
        db, "tenant-batch", "csv",
        [
            {"external_id": "same-id", "rating": 5, "text": "first"},
            {"external_id": "same-id", "rating": 1, "text": "second"},
        ],
        True,
    )
    assert accepted == 1
    assert failed == 0
    assert run.manifest["records_duplicate"] == 1
    assert db.query(Feedback).filter_by(tenant_id="tenant-batch").count() == 1


def test_invalid_records_are_reported_without_becoming_feedback():
    db = make_db()
    run, accepted, failed = collect_feedback_batch(
        db, "tenant-invalid", "csv",
        [
            {"rating": 9, "text": "bad rating"},
            {"rating": True, "text": "boolean is not a rating"},
            {"rating": 4, "text": 123},
        ],
        True,
    )
    assert accepted == 0
    assert failed == 3
    assert run.status == "partial"
    assert len(run.manifest["failure_details"]) == 3
    assert db.query(Feedback).filter_by(tenant_id="tenant-invalid").count() == 0


def test_collection_preserves_raw_payload_and_utc_timestamp():
    db = make_db()
    raw = {
        "external_id": "raw-1",
        "text": "hello",
        "occurred_at": "2026-12-01T10:00:00",
        "source_note": "provider metadata",
    }
    collect_feedback_batch(db, "tenant-raw", "csv", [raw], True)
    record = db.query(Feedback).filter_by(tenant_id="tenant-raw").one()
    assert record.raw_payload["source_note"] == "provider metadata"
    assert record.occurred_at.replace(tzinfo=timezone.utc).utcoffset().total_seconds() == 0


def test_same_source_id_can_exist_for_different_tenants():
    db = make_db()
    collect_feedback_batch(db, "tenant-one", "csv", [{"external_id": "id-1", "text": "A"}], True)
    collect_feedback_batch(db, "tenant-two", "csv", [{"external_id": "id-1", "text": "B"}], True)
    assert db.query(Feedback).count() == 2
