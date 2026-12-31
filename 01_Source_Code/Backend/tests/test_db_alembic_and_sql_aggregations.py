import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import database
from models import LiveGrievance
from performance_router import compute_department_metrics, compute_taluka_category_bottlenecks
from report_generator import generate_weekly_pdf_report


def test_database_url_normalization_and_dialect_detection():
    assert database.normalize_database_url("postgres://u:p@db:5432/app") == "postgresql+psycopg://u:p@db:5432/app"
    assert database.normalize_database_url("postgresql://u:p@db:5432/app") == "postgresql+psycopg://u:p@db:5432/app"
    assert database.is_sqlite_url("sqlite:///./grievance.db") is True
    assert database.is_sqlite_url("postgresql+psycopg://u:p@db:5432/app") is False


def test_alembic_upgrade_head_on_fresh_temp_sqlite(tmp_path):
    """Alembic initial migration creates all core & action tables on an empty DB."""
    backend_dir = Path(__file__).resolve().parent.parent
    alembic_exe = Path(sys.executable).parent / ("alembic.exe" if os.name == "nt" else "alembic")
    mig_db = tmp_path / "alembic_fresh.db"

    env = os.environ.copy()
    env["DB_PATH"] = str(mig_db)
    env.pop("DATABASE_URL", None)

    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"Alembic failed:\n{proc.stdout}\n{proc.stderr}"

    import sqlite3
    conn = sqlite3.connect(str(mig_db))
    try:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()}
    finally:
        conn.close()

    for expected in (
        "live_grievances",
        "grievance_history",
        "categories",
        "departments",
        "users",
        "auth_sessions",
        "audit_logs",
        "info_requests",
        "id_counters",
        "action_webhook_logs",
        "action_notification_logs",
        "background_jobs",
        "alembic_version",
    ):
        assert expected in tables, f"Missing table {expected} after alembic upgrade head"


def test_sql_group_by_performance_and_weekly_report(db_session):
    """Performance metrics, bottlenecks, and weekly PDF report aggregate via SQL GROUP BY."""
    db_session.add_all([
        LiveGrievance(
            grievance_id="GRV-SQL-1",
            complaint_text="Broken water pipe near Station Road",
            category_id="C003",
            category="Water Supply",
            department_id="D002",
            broad_location_taluka="Nanded",
            broad_location_locality="Station Road",
            submission_date="2026-12-01 10:00:00",
            resolution_date="2026-12-03 10:00:00",
            status="Resolved",
            priority="MEDIUM",
            sla_days=5,
            sla_breach_risk=False,
        ),
        LiveGrievance(
            grievance_id="GRV-SQL-2",
            complaint_text="Pothole on Vazirabad main road",
            category_id="C001",
            category="Roads and Infrastructure",
            department_id="D001",
            broad_location_taluka="Nanded",
            broad_location_locality="Vazirabad",
            submission_date="2026-12-01 10:00:00",
            status="In Progress",
            priority="HIGH",
            sla_days=3,
            sla_breach_risk=True,
        ),
    ])
    db_session.commit()

    metrics = compute_department_metrics(db_session)
    d001 = next(m for m in metrics if m["department_id"] == "D001")
    d002 = next(m for m in metrics if m["department_id"] == "D002")
    assert d001["sla_breached"] >= 1
    assert d002["resolved"] >= 1

    bottlenecks = compute_taluka_category_bottlenecks(db_session, limit=20)
    assert bottlenecks["total_cells"] >= 1
    assert any(r["taluka"] == "Nanded" for r in bottlenecks["rows"])

    pdf_bytes = generate_weekly_pdf_report(db_session, district_name="Nanded District")
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1500
