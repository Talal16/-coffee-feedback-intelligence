"""Before and after feedback for one branch around the time its action task was done."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from cfi.db.base import Base
from cfi.db.models import ActionTask, BusinessBranch, Feedback, Issue, Tenant
from cfi.services.action_measurement import measure_branch

DONE_AT = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


def _db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Tenant(id="owner-a", name="A"))
    db.add(BusinessBranch(id="br-1", tenant_id="owner-a", name="One", active=True))
    db.add(BusinessBranch(id="br-2", tenant_id="owner-a", name="Two", active=True))
    issue = Issue(id=str(uuid4()), tenant_id="owner-a", title="Slow service", approval_status="approved")
    db.add(issue)
    db.commit()
    return db, engine, issue.id


def _feedback(db, branch, rating, when, source="whatsapp", quality="validated"):
    db.add(Feedback(id=str(uuid4()), tenant_id="owner-a", source=source, rating=rating, text="x",
                    branch_id=branch, occurred_at=when, content_hash=str(uuid4()),
                    quality_status=quality, raw_payload={}))


def _done_task(db, issue_id, branch):
    db.add(ActionTask(id=str(uuid4()), tenant_id="owner-a", issue_id=issue_id, branch_id=branch,
                      assigned_role="staff", title="Slow service", status="done", note="",
                      done_at=DONE_AT))
    db.commit()


def test_improved_when_after_average_is_higher():
    db, engine, issue_id = _db()
    try:
        _done_task(db, issue_id, "br-1")
        for i in range(10):
            _feedback(db, "br-1", 2, DONE_AT - timedelta(days=1 + i % 5))
            _feedback(db, "br-1", 4, DONE_AT + timedelta(days=1 + i % 5))
        db.commit()
        result = measure_branch(db, "owner-a", issue_id, "br-1", window_days=14)
        assert result["status"] == "improved"
        assert result["delta_avg_rating"] == 2.0
        assert result["claim_type"] == "correlation"
    finally:
        db.close()
        engine.dispose()


def test_worse_and_no_change_bands():
    db, engine, issue_id = _db()
    try:
        _done_task(db, issue_id, "br-1")
        for i in range(10):
            _feedback(db, "br-1", 4, DONE_AT - timedelta(days=1 + i % 5))
            _feedback(db, "br-1", 2, DONE_AT + timedelta(days=1 + i % 5))
        db.commit()
        assert measure_branch(db, "owner-a", issue_id, "br-1")["status"] == "worse"
    finally:
        db.close()
        engine.dispose()


def test_too_few_records_is_insufficient_data():
    db, engine, issue_id = _db()
    try:
        _done_task(db, issue_id, "br-1")
        for i in range(3):
            _feedback(db, "br-1", 2, DONE_AT - timedelta(days=i + 1))
            _feedback(db, "br-1", 5, DONE_AT + timedelta(days=i + 1))
        db.commit()
        assert measure_branch(db, "owner-a", issue_id, "br-1")["status"] == "insufficient_data"
    finally:
        db.close()
        engine.dispose()


def test_not_started_without_a_done_task():
    db, engine, issue_id = _db()
    try:
        assert measure_branch(db, "owner-a", issue_id, "br-1")["status"] == "not_started"
    finally:
        db.close()
        engine.dispose()


def test_other_branch_and_unvalidated_rows_are_excluded_qr_counts():
    db, engine, issue_id = _db()
    try:
        _done_task(db, issue_id, "br-1")
        for i in range(10):
            _feedback(db, "br-1", 2, DONE_AT - timedelta(days=1 + i % 5), source="qr")
            _feedback(db, "br-1", 4, DONE_AT + timedelta(days=1 + i % 5), source="qr")
        # Noise that must not count
        _feedback(db, "br-2", 1, DONE_AT - timedelta(days=1))
        _feedback(db, "br-1", 1, DONE_AT - timedelta(days=1), quality="pending")
        db.commit()
        result = measure_branch(db, "owner-a", issue_id, "br-1")
        assert result["before"]["count"] == 10
        assert result["after"]["count"] == 10
        assert result["status"] == "improved"
    finally:
        db.close()
        engine.dispose()


def test_unrated_comments_do_not_supply_the_missing_rating_sample():
    db, engine, issue_id = _db()
    try:
        _done_task(db, issue_id, "br-1")
        for i in range(10):
            _feedback(db, "br-1", 2 if i == 0 else None, DONE_AT - timedelta(days=1))
            _feedback(db, "br-1", 5, DONE_AT)
        db.commit()
        result = measure_branch(db, "owner-a", issue_id, "br-1")
        assert result["status"] == "insufficient_data"
        assert result["before"] == {"count": 10, "rated_count": 1, "avg_rating": 2.0}
        assert result["after"]["rated_count"] == 10
        assert "delta_avg_rating" not in result
        for _ in range(9):
            _feedback(db, "br-1", 2, DONE_AT - timedelta(days=1))
        db.commit()
        result = measure_branch(db, "owner-a", issue_id, "br-1")
        assert result["status"] == "improved"
        assert result["before"]["count"] == 19
        assert result["before"]["rated_count"] == 10
    finally:
        db.close()
        engine.dispose()


def test_source_mix_can_hide_a_decline_in_every_channel():
    db, engine, issue_id = _db()
    try:
        _done_task(db, issue_id, "br-1")
        for source, n_before, n_after, score in [("qr", 10, 40, 5), ("whatsapp", 40, 10, 2)]:
            for _ in range(n_before):
                _feedback(db, "br-1", score, DONE_AT - timedelta(days=1), source)
            for _ in range(n_after):
                _feedback(db, "br-1", score - 1, DONE_AT, source)
        db.commit()
        result = measure_branch(db, "owner-a", issue_id, "br-1")
        assert result["status"] == "review_source_mix"
        assert result["delta_avg_rating"] == 0.8
        assert result["source_comparison"]["fixed_mix_delta"] == -1
        assert result["source_comparison"]["reason"] == "direction_changed"
    finally:
        db.close()
        engine.dispose()


def test_new_or_sparse_sources_cannot_be_treated_as_comparable():
    db, engine, issue_id = _db()
    try:
        _done_task(db, issue_id, "br-1")
        for _ in range(10):
            _feedback(db, "br-1", 2, DONE_AT - timedelta(days=1))
            _feedback(db, "br-1", 3, DONE_AT)
            _feedback(db, "br-1", 5, DONE_AT, "qr")
        db.commit()
        first = measure_branch(db, "owner-a", issue_id, "br-1")
        assert first["status"] == "review_source_mix"
        assert first["source_comparison"]["reason"] == "different_sources"
        _feedback(db, "br-1", 3, DONE_AT - timedelta(days=1), "qr")
        db.commit()
        sparse = measure_branch(db, "owner-a", issue_id, "br-1")
        assert sparse["status"] == "review_source_mix"
        assert sparse["source_comparison"]["reason"] == "sparse_source"
        for _ in range(9):
            _feedback(db, "br-1", 3, DONE_AT - timedelta(days=1), "qr")
        _feedback(db, "br-1", None, DONE_AT, "other")
        _feedback(db, "br-1", 1, DONE_AT, "excluded", "pending")
        _feedback(db, "br-2", 1, DONE_AT, "excluded")
        db.commit()
        result = measure_branch(db, "owner-a", issue_id, "br-1")
        assert result["status"] == "improved"
        assert result["source_comparison"]["fixed_mix_delta"] == 1.5
        assert result["source_comparison"]["reason"] == "consistent"
    finally:
        db.close()
        engine.dispose()
