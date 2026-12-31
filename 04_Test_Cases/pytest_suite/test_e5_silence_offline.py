"""Tests for E5: silence handling (no 72h auto-close) and idempotency."""

from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from models import AuditLog, Base, LiveGrievance
from silence_service import (
    get_idempotent_submission,
    process_silent_confirmations,
    save_idempotent_submission,
)


def _make_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    return Session()


def test_silence_never_auto_closes_and_reminds_once():
    db = _make_db()
    now = datetime(2026, 12, 29, 12, 0, 0)
    since = (now - timedelta(hours=30)).strftime("%Y-%m-%d %H:%M:%S")
    t = LiveGrievance(
        grievance_id="GRV-E5-001",
        status="Resolved - awaiting citizen confirmation",
        awaiting_confirmation_since=since,
        priority="MEDIUM",
        sensitive=False,
        identity_hiding=False,
        department_id="D001",
        category_id="C001",
        original_text="Pothole repair check",
        complaint_text="Pothole repair check",
        submission_date=since,
    )
    db.add(t)
    db.commit()

    r1 = process_silent_confirmations(db, as_of=now)
    assert r1["auto_closed_count"] == 0
    assert r1["reminded_count"] == 1
    assert r1["flagged_urgent_count"] == 0
    db.refresh(t)
    assert t.status == "Resolved - awaiting citizen confirmation"

    # Second run is deduplicated
    r2 = process_silent_confirmations(db, as_of=now)
    assert r2["reminded_count"] == 0
    assert (
        db.query(AuditLog)
        .filter(
            AuditLog.grievance_id == "GRV-E5-001",
            AuditLog.tool_action == "CITIZEN_SILENCE_REMINDER",
        )
        .count()
        == 1
    )


def test_urgent_silence_72h_flags_human_review_without_closing():
    db = _make_db()
    now = datetime(2026, 12, 29, 12, 0, 0)
    since = (now - timedelta(hours=80)).strftime("%Y-%m-%d %H:%M:%S")
    t = LiveGrievance(
        grievance_id="GRV-E5-002",
        status="Resolved - awaiting citizen confirmation",
        awaiting_confirmation_since=since,
        priority="HIGH",
        sensitive=False,
        identity_hiding=False,
        policy_gate_status="AUTO_ROUTED",
        department_id="D002",
        category_id="C002",
        original_text="Urgent water contamination",
        complaint_text="Urgent water contamination",
        submission_date=since,
    )
    db.add(t)
    db.commit()

    r = process_silent_confirmations(db, as_of=now)
    assert r["auto_closed_count"] == 0
    assert r["reminded_count"] == 1
    assert r["flagged_urgent_count"] == 1
    db.refresh(t)
    assert t.status == "Resolved - awaiting citizen confirmation"
    assert t.policy_gate_status == "HUMAN_REVIEW_REQUIRED"


def test_idempotency_returns_same_reference():
    db = _make_db()
    payload = {"grievance_id": "GRV-E5-IDEM-1", "status": "In Progress"}
    save_idempotent_submission(db, "idem-abc-123", "user-1", "GRV-E5-IDEM-1", payload)
    # Duplicate save does not overwrite
    save_idempotent_submission(
        db, "idem-abc-123", "user-1", "GRV-E5-IDEM-2", {"grievance_id": "GRV-E5-IDEM-2"}
    )
    replayed = get_idempotent_submission(db, "idem-abc-123", "user-1")
    assert replayed is not None
    assert replayed["grievance_id"] == "GRV-E5-IDEM-1"
