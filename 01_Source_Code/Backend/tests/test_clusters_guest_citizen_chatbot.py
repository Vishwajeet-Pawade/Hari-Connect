"""Tests for Part 1 (clusters N+1/limit/counts) and Part 2 (guest read-only, My Complaints, chatbot off-topic guard)."""

import uuid
from datetime import datetime
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import event

import chatbot_routes
import database
import main
from agents.incident_matcher import count_other_group_reporters
from auth import hash_contact
from models import LiveGrievance


def _signup_citizen(client: TestClient, idx: int = 1):
    suffix = f"{(int(uuid.uuid4().hex[:6], 16) % 900000) + 100000:06d}"
    phone = f"97{idx % 10}0{suffix}"
    res = client.post(
        "/api/auth/signup",
        json={"name": f"Test Citizen {idx}", "phone": phone, "password": "StrongPass#1"},
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}, res.json()["user"], phone


def test_incident_matcher_batches_group_members_single_query(db_session):
    """IncidentMatchingPipeline.match_grievance must batch-load group members in one query, not N queries."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    seeded = []
    for g_idx in range(1, 5):
        gid_group = f"INC-BATCH-{g_idx:03d}"
        for m_idx in range(2):
            seeded.append(
                LiveGrievance(
                    grievance_id=f"GRV-BAT-{g_idx}{m_idx}",
                    complaint_text="Huge dangerous pothole on Station Road near Government Hospital in Nanded.",
                    category_id="C001",
                    category="Roads and Infrastructure",
                    department_id="D001",
                    broad_location_taluka="Nanded",
                    broad_location_locality="Station Road",
                    status="In Progress",
                    priority="HIGH",
                    submission_date=now_str,
                    incident_group_id=gid_group,
                    sensitive=False,
                    identity_hiding=False,
                )
            )
    db_session.add_all(seeded)
    db_session.commit()

    select_queries = []

    def _before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT") and "live_grievances" in statement:
            select_queries.append(statement)

    event.listen(database.engine, "before_cursor_execute", _before_cursor_execute)
    try:
        res = main.rag_agent.pipeline.match_grievance(
            complaint_text="Deep pothole near Government Hospital on Station Road in Nanded",
            taluka="Nanded",
            db=db_session,
            category_id="C001",
            submission_time=now_str,
        )
    finally:
        event.remove(database.engine, "before_cursor_execute", _before_cursor_execute)

    assert res["decision"] == "MATCH"
    # Expected at most 2 SELECT queries on live_grievances: candidate retrieval + 1 batched IN query for all groups
    assert len(select_queries) <= 2, f"Expected <=2 SELECT queries (no N+1), saw {len(select_queries)}: {select_queries}"


def test_find_duplicate_candidates_applies_limit(db_session):
    """find_duplicate_candidates must apply SQL .limit() and exclude sensitive rows."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = []
    for idx in range(7):
        rows.append(
            LiveGrievance(
                grievance_id=f"GRV-LIM-{idx:03d}",
                complaint_text=f"Water leak #{idx} in Nanded Main Market",
                category_id="C003",
                department_id="D002",
                broad_location_taluka="Nanded",
                broad_location_locality="Main Market",
                status="In Progress",
                submission_date=now_str,
                sensitive=(idx == 6),
                identity_hiding=(idx == 6),
            )
        )
    db_session.add_all(rows)
    db_session.commit()

    limited = main.rag_agent.find_duplicate_candidates(taluka="Nanded", db=db_session, limit=3)
    assert len(limited) == 3
    assert all(not r.sensitive and not r.identity_hiding for r in limited)


