import os
import sys
import json
import uuid
import secrets
import tempfile
from pathlib import Path

# Add backend to sys.path
backend_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(backend_dir))

# Configure isolated temp database so verification NEVER touches real grievance.db
temp_db = Path(tempfile.gettempdir()) / f"verify_test_{uuid.uuid4().hex[:8]}.db"
import database
database.configure_db(str(temp_db))

import main
main.engine = database.engine
main.SessionLocal = database.SessionLocal
main.DB_PATH = database.DB_PATH

from fastapi.testclient import TestClient
from auth import hash_password

# Configure ephemeral process-local admin/dev hashes for TestClient if not already provided
_TEST_ADMIN_USER = os.getenv("ADMIN_USERNAME") or "verify_admin"
_TEST_ADMIN_PASS = "VerifyAdmin#2026"
if not os.getenv("ADMIN_PASSWORD_HASH") or os.getenv("ADMIN_PASSWORD_HASH", "").startswith("your_"):
    os.environ["ADMIN_USERNAME"] = _TEST_ADMIN_USER
    os.environ["ADMIN_PASSWORD_HASH"] = hash_password(_TEST_ADMIN_PASS)
    _ADMIN_LOGIN = (_TEST_ADMIN_USER, _TEST_ADMIN_PASS)
else:
    _ADMIN_LOGIN = None

_TEST_DEV_USER = os.getenv("DEV_USERNAME") or "verify_dev"
_TEST_DEV_PASS = "VerifyDev#2026"
if not os.getenv("DEV_PASSWORD_HASH") or os.getenv("DEV_PASSWORD_HASH", "").startswith("your_"):
    os.environ["DEV_USERNAME"] = _TEST_DEV_USER
    os.environ["DEV_PASSWORD_HASH"] = hash_password(_TEST_DEV_PASS)
    _DEV_LOGIN = (_TEST_DEV_USER, _TEST_DEV_PASS)
else:
    _DEV_LOGIN = None

from main import app, lifespan
from database import SessionLocal, Base, engine
from models import Category, Department, GrievanceHistory, LiveGrievance, AuditLog, User, AuthSession, LoginAttempt
from ingestion import ingest_csv_data


