"""
Comprehensive Localhost Explorer Seeder for SamadhanAI.
Populates multiple Officers, Departmental & All-Dept Supervisors, Senior Officer,
Field Workers, Citizens, and diverse complaints covering E1-E7 + new features.

Usage:
    cd backend
    .\\.venv\\Scripts\\python.exe seed_explore.py
"""

import base64
import io
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from fastapi.testclient import TestClient
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(dotenv_path=BACKEND_DIR / ".env", override=False)

import database
import main
from action_models import Base as ActionBase
from auth import AuthPrincipal, contact_lookup_candidates, create_auth_session, hash_password
from ingestion import ingest_csv_data
from models import LiveGrievance, User


def _sample_png(color=(20, 110, 90)) -> str:
    img = Image.new("RGB", (64, 64), color=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _ensure_user(
    db,
    *,
    username: str,
    role: str,
    name: str,
    password: str,
    department_id: str | None = None,
    phone: str | None = None,
    email: str | None = None,
) -> User:
    existing = db.query(User).filter(User.username == username).first()
    if existing:
        existing.role = role
        existing.name = name
        existing.department_id = department_id
        existing.password_hash = hash_password(password)
        existing.is_active = True
        existing.must_change_password = False
        if email is not None:
            existing.email = email
        db.commit()
        db.refresh(existing)
        return existing

    prefix = {
        "supervisor": "SUP",
        "senior": "SEN",
        "officer": "OFF",
        "field_worker": "FW",
        "citizen": "CIT",
    }.get(role, "USR")
    import uuid
    row = User(
        user_id=f"USR-{prefix}-{uuid.uuid4().hex[:8].upper()}",
        role=role,
        name=name,
        phone=phone,
        email=email,
        username=username,
        department_id=department_id,
        password_hash=hash_password(password),
        is_active=True,
        must_change_password=False,
        created_by="seed_explore",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _exists_marker(db, marker: str) -> str | None:
    like_pat = f"%{marker}%"
    row = (
        db.query(LiveGrievance)
        .filter(
            (LiveGrievance.original_text.ilike(like_pat))
            | (LiveGrievance.complaint_text.ilike(like_pat))
        )
        .first()
    )
    return row.grievance_id if row else None


def run_seed():
    database.Base.metadata.create_all(bind=database.engine)
    ActionBase.metadata.create_all(bind=database.engine)
    main.ensure_schema_migrations()

    with database.SessionLocal() as db:
        ingest_csv_data(db, force_reload=False)

        # 1. Seed Staff Accounts
        _ensure_user(db, username="sup_district", role="supervisor", name="District All-Dept Supervisor", password="SupPass@123", department_id=None)
        _ensure_user(db, username="sup_pwd_d001", role="supervisor", name="PWD Departmental Supervisor", password="SupPass@123", department_id="D001")
        _ensure_user(db, username="sup_water_d002", role="supervisor", name="Water Dept Supervisor", password="SupPass@123", department_id="D002")
        _ensure_user(db, username="senior_nanded", role="senior", name="Senior District Officer", password="SenPass@123", department_id=None)

        off_d1 = _ensure_user(db, username="officer_d001", role="officer", name="Rajesh Deshmukh (PWD)", password="OffPass@123", department_id="D001")
        off_d2 = _ensure_user(db, username="officer_d002", role="officer", name="Sneha Kulkarni (Water)", password="OffPass@123", department_id="D002")
        _ensure_user(db, username="officer_d003", role="officer", name="Amit Shinde (Electricity)", password="OffPass@123", department_id="D003")
        _ensure_user(db, username="officer_d004", role="officer", name="Priya Jadhav (Drainage)", password="OffPass@123", department_id="D004")
        _ensure_user(db, username="officer_d016", role="officer", name="Vikas Pawar (Vigilance)", password="OffPass@123", department_id="D016")

        fw_d1_a = _ensure_user(db, username="fw_d001_a", role="field_worker", name="Ramesh Suryawanshi (PWD FW-1)", password="FwPass@123", department_id="D001")
        _ensure_user(db, username="fw_d001_b", role="field_worker", name="Suresh Kamble (PWD FW-2)", password="FwPass@123", department_id="D001")
        fw_d2_a = _ensure_user(db, username="fw_d002_a", role="field_worker", name="Mahesh Chavan (Water FW)", password="FwPass@123", department_id="D002")
        _ensure_user(db, username="fw_d003_a", role="field_worker", name="KiranPatil (Elec FW)", password="FwPass@123", department_id="D003")

        # 2. Seed Citizens
        c1 = _ensure_user(db, username="9823001122", phone="9823001122", email="anita.kale@nanded.demo.in", role="citizen", name="Anita Kale", password="CitPass@123")
        c2 = _ensure_user(db, username="9823001133", phone="9823001133", email="rohit.patil@nanded.demo.in", role="citizen", name="Rohit Patil", password="CitPass@123")
        c3 = _ensure_user(db, username="9823001144", phone="9823001144", email=None, role="citizen", name="Sunita More", password="CitPass@123")

        admin_tok = create_auth_session(db, AuthPrincipal(user_id="ENV-ADMIN", role="admin", name="District Admin", username=os.getenv("ADMIN_USERNAME", "admin")))
        off1_tok = create_auth_session(db, AuthPrincipal(user_id=off_d1.user_id, role="officer", name=off_d1.name, username=off_d1.username, department_id="D001", department_name="Public Works Department"))
        off2_tok = create_auth_session(db, AuthPrincipal(user_id=off_d2.user_id, role="officer", name=off_d2.name, username=off_d2.username, department_id="D002", department_name="Water Supply Department"))
        c1_tok = create_auth_session(db, AuthPrincipal(user_id=c1.user_id, role="citizen", name=c1.name, username=c1.username, phone=c1.phone, email=c1.email))
        c2_tok = create_auth_session(db, AuthPrincipal(user_id=c2.user_id, role="citizen", name=c2.name, username=c2.username, phone=c2.phone, email=c2.email))
        c3_tok = create_auth_session(db, AuthPrincipal(user_id=c3.user_id, role="citizen", name=c3.name, username=c3.username, phone=c3.phone))
        off_d1_id = off_d1.user_id
        off_d2_id = off_d2.user_id
        fw_d1_a_id = fw_d1_a.user_id
        fw_d2_a_id = fw_d2_a.user_id

    adm_h = {"Authorization": f"Bearer {admin_tok}"}
    off1_h = {"Authorization": f"Bearer {off1_tok}"}
    off2_h = {"Authorization": f"Bearer {off2_tok}"}
    c1_h = {"Authorization": f"Bearer {c1_tok}"}
    c2_h = {"Authorization": f"Bearer {c2_tok}"}
    c3_h = {"Authorization": f"Bearer {c3_tok}"}

    created = []
    with TestClient(main.app) as client:
        # Register demo FCM token for Citizen 1
        client.post("/api/auth/push-token", json={"fcm_token": "demo-fcm-device-token-anita-001"}, headers=c1_h)

        # Scenario A: 3-Complaint Multilingual Cluster (Vazirabad Pothole)
        cluster_specs = [
            (c1_h, "Deep pothole near Vazirabad Main Road bus stop causing traffic jams [SEED-CLUSTER-1].", "Vazirabad"),
            (c2_h, "वजिराबाद मुख्य रस्त्यावर मोठा खड्डा पडला आहे, अपघात होत आहेत [SEED-CLUSTER-2].", "Vazirabad"),
            (c3_h, "वजीराबाद मेन रोड पर बड़ा गड्ढा है, गाड़ियां फंस रही हैं [SEED-CLUSTER-3].", "Vazirabad"),
        ]
        with database.SessionLocal() as db:
            for hdr, txt, loc in cluster_specs:
                marker = txt.split("[")[-1].rstrip("].")
                if not _exists_marker(db, marker):
                    r = client.post("/api/grievances", json={
                        "complaint_text": txt,
                        "category_id": "C001",
                        "broad_location_taluka": "Nanded",
                        "broad_location_locality": loc,
                    }, headers=hdr)
                    if r.status_code == 201:
                        created.append(r.json()["grievance_id"])

        # Scenario B: Multi-Department Linked Tasks (E3)
        with database.SessionLocal() as db:
            if not _exists_marker(db, "SEED-MULTIDEPT"):
                r = client.post("/api/grievances", json={
                    "complaint_text": "Burst water pipeline flooded the open drain and damaged the road surface in Cidco Sector 4 [SEED-MULTIDEPT].",
                    "category_id": "C004",
                    "broad_location_taluka": "Nanded",
                    "broad_location_locality": "Cidco Sector 4",
                }, headers=c1_h)
                if r.status_code == 201:
                    created.append(r.json()["grievance_id"])

        # Scenario C: Pending SLA Extension Request (Steel shortage)
        with database.SessionLocal() as db:
            ext_gid = _exists_marker(db, "SEED-SLA-EXT")
            if not ext_gid:
                r = client.post("/api/grievances", json={
                    "complaint_text": "Collapsed iron culvert slab on Taroda Naka bridge needs heavy steel plate replacement [SEED-SLA-EXT].",
                    "category_id": "C001",
                    "broad_location_taluka": "Nanded",
                    "broad_location_locality": "Taroda Naka",
                }, headers=c2_h)
                if r.status_code == 201:
                    ext_gid = r.json()["grievance_id"]
                    created.append(ext_gid)
            if ext_gid:
                proposed = (datetime.now() + timedelta(days=12)).strftime("%Y-%m-%d")
                client.post(f"/api/grievances/{ext_gid}/sla-extension", json={
                    "proposed_due_date": proposed,
                    "reason": "Unavailability of structural steel plates from PWD supplier; awaiting batch delivery.",
                }, headers=off1_h)

        # Scenario D: Field Worker Photo Uploaded -> Pending Officer Approval
        with database.SessionLocal() as db:
            fw_gid = _exists_marker(db, "SEED-FW-UPLOADED")
            if not fw_gid:
                r = client.post("/api/grievances", json={
                    "complaint_text": "Broken footpath kerb stones outside ITI Corner Nanded [SEED-FW-UPLOADED].",
                    "category_id": "C001",
                    "broad_location_taluka": "Nanded",
                    "broad_location_locality": "ITI Corner",
                }, headers=c1_h)
                if r.status_code == 201:
                    fw_gid = r.json()["grievance_id"]
                    created.append(fw_gid)
            if fw_gid:
                req_res = client.post(f"/api/grievances/{fw_gid}/field-worker-photo-request", json={
                    "dept_id": "D001",
                    "requested_by_officer_id": off_d1_id,
                    "field_worker_id": fw_d1_a_id,
                    "instruction": "Upload live photo after fixing kerb stones at ITI Corner.",
                }, headers=off1_h)
                if req_res.status_code == 200:
                    req_id = req_res.json()["id"]
                    client.post(f"/api/field-worker/photo-requests/{req_id}/upload", json={"image_b64": _sample_png((16, 130, 95))})

        # Scenario E: Resolved Ticket with Verified After-Fix Photo Shared with Citizen
        with database.SessionLocal() as db:
            res_gid = _exists_marker(db, "SEED-VERIFIED-PHOTO")
            if not res_gid:
                r = client.post("/api/grievances", json={
                    "complaint_text": "Main water supply valve leaking heavily in Shivaji Nagar [SEED-VERIFIED-PHOTO].",
                    "category_id": "C004",
                    "broad_location_taluka": "Nanded",
                    "broad_location_locality": "Shivaji Nagar",
                }, headers=c1_h)
                if r.status_code == 201:
                    res_gid = r.json()["grievance_id"]
                    created.append(res_gid)
            if res_gid:
                req_res = client.post(f"/api/grievances/{res_gid}/field-worker-photo-request", json={
                    "dept_id": "D002",
                    "requested_by_officer_id": off_d2_id,
                    "field_worker_id": fw_d2_a_id,
                    "instruction": "Upload photo of repaired water valve.",
                }, headers=off2_h)
                if req_res.status_code == 200:
                    req_id = req_res.json()["id"]
                    img_uri = _sample_png((25, 100, 165))
                    client.post(f"/api/field-worker/photo-requests/{req_id}/upload", json={"image_b64": img_uri})
                    client.post(f"/api/field-worker/photo-requests/{req_id}/verify", json={"approve": True, "note": "Valve replaced and tested cleanly."}, headers=off2_h)
                    client.patch(f"/api/grievances/{res_gid}/status", json={
                        "status": "Resolved",
                        "remarks": "Water valve replaced by field crew.",
                        "after_fix_photo_url": img_uri,
                    }, headers=off2_h)

        # Scenario F: Sensitive / Bribery Case with EXIF-Stripped Evidence
        with database.SessionLocal() as db:
            if not _exists_marker(db, "SEED-SENSITIVE-BRIBE"):
                r = client.post("/api/grievances", json={
                    "complaint_text": "Mr. Harshal at Vazirabad office demanded Rs 5000 bribe to approve water connection [SEED-SENSITIVE-BRIBE].",
                    "category_id": "C004",
                    "broad_location_taluka": "Nanded",
                    "broad_location_locality": "Vazirabad",
                    "identity_hiding": True,
                    "photo_url": _sample_png((180, 50, 50)),
                }, headers=c1_h)
                if r.status_code == 201:
                    created.append(r.json()["grievance_id"])

        # Scenario G: Overdue Electricity Ticket -> Escalate via E7 Ladder
        with database.SessionLocal() as db:
            esc_gid = _exists_marker(db, "SEED-ESCALATED-E7")
            if not esc_gid:
                r = client.post("/api/grievances", json={
                    "complaint_text": "Sparking electric transformer pole near Degloor Naka poses fire hazard [SEED-ESCALATED-E7].",
                    "category_id": "C010",
                    "broad_location_taluka": "Nanded",
                    "broad_location_locality": "Degloor Naka",
                }, headers=c2_h)
                if r.status_code == 201:
                    esc_gid = r.json()["grievance_id"]
                    created.append(esc_gid)
            if esc_gid:
                client.post(f"/api/grievances/{esc_gid}/expire-sla", headers=adm_h)
                future_as_of = (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S")
                client.post("/api/sla/run-scheduler", json={"as_of": future_as_of}, headers=adm_h)

        # Scenario H: E3 Inter-Department Chain-of-Custody (3-Dept: D003 -> D002 -> D001, Stage 1 Active)
        with database.SessionLocal() as db:
            from linked_tasks import ensure_task_tables, auto_create_linked_tasks, complete_stage_and_handoff
            ensure_task_tables(db)
            e3_active_gid = _exists_marker(db, "SEED-E3-CHAIN-ACTIVE")
            if not e3_active_gid:
                r = client.post("/api/grievances", json={
                    "complaint_text": "Fallen electric pole with live wire near burst water pipeline and large road pothole at Vazirabad Chowk [SEED-E3-CHAIN-ACTIVE].",
                    "broad_location_taluka": "Nanded",
                    "broad_location_locality": "Vazirabad Chowk",
                }, headers=c1_h)
                if r.status_code == 201:
                    e3_active_gid = r.json()["grievance_id"]
                    created.append(e3_active_gid)
            if e3_active_gid:
                auto_create_linked_tasks(
                    db,
                    e3_active_gid,
                    "Fallen electric pole with live wire near burst water pipeline and large road pothole",
                    primary_dept="D003",
                )

        # Scenario I: E3 Inter-Department Mid-Handoff (D002 Completed -> D001 Active)
        with database.SessionLocal() as db:
            from linked_tasks import ensure_task_tables, auto_create_linked_tasks, list_tasks_for_grievance, complete_stage_and_handoff
            ensure_task_tables(db)
            e3_mid_gid = _exists_marker(db, "SEED-E3-CHAIN-MID")
            if not e3_mid_gid:
                r = client.post("/api/grievances", json={
                    "complaint_text": "Burst water pipeline leaking onto Station Road causing deep pothole [SEED-E3-CHAIN-MID].",
                    "broad_location_taluka": "Nanded",
                    "broad_location_locality": "Station Road",
                }, headers=c2_h)
                if r.status_code == 201:
                    e3_mid_gid = r.json()["grievance_id"]
                    created.append(e3_mid_gid)
            if e3_mid_gid:
                auto_create_linked_tasks(
                    db,
                    e3_mid_gid,
                    "Burst water pipeline leaking onto Station Road causing deep pothole",
                    primary_dept="D002",
                )
                stages = list_tasks_for_grievance(db, e3_mid_gid)
                if stages and stages[0]["status"] != "DONE":
                    complete_stage_and_handoff(
                        db,
                        task_id=stages[0]["id"],
                        actor_user_id=off_d2_id,
                        actor_name="Water Officer (Seed)",
                        actor_dept="D002",
                        note="Pipeline welded and water leakage stopped; handed over to PWD Roads for resurfacing.",
                    )

        # Scenario J: Offline SMS Webhook Intake (SMD1| protocol, idempotent key)
        with database.SessionLocal() as db:
            if not _exists_marker(db, "SEED-OFFLINE-SMS"):
                r_sms = client.post("/api/webhooks/inbound-sms", json={
                    "from": "+919823001199",
                    "body": "SMD1|idem-seed-sms-001|C002|Nanded|Degloor Naka|19.1601,77.3112|ANON=0|Water supply line leak reported via offline SMS [SEED-OFFLINE-SMS]",
                })
                if r_sms.status_code == 200 and r_sms.json().get("grievance_id"):
                    created.append(r_sms.json()["grievance_id"])

    print(f"Seeded {len(created)} new demo grievances: {created}")


if __name__ == "__main__":
    run_seed()
