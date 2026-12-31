"""Phase 1 RBAC & access helper tests for backend/access.py, guest, and field_worker roles."""

import uuid
from datetime import datetime

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import main
from access import (
    ensure_department_access,
    ensure_ticket_access,
    filter_tickets_for_user,
    format_guest_tracking_view,
    is_supervisor,
    verify_guest_ticket_access,
)
from auth import AuthPrincipal, create_auth_session, hash_contact, hash_password
from models import LiveGrievance, User


def test_ensure_ticket_access_matrix(db_session):
    t_d001 = LiveGrievance(
        grievance_id="GRV-ACC-001",
        complaint_text="Pothole on Station Road",
        category_id="C001",
        department_id="D001",
        citizen_name="Citizen One",
        citizen_contact="9823001122",
        citizen_contact_hash=hash_contact("9823001122"),
        citizen_user_id="CIT-ONE",
    )
    t_d002 = LiveGrievance(
        grievance_id="GRV-ACC-002",
        complaint_text="Water pipe leak",
        category_id="C003",
        department_id="D002",
        citizen_name="Citizen Two",
        citizen_contact="9823009999",
        citizen_contact_hash=hash_contact("9823009999"),
        citizen_user_id="CIT-TWO",
    )
    db_session.add_all([t_d001, t_d002])
    db_session.commit()

    officer_d001 = AuthPrincipal(user_id="OFF-1", role="officer", name="Off 1", username="off1", department_id="D001")
    field_d001 = AuthPrincipal(user_id="FW-1", role="field_worker", name="FW 1", username="fw1", department_id="D001")
    supervisor = AuthPrincipal(user_id="SUP-1", role="supervisor", name="Sup", username="sup")
    admin = AuthPrincipal(user_id="ADM-1", role="admin", name="Adm", username="adm")
    dev = AuthPrincipal(user_id="DEV-1", role="developer", name="Dev", username="dev")
    cit_one = AuthPrincipal(user_id="CIT-ONE", role="citizen", name="C1", username="9823001122", phone="9823001122")
    guest = AuthPrincipal(user_id="GUEST-1", role="guest", name="Guest", username="guest-1")

    assert is_supervisor(supervisor) is True
    assert is_supervisor(admin) is True
    assert is_supervisor(officer_d001) is False

    # Officer & field_worker: same dept allowed, cross-dept 403
    ensure_ticket_access(officer_d001, t_d001)
    ensure_ticket_access(field_d001, t_d001, write=True)
    with pytest.raises(HTTPException) as exc1:
        ensure_ticket_access(officer_d001, t_d002)
    assert exc1.value.status_code == 403
    with pytest.raises(HTTPException) as exc2:
        ensure_ticket_access(field_d001, t_d002)
    assert exc2.value.status_code == 403

    # Supervisor / admin: all allowed
    ensure_ticket_access(supervisor, t_d002, write=True)
    ensure_ticket_access(admin, t_d001, write=True)

    # Developer: read allowed, write 403
    ensure_ticket_access(dev, t_d001, write=False)
    with pytest.raises(HTTPException) as exc_dev:
        ensure_ticket_access(dev, t_d001, write=True)
    assert exc_dev.value.status_code == 403

    # Citizen: owner only
    ensure_ticket_access(cit_one, t_d001)
    with pytest.raises(HTTPException) as exc_cit:
        ensure_ticket_access(cit_one, t_d002)
    assert exc_cit.value.status_code == 403

    # Guest: 403 on direct ticket access / write
    with pytest.raises(HTTPException) as exc_guest:
        ensure_ticket_access(guest, t_d001)
    assert exc_guest.value.status_code == 403

    # Department access helper
    ensure_department_access(officer_d001, "D001")
    with pytest.raises(HTTPException) as exc_dept:
        ensure_department_access(officer_d001, "D002")
    assert exc_dept.value.status_code == 403

    # Query filter
    d001_rows = filter_tickets_for_user(db_session.query(LiveGrievance), officer_d001).all()
    d001_ids = {r.grievance_id for r in d001_rows}
    assert "GRV-ACC-001" in d001_ids
    assert "GRV-ACC-002" not in d001_ids
    assert all(r.department_id == "D001" for r in d001_rows)
    cit_rows = filter_tickets_for_user(db_session.query(LiveGrievance), cit_one).all()
    cit_ids = {r.grievance_id for r in cit_rows}
    assert "GRV-ACC-001" in cit_ids
    assert "GRV-ACC-002" not in cit_ids
    guest_rows = filter_tickets_for_user(db_session.query(LiveGrievance), guest).all()
    assert guest_rows == []


