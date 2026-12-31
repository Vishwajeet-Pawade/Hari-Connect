"""Step 0b/0c: Reproduce and verify E3 Queue visibility via access.py."""

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from access import filter_tickets_for_user
from auth import AuthPrincipal
from models import Base, LiveGrievance


def _make_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS grievance_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                grievance_id TEXT NOT NULL,
                title TEXT NOT NULL,
                owner_dept TEXT NOT NULL,
                deadline TEXT,
                status TEXT NOT NULL DEFAULT 'OPEN',
                depends_on_id INTEGER,
                required INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
            """
        )
    )
    db.commit()
    return db


def test_d001_officer_sees_d002_parent_with_d001_linked_task_and_not_unrelated():
    db = _make_db()
    # Unrelated D002 ticket (no D001 task) -> must NOT be visible to D001
    db.add(LiveGrievance(
        grievance_id="GRV-UNREL-1",
        department_id="D002",
        category_id="C003",
        status="In Progress",
        priority="MEDIUM",
        submission_date="2026-12-20 10:00:00",
        original_text="Water only",
        complaint_text="Water only",
    ))
    # Shared D002 parent ticket WITH a D001 linked task -> MUST be visible to D001
    db.add(LiveGrievance(
        grievance_id="GRV-MIX-1",
        department_id="D002",
        category_id="C003",
        status="In Progress",
        priority="HIGH",
        submission_date="2026-12-20 10:00:00",
        original_text="Burst pipe damaged road",
        complaint_text="Burst pipe damaged road",
    ))
    # Native D001 ticket -> MUST be visible to D001
    db.add(LiveGrievance(
        grievance_id="GRV-D001-1",
        department_id="D001",
        category_id="C001",
        status="In Progress",
        priority="MEDIUM",
        submission_date="2026-12-20 10:00:00",
        original_text="Pothole",
        complaint_text="Pothole",
    ))
    db.execute(
        text(
            "INSERT INTO grievance_tasks (grievance_id, title, owner_dept, status, required, created_at) "
            "VALUES ('GRV-MIX-1', 'Repair road', 'D001', 'READY', 1, '2026-12-20 10:00:00')"
        )
    )
    db.commit()

    d001 = AuthPrincipal(
        user_id="USR-OFF-D001",
        username="officer_d001",
        name="Officer D001",
        role="officer",
        department_id="D001",
    )
    rows = filter_tickets_for_user(db.query(LiveGrievance), d001).all()
    ids = {r.grievance_id for r in rows}
    assert "GRV-D001-1" in ids
    assert "GRV-MIX-1" in ids, f"Expected GRV-MIX-1 in D001 queue, got {ids}"
    assert "GRV-UNREL-1" not in ids