def run_verification():
    print("=== STARTING BACKEND VERIFICATION ===")
    Base.metadata.create_all(bind=engine)

    # 1. Ingest CSV data
    db = SessionLocal()
    try:
        print("[1] Ingesting CSVs into SQLite...")
        ingest_csv_data(db, force_reload=True)
        cat_count = db.query(Category).count()
        dept_count = db.query(Department).count()
        hist_count = db.query(GrievanceHistory).count()
        print(f"    Categories in DB: {cat_count}")
        print(f"    Departments in DB: {dept_count}")
        print(f"    Grievance History in DB: {hist_count}")
        assert cat_count > 0, "No categories ingested!"
        assert dept_count > 0, "No departments ingested!"
        assert hist_count > 0, "No grievance history ingested!"
    finally:
        db.close()

    # 2. Test Endpoints via TestClient
    with TestClient(app) as client:
        print("\n[2] Testing Auth, RBAC & REST Endpoints:")

        # 0. Root frontend
        r_root = client.get("/")
        print(f"    GET / (Frontend Delivery) -> Status: {r_root.status_code}")
        assert r_root.status_code == 200
        assert "District Grievance" in r_root.text

        # Unauthenticated guard check
        r_unauth = client.get("/api/grievances")
        print(f"    GET /api/grievances (Unauthenticated) -> Status: {r_unauth.status_code}")
        assert r_unauth.status_code == 401

        # Citizen 1 signup
        suffix = uuid.uuid4().hex[:4]
        phone1 = f"987654{int(suffix, 16) % 10000:04d}"
        r_s1 = client.post("/api/auth/signup", json={
            "name": "Ramesh Kumar",
            "phone": phone1,
            "password": "CitizenPassword1!"
        })
        assert r_s1.status_code == 201, r_s1.text
        cit1_headers = {"Authorization": f"Bearer {r_s1.json()['token']}"}
        assert r_s1.json()["user"]["role"] == "citizen"

        # Citizen 2 signup
        phone2 = f"912345{int(suffix, 16) % 10000:04d}"
        r_s2 = client.post("/api/auth/signup", json={
            "name": "Vijay Deshmukh",
            "phone": phone2,
            "password": "CitizenPassword2!"
        })
        assert r_s2.status_code == 201, r_s2.text
        cit2_headers = {"Authorization": f"Bearer {r_s2.json()['token']}"}

        # Resolve demo officer password from env, or generate a random one once
        demo_officer_pw = os.getenv("DEMO_OFFICER_PASSWORD", "").strip()
        if not demo_officer_pw or demo_officer_pw.startswith("your_"):
            demo_officer_pw = secrets.token_urlsafe(16)
            print(f"    [Auth] Generated random DEMO_OFFICER_PASSWORD: {demo_officer_pw}")

        # Admin login & Officer provisioning
        off_headers = None
        if _ADMIN_LOGIN:
            r_adm = client.post("/api/auth/login", json={
                "identifier": _ADMIN_LOGIN[0],
                "password": _ADMIN_LOGIN[1],
                "login_type": "other"
            })
            assert r_adm.status_code == 200, r_adm.text
            assert r_adm.json()["user"]["role"] == "admin"
            adm_headers = {"Authorization": f"Bearer {r_adm.json()['token']}"}

            off_uname = f"officer_{suffix}"
            r_co = client.post("/api/admin/officers", headers=adm_headers, json={
                "name": "Inspector Joshi",
                "department_id": "D001",
                "temporary_password": demo_officer_pw,
                "username": off_uname
            })
            assert r_co.status_code == 201, r_co.text
            r_ol = client.post("/api/auth/login", json={
                "identifier": off_uname,
                "password": demo_officer_pw,
                "login_type": "officer"
            })
            assert r_ol.status_code == 200, r_ol.text
            assert r_ol.json()["user"]["role"] == "officer"
            off_headers = {"Authorization": f"Bearer {r_ol.json()['token']}"}

            # Citizen cannot create officers or access admin endpoints
            assert client.get("/api/admin/officers", headers=cit1_headers).status_code == 403
            print(f"    Auth & Admin officer provisioning verified (officer: {off_uname})")
        else:
            # Fallback if external .env admin hash already set: create officer directly for verification
            off_uname = f"officer_{suffix}"
            db = SessionLocal()
            try:
                db.add(User(
                    user_id=f"USR-OFF-{suffix.upper()}",
                    role="officer",
                    name="Inspector Joshi",
                    username=off_uname,
                    department_id="D001",
                    password_hash=hash_password(demo_officer_pw),
                    is_active=True,
                    created_by="VERIFY",
                    created_at="2026-12-01 00:00:00"
                ))
                db.commit()
            finally:
                db.close()
            r_ol = client.post("/api/auth/login", json={"identifier": off_uname, "password": demo_officer_pw})
            assert r_ol.status_code == 200
            off_headers = {"Authorization": f"Bearer {r_ol.json()['token']}"}

        # Failed login lockout test (5 failures -> 429)
        lock_user = f"lock_probe_{suffix}"
        for _ in range(5):
            r_fail = client.post("/api/auth/login", json={"identifier": lock_user, "password": "wrong"})
            assert r_fail.status_code == 401
        r_locked = client.post("/api/auth/login", json={"identifier": lock_user, "password": "wrong"})
        print(f"    Login lockout after 5 failures -> Status: {r_locked.status_code}")
        assert r_locked.status_code == 429

        # 1. GET /api/categories
        r = client.get("/api/categories")
        print(f"    GET /api/categories -> Status: {r.status_code}, Found {len(r.json())} categories")
        assert r.status_code == 200
        first_cat = r.json()[0]
        assert "category_id" in first_cat and "sla_days" in first_cat

        # 2. GET /api/departments
        r = client.get("/api/departments")
        print(f"    GET /api/departments -> Status: {r.status_code}, Found {len(r.json())} departments")
        assert r.status_code == 200
        first_dept = r.json()[0]
        assert "department_id" in first_dept and "department_name" in first_dept

        # 3. GET /api/grievances/history (Officer)
        r = client.get("/api/grievances/history?limit=5", headers=off_headers)
        print(f"    GET /api/grievances/history -> Status: {r.status_code}, Total: {r.json()['total']}")
        assert r.status_code == 200
        assert len(r.json()["items"]) > 0

        # 4. POST /api/intake (Multilingual, Citizen)
        r = client.post("/api/intake", headers=cit1_headers, json={
            "text": "नांदेड मध्ये खड्डे खूप आहेत आणि रस्ता तुटला आहे. तातडीने दुरुस्ती करा.",
            "language": "mr"
        })
        print(f"    POST /api/intake (Marathi) -> Status: {r.status_code}")
        assert r.status_code == 200
        intake_res = r.json()
        print(f"    Intake Result: Category suggestion: {intake_res.get('category_id_suggestion')}, Taluka: {intake_res.get('broad_location_taluka')}")

        # 5. POST /api/grievances (Routine Auto-Routed Case, Citizen 1)
        payload_routine = {
            "complaint_text": "Large pothole in front of Government Hospital, Nanded. Damaged road causing severe traffic.",
            "citizen_name": "Ramesh Kumar",
            "citizen_contact": phone1,
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
            "priority": "HIGH"
        }
        r_routine = client.post("/api/grievances", headers=cit1_headers, json=payload_routine)
        print(f"    POST /api/grievances (Routine) -> Status: {r_routine.status_code}")
        assert r_routine.status_code == 201
        routine_data = r_routine.json()
        gid_routine = routine_data["grievance_id"]
        print(f"    Routine Case Created: {gid_routine}, Policy Status: {routine_data['policy_gate_status']}")
        assert routine_data["policy_gate_status"] == "AUTO_ROUTED"

        # 6. POST /api/grievances (Sensitive / Confidential Case, Citizen 1)
        payload_sensitive = {
            "complaint_text": "Urgent confidential child safety concern near Bahadarpura school. Contact father Ramesh at 9876543210.",
            "citizen_name": "Suresh Patil",
            "citizen_contact": phone1,
            "category_id": "C018",
            "broad_location_taluka": "Kandhar",
            "broad_location_locality": "Bahadarpura",
            "priority": "CRITICAL"
        }
        r_sensitive = client.post("/api/grievances", headers=cit1_headers, json=payload_sensitive)
        print(f"    POST /api/grievances (Sensitive) -> Status: {r_sensitive.status_code}")
        assert r_sensitive.status_code == 201
        sensitive_data = r_sensitive.json()
        gid_sensitive = sensitive_data["grievance_id"]
        print(f"    Sensitive Case: {gid_sensitive}, Policy Status: {sensitive_data['policy_gate_status']}")
        print(f"    Citizen Name Masked: {sensitive_data['citizen_name']}")
        print(f"    Masked Complaint: {sensitive_data['complaint_text']}")
        assert sensitive_data["policy_gate_status"] == "HUMAN_REVIEW_REQUIRED"
        assert sensitive_data["citizen_name"] == "[ANONYMOUS_CITIZEN]"
        assert "[REDACTED_PHONE]" in sensitive_data["complaint_text"]

        # 7. Duplicate Check Test (Different Citizen 2 in same taluka within 48h)
        payload_dup = {
            "complaint_text": "Very large pothole near Station Road Government Hospital, Nanded road is broken.",
            "citizen_name": "Vijay Deshmukh",
            "citizen_contact": phone2,
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road"
        }
        r_dup = client.post("/api/grievances", headers=cit2_headers, json=payload_dup)
        print(f"    POST /api/grievances (Potential Duplicate) -> Status: {r_dup.status_code}")
        assert r_dup.status_code == 201
        dup_data = r_dup.json()
        gid_dup = dup_data["grievance_id"]
        print(f"    Suggested Incident Group: {dup_data.get('suggested_incident_id')}")
        assert dup_data.get("suggested_incident_id") is not None or dup_data.get("incident_group_id") is not None

        # 8. GET /api/grievances (Officer sees only own department D001, Citizen 2 sees only own, Developer sees protected masked)
        r = client.get("/api/grievances", headers=off_headers)
        print(f"    GET /api/grievances (Officer D001) -> Status: {r.status_code}, Count: {len(r.json())}")
        assert r.status_code == 200
        assert len(r.json()) >= 2
        assert all(t["department_id"] == "D001" for t in r.json()), "D001 officer must only see D001 tickets"
        assert client.get(f"/api/grievances/{gid_sensitive}", headers=off_headers).status_code == 403

        # Provision/login D018 officer to handle D018 sensitive ticket
        off_d018_uname = f"officer_d018_{suffix}"
        if _ADMIN_LOGIN:
            r_co18 = client.post("/api/admin/officers", headers=adm_headers, json={
                "name": "Inspector Deshmukh (D018)",
                "department_id": "D018",
                "temporary_password": demo_officer_pw,
                "username": off_d018_uname
            })
            assert r_co18.status_code == 201, r_co18.text
        else:
            db = SessionLocal()
            try:
                db.add(User(
                    user_id=f"USR-OFF18-{suffix.upper()}",
                    role="officer",
                    name="Inspector Deshmukh (D018)",
                    username=off_d018_uname,
                    department_id="D018",
                    password_hash=hash_password(demo_officer_pw),
                    is_active=True,
                    created_by="VERIFY",
                    created_at="2026-12-01 00:00:00"
                ))
                db.commit()
            finally:
                db.close()
        r_ol18 = client.post("/api/auth/login", json={"identifier": off_d018_uname, "password": demo_officer_pw})
        assert r_ol18.status_code == 200, r_ol18.text
        off_d018_headers = {"Authorization": f"Bearer {r_ol18.json()['token']}"}

        r_c2_list = client.get("/api/grievances", headers=cit2_headers)
        assert r_c2_list.status_code == 200
        assert all(t["grievance_id"] == gid_dup for t in r_c2_list.json()), "Citizen 2 should only see own ticket"

        if _DEV_LOGIN:
            r_dl = client.post("/api/auth/login", json={"identifier": _DEV_LOGIN[0], "password": _DEV_LOGIN[1]})
            assert r_dl.status_code == 200
            dev_headers = {"Authorization": f"Bearer {r_dl.json()['token']}"}
            r_dev_t = client.get(f"/api/grievances/{gid_sensitive}", headers=dev_headers)
            assert r_dev_t.status_code == 200
            assert r_dev_t.json()["complaint_text"] == "[PROTECTED_CITIZEN_COMPLAINT_MASKED]"
            assert r_dev_t.json()["broad_location_locality"] == "[REDACTED_LOCALITY]"
            assert client.get("/api/dev/system", headers=dev_headers).status_code == 200
            assert client.get("/api/dev/system", headers=off_headers).status_code == 403
            print("    Developer role health & protected-citizen masking verified OK!")

        # 9. PATCH /api/grievances/{id}/assign (D018 officer allowed on D018, D001 officer 403, Citizen 403)
        assert client.patch(f"/api/grievances/{gid_sensitive}/assign", headers=cit1_headers, json={"department_id": "D018"}).status_code == 403
        assert client.patch(f"/api/grievances/{gid_sensitive}/assign", headers=off_headers, json={"department_id": "D018"}).status_code == 403
        r = client.patch(f"/api/grievances/{gid_sensitive}/assign", headers=off_d018_headers, json={
            "department_id": "D018",
            "officer_notes": "Assigned to Women & Child Welfare senior inspector for confidential inquiry."
        })
        print(f"    PATCH /api/grievances/{gid_sensitive}/assign -> Status: {r.status_code}")
        assert r.status_code == 200
        assert r.json()["status"] == "Assigned"

        # 10. PATCH /api/grievances/{id}/status (Officer Proposed Resolve, then Citizen 1 Dispute Reopen)
        r_res = client.patch(f"/api/grievances/{gid_routine}/status", headers=off_headers, json={
            "status": "Resolved",
            "resolution_text": "Pothole filled with cold mix asphalt."
        })
        assert r_res.status_code == 200
        assert r_res.json()["status"] in ("Proposed Resolved", "Resolved")

        r_disp = client.patch(f"/api/grievances/{gid_routine}/status", headers=cit1_headers, json={
            "status": "Disputed",
            "actor": "CITIZEN",
            "dispute_reason": "Pothole was only partially covered and broke again after morning rain!"
        })
        print(f"    PATCH /api/grievances/{gid_routine}/status (Citizen Dispute) -> Status: {r_disp.status_code}")
        assert r_disp.status_code == 200
        disp_data = r_disp.json()
        assert disp_data["dispute_count"] == 1
        assert "Dispute" in disp_data["status"]

        # 11. POST /api/work-orders (Officer)
        r_wo = client.post("/api/work-orders", headers=off_headers, json={
            "grievance_id": gid_routine,
            "department_id": "D001",
            "category_id": "C001",
            "action_type": "EMERGENCY_ROAD_REPAIR",
            "taluka": "Nanded",
            "locality": "Station Road"
        })
        print(f"    POST /api/work-orders -> Status: {r_wo.status_code}, Order ID: {r_wo.json().get('work_order_id')}")
        assert r_wo.status_code == 200

        # 12. GET /api/audit-logs (Officer)
        r_audit = client.get("/api/audit-logs", headers=off_headers)
        print(f"    GET /api/audit-logs -> Status: {r_audit.status_code}, Total logs: {len(r_audit.json())}")
        assert r_audit.status_code == 200
        assert len(r_audit.json()) > 0
        actors = {l["actor"] for l in r_audit.json()}
        print(f"    Audit actors verified: {actors}")
        assert "AI_SYSTEM" in actors

        # 13. Predictive SLA Endpoints (Officer auth enforced, sensitive pre-mortem generic)
        assert client.get(f"/api/sla/risk/{gid_routine}").status_code == 401
        r_sla_risk = client.get(f"/api/sla/risk/{gid_routine}", headers=off_headers)
        assert r_sla_risk.status_code == 200, r_sla_risk.text
        sla_risk_data = r_sla_risk.json()
        assert "risk" in sla_risk_data and "alert_tier" in sla_risk_data

        r_sla_pm = client.post(f"/api/sla/premortem/{gid_sensitive}", headers=off_d018_headers)
        assert r_sla_pm.status_code == 200, r_sla_pm.text
        pm_data = r_sla_pm.json()
        if pm_data.get("premortem_generated"):
            assert "Confidential case held under elevated SLA monitoring" in pm_data["premortem_explanation"]
            assert "Bahadarpura" not in pm_data["premortem_explanation"]

        r_bt = client.get("/api/sla/backtest", headers=off_headers)
        assert r_bt.status_code == 200, r_bt.text
        assert "predictive_model_performance" in r_bt.json() and "disclaimer" in r_bt.json()
        print("    Predictive SLA endpoints (/api/sla/risk, /premortem, /backtest) verified OK!")

    print("\n=== ALL BACKEND ENDPOINTS AND AGENT LOGIC VERIFIED 100% OK! ===")
    try:
        database.engine.dispose()
        if temp_db.exists():
            temp_db.unlink()
    except Exception:
        pass


if __name__ == "__main__":
    run_verification()
