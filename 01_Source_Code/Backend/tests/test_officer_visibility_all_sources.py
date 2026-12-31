"""Regression test: complaints from portal, chat, WhatsApp, and SMS are visible to assigned officer (and respect E7)."""

import uuid
from datetime import datetime

from fastapi.testclient import TestClient

import main as app_main
from auth import hash_password
from models import LiveGrievance, User


def test_assigned_officer_sees_portal_chat_whatsapp_sms_and_respects_e7(db_session):
    suffix = uuid.uuid4().hex[:6]
    off_id = f"USR-VIS-OFF-{suffix.upper()}"
    off_uname = f"vis_off_{suffix}"
    off_pw = "VisOffPass123!"
    sup_id = f"USR-VIS-SUP-{suffix.upper()}"
    sup_uname = f"vis_sup_{suffix}"
    sup_pw = "VisSupPass123!"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    db_session.add(User(
        user_id=off_id,
        role="officer",
        name="Visibility Officer D001",
        username=off_uname,
        department_id="D001",
        password_hash=hash_password(off_pw),
        is_active=True,
        must_change_password=False,
        created_by="PYTEST",
        created_at=now_str,
    ))
    db_session.add(User(
        user_id=sup_id,
        role="supervisor",
        name="District Supervisor",
        username=sup_uname,
        department_id=None,
        password_hash=hash_password(sup_pw),
        is_active=True,
        must_change_password=False,
        created_by="PYTEST",
        created_at=now_str,
    ))

    sources = [
        ("LIVE_PORTAL", "D001", "OFFICER"),
        ("AI_CHATBOT", "D001", "officer"),   # lowercase escalation_level edge case
        ("WHATSAPP", "D001", None),           # NULL escalation_level edge case
        ("OFFLINE_SMS", "D005", ""),          # reassigned/drifted dept but still assigned_officer_id
    ]
    gids = {}
    for origin, dept_id, esc in sources:
        gid = f"TEST-VIS-{origin[:3]}-{suffix.upper()}"
        gids[origin] = gid
        db_session.add(LiveGrievance(
            grievance_id=gid,
            submission_date=now_str,
            category_id="C001",
            department_id=dept_id,
            broad_location_taluka="Nanded",
            broad_location_locality="Station Road",
            complaint_text=f"Test complaint from {origin}.",
            status="In Progress",
            priority="MEDIUM",
            sla_days=5,
            assigned_officer_id=off_id,
            escalation_level=esc,
            data_origin=origin,
        ))
    # Escalated ticket must stay ONLY with supervisor (E7 preserved)
    esc_gid = f"TEST-VIS-ESC-{suffix.upper()}"
    db_session.add(LiveGrievance(
        grievance_id=esc_gid,
        submission_date=now_str,
        category_id="C001",
        department_id="D001",
        broad_location_taluka="Nanded",
        broad_location_locality="Station Road",
        complaint_text="Escalated complaint.",
        status="Reopened - Dispute Under Review",
        priority="CRITICAL",
        sla_days=5,
        assigned_officer_id=off_id,
        escalation_level="SUPERVISOR",
        escalation_owner_role="SUPERVISOR",
        escalation_owner_id=sup_id,
        data_origin="WHATSAPP",
    ))
    db_session.commit()

    client = TestClient(app_main.app)
    off_tok = client.post("/api/auth/login", json={"identifier": off_uname, "password": off_pw, "login_type": "officer"}).json()["token"]
    sup_tok = client.post("/api/auth/login", json={"identifier": sup_uname, "password": sup_pw, "login_type": "supervisor"}).json()["token"]

    off_ids = {t["grievance_id"] for t in client.get("/api/grievances", headers={"Authorization": f"Bearer {off_tok}"}).json()}
    sup_ids = {t["grievance_id"] for t in client.get("/api/grievances", headers={"Authorization": f"Bearer {sup_tok}"}).json()}

    for origin, gid in gids.items():
        assert gid in off_ids, f"Officer missing {origin} ticket {gid}"
    assert esc_gid not in off_ids
    assert esc_gid in sup_ids
