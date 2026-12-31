"""
Phase 5 Requirement Gaps tests.
Task 5.1: Auth on all 5 MCP endpoints, remove citizen_name from community feed, restrict CORS to .env origin.
"""

import main
from fastapi.testclient import TestClient


def test_phase5_1_mcp_endpoints_require_auth(db_session, citizen_session, monkeypatch):
    """All 5 previously unprotected MCP endpoints must reject unauthenticated callers and allow valid auth/MCP token."""
    monkeypatch.setattr(main.intake_agent, "client", None)
    client = TestClient(main.app)

    r_create = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Large pothole on Station Road Nanded near market.",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
            "citizen_name": "Privacy Check Citizen",
        },
    )
    assert r_create.status_code == 201, r_create.text
    gid = r_create.json()["grievance_id"]

    # Unauthenticated calls must all be rejected (401 or 403)
    assert client.post("/api/mcp/search-similar", json={"complaint_text": "pothole"}).status_code == 401
    assert client.post("/api/mcp/check-duplicate", json={"complaint_text": "pothole", "taluka": "Nanded"}).status_code == 401
    assert client.get(f"/api/mcp/complaints/{gid}/timeline").status_code in (401, 403)
    assert client.get(f"/api/mcp/complaints/{gid}/tracking").status_code in (401, 403)
    assert client.post("/api/mcp/validate-complaint", json={"description": "pothole test"}).status_code == 401

    # Authenticated user succeeds
    assert client.post("/api/mcp/search-similar", headers=citizen_session["headers"], json={"complaint_text": "pothole"}).status_code == 200
    assert client.post("/api/mcp/check-duplicate", headers=citizen_session["headers"], json={"complaint_text": "pothole", "taluka": "Nanded"}).status_code == 200
    assert client.get(f"/api/mcp/complaints/{gid}/timeline", headers=citizen_session["headers"]).status_code == 200
    assert client.get(f"/api/mcp/complaints/{gid}/tracking", headers=citizen_session["headers"]).status_code == 200
    assert client.post("/api/mcp/validate-complaint", headers=citizen_session["headers"], json={"description": "pothole test"}).status_code == 200

    # MCP service token also succeeds
    monkeypatch.setenv("MCP_SERVICE_TOKEN", "test-mcp-secret-token")
    mcp_headers = {"Authorization": "Bearer test-mcp-secret-token"}
    assert client.post("/api/mcp/search-similar", headers=mcp_headers, json={"complaint_text": "pothole"}).status_code == 200
    assert client.get(f"/api/mcp/complaints/{gid}/tracking", headers=mcp_headers).status_code == 200


