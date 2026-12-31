"""
Demo reset script for SamadhanAI (HackFusion 4.0).

Clears transient live tables (live_grievances, reminders, action_webhook_logs,
action_notification_logs, audit_logs, complaint_status_history, chat_sessions),
resets id_counters, ensures CSV master data and ChromaDB index are populated,
and runs the idempotent demo seeder so judges start from a clean, predictable state.

Usage:
    python reset_demo.py                  # Uses default database.DB_PATH
    python reset_demo.py --db /tmp/demo.db
    python reset_demo.py --no-seed        # Clears transient tables without seeding demo tickets
"""

import argparse
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv

load_dotenv(dotenv_path=BACKEND_DIR / ".env", override=False)


def reset_demo_db(db_path: Path, seed: bool = True) -> dict:
    os.environ["DB_PATH"] = str(db_path)

    import database
    database.configure_db(str(db_path))

    from action_models import ActionNotificationLog, ActionWebhookLog, Base as ActionBase
    from ingestion import ingest_csv_data
    import main
    from models import (
        AuditLog,
        Category,
        ChatSession,
        ComplaintStatusHistory,
        GrievanceHistory,
        IdCounter,
        LiveGrievance,
        Reminder,
        User,
    )
    from seed_demo import seed_demo

    main.engine = database.engine
    main.SessionLocal = database.SessionLocal
    main.DB_PATH = database.DB_PATH

    database.Base.metadata.create_all(bind=database.engine)
    ActionBase.metadata.create_all(bind=database.engine)
    main.ensure_schema_migrations()

    db = database.SessionLocal()
    try:
        deleted = {
            "reminders": db.query(Reminder).delete(),
            "action_webhook_logs": db.query(ActionWebhookLog).delete(),
            "action_notification_logs": db.query(ActionNotificationLog).delete(),
            "complaint_status_history": db.query(ComplaintStatusHistory).delete(),
            "chat_sessions": db.query(ChatSession).delete(),
            "audit_logs": db.query(AuditLog).delete(),
            "live_grievances": db.query(LiveGrievance).delete(),
            "id_counters": db.query(IdCounter).delete(),
        }
        db.commit()

        ingest_csv_data(db, force_reload=False)
        main.rag_agent.index_history_if_needed(db, max_records=800)
    finally:
        db.close()

    if seed:
        seed_demo(str(db_path))

    verify_db = database.SessionLocal()
    try:
        summary = {
            "db_path": str(db_path),
            "deleted": deleted,
            "categories": verify_db.query(Category).count(),
            "history_records": verify_db.query(GrievanceHistory).count(),
            "users": verify_db.query(User).count(),
            "live_grievances": verify_db.query(LiveGrievance).count(),
        }
    finally:
        verify_db.close()

    return summary


def main_cli():
    parser = argparse.ArgumentParser(description="Reset SamadhanAI demo tables cleanly between judge sessions.")
    parser.add_argument("--db", default=str(BACKEND_DIR / "grievance.db"), help="Path to SQLite database file")
    parser.add_argument("--no-seed", action="store_true", help="Do not re-seed demo tickets after clearing")
    args = parser.parse_args()

    res = reset_demo_db(Path(args.db).resolve(), seed=not args.no_seed)
    print("=" * 64)
    print("SAMADHANAI DEMO RESET COMPLETE")
    print("=" * 64)
    print(f"Database:        {res['db_path']}")
    print(f"Deleted counts:  {res['deleted']}")
    print(f"Active counts:   categories={res['categories']}, history={res['history_records']}, users={res['users']}, live_grievances={res['live_grievances']}")


if __name__ == "__main__":
    main_cli()
