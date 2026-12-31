"""Tests for V (feat/officer-backend) deliverables."""

import uuid
import secrets
from datetime import datetime
from fastapi.testclient import TestClient

import main
from auth import hash_password
from models import InfoRequest, LiveGrievance, User
from receipt_generator import get_receipt_data
from report_generator import generate_weekly_pdf_report


def test_weekly_pdf_dept_scoped_and_no_rts_claim(db_session, citizen_session, officer_headers):
    client = TestClient(main.app)

    # Create a D001 ticket and a D002 ticket
    r1 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Deep road pothole on Station Road Nanded",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r1.status_code == 201, r1.text

    r2 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Water pipeline leak in Mukhed",
            "category_id": "C003",
            "broad_location_taluka": "Mukhed",
            "broad_location_locality": "Main Chowk",
        },
    )
    assert r2.status_code == 201, r2.text

    # Officer (D001) gets dept-scoped PDF and is blocked from /weekly/all
    r_pdf = client.get("/api/reports/weekly", headers=officer_headers)
    assert r_pdf.status_code == 200
    assert r_pdf.headers["content-type"] == "application/pdf"
    assert "D001" in r_pdf.headers.get("content-disposition", "")

    r_all = client.get("/api/reports/weekly/all", headers=officer_headers)
    assert r_all.status_code == 403

    # Verify dept-scoped PDF is smaller than all-dept PDF and omits RTS 2015 text
    pdf_d001 = generate_weekly_pdf_report(db_session, department_id="D001")
    pdf_all = generate_weekly_pdf_report(db_session, department_id=None)
    assert pdf_d001.startswith(b"%PDF")
    assert len(pdf_d001) < len(pdf_all)
    assert b"Right to Services Act 2015" not in pdf_d001


def test_performance_and_bottlenecks_scoped_for_officer(db_session, officer_headers):
    client = TestClient(main.app)
    r_perf = client.get("/api/performance/officers", headers=officer_headers)
    assert r_perf.status_code == 200
    rows = r_perf.json()
    assert len(rows) >= 1
    assert all(r["department_id"] == "D001" for r in rows)

    r_bn = client.get("/api/performance/bottlenecks", headers=officer_headers)
    assert r_bn.status_code == 200
    # C018 belongs to D016, so D001 officer must not see D016 categories
    bn_cats = {row["category_id"] for row in r_bn.json()["rows"]}
    assert "C018" not in bn_cats


def test_officer_cannot_reassign_other_department_ticket(db_session, citizen_session, officer_headers):
    client = TestClient(main.app)
    r2 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Water supply pipeline burst near Vazirabad Nanded",
            "category_id": "C003",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
        },
    )
    assert r2.status_code == 201
    gid_d002 = r2.json()["grievance_id"]

    r_re = client.patch(
        f"/api/grievances/{gid_d002}/assign",
        headers=officer_headers,
        json={"department_id": "D001"},
    )
    assert r_re.status_code == 403


def test_pothole_not_auto_fixed_and_officer_resolve_closes_open_info_requests(db_session, citizen_session, officer_headers):
    client = TestClient(main.app)
    # 1. Physical pothole (C001) must NOT be auto-closed to awaiting citizen confirmation at intake
    r1 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Large potholes and waterlogging near Station Road bus stop in Nanded.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r1.status_code == 201
    assert r1.json()["status"] in ("In Progress", "Assigned")
    assert r1.json()["ai_auto_closed"] is False

    # 2. In-progress ticket with an open InfoRequest closes that request when officer marks Proposed Resolved
    r2 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Large road pothole causing traffic hazard on Main Road Nanded",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Main Road",
        },
    )
    assert r2.status_code == 201
    gid2 = r2.json()["grievance_id"]
    assert r2.json()["open_info_requests_count"] >= 1

    r_res = client.patch(
        f"/api/grievances/{gid2}/status",
        headers=officer_headers,
        json={"status": "Proposed Resolved", "resolution_text": "Replaced manhole cover on site."},
    )
    assert r_res.status_code == 200, r_res.text
    assert r_res.json()["status"] == "Proposed Resolved"

    remaining_open = db_session.query(InfoRequest).filter(
        InfoRequest.grievance_id == gid2,
        InfoRequest.status == "OPEN",
    ).count()
    assert remaining_open == 0


