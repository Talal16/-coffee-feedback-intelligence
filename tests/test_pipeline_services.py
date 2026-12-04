from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from cfi.db.base import Base
from cfi.services.collection import collect_feedback_batch
from cfi.services.quality import validate_pending_feedback
from cfi.services.analysis import analyze_validated_feedback


def make_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_collection_quality_analysis_are_separate():
    db = make_db()
    run, accepted, failed = collect_feedback_batch(db, "tenant-a", "qr",
        [{"rating": 1, "text": "slow service", "external_id": "x"}], True)
    assert accepted == 1 and failed == 0
    assert run.manifest["analysis_status"] == "pending"
    assert db.query(__import__("cfi.db.models", fromlist=["Feedback"]).Feedback).first().quality_status == "pending"
    quality = validate_pending_feedback(db, "tenant-a")
    assert quality["accepted_count"] == 1
    result = analyze_validated_feedback(db, "tenant-a")
    assert result["records_covered"] == 1


def test_collection_requires_verified_permissions():
    import pytest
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
    from cfi.db.models import Feedback

    db = make_db()
    first, accepted, failed = collect_feedback_batch(
        db, "tenant-dedupe", "csv",
        [{"external_id": "source-123", "rating": 5, "text": "Great"}], True
    )
    second, accepted_again, failed_again = collect_feedback_batch(
        db, "tenant-dedupe", "csv",
        [{"external_id": "source-123", "rating": 1, "text": "Changed payload"}], True
    )
    assert accepted == 1 and failed == 0
    assert accepted_again == 0 and failed_again == 0
    assert second.manifest["records_duplicate"] == 1
    assert db.query(Feedback).filter_by(tenant_id="tenant-dedupe").count() == 1


def test_collection_normalizes_naive_timestamps_to_utc():
    from datetime import timezone
    from cfi.db.models import Feedback

    db = make_db()
    collect_feedback_batch(
        db, "tenant-time", "csv",
        [{"external_id": "time-1", "text": "hello", "occurred_at": "2026-12-01T10:00:00"}],
        True,
    )
    record = db.query(Feedback).filter_by(tenant_id="tenant-time").one()
    assert record.occurred_at.replace(tzinfo=timezone.utc).utcoffset().total_seconds() == 0


def test_collection_quarantines_bad_rows_without_leaking_input_values():
    from cfi.db.models import Feedback

    db = make_db()
    run, accepted, failed = collect_feedback_batch(
        db, "tenant-partial", "csv",
        [
            {"external_id": "good-1", "text": "valid"},
            {"external_id": "bad-1", "text": {"private": "do-not-log"}},
            {"external_id": "good-2", "text": "also valid"},
        ],
        True,
    )
    assert accepted == 2 and failed == 1
    assert db.query(Feedback).filter_by(tenant_id="tenant-partial").count() == 2
    assert run.manifest["failure_details"] == [{"row": 2, "reason": "TypeError"}]
    assert "do-not-log" not in str(run.manifest)


def test_baseline_analysis_streams_large_dataset_and_bounds_evidence_sample():
    db = make_db()
    records = [
        {"rating": (index % 5) + 1, "text": f"Customer feedback service {index}"}
        for index in range(150)
    ]
    _, accepted, failed = collect_feedback_batch(
        db, "tenant-large", "csv", records, True
    )
    assert accepted == 150 and failed == 0
    validate_pending_feedback(db, "tenant-large")
    result = analyze_validated_feedback(db, "tenant-large")
    assert result["records_covered"] == 150
    assert len(result["evidence_ids"]) == 100
