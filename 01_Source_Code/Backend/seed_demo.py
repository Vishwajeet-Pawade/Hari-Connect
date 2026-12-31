"""
Idempotent demo data seeder for the Grievance Triage platform.

Uses the FastAPI routes (via TestClient) so every seeded citizen, officer, and
complaint goes through normal auth normalization, policy gating, masking, SLA,
routing, and incident matching without touching real admin/developer secrets.

Usage:
    python seed_demo.py                  # Uses default database.DB_PATH
    python seed_demo.py --db /tmp/demo.db
"""

import argparse
import os
import secrets
import sys
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(dotenv_path=BACKEND_DIR / ".env", override=False)

_PLACEHOLDER_PASSWORDS = {
    "",
    "your_demo_citizen_password_here",
    "your_demo_officer_password_here",
}


def _resolve_password(env_name: str) -> tuple[str, bool]:
    """Return (password, generated_randomly) from env or a one-time random token."""
    raw = (os.getenv(env_name) or "").strip()
    if raw in _PLACEHOLDER_PASSWORDS:
        return secrets.token_urlsafe(12), True
    return raw, False


def _ensure_complaint_absent(db, marker: str) -> Optional[str]:
    """Return existing grievance_id if a complaint matching marker exists, else None."""
    from models import LiveGrievance

    like_pat = f"%{marker}%"
    existing = (
        db.query(LiveGrievance)
        .filter(
            (LiveGrievance.original_text.ilike(like_pat))
            | (LiveGrievance.complaint_text.ilike(like_pat))
        )
        .first()
    )
    return existing.grievance_id if existing else None