def test_phase5_1_community_feed_removes_citizen_name_and_cors_restricted(db_session, citizen_session, officer_headers, monkeypatch):
    """Community feed strips citizen_name and citizen_contact; CORS rejects arbitrary origins and '*'."""
    monkeypatch.setattr(main.intake_agent, "client", None)
    client = TestClient(main.app)

    r_create = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Large dangerous pothole on Station Road Nanded near hospital.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
            "citizen_name": "Secret Feed Citizen Name",
            "citizen_contact": "9876543210",
        },
    )
    assert r_create.status_code == 201, r_create.text
    gid = r_create.json()["grievance_id"]

    # Check community feed for both citizen and officer: citizen_name & citizen_contact must be stripped on EVERY item
    for hdrs in (citizen_session["headers"], officer_headers):
        r_feed = client.get("/api/grievances/community-feed?limit=50", headers=hdrs)
        assert r_feed.status_code == 200, r_feed.text
        feed_items = r_feed.json()
        assert len(feed_items) > 0
        for item in feed_items:
            assert item["citizen_name"] is None
            assert item["citizen_contact"] is None

    # Verify CORS helper never allows '*' and honors configured FRONTEND_ORIGIN
    monkeypatch.setenv("FRONTEND_ORIGIN", "https://samadhan.example.gov.in")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    origins = main.get_allowed_cors_origins()
    assert "*" not in origins
    assert origins == ["https://samadhan.example.gov.in"]

    # Verify middleware rejects untrusted origin preflight / does not echo evil.example.com
    r_preflight = client.options(
        "/api/health",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r_preflight.headers.get("access-control-allow-origin") != "*"
    assert r_preflight.headers.get("access-control-allow-origin") != "https://evil.example.com"

    # Configured default origin http://localhost:5173 is allowed
    r_ok_cors = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r_ok_cors.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_phase5_2_audit_log_model_honesty(db_session, citizen_session, officer_headers, monkeypatch):
    """
    Task 5.2:
    - Human and citizen audit rows always have model=None.
    - Rule-based steps get named engine tags (sensitivity-guard-v1, priority-scorer-v1, sla-empirical-v1,
      evidence-scorer-v1, policy-gate-v1, incident-matcher-v1, rule-based-fallback) and numeric scores.
    - Gemini model names are recorded ONLY when a Gemini call succeeded.
    """
    from models import AuditLog
    from unittest.mock import MagicMock

    monkeypatch.setattr(main.intake_agent, "client", None)
    client = TestClient(main.app)

    # 1. Sensitive ticket with Gemini OFF: must have rule engine tags and ZERO Gemini model names
    r_sens = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Clerk demanded Rs 5000 bribe at Mukhed tehsil office.",
            "broad_location_taluka": "Mukhed",
            "broad_location_locality": "Tehsil Road",
            "citizen_name": "Honest Audit Citizen",
        },
    )
    assert r_sens.status_code == 201, r_sens.text
    gid_s = r_sens.json()["grievance_id"]

    logs = db_session.query(AuditLog).filter(AuditLog.grievance_id == gid_s).all()
    by_action = {l.tool_action: l for l in logs}

    assert by_action["INTAKE_CLASSIFICATION"].model == "rule-based-fallback"
    assert by_action["RAG_EVIDENCE_RETRIEVAL"].model == "evidence-scorer-v1"
    assert isinstance(by_action["RAG_EVIDENCE_RETRIEVAL"].risk_score, float)
    assert by_action["POLICY_GATE_CHECK"].model == "policy-gate-v1"
    assert by_action["SENSITIVITY_GUARD"].model == "sensitivity-guard-v1"
    assert by_action["SENSITIVITY_GUARD"].risk_score == 1.0
    assert by_action["SLA_PREDICTION"].model == "sla-empirical-v1"
    assert isinstance(by_action["SLA_PREDICTION"].risk_score, float)
    assert by_action["PRIORITY_SCORE"].model == "priority-scorer-v1"
    assert isinstance(by_action["PRIORITY_SCORE"].risk_score, float) and by_action["PRIORITY_SCORE"].risk_score > 0
    assert by_action["TOOL_ASSIGN_DEPARTMENT"].model == "action-agent-v1"
    assert by_action["TOOL_SEND_NOTIFICATIONS"].model == "action-agent-v1"

    for row in logs:
        assert "gemini" not in str(row.model or "").lower(), f"Gemini leaked onto offline audit row: {row.tool_action}={row.model}"

    # Citizen & Human Officer audit rows must have model=None, and AUTO_ROUTED runs webhook with action-agent-v1
    r_norm = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Pothole on Station Road Nanded.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r_norm.status_code == 201
    gid_n = r_norm.json()["grievance_id"]
    norm_logs = {l.tool_action: l for l in db_session.query(AuditLog).filter(AuditLog.grievance_id == gid_n).all()}
    assert norm_logs["TOOL_DISPATCH_WEBHOOK"].model == "action-agent-v1"

    assert client.patch(
        f"/api/grievances/{gid_n}/assign",
        headers=officer_headers,
        json={"department_id": "D001", "officer_notes": "Assigned field unit"},
    ).status_code == 200
    assert client.patch(
        f"/api/grievances/{gid_n}/status",
        headers=officer_headers,
        json={"status": "Proposed Resolved", "resolution_text": "Pothole patched."},
    ).status_code == 200
    assert client.patch(
        f"/api/grievances/{gid_n}/status",
        headers=citizen_session["headers"],
        json={"status": "Resolved", "citizen_feedback": "Verified fixed."},
    ).status_code == 200

    human_rows = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.grievance_id == gid_n,
            AuditLog.actor.in_(["HUMAN_OFFICER", "CITIZEN", "ADMIN", "DEVELOPER"]),
        )
        .all()
    )
    assert len(human_rows) >= 3
    for h_row in human_rows:
        assert h_row.model is None, f"Expected model=None for human/citizen row {h_row.tool_action}, got {h_row.model}"

    # 2. When mocked Gemini intake succeeds, INTAKE_CLASSIFICATION records Gemini model name
    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.text = (
        '{"original_text":"Water leak in Degloor market","description":"Water pipeline leaking near Degloor market",'
        '"category_id_suggestion":"C003","broad_location_taluka":"Degloor","broad_location_locality":"Main Market",'
        '"urgency":"HIGH","missing_details":[],"detected_language":"en","ai_confidence":0.95,"sensitive_flag":false,"identity_hiding_flag":false}'
    )
    mock_client.models.generate_content.return_value = mock_resp
    monkeypatch.setattr(main.intake_agent, "client", mock_client)
    from llm_gateway import get_llm_gateway
    get_llm_gateway().reset_state()

    r_gem = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Fresh water leak at Degloor main market chowk.",
            "broad_location_taluka": "Degloor",
            "broad_location_locality": "Main Market",
        },
    )
    assert r_gem.status_code == 201, r_gem.text
    gid_g = r_gem.json()["grievance_id"]
    gem_intake = db_session.query(AuditLog).filter(AuditLog.grievance_id == gid_g, AuditLog.tool_action == "INTAKE_CLASSIFICATION").first()
    assert gem_intake is not None
    assert "gemini" in (gem_intake.model or "").lower()