def test_cluster_report_avoids_per_cluster_query_loop(db_session, officer_headers):
    """GET /api/mcp/cluster-report must batch-load members instead of issuing one SQL query per cluster."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = []
    for c_idx in range(1, 5):
        grp = f"INC-RPT-{c_idx:03d}"
        for m_idx in range(2):
            rows.append(
                LiveGrievance(
                    grievance_id=f"GRV-RPT-{c_idx}{m_idx}",
                    complaint_text=f"Broken road #{c_idx} near Station Road in Nanded",
                    original_text=f"रस्त्यावर खड्डा #{c_idx} स्टेशन रोड नांदेड येथे आहे",
                    detected_language="mr",
                    category_id="C001",
                    category="Roads and Infrastructure",
                    department_id="D001",
                    broad_location_taluka="Nanded",
                    broad_location_locality="Station Road",
                    status="In Progress",
                    submission_date=now_str,
                    incident_group_id=grp,
                    sensitive=False,
                    identity_hiding=False,
                )
            )
    db_session.add_all(rows)
    db_session.commit()

    client = TestClient(main.app)
    select_queries = []

    def _before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT") and "live_grievances" in statement:
            select_queries.append(statement)

    event.listen(database.engine, "before_cursor_execute", _before_cursor_execute)
    try:
        resp = client.get("/api/mcp/cluster-report?min_count=2", headers=officer_headers)
    finally:
        event.remove(database.engine, "before_cursor_execute", _before_cursor_execute)

    assert resp.status_code == 200, resp.text
    data = resp.json()
    found_ids = {c["incident_group_id"] for c in data["clusters"]}
    assert {"INC-RPT-001", "INC-RPT-002", "INC-RPT-003", "INC-RPT-004"}.issubset(found_ids)
    # 1 query in scan_all_duplicates + 1 batch IN query in get_cluster_report = 2 total (never 1 + 4)
    assert len(select_queries) <= 2, f"Expected <=2 queries for 4 clusters, saw {len(select_queries)}"


def test_count_other_group_reporters_returns_count_only_no_pii(db_session, monkeypatch):
    """count_other_group_reporters returns int count only; filing response exposes count with no other-citizen PII."""
    monkeypatch.setattr(main.intake_agent, "client", None)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    grp = "INC-CNT-900"
    u1_hash = hash_contact("9823010101")
    u2_hash = hash_contact("9823020202")
    db_session.add_all([
        LiveGrievance(
            grievance_id="GRV-CNT-001",
            complaint_text="Huge pothole on Station Road near Government Hospital in Nanded.",
            category_id="C001",
            department_id="D001",
            broad_location_taluka="Nanded",
            broad_location_locality="Station Road",
            status="In Progress",
            submission_date=now_str,
            incident_group_id=grp,
            citizen_user_id="USR-ONE",
            citizen_name="Secret Name One",
            citizen_contact="9823010101",
            citizen_contact_hash=u1_hash,
            sensitive=False,
            identity_hiding=False,
        ),
        LiveGrievance(
            grievance_id="GRV-CNT-002",
            complaint_text="Pothole on Station Road near Government Hospital in Nanded causing slips.",
            category_id="C001",
            department_id="D001",
            broad_location_taluka="Nanded",
            broad_location_locality="Station Road",
            status="In Progress",
            submission_date=now_str,
            incident_group_id=grp,
            citizen_user_id="USR-TWO",
            citizen_name="Secret Name Two",
            citizen_contact="9823020202",
            citizen_contact_hash=u2_hash,
            sensitive=False,
            identity_hiding=False,
        ),
        # Sensitive ticket must NEVER be included in group count
        LiveGrievance(
            grievance_id="GRV-CNT-SENS",
            complaint_text="Protected case",
            category_id="C020",
            department_id="D010",
            broad_location_taluka="Nanded",
            status="Pending Review",
            submission_date=now_str,
            incident_group_id=grp,
            citizen_user_id="USR-THREE",
            sensitive=True,
            identity_hiding=True,
        ),
    ])
    db_session.commit()

    cnt = count_other_group_reporters(
        db=db_session,
        incident_group_id=grp,
        exclude_grievance_id="GRV-CNT-003",
        exclude_user_id="USR-NEW",
    )
    assert isinstance(cnt, int)
    assert cnt == 2

    client = TestClient(main.app)
    cit3_headers, _, _ = _signup_citizen(client, 3)
    resp = client.post(
        "/api/grievances",
        headers=cit3_headers,
        json={
            "complaint_text": "Huge pothole near Government Hospital on Station Road in Nanded.",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
            "category_id": "C001",
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["other_reporters_count"] == 2
    assert "Secret Name One" not in str(body)
    assert "9823010101" not in str(body)


def test_guest_login_read_only_community_feed_and_guest_track(db_session):
    """Guest login can read community feed and track ticket with ID+last4, strictly read-only and zero PII."""
    client = TestClient(main.app)
    cit_headers, cit_user, cit_phone = _signup_citizen(client, 4)
    r_create = client.post(
        "/api/grievances",
        headers=cit_headers,
        json={
            "complaint_text": "Overflowing garbage dump near Degloor Bus Stand.",
            "broad_location_taluka": "Degloor",
            "broad_location_locality": "Bus Stand",
            "category_id": "C007",
            "gps_latitude": 18.5524,
            "gps_longitude": 77.5812,
            "gps_address": "Secret Private Lane 12",
        },
    )
    assert r_create.status_code == 201, r_create.text
    gid = r_create.json()["grievance_id"]
    last4 = cit_phone[-4:]

    r_guest = client.post("/api/auth/guest")
    assert r_guest.status_code == 200, r_guest.text
    g_headers = {"Authorization": f"Bearer {r_guest.json()['token']}"}

    # Community feed accessible read-only, zero citizen PII or GPS
    r_feed = client.get("/api/grievances/community-feed", headers=g_headers)
    assert r_feed.status_code == 200, r_feed.text
    feed_items = r_feed.json()
    assert len(feed_items) >= 1
    for item in feed_items:
        assert item["citizen_name"] is None
        assert item["citizen_contact"] is None
        assert item["citizen_user_id"] is None
        assert item["photo_url"] is None
        assert item["gps_latitude"] is None
        assert item["gps_longitude"] is None

    # Guest track works only with exact last 4 digits and hides private text/name/phone/GPS
    r_track_ok = client.get(f"/api/grievances/guest-track?grievance_id={gid}&phone_last4={last4}", headers=g_headers)
    assert r_track_ok.status_code == 200, r_track_ok.text
    t_body = r_track_ok.json()
    assert t_body["grievance_id"] == gid
    assert t_body["status"]
    for secret_key in ("citizen_name", "citizen_contact", "complaint_text", "original_text", "photo_url", "gps_latitude"):
        assert secret_key not in t_body

    # Wrong last 4 digits rejected
    wrong_last4 = "0001" if last4 != "0001" else "0002"
    r_track_bad = client.get(f"/api/grievances/guest-track?grievance_id={gid}&phone_last4={wrong_last4}", headers=g_headers)
    assert r_track_bad.status_code == 403

    # Write actions & direct ticket endpoint forbidden for guest
    assert client.post("/api/grievances", headers=g_headers, json={"complaint_text": "Road pothole in Nanded"}).status_code == 403
    assert client.post(f"/api/grievances/{gid}/vote", headers=g_headers).status_code == 403
    assert client.post("/api/chatbot/message", headers=g_headers, json={"message": "Road pothole in Nanded"}).status_code == 403
    assert client.get(f"/api/grievances/{gid}", headers=g_headers).status_code == 403


def test_my_complaints_shows_all_user_tickets_and_supports_pagination(db_session, monkeypatch):
    """GET /api/grievances returns all tickets owned by the logged-in citizen with optional pagination."""
    monkeypatch.setattr(main.intake_agent, "client", None)
    client = TestClient(main.app)
    cit1_headers, _, _ = _signup_citizen(client, 5)
    cit2_headers, _, _ = _signup_citizen(client, 6)

    created_ids = []
    issues = [
        ("Road pothole near Vazirabad Chowk in Nanded", "Vazirabad"),
        ("Water pipeline leak near Shivaji Nagar in Nanded", "Shivaji Nagar"),
        ("Garbage overflow at Taroda Naka in Nanded", "Taroda"),
        ("Streetlight outage near CIDCO Sector in Nanded", "CIDCO"),
        ("Blocked drainage near Bahadarpura Ward in Nanded", "Bahadarpura"),
    ]
    for text, loc in issues:
        r = client.post(
            "/api/grievances",
            headers=cit1_headers,
            json={"complaint_text": text, "broad_location_taluka": "Nanded", "broad_location_locality": loc},
        )
        assert r.status_code == 201, r.text
        created_ids.append(r.json()["grievance_id"])

    r_other = client.post(
        "/api/grievances",
        headers=cit2_headers,
        json={"complaint_text": "Water shortage in Mukhed Market Ward", "broad_location_taluka": "Mukhed", "broad_location_locality": "Main Market"},
    )
    assert r_other.status_code == 201
    other_gid = r_other.json()["grievance_id"]

    r_all = client.get("/api/grievances", headers=cit1_headers)
    assert r_all.status_code == 200
    all_ids = [t["grievance_id"] for t in r_all.json()]
    assert len(all_ids) == 5
    assert set(all_ids) == set(created_ids)
    assert other_gid not in all_ids

    r_page = client.get("/api/grievances?limit=2&offset=2", headers=cit1_headers)
    assert r_page.status_code == 200
    assert len(r_page.json()) == 2


def test_chatbot_off_topic_refusal_runs_before_gemini_multilingual(db_session, citizen_session, monkeypatch):
    """Off-topic chatbot inputs fail spam_guard before Gemini is called and reply in user's language (mr/hi/en)."""
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = AssertionError("Gemini must NEVER be called for off-topic messages!")
    monkeypatch.setattr(chatbot_routes.chatbot_agent, "client", mock_client)

    client = TestClient(main.app)

    cases = [
        ("en", "What is the capital of France?", "I can only help with grievance-related questions."),
        ("mr", "मला एक छान कविता लिहून देशील का?", "मी फक्त तक्रारीशी संबंधित प्रश्नांमध्येच मदत करू शकतो."),
        ("hi", "आज का क्रिकेट मैच किसने जीता है?", "मैं केवल शिकायत से संबंधित प्रश्नों में ही मदद कर सकता हूँ।"),
    ]
    for lang, msg, expected_phrase in cases:
        resp = client.post(
            "/api/chatbot/message",
            headers=citizen_session["headers"],
            json={"message": msg, "language": lang},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["off_topic"] is True
        assert data["ready_for_confirmation"] is False
        assert data["review_card"] is None
        assert expected_phrase in data["reply_text"]

    assert mock_client.models.generate_content.call_count == 0

    # Real civic grievance still works normally without triggering off-topic refusal
    monkeypatch.setattr(chatbot_routes.chatbot_agent, "client", None)
    r_ok = client.post(
        "/api/chatbot/message",
        headers=citizen_session["headers"],
        json={"message": "मुखेड मुख्य रस्त्यावर मोठा खड्डा पडला आहे", "language": "mr"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json().get("off_topic") is not True
    assert r_ok.json()["ready_for_confirmation"] is True


def test_pre_submit_open_similar_warning_different_spot_and_identity_redaction(db_session, monkeypatch):
    """Pre-submit check warns with own open ticket ID (same category+taluka), different_spot creates separate ticket without blocking, and identity redaction stays intact."""
    monkeypatch.setattr(main.intake_agent, "client", None)
    client = TestClient(main.app)
    cit1_hdrs, _, _ = _signup_citizen(client, 71)
    cit2_hdrs, _, _ = _signup_citizen(client, 72)

    # 1. File open complaint for citizen 1 in C001 + Nanded
    r1 = client.post(
        "/api/grievances",
        headers=cit1_hdrs,
        json={
            "complaint_text": "Large dangerous pothole on Station Road in Nanded.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r1.status_code == 201, r1.text
    gid1 = r1.json()["grievance_id"]

    # Pre-submit check warns citizen 1 with gid1
    pre1 = client.post(
        "/api/grievances/precheck-open-similar",
        headers=cit1_hdrs,
        json={"category_id": "C001", "broad_location_taluka": "Nanded"},
    )
    assert pre1.status_code == 200
    assert pre1.json()["has_similar_open"] is True
    assert pre1.json()["match"]["grievance_id"] == gid1

    # Different citizen, different taluka, and different category do NOT trigger own-open warning
    assert client.post("/api/grievances/precheck-open-similar", headers=cit2_hdrs, json={"category_id": "C001", "broad_location_taluka": "Nanded"}).json()["has_similar_open"] is False
    assert client.post("/api/grievances/precheck-open-similar", headers=cit1_hdrs, json={"category_id": "C001", "broad_location_taluka": "Mukhed"}).json()["has_similar_open"] is False
    assert client.post("/api/grievances/precheck-open-similar", headers=cit1_hdrs, json={"category_id": "C005", "broad_location_taluka": "Nanded"}).json()["has_similar_open"] is False

    # Choosing "Different spot" with a landmark/GPS never auto-blocks and creates a second ticket
    r2 = client.post(
        "/api/grievances",
        headers=cit1_hdrs,
        json={
            "complaint_text": "Large dangerous pothole near Station Road in Nanded.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Civil Hospital Gate",
            "gps_latitude": 19.1602,
            "gps_longitude": 77.3199,
            "different_spot": True,
        },
    )
    assert r2.status_code == 201, r2.text
    assert r2.json()["grievance_id"] != gid1
    assert r2.json().get("new_ticket_created") is True

    # Sensitive/identity-hiding ticket keeps locality, GPS, photo, and PII redacted in precheck
    r_sens = client.post(
        "/api/grievances",
        headers=cit1_hdrs,
        json={
            "complaint_text": "Bribe demanded at office counter in Degloor.",
            "category_id": "C018",
            "broad_location_taluka": "Degloor",
            "broad_location_locality": "Secret Ward 5 Lane",
            "identity_hiding": True,
        },
    )
    assert r_sens.status_code == 201, r_sens.text
    gid_sens = r_sens.json()["grievance_id"]

    pre_sens = client.post(
        "/api/grievances/precheck-open-similar",
        headers=cit1_hdrs,
        json={"category_id": r_sens.json()["category_id"], "broad_location_taluka": "Degloor", "identity_hiding": True},
    )
    assert pre_sens.status_code == 200
    assert pre_sens.json()["has_similar_open"] is False
    assert pre_sens.json()["match"] is None