def seed_demo(db_path: Optional[str] = None) -> dict:
    """Seed 1 citizen, 3 department officers (D001/D016/D020), and 5 demo complaints."""
    if db_path:
        resolved = str(Path(db_path).resolve())
        os.environ["DB_PATH"] = resolved

    import database

    if db_path:
        database.configure_db(str(Path(db_path).resolve()))

    from action_models import Base as ActionBase
    from auth import AuthPrincipal, contact_lookup_candidates, create_auth_session, normalize_contact
    from ingestion import ingest_csv_data
    from models import LiveGrievance, User
    import main
    from fastapi.testclient import TestClient

    if db_path:
        main.engine = database.engine
        main.SessionLocal = database.SessionLocal
        main.DB_PATH = database.DB_PATH

    database.Base.metadata.create_all(bind=database.engine)
    ActionBase.metadata.create_all(bind=database.engine)
    main.ensure_schema_migrations()

    with database.SessionLocal() as init_db:
        ingest_csv_data(init_db, force_reload=False)

    citizen_pw, citizen_pw_random = _resolve_password("DEMO_CITIZEN_PASSWORD")
    officer_pw, officer_pw_random = _resolve_password("DEMO_OFFICER_PASSWORD")

    citizen_phone = "9823001122"
    citizen_name = "Demo Citizen (Nanded)"
    officers_spec = [
        ("demo_officer_d001", "Demo Officer (Roads & PWD)", "D001"),
        ("demo_officer_d016", "Demo Officer (Vigilance & Anti-Corruption)", "D016"),
        ("demo_officer_d020", "Demo Officer (General Administration)", "D020"),
    ]

    summary = {
        "db_path": database.DB_PATH,
        "citizen_created": False,
        "officers_created": [],
        "officers_skipped": [],
        "complaints_created": [],
        "complaints_skipped": [],
        "accounts": [],
    }

    with TestClient(main.app) as client:
        with database.SessionLocal() as db:
            admin_token = create_auth_session(
                db,
                AuthPrincipal(
                    user_id="ENV-ADMIN",
                    role="admin",
                    name="System Admin",
                    username="seed_admin",
                ),
            )
            admin_headers = {"Authorization": f"Bearer {admin_token}"}

            candidates = contact_lookup_candidates(citizen_phone)
            existing_citizen = (
                db.query(User)
                .filter(User.username.in_(candidates) | User.phone.in_(candidates))
                .first()
            )
            if existing_citizen is None:
                signup_res = client.post(
                    "/api/auth/signup",
                    json={
                        "name": citizen_name,
                        "phone": citizen_phone,
                        "password": citizen_pw,
                    },
                )
                if signup_res.status_code != 201:
                    raise RuntimeError(
                        f"Citizen signup failed ({signup_res.status_code}): {signup_res.text}"
                    )
                citizen_token = signup_res.json()["token"]
                summary["citizen_created"] = True
                summary["accounts"].append(("citizen", citizen_phone, "-", "created"))
                if citizen_pw_random:
                    print(f"[seed_demo] Created citizen '{citizen_phone}' with one-time password: {citizen_pw}")
                else:
                    print(f"[seed_demo] Created citizen '{citizen_phone}' (using DEMO_CITIZEN_PASSWORD).")
            else:
                summary["accounts"].append(("citizen", citizen_phone, "-", "existing"))
                citizen_token = create_auth_session(
                    db,
                    AuthPrincipal(
                        user_id=existing_citizen.user_id,
                        role=existing_citizen.role,
                        name=existing_citizen.name,
                        username=existing_citizen.username,
                        department_id=existing_citizen.department_id,
                    ),
                )
                print(f"[seed_demo] Citizen '{citizen_phone}' already exists; skipping.")

            citizen_headers = {"Authorization": f"Bearer {citizen_token}"}

            for uname, full_name, dept_id in officers_spec:
                norm_u = normalize_contact(uname)
                existing_off = db.query(User).filter(User.username == norm_u).first()
                if existing_off is not None:
                    summary["officers_skipped"].append(uname)
                    summary["accounts"].append(("officer", uname, dept_id, "existing"))
                    print(f"[seed_demo] Officer '{uname}' ({dept_id}) already exists; skipping.")
                    continue
                off_res = client.post(
                    "/api/admin/officers",
                    json={
                        "name": full_name,
                        "department_id": dept_id,
                        "temporary_password": officer_pw,
                        "username": uname,
                    },
                    headers=admin_headers,
                )
                if off_res.status_code != 201:
                    raise RuntimeError(
                        f"Officer creation failed for {uname} ({off_res.status_code}): {off_res.text}"
                    )
                summary["officers_created"].append(uname)
                summary["accounts"].append(("officer", uname, dept_id, "created"))
                if officer_pw_random:
                    print(f"[seed_demo] Created officer '{uname}' ({dept_id}) with one-time password: {officer_pw}")
                else:
                    print(f"[seed_demo] Created officer '{uname}' ({dept_id}) (using DEMO_OFFICER_PASSWORD).")

            # Seed demo supervisor account (cross-department oversight)
            sup_uname = normalize_contact("demo_supervisor")
            existing_sup = db.query(User).filter(User.username == sup_uname).first()
            if existing_sup is not None:
                summary["accounts"].append(("supervisor", "demo_supervisor", "ALL", "existing"))
            else:
                from auth import hash_password
                from datetime import datetime
                sup_user = User(
                    user_id="USR-DEMO-SUPERVISOR",
                    role="supervisor",
                    name="District Grievance Supervisor",
                    username=sup_uname,
                    department_id=None,
                    password_hash=hash_password(officer_pw),
                    is_active=True,
                    created_by="SEED_DEMO",
                    created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                )
                db.add(sup_user)
                db.commit()
                summary["accounts"].append(("supervisor", "demo_supervisor", "ALL", "created"))
                if officer_pw_random:
                    print(f"[seed_demo] Created supervisor 'demo_supervisor' with one-time password: {officer_pw}")
                else:
                    print("[seed_demo] Created supervisor 'demo_supervisor' (using DEMO_OFFICER_PASSWORD).")

            # Seed demo field worker account (D001)
            fw_uname = normalize_contact("demo_worker_d001")
            existing_fw = db.query(User).filter(User.username == fw_uname).first()
            if existing_fw is not None:
                summary["accounts"].append(("field_worker", "demo_worker_d001", "D001", "existing"))
            else:
                from auth import hash_password
                from datetime import datetime
                fw_user = User(
                    user_id="USR-DEMO-WORKER-D001",
                    role="field_worker",
                    name="Demo Field Worker (D001)",
                    username=fw_uname,
                    department_id="D001",
                    password_hash=hash_password(officer_pw),
                    is_active=True,
                    created_by="SEED_DEMO",
                    created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                )
                db.add(fw_user)
                db.commit()
                summary["accounts"].append(("field_worker", "demo_worker_d001", "D001", "created"))
                if officer_pw_random:
                    print(f"[seed_demo] Created field worker 'demo_worker_d001' with one-time password: {officer_pw}")
                else:
                    print("[seed_demo] Created field worker 'demo_worker_d001' (using DEMO_OFFICER_PASSWORD).")

            # Seed demo senior officer account (E7 SENIOR escalation owner)
            sen_uname = normalize_contact("demo_senior")
            existing_sen = db.query(User).filter(User.username == sen_uname).first()
            if existing_sen is not None:
                summary["accounts"].append(("senior", "demo_senior", "ALL", "existing"))
            else:
                from auth import hash_password
                from datetime import datetime
                sen_user = User(
                    user_id="USR-DEMO-SENIOR",
                    role="senior",
                    name="Senior District Officer",
                    username=sen_uname,
                    department_id=None,
                    password_hash=hash_password(officer_pw),
                    is_active=True,
                    created_by="SEED_DEMO",
                    created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                )
                db.add(sen_user)
                db.commit()
                summary["accounts"].append(("senior", "demo_senior", "ALL", "created"))
                if officer_pw_random:
                    print(f"[seed_demo] Created senior officer 'demo_senior' with one-time password: {officer_pw}")
                else:
                    print("[seed_demo] Created senior officer 'demo_senior' (using DEMO_OFFICER_PASSWORD).")

            # 1. Routine Marathi pothole auto-routed (Nanded, Vazirabad)
            c1_marker = "वजिराबाद, नांदेड येथील मुख्य रस्त्यावर"
            c1_id = _ensure_complaint_absent(db, c1_marker)
            if c1_id:
                summary["complaints_skipped"].append(("routine_marathi_pothole", c1_id))
            else:
                r1 = client.post(
                    "/api/grievances",
                    json={
                        "complaint_text": "वजिराबाद, नांदेड येथील मुख्य रस्त्यावर मोठे खड्डे पडले आहेत आणि पाणी साचले आहे.",
                        "citizen_name": citizen_name,
                        "citizen_contact": citizen_phone,
                        "category_id": "C001",
                        "district": "Nanded",
                        "broad_location_taluka": "Nanded",
                        "broad_location_locality": "Vazirabad",
                    },
                    headers=citizen_headers,
                )
                if r1.status_code not in (200, 201):
                    raise RuntimeError(f"Complaint 1 failed ({r1.status_code}): {r1.text}")
                c1_id = r1.json()["grievance_id"]
                summary["complaints_created"].append(("routine_marathi_pothole", c1_id))

            # 2. Hindi bribery complaint held & masked
            c2_marker = "रिश्वत मांग रहा है"
            c2_id = _ensure_complaint_absent(db, c2_marker)
            if c2_id:
                summary["complaints_skipped"].append(("hindi_bribery_sensitive", c2_id))
            else:
                r2 = client.post(
                    "/api/grievances",
                    json={
                        "complaint_text": "तहसील कार्यालय में अधिकारी प्रमाणपत्र के लिए 2000 रुपये रिश्वत मांग रहा है, मेरा नाम राजेश शर्मा और फोन 9876543210 है।",
                        "citizen_name": "राजेश शर्मा",
                        "citizen_contact": citizen_phone,
                        "district": "Nanded",
                        "broad_location_taluka": "Mukhed",
                        "broad_location_locality": "Tehsil Office",
                    },
                    headers=citizen_headers,
                )
                if r2.status_code not in (200, 201):
                    raise RuntimeError(f"Complaint 2 failed ({r2.status_code}): {r2.text}")
                c2_id = r2.json()["grievance_id"]
                summary["complaints_created"].append(("hindi_bribery_sensitive", c2_id))

            # 3a & 3b. Two similar Nanded Station Road complaints grouped into one incident
            c3a_marker = "Station Road bus stop in Nanded have broken the main road surface"
            c3a_id = _ensure_complaint_absent(db, c3a_marker)
            c3a_data = None
            if c3a_id:
                summary["complaints_skipped"].append(("station_road_group_a", c3a_id))
            else:
                r3a = client.post(
                    "/api/grievances",
                    json={
                        "complaint_text": "Large potholes and waterlogging near Station Road bus stop in Nanded have broken the main road surface.",
                        "citizen_name": citizen_name,
                        "citizen_contact": citizen_phone,
                        "category_id": "C001",
                        "district": "Nanded",
                        "broad_location_taluka": "Nanded",
                        "broad_location_locality": "Station Road",
                    },
                    headers=citizen_headers,
                )
                if r3a.status_code not in (200, 201):
                    raise RuntimeError(f"Complaint 3a failed ({r3a.status_code}): {r3a.text}")
                c3a_data = r3a.json()
                c3a_id = c3a_data["grievance_id"]
                summary["complaints_created"].append(("station_road_group_a", c3a_id))

            c3b_marker = "नांदेड स्टेशन रोड बस स्टॉपजवळ मुख्य रस्त्यावर"
            c3b_id = _ensure_complaint_absent(db, c3b_marker)
            c3b_data = None
            if c3b_id:
                summary["complaints_skipped"].append(("station_road_group_b", c3b_id))
            else:
                r3b = client.post(
                    "/api/mcp/register-complaint",
                    json={
                        "category_id": "C001",
                        "problem_type": "Pothole / Road Damage",
                        "description": "Large potholes and waterlogging near Station Road bus stop in Nanded.",
                        "original_text": "नांदेड स्टेशन रोड बस स्टॉपजवळ मुख्य रस्त्यावर मोठे खड्डे आणि पाणी साचले आहे.",
                        "taluka": "Nanded",
                        "locality": "Station Road",
                        "priority": "HIGH",
                        "citizen_name": "Station Road Commuter",
                        "citizen_contact": "9823001199",
                    },
                    headers=admin_headers,
                )
                if r3b.status_code not in (200, 201):
                    raise RuntimeError(f"Complaint 3b failed ({r3b.status_code}): {r3b.text}")
                c3b_data = r3b.json()
                c3b_id = c3b_data["grievance_id"]
                summary["complaints_created"].append(("station_road_group_b", c3b_id))

            # Ensure 3a and 3b share an incident_group_id if created or currently ungrouped
            t3a = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == c3a_id).first()
            t3b = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == c3b_id).first()
            if t3a and t3b and (
                not t3a.incident_group_id
                or not t3b.incident_group_id
                or t3a.incident_group_id != t3b.incident_group_id
            ):
                target_group = (
                    (t3b.incident_group_id if t3b else None)
                    or (t3a.incident_group_id if t3a else None)
                    or (t3b.suggested_incident_id if t3b else None)
                    or f"INC-STATION-{c3a_id}"
                )
                for gid in (c3a_id, c3b_id):
                    cg_res = client.post(
                        f"/api/grievances/{gid}/confirm-group",
                        json={"incident_group_id": target_group},
                        headers=admin_headers,
                    )
                    if cg_res.status_code != 200:
                        raise RuntimeError(
                            f"confirm-group failed for {gid} ({cg_res.status_code}): {cg_res.text}"
                        )

            # 4. Streetlight complaint (Bhokar, Bhokar Town -> STRONG precedent awaiting citizen confirmation)
            c4_marker = "Two streetlights on the lane near Bhokar Town are switched off"
            c4_id = _ensure_complaint_absent(db, c4_marker)
            if c4_id:
                summary["complaints_skipped"].append(("streetlight_bhokar", c4_id))
            else:
                r4 = client.post(
                    "/api/grievances",
                    json={
                        "complaint_text": "Two streetlights on the lane near Bhokar Town are switched off.",
                        "citizen_name": citizen_name,
                        "citizen_contact": citizen_phone,
                        "category_id": "C009",
                        "district": "Nanded",
                        "broad_location_taluka": "Bhokar",
                        "broad_location_locality": "Bhokar Town",
                    },
                    headers=citizen_headers,
                )
                if r4.status_code not in (200, 201):
                    raise RuntimeError(f"Complaint 4 failed ({r4.status_code}): {r4.text}")
                c4_id = r4.json()["grievance_id"]
                summary["complaints_created"].append(("streetlight_bhokar", c4_id))

    print("\n[seed_demo] Demo Accounts Summary (passwords in backend/.env):")
    print(f"{'Role':<10} | {'Username':<20} | {'Department':<12} | {'Status'}")
    print("-" * 60)
    for role_name, uname, dept, st in summary["accounts"]:
        print(f"{role_name:<10} | {uname:<20} | {dept:<12} | {st}")

    return summary


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Seed idempotent demo accounts and complaints.")
    parser.add_argument(
        "--db",
        dest="db_path",
        default=None,
        help="Optional SQLite DB path (uses backend/grievance.db when omitted).",
    )
    args = parser.parse_args()
    result = seed_demo(db_path=args.db_path)
    print(f"[seed_demo] Done: created={len(result['complaints_created'])}, skipped={len(result['complaints_skipped'])}")


if __name__ == "__main__":
    main_cli()
