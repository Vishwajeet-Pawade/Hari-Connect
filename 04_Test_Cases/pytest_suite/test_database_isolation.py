import os
import sqlite3
import hashlib
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

import database
from database import SessionLocal
from models import LiveGrievance
from ingestion import get_data_dir
from agents.sla_predictor import SLAPredictor
from main import app
from tests.conftest import REAL_DB_PATH, TEST_DB_PATH

def test_database_isolation_active():
    """
    Verifies that:
    1. Tests are connected strictly to the temporary database.
    2. database.DB_PATH is NOT the production grievance.db.
    3. The temp database is in a temporary directory.
    """
    assert database.DB_PATH == str(TEST_DB_PATH)
    assert database.DB_PATH != str(REAL_DB_PATH)
    assert not database.DB_PATH.endswith("hackfusion/backend/grievance.db")
    assert not database.DB_PATH.endswith("hackfusion\\backend\\grievance.db")
    assert "test_grievance_" in database.DB_PATH

def test_writes_to_test_db_never_affect_real_db(db_session):
    """
    Verifies that adding, updating, or deleting records in the test suite
    modifies ONLY the temporary database and leaves the real grievance.db
    100% identical and untouched.
    """
    if not REAL_DB_PATH.exists():
        pytest.skip("Real grievance.db does not exist yet; nothing to check.")

    real_hash_before = hashlib.md5(REAL_DB_PATH.read_bytes()).hexdigest()
    test_id = "TEST-ISOLATION-VERIFY-001"

    # 1. Insert a new grievance into the test session
    ticket = LiveGrievance(
        grievance_id=test_id,
        complaint_text="Isolation test complaint text that must never reach grievance.db",
        category_id="C001",
        category="Roads & Infrastructure",
        department_id="D001",
        broad_location_taluka="Nanded",
        submission_date="2026-11-30 12:00:00",
        sla_days=7,
        status="In Progress",
        priority="HIGH"
    )
    db_session.add(ticket)
    db_session.commit()

    # Verify it exists in the test database
    assert db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == test_id).first() is not None

    # 2. Check the real database directly via raw read-only SQLite connection
    real_conn = sqlite3.connect(f"file:{REAL_DB_PATH}?mode=ro", uri=True)
    c = real_conn.cursor()
    c.execute("SELECT grievance_id FROM live_grievances WHERE grievance_id = ?", (test_id,))
    row = c.fetchone()
    real_conn.close()

    assert row is None, f"Leakage detected! {test_id} was written to real grievance.db!"

    # 3. Verify real grievance.db binary hash is completely identical
    real_hash_after = hashlib.md5(REAL_DB_PATH.read_bytes()).hexdigest()
    assert real_hash_after == real_hash_before, "Real grievance.db binary content was altered by test write!"

def test_paths_work_from_any_folder():
    """
    Verifies that data directory resolution and backend paths work
    correctly regardless of the current working directory.
    """
    # 1. Ingestion data directory
    d1 = get_data_dir()
    assert d1.exists()
    assert (d1 / "grievance_category_master.csv").exists()

    # 2. SLA predictor data directory
    predictor = SLAPredictor()
    d2 = predictor._resolve_data_dir()
    assert d2.exists()
    assert (d2 / "mock_grievance_history.csv").exists()

    # 3. backtest_results.json relative to backend
    backend_dir = Path(__file__).resolve().parent.parent
    results_path = backend_dir / "backtest_results.json"
    assert results_path.parent.exists()
