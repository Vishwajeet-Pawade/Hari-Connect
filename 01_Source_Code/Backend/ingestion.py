import os
import csv
from pathlib import Path
from sqlalchemy.orm import Session
from models import Category, Department, GrievanceHistory
from policy_models import PolicyVersion
from database import Base, engine

def to_bool(val) -> bool:
    if val is None:
        return False
    s = str(val).strip().lower()
    return s in ("true", "1", "yes", "t")

def to_int(val, default=0) -> int:
    try:
        if val is None or str(val).strip() == "":
            return default
        return int(float(val))
    except (ValueError, TypeError):
        return default

def get_data_dir() -> Path:
    env_dir = os.getenv("DATA_DIR")
    if env_dir:
        p = Path(env_dir)
        if not p.is_absolute():
            p = (Path(__file__).resolve().parent / p).resolve()
        if p.exists():
            return p
    backend_dir = Path(__file__).resolve().parent
    candidates = [
        backend_dir.parent / "data",              # hackfusion/data
        backend_dir / "data",                     # hackfusion/backend/data
        backend_dir.parent.parent / "data",       # Hackfusion_4.0/data
        backend_dir.parent.parent / "hackfusion" / "data",
    ]
    for c in candidates:
        if c.exists() and (c / "grievance_category_master.csv").exists():
            return c
    return (backend_dir.parent / "data").resolve()

def ingest_csv_data(db: Session, force_reload: bool = False):
    """
    Ingests grievance_category_master.csv, department_directory.csv, and mock_grievance_history.csv
    into SQLite tables dynamically. Preserves IDs and exact column definitions.
    Judges may swap CSVs in /data during evaluation, so this dynamically loads everything.
    """
    Base.metadata.create_all(bind=engine)
    data_dir = get_data_dir()
    cat_csv = data_dir / "grievance_category_master.csv"
    dept_csv = data_dir / "department_directory.csv"
    hist_csv = data_dir / "mock_grievance_history.csv"

    # 1. Categories
    if cat_csv.exists():
        existing_count = db.query(Category).count()
        if existing_count == 0 or force_reload:
            if force_reload:
                db.query(Category).delete()
            with open(cat_csv, mode="r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    cid = row.get("category_id", "").strip()
                    if not cid:
                        continue
                    cat_obj = Category(
                        category_id=cid,
                        category=row.get("category", "").strip(),
                        subcategory=row.get("subcategory", "").strip(),
                        responsible_department_id=row.get("responsible_department_id", "").strip(),
                        responsible_department=row.get("responsible_department", "").strip(),
                        default_assignee=row.get("default_assignee", "").strip(),
                        sla_days=to_int(row.get("sla_days"), 7),
                        sensitive=to_bool(row.get("sensitive")),
                        identity_hiding=to_bool(row.get("identity_hiding")),
                        default_priority=row.get("default_priority", "MEDIUM").strip() or "MEDIUM",
                        auto_resolution_allowed=to_bool(row.get("auto_resolution_allowed")),
                        policy_note=row.get("policy_note", "").strip(),
                        required_fields=(row.get("required_fields") or "").strip() or None,
                        evidence_mode=(row.get("evidence_mode") or "").strip() or None,
                        escalation_hours=(row.get("escalation_hours") or "24|12").strip() or "24|12",
                        policy_version="V1",
                    )
                    db.merge(cat_obj)
            db.commit()

    # 2. Departments
    if dept_csv.exists():
        existing_count = db.query(Department).count()
        if existing_count == 0 or force_reload:
            if force_reload:
                db.query(Department).delete()
            with open(dept_csv, mode="r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    did = row.get("department_id", "").strip()
                    if not did:
                        continue
                    dept_obj = Department(
                        department_id=did,
                        department_name=row.get("department_name", "").strip(),
                        service_scope=row.get("service_scope", "").strip(),
                        jurisdiction_type=row.get("jurisdiction_type", "").strip(),
                        jurisdiction_mapping=row.get("jurisdiction_mapping", "").strip(),
                        contact_email_demo=row.get("contact_email_demo", "").strip(),
                        contact_channel=row.get("contact_channel", "").strip(),
                        mock_webhook_id=row.get("mock_webhook_id", "").strip(),
                        is_real_contact=to_bool(row.get("is_real_contact")),
                        notes=row.get("notes", "").strip()
                    )
                    db.merge(dept_obj)
            db.commit()

    # 3. Grievance History
    if hist_csv.exists():
        existing_count = db.query(GrievanceHistory).count()
        if existing_count == 0 or force_reload:
            if force_reload:
                db.query(GrievanceHistory).delete()
            with open(hist_csv, mode="r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                batch = []
                for row in reader:
                    gid = row.get("grievance_id", "").strip()
                    if not gid:
                        continue
                    hist_obj = GrievanceHistory(
                        grievance_id=gid,
                        complaint_text=row.get("complaint_text", "").strip(),
                        category_id=row.get("category_id", "").strip(),
                        category=row.get("category", "").strip(),
                        subcategory=row.get("subcategory", "").strip(),
                        department_id=row.get("department_id", "").strip(),
                        broad_location_taluka=row.get("broad_location_taluka", "").strip(),
                        broad_location_locality=row.get("broad_location_locality", "").strip(),
                        submission_date=row.get("submission_date", "").strip(),
                        resolution_date=row.get("resolution_date", "").strip() or None,
                        status=row.get("status", "In Progress").strip(),
                        resolution_text=row.get("resolution_text", "").strip() or None,
                        citizen_feedback=row.get("citizen_feedback", "").strip() or None,
                        priority=row.get("priority", "MEDIUM").strip() or "MEDIUM",
                        sla_days=to_int(row.get("sla_days"), 7),
                        sensitive=to_bool(row.get("sensitive")),
                        identity_hiding=to_bool(row.get("identity_hiding")),
                        resolution_actor=row.get("resolution_actor", "").strip() or None,
                        ai_auto_closed=to_bool(row.get("ai_auto_closed")),
                        data_origin=row.get("data_origin", "SYNTHETIC_DEMO").strip()
                    )
                    batch.append(hist_obj)
                    if len(batch) >= 500:
                        db.bulk_save_objects(batch)
                        db.commit()
                        batch = []
                if batch:
                    db.bulk_save_objects(batch)
                    db.commit()

    # 4. Seed baseline PolicyVersion V1 log entry if none exists
    if db.query(PolicyVersion).count() == 0:
        from datetime import datetime
        db.add(PolicyVersion(
            version_name="V1",
            source_path=str(data_dir),
            status="ACTIVE",
            is_active=True,
            activated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            activated_by="SYSTEM_STARTUP",
            departments_count=db.query(Department).count(),
            categories_count=db.query(Category).count(),
            local_rules_count=0,
            fields_count=0,
            reevaluated_open_cases=0,
        ))
        db.commit()
