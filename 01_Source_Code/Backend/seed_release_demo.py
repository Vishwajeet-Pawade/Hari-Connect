"""
Idempotent, add-only release demo seeder.
- Never deletes or overwrites existing records.
- Ensures multiple distinct citizens exist.
- Ensures EVERY department in the database has an active officer, field worker,
  and a few complaints spread across different citizens.
- Prints a summary table of logins created or found (never prints admin/dev secrets).

Usage:
  cd backend
  .venv/bin/python seed_release_demo.py
"""

import os
import secrets
import sys
import uuid
from datetime import datetime, timedelta

_backend_dir = os.path.dirname(os.path.abspath(__file__))
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

from dotenv import load_dotenv
load_dotenv(os.path.join(_backend_dir, ".env"))

from auth import hash_contact, hash_password
from database import Base, SessionLocal
from ingestion import ingest_csv_data
from models import Category, Department, LiveGrievance, User


def _ensure_user(db, *, role: str, username: str, name: str, password: str, department_id=None, phone=None):
    existing = db.query(User).filter(User.username == username).first()
    if existing:
        return existing, False
    if phone:
        by_phone = db.query(User).filter(User.phone == phone).first()
        if by_phone:
            return by_phone, False
    prefix = {"citizen": "CIT", "officer": "OFF", "field_worker": "FW", "supervisor": "SUP", "senior": "SEN"}.get(role, "USR")
    user = User(
        user_id=f"USR-{prefix}-{uuid.uuid4().hex[:8].upper()}",
        role=role,
        name=name,
        phone=phone,
        username=username,
        department_id=department_id,
        password_hash=hash_password(password),
        is_active=True,
        must_change_password=False,
        created_by="seed_release_demo",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user, True


def run_seed(min_complaints_per_dept: int = 2):
    cit_pw = os.getenv("DEMO_CITIZEN_PASSWORD") or f"CitDemo#{secrets.token_hex(4)}"
    off_pw = os.getenv("DEMO_OFFICER_PASSWORD") or f"OffDemo#{secrets.token_hex(4)}"
    generated_cit = not bool(os.getenv("DEMO_CITIZEN_PASSWORD"))
    generated_off = not bool(os.getenv("DEMO_OFFICER_PASSWORD"))

    db = SessionLocal()
    report_rows = []
    try:
        Base.metadata.create_all(bind=db.get_bind())
        if db.query(Department).count() == 0:
            ingest_csv_data(db, force_reload=False)

        now = datetime.now()
        now_str = now.strftime("%Y-%m-%d %H:%M:%S")

        # 1. Diverse citizens
        citizen_specs = [
            ("9823100101", "Asha Deshmukh", "Nanded"),
            ("9823100102", "Ramesh Kulkarni", "Degloor"),
            ("9823100103", "Farhan Shaikh", "Mukhed"),
            ("9823100104", "Sneha Patil", "Bhokar"),
            ("9823100105", "Vitthal Jadhav", "Loha"),
        ]
        citizens = []
        for phone, name, _tal in citizen_specs:
            u, created = _ensure_user(db, role="citizen", username=phone, name=name, password=cit_pw, phone=phone)
            citizens.append(u)
            report_rows.append(("citizen", u.username, "-", "CREATED" if created else "EXISTS"))

        # 2. All-dept Supervisor & Senior Officer
        sup, sup_new = _ensure_user(db, role="supervisor", username="sup_district", name="District All-Dept Supervisor", password=off_pw)
        report_rows.append(("supervisor", sup.username, "ALL", "CREATED" if sup_new else "EXISTS"))

        sen, sen_new = _ensure_user(db, role="senior", username="senior_nanded", name="Senior District Officer", password=off_pw)
        report_rows.append(("senior", sen.username, "ALL", "CREATED" if sen_new else "EXISTS"))

        # 3. Every department gets an officer, a field worker, and complaints across different citizens
        depts = db.query(Department).order_by(Department.department_id.asc()).all()
        seeded_tickets = 0
        cit_idx = 0
        talukas = ["Nanded", "Degloor", "Mukhed", "Bhokar", "Loha", "Kinwat"]

        for dept in depts:
            did = dept.department_id
            dslug = did.lower()
            off = db.query(User).filter(User.role == "officer", User.department_id == did, User.is_active.is_(True)).first()
            if not off:
                off, off_new = _ensure_user(
                    db, role="officer", username=f"demo_off_{dslug}",
                    name=f"{dept.department_name} Officer", password=off_pw, department_id=did,
                )
                report_rows.append(("officer", off.username, did, "CREATED" if off_new else "EXISTS"))
            else:
                report_rows.append(("officer", off.username, did, "EXISTS"))

            fw = db.query(User).filter(User.role == "field_worker", User.department_id == did, User.is_active.is_(True)).first()
            if not fw:
                fw, fw_new = _ensure_user(
                    db, role="field_worker", username=f"demo_fw_{dslug}",
                    name=f"{dept.department_name} Field Worker", password=off_pw, department_id=did,
                )
                report_rows.append(("field_worker", fw.username, did, "CREATED" if fw_new else "EXISTS"))
            else:
                report_rows.append(("field_worker", fw.username, did, "EXISTS"))

            existing_cnt = db.query(LiveGrievance).filter(LiveGrievance.department_id == did).count()
            cat = db.query(Category).filter(Category.responsible_department_id == did).first()
            cat_id = cat.category_id if cat else "C001"
            cat_name = cat.category if cat else dept.department_name
            subcat_name = cat.subcategory if cat else "General"
            is_sens = bool(cat and cat.sensitive)

            to_add = max(0, min_complaints_per_dept - existing_cnt)
            for i in range(to_add):
                cit = citizens[cit_idx % len(citizens)]
                tal = talukas[cit_idx % len(talukas)]
                cit_idx += 1
                gid = f"GRV-SEED-{did}-{i + 1:02d}"
                if db.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first():
                    continue
                due_str = (now + timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S")
                db.add(LiveGrievance(
                    grievance_id=gid,
                    submission_date=now_str,
                    category_id=cat_id,
                    category=cat_name,
                    subcategory=subcat_name,
                    department_id=did,
                    broad_location_taluka=tal,
                    broad_location_locality="[REDACTED_LOCALITY]" if is_sens else f"Main Ward {i + 1}",
                    complaint_text=(
                        f"Confidential {cat_name} complaint awaiting review."
                        if is_sens
                        else f"Sample {cat_name} ({subcat_name}) issue reported in {tal} ward {i + 1}."
                    ),
                    status="Pending Review" if is_sens else "In Progress",
                    priority="HIGH" if is_sens else "MEDIUM",
                    sla_days=5,
                    sla_due_date=due_str,
                    original_sla_due_date=due_str,
                    sensitive=is_sens,
                    identity_hiding=is_sens,
                    citizen_name="[ANONYMOUS_CITIZEN]" if is_sens else cit.name,
                    citizen_contact="[CONFIDENTIAL_PROTECTED]" if is_sens else cit.phone,
                    citizen_user_id=cit.user_id,
                    citizen_contact_hash=hash_contact(cit.phone),
                    assigned_officer_id=off.user_id,
                    assigned_officer_name=off.name,
                    assigned_field_worker_id=fw.user_id,
                    assigned_field_worker_name=fw.name,
                    escalation_level="OFFICER",
                    data_origin="LIVE_PORTAL",
                ))
                db.commit()
                seeded_tickets += 1

        print(f"\n{'ROLE':<14} | {'USERNAME':<20} | {'DEPT':<6} | STATUS")
        print("-" * 60)
        for role, uname, dept_id, st in report_rows:
            print(f"{role:<14} | {uname:<20} | {dept_id:<6} | {st}")
        print(f"\nDepartments covered: {len(depts)} | New complaints seeded: {seeded_tickets}")
        print("Citizen password:", cit_pw if generated_cit else "(from DEMO_CITIZEN_PASSWORD)")
        print("Staff password:  ", off_pw if generated_off else "(from DEMO_OFFICER_PASSWORD)")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
