import os
import sys
import json
import uuid
import secrets
from datetime import datetime
from pathlib import Path

backend_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(backend_dir))

from fastapi.testclient import TestClient

from auth import hash_password
from database import SessionLocal, Base, engine
from ingestion import ingest_csv_data
from models import LiveGrievance, AuditLog, User
from action_models import ActionWebhookLog, ActionNotificationLog

# Configure ephemeral process-local admin hash if not already set (same as verify_backend.py)
_TEST_ADMIN_USER = os.getenv("ADMIN_USERNAME") or "verify_f6_admin"
_TEST_ADMIN_PASS = "VerifyAdmin#2026"
if not os.getenv("ADMIN_PASSWORD_HASH") or os.getenv("ADMIN_PASSWORD_HASH", "").startswith("your_"):
    os.environ["ADMIN_USERNAME"] = _TEST_ADMIN_USER
    os.environ["ADMIN_PASSWORD_HASH"] = hash_password(_TEST_ADMIN_PASS)
    _ADMIN_LOGIN = (_TEST_ADMIN_USER, _TEST_ADMIN_PASS)
else:
    _ADMIN_LOGIN = None

from main import app, ensure_schema_migrations


def run_feature6_verification():
    print("=== STARTING FEATURE 06 (ACTION AGENT) VERIFICATION ===")
    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations()

    db = SessionLocal()
    try:
        ingest_csv_data(db, force_reload=False)

        # Seed 3 test live tickets if not present
        test_tickets = [
            LiveGrievance(
                grievance_id="GRV-F6-ROUTINE",
                complaint_text="Severe potholes on Station Road, Nanded.",
                category_id="C001",
                category="Roads and Infrastructure",
                subcategory="Potholes / damaged roads",
                department_id="D001",
                broad_location_taluka="Nanded",
                broad_location_locality="Station Road",
                submission_date="2026-11-29 10:00:00",
                status="In Progress",
                priority="HIGH",
                sla_days=5,
                sensitive=False,
                identity_hiding=False,
                ai_auto_closed=False,
                citizen_name="Ramesh Kumar",
                citizen_contact="9823012345",
                ai_summary="Potholes on Station Road, Nanded.",
                ai_confidence=0.94,
                policy_gate_status="AUTO_ROUTED",
                sla_due_date="2026-12-04 10:00:00",
                sla_breach_risk=False,
            ),
            LiveGrievance(
                grievance_id="GRV-F6-SENSITIVE",
                complaint_text="Confidential child safety concern near school.",
                category_id="C018",
                category="Women and Child Welfare",
                subcategory="Child safety / protection concern",
                department_id="D018",
                broad_location_taluka="Kandhar",
                broad_location_locality="Bahadarpura",
                submission_date="2026-11-29 10:05:00",
                status="Pending Review",
                priority="CRITICAL",
                sla_days=1,
                sensitive=True,
                identity_hiding=True,
                ai_auto_closed=False,
                citizen_name="[ANONYMOUS_CITIZEN]",
                citizen_contact="[CONFIDENTIAL_PROTECTED]",
                ai_summary="Confidential child protection review requested.",
                ai_confidence=0.91,
                policy_gate_status="HUMAN_REVIEW_REQUIRED",
                sla_due_date="2026-11-30 10:05:00",
                sla_breach_risk=False,
            ),
            LiveGrievance(
                grievance_id="GRV-F6-SLA-RISK",
                complaint_text="Pipeline leakage in Mukhed main market.",
                category_id="C003",
                category="Water Supply",
                subcategory="Pipeline leakage",
                department_id="D002",
                broad_location_taluka="Mukhed",
                broad_location_locality="Main Market",
                submission_date="2026-11-25 10:00:00",
                status="In Progress",
                priority="HIGH",
                sla_days=3,
                sensitive=False,
                identity_hiding=False,
                ai_auto_closed=False,
                citizen_name="Anita Joshi",
                citizen_contact="9811122233",
                ai_summary="Drinking water pipeline leakage in Mukhed.",
                ai_confidence=0.93,
                policy_gate_status="AUTO_ROUTED",
                sla_due_date="2026-11-28 10:00:00",
                sla_breach_risk=True,
            ),
        ]
        for t in test_tickets:
            db.merge(t)
        db.commit()
    finally:
        db.close()

    # Seed officer account directly if external admin hash is configured (same pattern as verify_backend.py)
    off_uname = f"f6_officer_{uuid.uuid4().hex[:6]}"
    off_pw = secrets.token_urlsafe(16)
    if not _ADMIN_LOGIN:
        db = SessionLocal()
        try:
            db.add(User(
                user_id=f"USR-F6-{uuid.uuid4().hex[:8].upper()}",
                role="officer",
                name="Feature 6 Duty Officer",
                username=off_uname,
                password_hash=hash_password(off_pw),
                department_id="D001",
                is_active=True,
                created_by="VERIFY_F6",
                created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ))
            db.commit()
        finally:
            db.close()

    with TestClient(app) as client:
        if _ADMIN_LOGIN:
            r_adm = client.post("/api/auth/login", json={
                "identifier": _ADMIN_LOGIN[0],
                "password": _ADMIN_LOGIN[1],
                "login_type": "other",
            })
            assert r_adm.status_code == 200, r_adm.text
            adm_headers = {"Authorization": f"Bearer {r_adm.json()['token']}"}
            r_co = client.post("/api/admin/officers", headers=adm_headers, json={
                "name": "Feature 6 Duty Officer",
                "department_id": "D001",
                "temporary_password": off_pw,
                "username": off_uname,
            })
            assert r_co.status_code == 201, r_co.text

        r_ol = client.post("/api/auth/login", json={
            "identifier": off_uname,
            "password": off_pw,
            "login_type": "officer",
        })
        assert r_ol.status_code == 200, r_ol.text
        auth_headers = {"Authorization": f"Bearer {r_ol.json()['token']}"}

        # 1. Routine AUTO_ROUTED execution (Marathi WhatsApp + Email + Webhook)
        r1 = client.post("/api/actions/execute/GRV-F6-ROUTINE", headers=auth_headers, json={"language": "mr"})
        assert r1.status_code == 200, r1.text
        d1 = r1.json()
        print(f"[1] Routine Execution -> Mode: {d1['assignment']['mode']}, Assignee: {d1['assignment']['assignee']}, Webhook: {d1['webhook_dispatched']}")
        assert d1["assignment"]["mode"] == "AUTO_ASSIGNED"
        assert d1["webhook_dispatched"] is True
        assert d1["notifications_sent"] == 2

        # 2. Sensitive + Identity Hiding execution (must hold for human review & mask PII)
        r2 = client.post("/api/actions/execute/GRV-F6-SENSITIVE", headers=auth_headers, json={"language": "en", "force_webhook": True})
        assert r2.status_code == 200, r2.text
        d2 = r2.json()
        print(f"[2] Sensitive Execution -> Mode: {d2['assignment']['mode']}, Status: {d2['assignment']['status']}")
        assert d2["assignment"]["mode"] == "HELD_FOR_HUMAN_REVIEW"
        assert d2["assignment"]["status"] == "Pending Review"

        # 3. Proactive SLA Escalation sweep
        r3 = client.post("/api/actions/escalate-sla", headers=auth_headers)
        assert r3.status_code == 200, r3.text
        d3 = r3.json()
        print(f"[3] SLA Escalation Sweep -> Escalated: {d3['escalated_grievance_ids']}")
        assert "GRV-F6-SLA-RISK" in d3["escalated_grievance_ids"]

        # 4. Inspect Webhooks & Notifications endpoints
        r_wh = client.get("/api/actions/webhooks?grievance_id=GRV-F6-SENSITIVE", headers=auth_headers)
        assert r_wh.status_code == 200
        wh_payload = json.loads(r_wh.json()[0]["payload_json"])
        assert wh_payload["locality"] == "[REDACTED_LOCALITY]"

        r_wa = client.get("/api/actions/notifications?channel=WHATSAPP&grievance_id=GRV-F6-SENSITIVE", headers=auth_headers)
        assert r_wa.status_code == 200
        assert r_wa.json()[0]["recipient_address"] == "[CONFIDENTIAL_MASKED]"

        r_mr = client.get("/api/actions/notifications?channel=WHATSAPP&grievance_id=GRV-F6-ROUTINE", headers=auth_headers)
        assert r_mr.status_code == 200
        assert "नमस्कार" in r_mr.json()[0]["message_body"]

        print("[4] PII masking, Marathi WhatsApp, Email, and Webhook logs verified OK!")

    print("=== FEATURE 06 VERIFICATION PASSED 100% ===")


if __name__ == "__main__":
    run_feature6_verification()
