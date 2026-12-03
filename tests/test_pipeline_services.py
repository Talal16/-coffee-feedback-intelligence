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