def test_phase5_3_reassignment_autoclose_and_scheduler_notifications(db_session, citizen_session, officer_headers, monkeypatch):
    """
    Task 5.3:
    - Officer reassignment writes notification logs via ActionAgent.
    - 72h auto-closure writes timeline & notification logs via ActionAgent.
    - 15-minute SLA scheduler routes escalations through ActionAgent writing webhook + notification logs.
    """
    from datetime import datetime, timedelta
    from models import LiveGrievance
    from action_models import ActionWebhookLog, ActionNotificationLog
    from auth import hash_password

    monkeypatch.setattr(main.intake_agent, "client", None)
    client = TestClient(main.app)

    # Admin token for full scheduler run + reassignment across departments
    monkeypatch.setenv("ADMIN_USERNAME", "adm_p5_3")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", hash_password("AdmPass#53"))
    r_adm = client.post("/api/auth/login", json={"identifier": "adm_p5_3", "password": "AdmPass#53"})
    assert r_adm.status_code == 200
    adm_headers = {"Authorization": f"Bearer {r_adm.json()['token']}"}

    # 1. Create ticket & reassign -> verify DEPARTMENT_REASSIGNED notification log added
    r_c = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Pothole on Station Road Nanded.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r_c.status_code == 201
    gid = r_c.json()["grievance_id"]
    before_notifs = db_session.query(ActionNotificationLog).filter(ActionNotificationLog.grievance_id == gid).count()

    r_reassign = client.patch(
        f"/api/grievances/{gid}/assign",
        headers=officer_headers,
        json={"department_id": "D002", "officer_notes": "Routing to water/drain team"},
    )
    assert r_reassign.status_code == 200, r_reassign.text
    after_notifs = db_session.query(ActionNotificationLog).filter(ActionNotificationLog.grievance_id == gid).count()
    assert after_notifs >= before_notifs + 2

    # 2. E5: 72h silence never auto-closes Proposed Resolved ticket; sends reminder/review audit instead
    expired_time = (datetime.now() - timedelta(hours=75)).strftime("%Y-%m-%d %H:%M:%S")
    t_obj = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()
    t_obj.status = "Proposed Resolved"
    t_obj.awaiting_confirmation_since = expired_time
    db_session.commit()

    main._auto_close_expired_confirmations(db_session)
    db_session.refresh(t_obj)
    assert t_obj.status == "Proposed Resolved"
    assert t_obj.awaiting_confirmation_since is not None
    from models import AuditLog
    silence_log = (
        db_session.query(AuditLog)
        .filter(AuditLog.grievance_id == gid, AuditLog.tool_action == "CITIZEN_SILENCE_REMINDER")
        .first()
    )
    assert silence_log is not None

    # 3. 15-min SLA scheduler routes escalation through ActionAgent -> ActionWebhookLog + ActionNotificationLog
    sla_gid = "GRV-SCHED-P53"
    db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == sla_gid).delete()
    db_session.add(
        LiveGrievance(
            grievance_id=sla_gid,
            complaint_text="Water pipeline broken at Kandhar main road",
            category_id="C003",
            category="Water Supply",
            department_id="D002",
            broad_location_taluka="Kandhar",
            broad_location_locality="Main Road",
            submission_date=(datetime.now() - timedelta(days=4)).strftime("%Y-%m-%d %H:%M:%S"),
            status="In Progress",
            sla_days=3,
            priority="HIGH",
            sensitive=False,
            identity_hiding=False,
            data_origin="LIVE_PORTAL",
        )
    )
    db_session.commit()

    r_sched = client.post("/api/sla/run-scheduler", headers=adm_headers)
    assert r_sched.status_code == 200, r_sched.text

    wh_logs = db_session.query(ActionWebhookLog).filter(ActionWebhookLog.grievance_id == sla_gid).all()
    notif_logs = db_session.query(ActionNotificationLog).filter(ActionNotificationLog.grievance_id == sla_gid).all()
    assert len(wh_logs) >= 1, "Scheduler did not write ActionWebhookLog via ActionAgent"
    assert len(notif_logs) >= 2, "Scheduler did not write ActionNotificationLog via ActionAgent"


def test_phase5_5_supervisor_taluka_category_bottlenecks(db_session, citizen_session, officer_headers):
    """Task 5.5: Supervisor taluka x category bottleneck endpoint enforces roles and aggregates counts."""
    from datetime import datetime
    from models import LiveGrievance

    db_session.add(
        LiveGrievance(
            grievance_id="TEST-BN-D001",
            complaint_text="Sample pothole live grievance for bottleneck aggregation",
            category_id="C001",
            category="Roads",
            department_id="D001",
            broad_location_taluka="Nanded",
            broad_location_locality="Station Road",
            submission_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            status="In Progress",
            priority="MEDIUM",
            sla_days=5,
            data_origin="LIVE_PORTAL",
        )
    )
    db_session.commit()

    client = TestClient(main.app)
    assert client.get("/api/performance/bottlenecks").status_code == 401
    assert client.get("/api/performance/bottlenecks", headers=citizen_session["headers"]).status_code == 403

    r_ok = client.get("/api/performance/bottlenecks", headers=officer_headers)
    assert r_ok.status_code == 200, r_ok.text
    body = r_ok.json()
    assert "rows" in body and isinstance(body["rows"], list)
    assert len(body["rows"]) > 0
    top = body["rows"][0]
    for field in ("taluka", "category_id", "category", "total", "open_count", "breach_count", "breach_rate", "avg_resolution_days"):
        assert field in top