def test_guest_login_and_field_worker_auth_and_guest_tracking_masking(db_session):
    client = TestClient(main.app)

    # 1. Guest session endpoint works and cannot write
    r_guest = client.post("/api/auth/guest")
    assert r_guest.status_code == 200, r_guest.text
    g_data = r_guest.json()
    assert g_data["user"]["role"] == "guest"
    g_headers = {"Authorization": f"Bearer {g_data['token']}"}

    assert client.get("/api/auth/me", headers=g_headers).json()["role"] == "guest"
    r_write = client.post(
        "/api/grievances",
        headers=g_headers,
        json={"complaint_text": "Guest cannot file"},
    )
    assert r_write.status_code == 403

    # 2. Field worker DB user can log in and authenticate
    suffix = uuid.uuid4().hex[:6]
    fw_user = User(
        user_id=f"USR-FW-{suffix.upper()}",
        role="field_worker",
        name="Ground Worker",
        username=f"fw_{suffix}",
        department_id="D001",
        password_hash=hash_password("FieldPass#1"),
        is_active=True,
        created_by="PYTEST",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db_session.add(fw_user)
    db_session.commit()

    r_fw = client.post("/api/auth/login", json={"identifier": f"fw_{suffix}", "password": "FieldPass#1"})
    assert r_fw.status_code == 200, r_fw.text
    assert r_fw.json()["user"]["role"] == "field_worker"
    assert r_fw.json()["user"]["department_id"] == "D001"
    fw_headers = {"Authorization": f"Bearer {r_fw.json()['token']}"}

    # Field worker can update own-dept ticket status & timeline, blocked on other dept
    t_fw_d001 = LiveGrievance(
        grievance_id=f"GRV-FW-D1-{suffix}",
        complaint_text="D001 field check",
        category_id="C001",
        department_id="D001",
        status="In Progress",
        priority="MEDIUM",
        citizen_name="C",
        citizen_contact="9823001122",
        citizen_contact_hash=hash_contact("9823001122"),
    )
    t_fw_d002 = LiveGrievance(
        grievance_id=f"GRV-FW-D2-{suffix}",
        complaint_text="D002 field check",
        category_id="C003",
        department_id="D002",
        status="In Progress",
        priority="MEDIUM",
        citizen_name="C",
        citizen_contact="9823001122",
        citizen_contact_hash=hash_contact("9823001122"),
    )
    db_session.add_all([t_fw_d001, t_fw_d002])
    db_session.commit()
    assert client.patch(
        f"/api/grievances/{t_fw_d001.grievance_id}/status",
        headers=fw_headers,
        json={"status": "Proposed Resolved", "resolution_text": "Fixed on site"},
    ).status_code == 200
    assert client.patch(
        f"/api/grievances/{t_fw_d002.grievance_id}/status",
        headers=fw_headers,
        json={"status": "Proposed Resolved"},
    ).status_code == 403
    assert client.post(
        f"/api/grievances/{t_fw_d001.grievance_id}/timeline",
        headers=fw_headers,
        json={"stage_name": "On-Site Inspection", "description": "Checked site"},
    ).status_code == 200
    assert client.post(
        f"/api/grievances/{t_fw_d002.grievance_id}/timeline",
        headers=fw_headers,
        json={"stage_name": "On-Site Inspection", "description": "Checked site"},
    ).status_code == 403

    # 3. Guest tracking verification & strict PII stripping
    t = LiveGrievance(
        grievance_id="GRV-GUEST-CHK",
        complaint_text="Secret complaint text",
        category_id="C001",
        department_id="D001",
        status="In Progress",
        priority="HIGH",
        broad_location_taluka="Nanded",
        citizen_name="Rameshwar Patil",
        citizen_contact="9823004455",
        citizen_contact_hash=hash_contact("9823004455"),
    )
    assert verify_guest_ticket_access(t, "4455") is True
    assert verify_guest_ticket_access(t, "0000") is False
    view = format_guest_tracking_view(t)
    assert view["grievance_id"] == "GRV-GUEST-CHK"
    assert view["status"] == "In Progress"
    assert "citizen_name" not in view
    assert "citizen_contact" not in view
    assert "complaint_text" not in view


def test_phase2_cross_department_and_citizen_isolation_and_guest_track_and_dev_reset(
    db_session, citizen_session, officer_headers, monkeypatch
):
    from models import AuditLog, ChatSession
    from agents.action_agent import ActionWebhookLog, ActionNotificationLog

    client = TestClient(main.app)

    # Create D001 and D002 tickets
    t1 = LiveGrievance(
        grievance_id="GRV-P2-D001",
        complaint_text="D001 road pothole",
        category_id="C001",
        department_id="D001",
        status="In Progress",
        priority="HIGH",
        citizen_name="Citizen Alpha",
        citizen_contact=citizen_session["phone"],
        citizen_contact_hash=hash_contact(citizen_session["phone"]),
        citizen_user_id=citizen_session["user"]["user_id"],
    )
    t2 = LiveGrievance(
        grievance_id="GRV-P2-D002",
        complaint_text="D002 water leak",
        category_id="C003",
        department_id="D002",
        status="In Progress",
        priority="HIGH",
        citizen_name="Citizen Beta",
        citizen_contact="9823007788",
        citizen_contact_hash=hash_contact("9823007788"),
        citizen_user_id="CIT-OTHER-BETA",
    )
    db_session.add_all([t1, t2])
    db_session.add_all([
        ActionWebhookLog(
            grievance_id="GRV-P2-D002",
            department_id="D002",
            target_url="https://mock.local/d002",
            action_type="DISPATCH_WORK_ORDER",
            payload_json='{"dept":"D002"}',
            http_status=200,
            execution_mode="SIMULATED_MOCK",
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ),
        ActionNotificationLog(
            grievance_id="GRV-P2-D002",
            channel="WHATSAPP",
            recipient_role="CITIZEN",
            recipient_address="9823007788",
            language="en",
            message_body="D002 update",
            delivery_status="SIMULATED_DELIVERED",
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ),
        AuditLog(
            actor="AI_SYSTEM",
            grievance_id="GRV-P2-D002",
            tool_action="TEST_D002",
            policy_rule="TEST",
            reasoning="D002 secret audit",
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ),
        ChatSession(
            session_id="SESS-P2-BETA",
            citizen_user_id="CIT-OTHER-BETA",
            language="en",
            is_submitted=True,
            grievance_id="GRV-P2-D002",
            collected_data_json="{}",
            messages_json="[]",
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            updated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ),
    ])
    db_session.commit()

    # Officer D001 blocked from D002 across every hardened endpoint
    assert client.post("/api/actions/execute/GRV-P2-D002", headers=officer_headers, json={}).status_code == 403
    assert client.post(
        "/api/work-orders",
        headers=officer_headers,
        json={"grievance_id": "GRV-P2-D002", "department_id": "D002", "action": "DISPATCH"},
    ).status_code == 403
    assert client.get("/api/grievances/GRV-P2-D002/evidence", headers=officer_headers).status_code == 403
    assert client.get("/api/chatbot/session/SESS-P2-BETA", headers=officer_headers).status_code == 403

    wh_ids = {w["grievance_id"] for w in client.get("/api/actions/webhooks", headers=officer_headers).json()}
    assert "GRV-P2-D002" not in wh_ids
    notif_ids = {n["grievance_id"] for n in client.get("/api/actions/notifications", headers=officer_headers).json()}
    assert "GRV-P2-D002" not in notif_ids
    audit_ids = {a["grievance_id"] for a in client.get("/api/audit-logs", headers=officer_headers).json()}
    assert "GRV-P2-D002" not in audit_ids

    hist_items = client.get("/api/grievances/history", headers=officer_headers).json()["items"]
    assert all(item["department_id"] == "D001" for item in hist_items)

    perf_off = client.get("/api/performance/officers", headers=officer_headers).json()
    assert all(d["department_id"] == "D001" for d in perf_off)
    perf_lb = client.get("/api/performance/leaderboard", headers=officer_headers).json()
    assert all(d["department_id"] == "D001" for d in perf_lb)

    # Weekly report scoping: officer gets dept PDF, 403 on /all; admin gets 200 on /all
    r_wk_off = client.get("/api/reports/weekly", headers=officer_headers)
    assert r_wk_off.status_code == 200
    assert "D001" in r_wk_off.headers.get("Content-Disposition", "")
    assert client.get("/api/reports/weekly/all", headers=officer_headers).status_code == 403

    adm_tok = create_auth_session(
        db_session,
        AuthPrincipal(user_id="ENV-ADMIN", role="admin", name="Admin", username="admin_test"),
    )
    assert client.get("/api/reports/weekly/all", headers={"Authorization": f"Bearer {adm_tok}"}).status_code == 200

    # Citizen A cannot read Citizen B's ticket or chat session
    assert client.get("/api/grievances/GRV-P2-D002", headers=citizen_session["headers"]).status_code == 403
    assert client.get("/api/grievances/track/GRV-P2-D002", headers=citizen_session["headers"]).status_code == 403
    assert client.get("/api/chatbot/session/SESS-P2-BETA", headers=citizen_session["headers"]).status_code == 403

    # Guest tracking: valid last4 works (zero PII), wrong last4 -> 403
    g_tok = client.post("/api/auth/guest").json()["token"]
    g_headers = {"Authorization": f"Bearer {g_tok}"}
    assert client.get("/api/grievances/track/GRV-P2-D002?phone_last4=0000", headers=g_headers).status_code == 403
    r_trk = client.get("/api/grievances/track/GRV-P2-D002?phone_last4=7788", headers=g_headers)
    assert r_trk.status_code == 200, r_trk.text
    trk_data = r_trk.json()
    assert trk_data["grievance_id"] == "GRV-P2-D002"
    assert trk_data["status"] == "In Progress"
    for secret_key in ("citizen_name", "citizen_contact", "complaint_text", "original_text", "photo_url", "gps_latitude"):
        assert secret_key not in trk_data

    # /api/dev/reset-db blocked unless ALLOW_DEV_RESET=true
    dev_tok = create_auth_session(
        db_session,
        AuthPrincipal(user_id="ENV-DEV", role="developer", name="Dev", username="developer"),
    )
    dev_headers = {"Authorization": f"Bearer {dev_tok}"}
    monkeypatch.delenv("ALLOW_DEV_RESET", raising=False)
    assert client.post("/api/dev/reset-db", headers=dev_headers).status_code == 403


def test_phase3_pagination_and_rate_limits(db_session, citizen_session, monkeypatch):
    from rate_limit import reset_rate_limits

    reset_rate_limits()
    client = TestClient(main.app)

    # Create 3 tickets for pagination test
    for idx in range(3):
        db_session.add(
            LiveGrievance(
                grievance_id=f"GRV-PAG-{idx}",
                complaint_text=f"Pagination test ticket {idx}",
                category_id="C001",
                department_id="D001",
                status="In Progress",
                priority="MEDIUM",
                citizen_name="Pag User",
                citizen_contact=citizen_session["phone"],
                citizen_contact_hash=hash_contact(citizen_session["phone"]),
                citizen_user_id=citizen_session["user"]["user_id"],
            )
        )
    db_session.commit()

    page1 = client.get("/api/grievances?limit=2&offset=0", headers=citizen_session["headers"]).json()
    page2 = client.get("/api/grievances?limit=2&offset=2", headers=citizen_session["headers"]).json()
    assert len(page1) == 2
    assert len(page2) >= 1
    assert {t["grievance_id"] for t in page1}.isdisjoint({t["grievance_id"] for t in page2})

    # Per-IP & per-user rate limit test (temporarily set limit=2/min)
    monkeypatch.setenv("RATE_LIMIT_PER_IP_PER_MIN", "2")
    monkeypatch.setenv("RATE_LIMIT_PER_USER_PER_MIN", "2")
    reset_rate_limits()

    assert client.post("/api/auth/guest").status_code == 200
    assert client.post("/api/auth/guest").status_code == 200
    assert client.post("/api/auth/guest").status_code == 429

    reset_rate_limits()