def test_notifications_include_new_complaint_for_officer(db_session, citizen_session, officer_headers):
    client = TestClient(main.app)
    r1 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Severe potholes and damaged road surface near Nanded Bus Stand",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Bus Stand",
        },
    )
    assert r1.status_code == 201
    gid = r1.json()["grievance_id"]

    r_notif = client.get("/api/notifications", headers=officer_headers)
    assert r_notif.status_code == 200
    items = r_notif.json()["notifications"]
    assert any(n["grievance_id"] == gid and n["kind"] == "NEW_COMPLAINT" for n in items)


def test_receipt_uses_configured_public_base_url(db_session, citizen_session, monkeypatch):
    client = TestClient(main.app)
    r1 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Street pothole near Vazirabad Chowk",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
        },
    )
    assert r1.status_code == 201
    gid = r1.json()["grievance_id"]

    monkeypatch.setenv("PUBLIC_BASE_URL", "https://samadhan.example.org")
    receipt = get_receipt_data(db_session, gid, base_url="http://127.0.0.1:8000")
    assert receipt["tracking_url"] == f"https://samadhan.example.org/track/{gid}"


def test_demo_otp_hidden_for_non_demo_citizen_account(db_session):
    client = TestClient(main.app)
    real_phone = f"96{(int(uuid.uuid4().hex[:6], 16) % 90000000) + 10000000:08d}"
    real_user = User(
        user_id=f"USR-REAL-{uuid.uuid4().hex[:6].upper()}",
        role="citizen",
        name="Real Citizen",
        phone=real_phone,
        username=real_phone,
        password_hash=hash_password(secrets.token_urlsafe(12)),
        is_active=True,
        created_by="CITIZEN_SIGNUP",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db_session.add(real_user)
    db_session.commit()

    res = client.post("/api/auth/citizen/otp/request", json={"phone": real_phone})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["is_demo_otp"] is False
    assert "demo_otp" not in body


def test_supervisor_can_read_details_evidence_timeline_and_bottlenecks(db_session, citizen_session):
    from auth import AuthPrincipal, create_auth_session
    client = TestClient(main.app)

    r1 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Main road streetlight broken near Station Road Nanded",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r1.status_code == 201
    gid = r1.json()["grievance_id"]

    sup_tok = create_auth_session(
        db_session,
        AuthPrincipal(
            user_id="USR-TEST-SUP",
            role="supervisor",
            name="Test Supervisor",
            username="test_supervisor",
            department_id=None,
        ),
    )
    sup_headers = {"Authorization": f"Bearer {sup_tok}"}

    assert client.get(f"/api/grievances/{gid}", headers=sup_headers).status_code == 200
    assert client.get(f"/api/grievances/{gid}/evidence", headers=sup_headers).status_code == 200
    assert client.get(f"/api/grievances/{gid}/timeline", headers=sup_headers).status_code == 200
    assert client.get("/api/performance/bottlenecks", headers=sup_headers).status_code == 200


def test_developer_masked_in_cluster_members(db_session, citizen_session):
    from auth import AuthPrincipal, create_auth_session
    client = TestClient(main.app)

    r1 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Waterlogging near Vazirabad Market Nanded",
            "citizen_name": "Ramesh Kulkarni",
            "citizen_contact": "9876543210",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
        },
    )
    assert r1.status_code == 201
    gid = r1.json()["grievance_id"]
    ticket = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()
    ticket.incident_group_id = "GRP-TEST-DEV-MASK"
    db_session.commit()

    dev_tok = create_auth_session(
        db_session,
        AuthPrincipal(
            user_id="ENV-DEV",
            role="developer",
            name="Developer",
            username="developer",
        ),
    )
    dev_headers = {"Authorization": f"Bearer {dev_tok}"}
    res = client.get("/api/mcp/cluster-members/GRP-TEST-DEV-MASK", headers=dev_headers)
    assert res.status_code == 200, res.text
    payload = res.json()
    members = payload["members"] if isinstance(payload, dict) else payload
    assert len(members) >= 1
    assert all(m["citizen_name"] == "[MASKED_CITIZEN]" for m in members)
    assert all(m["citizen_contact"] == "[MASKED_CONTACT]" for m in members)
