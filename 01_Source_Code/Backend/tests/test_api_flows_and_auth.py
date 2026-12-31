import base64
import secrets
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

import database
import main
from action_models import ActionNotificationLog
from auth import AuthPrincipal, create_auth_session, hash_password
from models import LiveGrievance, User


def _create_user_and_login(client: TestClient, db_session, *, role: str, department_id: str = None, username: str = None, name: str = "Test User", phone: str = None):
    suffix = uuid.uuid4().hex[:6]
    uname = username or f"{role}_{suffix}"
    pw = secrets.token_urlsafe(12)
    row = User(
        user_id=f"USR-{role.upper()}-{suffix.upper()}",
        role=role,
        name=name,
        phone=phone,
        username=uname,
        department_id=department_id,
        password_hash=hash_password(pw),
        is_active=True,
        created_by="PYTEST",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db_session.add(row)
    db_session.commit()
    res = client.post("/api/auth/login", json={"identifier": uname, "password": pw, "login_type": role})
    assert res.status_code == 200, res.text
    return {"headers": {"Authorization": f"Bearer {res.json()['token']}"}, "user": res.json()["user"], "username": uname, "password": pw}


def test_part2_lockout_per_account_never_global_and_resets_on_success(db_session, monkeypatch):
    admin_pw = "AdminPass#2026"
    dev_pw = "DevPass#2026"
    monkeypatch.setenv("ADMIN_USERNAME", "locktest_admin")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", hash_password(admin_pw))
    monkeypatch.setenv("DEV_USERNAME", "locktest_dev")
    monkeypatch.setenv("DEV_PASSWORD_HASH", hash_password(dev_pw))

    client = TestClient(main.app)
    suffix = uuid.uuid4().hex[:6]

    # Citizen & officer sharing numeric suffix 123456 with probe account
    cit_phone = f"9876123456"
    if not db_session.query(User).filter(User.username == cit_phone).first():
        r_su = client.post("/api/auth/signup", json={"name": "Lock Citizen", "phone": cit_phone, "password": "CitPass#1"})
        assert r_su.status_code == 201, r_su.text

    off_uname = f"officer_{suffix}_123456"
    off_pw = "OffPass#1"
    db_session.add(User(
        user_id=f"USR-LOCKOFF-{suffix.upper()}",
        role="officer",
        name="Lock Officer",
        username=off_uname,
        department_id="D001",
        password_hash=hash_password(off_pw),
        is_active=True,
        created_by="PYTEST",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    ))
    db_session.commit()

    # Trigger lockout on unrelated account
    probe_user = f"victim_{suffix}_123456"
    for _ in range(5):
        assert client.post("/api/auth/login", json={"identifier": probe_user, "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"identifier": probe_user, "password": "wrong"}).status_code == 429

    # Other accounts (admin, developer, officer, citizen) must NOT be locked out
    assert client.post("/api/auth/login", json={"identifier": "locktest_admin", "password": admin_pw}).status_code == 200
    assert client.post("/api/auth/login", json={"identifier": "locktest_dev", "password": dev_pw}).status_code == 200
    assert client.post("/api/auth/login", json={"identifier": off_uname, "password": off_pw}).status_code == 200
    assert client.post("/api/auth/login", json={"identifier": cit_phone, "password": "CitPass#1"}).status_code == 200

    # Fail 4 times on admin, succeed on 5th, then verify counter was reset (next failure is 401, not 429)
    for _ in range(4):
        assert client.post("/api/auth/login", json={"identifier": "locktest_admin", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"identifier": "locktest_admin", "password": admin_pw}).status_code == 200
    assert client.post("/api/auth/login", json={"identifier": "locktest_admin", "password": "wrong"}).status_code == 401


def test_part2_citizen_signup_login_normalization_and_restart(db_session):
    client = TestClient(main.app)
    raw_tail = f"{int(uuid.uuid4().hex[:6], 16) % 900000 + 100000}"
    ten_digit = f"9876{raw_tail}"
    signup_phone = f"+91 {ten_digit[:5]} {ten_digit[5:]}"
    pw = "CitizenStrong#99"

    r_su = client.post("/api/auth/signup", json={"name": "Normalized Citizen", "phone": signup_phone, "password": pw})
    assert r_su.status_code == 201, r_su.text
    assert r_su.json()["user"]["phone"] == ten_digit

    for variant in (ten_digit, f"+91{ten_digit}", f" +91 {ten_digit[:5]}-{ten_digit[5:]} ", f"0{ten_digit}"):
        r_li = client.post("/api/auth/login", json={"identifier": variant, "password": pw})
        assert r_li.status_code == 200, f"Login failed for phone variant '{variant}': {r_li.text}"

    # Simulate backend restart by rebinding DB sessions against same temp DB file
    database.engine.dispose()
    fresh_client = TestClient(main.app)
    r_after_restart = fresh_client.post("/api/auth/login", json={"identifier": ten_digit, "password": pw})
    assert r_after_restart.status_code == 200, r_after_restart.text


def test_part2_admin_and_dev_work_after_db_wipe(monkeypatch):
    admin_pw = "FreshAdmin#2026"
    dev_pw = "FreshDev#2026"
    monkeypatch.setenv("ADMIN_USERNAME", "fresh_admin")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", f'"{hash_password(admin_pw)}"')
    monkeypatch.setenv("DEV_USERNAME", "fresh_dev")
    monkeypatch.setenv("DEV_PASSWORD_HASH", f"'{hash_password(dev_pw)}'")

    orig_db_path = database.DB_PATH
    wipe_db = Path(tempfile.gettempdir()) / f"wipe_test_{uuid.uuid4().hex[:8]}.db"
    try:
        database.configure_db(str(wipe_db))
        main.engine = database.engine
        main.SessionLocal = database.SessionLocal
        main.DB_PATH = database.DB_PATH
        database.Base.metadata.create_all(bind=database.engine)

        # Delete DB file and recreate fresh empty schema (simulating DB wipe)
        database.engine.dispose()
        if wipe_db.exists():
            wipe_db.unlink()
        database.configure_db(str(wipe_db))
        main.engine = database.engine
        main.SessionLocal = database.SessionLocal
        database.Base.metadata.create_all(bind=database.engine)

        client = TestClient(main.app)
        r_adm = client.post("/api/auth/login", json={"identifier": "fresh_admin", "password": admin_pw})
        assert r_adm.status_code == 200, r_adm.text
        assert r_adm.json()["user"]["role"] == "admin"
        assert client.get("/api/admin/officers", headers={"Authorization": f"Bearer {r_adm.json()['token']}"}).status_code == 200

        r_dev = client.post("/api/auth/login", json={"identifier": "fresh_dev", "password": dev_pw})
        assert r_dev.status_code == 200, r_dev.text
        assert r_dev.json()["user"]["role"] == "developer"
        assert client.get("/api/dev/system", headers={"Authorization": f"Bearer {r_dev.json()['token']}"}).status_code == 200
    finally:
        database.configure_db(orig_db_path)
        main.engine = database.engine
        main.SessionLocal = database.SessionLocal
        main.DB_PATH = database.DB_PATH
        if wipe_db.exists():
            try:
                wipe_db.unlink()
            except Exception:
                pass


def test_part3_1_same_pothole_en_then_mr_repeat_and_expire_sla(db_session, citizen_session, monkeypatch):
    monkeypatch.setenv("DEMO_ALLOW_PAST_SLA", "false")
    client = TestClient(main.app)
    before_count = db_session.query(LiveGrievance).count()

    r1 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Dangerous large pothole on Station Road near Government Hospital Nanded.",
            "citizen_name": "Test Citizen",
            "citizen_contact": citizen_session["phone"],
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r1.status_code == 201, r1.text
    gid = r1.json()["grievance_id"]
    assert r1.json()["stars"] == 1

    # Same pothole in Marathi -> already registered, no new ticket, 1 star
    r2 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "नांदेड स्टेशन रोडवर सरकारी दवाखान्यासमोर मोठा खड्डा पडला आहे.",
            "citizen_name": "Test Citizen",
            "citizen_contact": citizen_session["phone"],
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r2.status_code == 200, r2.text
    d2 = r2.json()
    assert d2["repeat_detected"] is True
    assert d2["new_ticket_created"] is False
    assert d2["grievance_id"] == gid
    assert d2["stars"] == 1
    assert db_session.query(LiveGrievance).count() == before_count + 1

    # Admin expires SLA, citizen resubmits -> 2 stars
    adm_tok = create_auth_session(db_session, AuthPrincipal(user_id="ENV-ADMIN", role="admin", name="Admin", username="adm"))
    r_exp = client.post(f"/api/grievances/{gid}/expire-sla", headers={"Authorization": f"Bearer {adm_tok}"})
    assert r_exp.status_code == 200, r_exp.text

    r3 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "नांदेड स्टेशन रोडवर सरकारी दवाखान्यासमोर मोठा खड्डा पडला आहे.",
            "citizen_name": "Test Citizen",
            "citizen_contact": citizen_session["phone"],
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r3.status_code == 200, r3.text
    d3 = r3.json()
    assert d3["repeat_detected"] is True
    assert d3["reminder_added"] is True
    assert d3["new_ticket_created"] is False
    assert d3["stars"] == 2


def test_part3_2_streetlight_awaiting_confirm_and_not_fixed_reopens(db_session, citizen_session):
    client = TestClient(main.app)
    r = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Two streetlights on the lane near Bhokar Town are switched off.",
            "citizen_name": "Test Citizen",
            "citizen_contact": citizen_session["phone"],
            "category_id": "C009",
            "broad_location_taluka": "Bhokar",
            "broad_location_locality": "Bhokar Town",
        },
    )
    assert r.status_code == 201, r.text
    data = r.json()
    gid = data["grievance_id"]
    assert data["ai_auto_closed"] is False
    assert data["status"] in ("Assigned", "In Progress")

    dept_officer = _create_user_and_login(
        client,
        db_session,
        role="officer",
        department_id=data["department_id"],
    )
    r_prop = client.patch(
        f"/api/grievances/{gid}/status",
        headers=dept_officer["headers"],
        json={"status": "Resolved", "resolution_text": "Streetlights repaired by field team."},
    )
    assert r_prop.status_code == 200, r_prop.text
    assert r_prop.json()["status"] == "Resolved"

    r_nf = client.patch(
        f"/api/grievances/{gid}/status",
        headers=citizen_session["headers"],
        json={"status": "Not fixed", "actor": "CITIZEN", "dispute_reason": "Streetlights remain off at night."},
    )
    assert r_nf.status_code == 200, r_nf.text
    nf_data = r_nf.json()
    assert "Reopened" in nf_data["status"]
    assert nf_data["stars"] == 2
    assert nf_data["dispute_count"] == 1


def test_part3_3_officer_propose_resolved_and_citizen_confirm_closes(db_session, citizen_session, officer_headers):
    client = TestClient(main.app)
    r = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Pothole repair needed urgently in Vazirabad Nanded.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
        },
    )
    assert r.status_code == 201, r.text
    gid = r.json()["grievance_id"]

    r_off = client.patch(
        f"/api/grievances/{gid}/status",
        headers=officer_headers,
        json={"status": "Proposed Resolved", "resolution_text": "Road surface patched."},
    )
    assert r_off.status_code == 200, r_off.text
    assert r_off.json()["status"] == "Proposed Resolved"

    r_cit = client.patch(
        f"/api/grievances/{gid}/status",
        headers=citizen_session["headers"],
        json={"status": "Resolved", "actor": "CITIZEN", "citizen_feedback": "Verified fixed"},
    )
    assert r_cit.status_code == 200, r_cit.text
    assert r_cit.json()["status"] == "Resolved"
    assert r_cit.json()["resolution_date"] is not None


def test_part3_4_vague_and_cow_rocket_held_medium_no_sla_alarm(db_session, citizen_session, monkeypatch):
    monkeypatch.setenv("DEMO_ALLOW_PAST_SLA", "false")
    client = TestClient(main.app)
    for text in ("something happened help", "my cow ate a rocket"):
        r = client.post(
            "/api/grievances",
            headers=citizen_session["headers"],
            json={"complaint_text": text, "broad_location_taluka": "Nanded", "broad_location_locality": "Main Ward"},
        )
        assert r.status_code == 201, r.text
        d = r.json()
        assert d["policy_gate_status"] == "HUMAN_REVIEW_REQUIRED", f"Expected hold for '{text}'"
        assert d["status"] == "Pending Review"
        assert d["priority"] == "MEDIUM", f"Expected MEDIUM priority for '{text}', got {d['priority']}"
        assert d["sla_breach_risk"] is False, f"Expected no SLA alarm for '{text}'"
        assert d["ai_auto_closed"] is False


def test_part3_5_oversized_photo_rejected_and_small_photo_gps_accepted(db_session, citizen_session):
    client = TestClient(main.app)
    oversized_b64 = base64.b64encode(b"x" * (6 * 1024 * 1024 + 512)).decode("ascii")
    r_big = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Pothole near bus stand with photo",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Bus Stand",
            "photo_url": f"data:image/jpeg;base64,{oversized_b64}",
        },
    )
    assert r_big.status_code == 400, r_big.text

    small_png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode("ascii")
    r_ok = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Pothole near Nanded Railway Station with photo and GPS",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
            "photo_url": f"data:image/png;base64,{small_png_b64}",
            "gps_latitude": 19.1606,
            "gps_longitude": 77.3149,
            "gps_address": "Station Road, Nanded",
        },
    )
    assert r_ok.status_code == 201, r_ok.text
    d = r_ok.json()
    assert d["photo_url"] is not None
    assert abs(d["gps_latitude"] - 19.1606) < 1e-4
    assert abs(d["gps_longitude"] - 77.3149) < 1e-4
    assert d["gps_address"] == "Station Road, Nanded"


def test_part3_6_marathi_ticket_officer_update_notifies_in_marathi(db_session, citizen_session, officer_headers):
    client = TestClient(main.app)
    r = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "नांदेड स्टेशन रोडवर मोठा खड्डा पडला आहे.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r.status_code == 201, r.text
    gid = r.json()["grievance_id"]
    assert r.json()["detected_language"] == "mr"

    r_upd = client.patch(
        f"/api/grievances/{gid}/status",
        headers=officer_headers,
        json={"status": "Proposed Resolved"},
    )
    assert r_upd.status_code == 200, r_upd.text

    notifs = (
        db_session.query(ActionNotificationLog)
        .filter(ActionNotificationLog.grievance_id == gid, ActionNotificationLog.channel == "WHATSAPP")
        .all()
    )
    assert len(notifs) >= 1
    latest = notifs[-1]
    assert latest.language == "mr"
    assert "नमस्कार" in latest.message_body or any("\u0900" <= ch <= "\u097f" for ch in latest.message_body)


def test_part3_7_sensitive_hindi_bribery_held_masked_and_excluded(db_session, citizen_session, monkeypatch):
    client = TestClient(main.app)
    small_png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"1" * 32).decode("ascii")
    r = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "कार्यालय अधिकारी से प्रमाणपत्र के लिए रिश्वत मांग रहा है, मेरा नाम Suresh Deshmukh और फोन 9876543210 है।",
            "citizen_name": "Suresh Deshmukh",
            "citizen_contact": "9876543210",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Bahadarpura Lane",
            "photo_url": f"data:image/png;base64,{small_png_b64}",
            "gps_latitude": 19.145,
            "gps_longitude": 77.318,
            "gps_address": "Bahadarpura Lane, Nanded",
        },
    )
    assert r.status_code == 201, r.text
    d = r.json()
    gid = d["grievance_id"]

    assert d["policy_gate_status"] == "HUMAN_REVIEW_REQUIRED"
    assert d["status"] == "Pending Review"
    assert d["sensitive"] is True
    assert d["identity_hiding"] is True
    assert d["ai_auto_closed"] is False
    assert d["citizen_name"] == "[ANONYMOUS_CITIZEN]"
    assert d["citizen_contact"] == "[CONFIDENTIAL_PROTECTED]"
    # Per origin/main EXIF-stripping policy (test_s3_storage_and_exif.py), citizen evidence is EXIF-stripped
    # while GPS coordinates are strictly dropped and developer view masks photo_url.
    assert d["gps_latitude"] is None
    assert d["gps_longitude"] is None
    assert d["gps_address"] is None
    assert d["incident_group_id"] is None
    assert d["suggested_incident_id"] is None

    # Excluded from community feed
    feed_ids = {t["grievance_id"] for t in client.get("/api/grievances/community-feed", headers=citizen_session["headers"]).json()}
    assert gid not in feed_ids

    # Developer / hotspot map consumer sees masked/protected ticket (HotspotMap UI filters out sensitive & HUMAN_REVIEW_REQUIRED)
    monkeypatch.setenv("DEV_USERNAME", "dev_probe_b7")
    monkeypatch.setenv("DEV_PASSWORD_HASH", hash_password("DevProbe#7"))
    r_dl = client.post("/api/auth/login", json={"identifier": "dev_probe_b7", "password": "DevProbe#7"})
    assert r_dl.status_code == 200
    dev_h = {"Authorization": f"Bearer {r_dl.json()['token']}"}
    dev_list = client.get("/api/grievances", headers=dev_h).json()
    dev_match = next(t for t in dev_list if t["grievance_id"] == gid)
    assert dev_match["complaint_text"] == "[PROTECTED_CITIZEN_COMPLAINT_MASKED]"
    assert dev_match["photo_url"] is None
    assert dev_match["gps_latitude"] is None
    assert dev_match["gps_longitude"] is None

    # Excluded from MCP output
    assert client.get(f"/api/mcp/complaints/{gid}/tracking").status_code == 403
    assert client.get(f"/api/mcp/complaints/{gid}/timeline").status_code == 403
    clusters = client.get("/api/mcp/cluster-report", headers=dev_h).json().get("clusters", [])
    for c in clusters:
        members = client.get(f"/api/mcp/cluster-members/{c['incident_group_id']}", headers=dev_h).json().get("members", [])
        assert all(m["grievance_id"] != gid for m in members)


def test_part3_8_officer_department_isolation(db_session, citizen_session, officer_headers):
    client = TestClient(main.app)
    r_b = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Pipeline leak in Mukhed water supply line",
            "category_id": "C003",
            "broad_location_taluka": "Mukhed",
            "broad_location_locality": "Main Market",
        },
    )
    assert r_b.status_code == 201, r_b.text
    gid_b = r_b.json()["grievance_id"]
    assert r_b.json()["department_id"] == "D002"

    # Department A (D001) officer cannot read or mutate Department B (D002) ticket
    assert client.get(f"/api/grievances/{gid_b}", headers=officer_headers).status_code == 403
    assert client.get(f"/api/grievances/{gid_b}/evidence", headers=officer_headers).status_code == 403
    assert client.get(f"/api/complaints/{gid_b}/timeline", headers=officer_headers).status_code == 403
    assert client.patch(f"/api/grievances/{gid_b}/status", headers=officer_headers, json={"status": "In Progress"}).status_code == 403
    assert client.patch(f"/api/grievances/{gid_b}/assign", headers=officer_headers, json={"department_id": "D001"}).status_code == 403
    assert client.post(f"/api/grievances/{gid_b}/confirm-group", headers=officer_headers, json={}).status_code == 403
    assert client.post(
        f"/api/complaints/{gid_b}/timeline",
        headers=officer_headers,
        json={"stage_name": "Check", "description": "Unauthorized update"},
    ).status_code == 403


def test_officer_detail_held_normal_and_cross_dept_403(db_session, citizen_session, officer_headers):
    client = TestClient(main.app)

    # Normal routine ticket in D001
    r_norm = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "माझ्या रस्त्यावर मोठा खड्डा आहे, कृपया दुरुस्त करा.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r_norm.status_code == 201, r_norm.text
    norm_id = r_norm.json()["grievance_id"]
    assert r_norm.json()["department_id"] == "D001"

    # Held/protected ticket routed to another department (C024/C026/C017 -> check actual dept & create matching officer)
    r_held = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "तहसील अधिकारी रिश्वत मांग रहा है, मेरा फोन 9876543210 है।",
            "citizen_name": "Ramesh Sharma",
            "broad_location_taluka": "Mukhed",
            "broad_location_locality": "Tehsil Market",
            "gps_latitude": 18.7042,
            "gps_longitude": 77.3692,
        },
    )
    assert r_held.status_code == 201, r_held.text
    held_data = r_held.json()
    held_id = held_data["grievance_id"]
    held_dept = held_data["department_id"]
    assert held_data["policy_gate_status"] == "HUMAN_REVIEW_REQUIRED"
    assert held_data["sensitive"] is True
    assert held_dept != "D001"

    # Create an officer in held_dept
    other_off = User(
        user_id=f"USR-OFF-{uuid.uuid4().hex[:8].upper()}",
        role="officer",
        name="Dept Held Officer",
        username=f"off_held_{uuid.uuid4().hex[:6]}",
        department_id=held_dept,
        password_hash=hash_password("HeldPass#123"),
        is_active=True,
        created_by="PYTEST",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db_session.add(other_off)
    db_session.commit()
    held_off_tok = create_auth_session(
        db_session,
        AuthPrincipal(
            user_id=other_off.user_id,
            role="officer",
            name=other_off.name,
            username=other_off.username,
            department_id=held_dept,
        ),
    )
    held_off_headers = {"Authorization": f"Bearer {held_off_tok}"}

    # 1. Officer opens normal ticket of their own department (D001)
    d_norm = client.get(f"/api/grievances/{norm_id}", headers=officer_headers)
    assert d_norm.status_code == 200, d_norm.text
    norm_detail = d_norm.json()
    assert norm_detail["grievance_id"] == norm_id
    assert norm_detail["policy_gate_reason"] is not None
    assert norm_detail["ai_confidence"] is not None
    assert norm_detail["original_text"] is not None
    assert client.get(f"/api/grievances/{norm_id}/evidence", headers=officer_headers).status_code == 200
    assert client.get(f"/api/complaints/{norm_id}/timeline", headers=officer_headers).status_code == 200

    # 2. Officer opens held/protected ticket of their own department (held_dept)
    d_held = client.get(f"/api/grievances/{held_id}", headers=held_off_headers)
    assert d_held.status_code == 200, d_held.text
    held_detail = d_held.json()
    assert held_detail["grievance_id"] == held_id
    assert held_detail["policy_gate_status"] == "HUMAN_REVIEW_REQUIRED"
    assert held_detail["citizen_name"] == "[ANONYMOUS_CITIZEN]"
    assert "9876543210" not in (held_detail["complaint_text"] or "")
    assert "9876543210" not in (held_detail["original_text"] or "")
    assert held_detail["photo_url"] is None
    assert held_detail["gps_latitude"] is None
    assert held_detail["gps_longitude"] is None
    assert client.get(f"/api/grievances/{held_id}/evidence", headers=held_off_headers).status_code == 200
    assert client.get(f"/api/complaints/{held_id}/timeline", headers=held_off_headers).status_code == 200

    # 3. Officer (D001) gets 403 for another department's held ticket, and held_dept officer gets 403 for D001
    assert client.get(f"/api/grievances/{held_id}", headers=officer_headers).status_code == 403
    assert client.get(f"/api/grievances/{held_id}/evidence", headers=officer_headers).status_code == 403
    assert client.get(f"/api/grievances/{norm_id}", headers=held_off_headers).status_code == 403
    assert client.get(f"/api/grievances/{norm_id}/evidence", headers=held_off_headers).status_code == 403

    # 4. Admin opens detail for BOTH held and normal tickets across departments
    adm_tok = create_auth_session(db_session, AuthPrincipal(user_id="ENV-ADMIN", role="admin", name="Admin", username="adm_detail"))
    adm_headers = {"Authorization": f"Bearer {adm_tok}"}
    assert client.get(f"/api/grievances/{held_id}", headers=adm_headers).status_code == 200
    assert client.get(f"/api/grievances/{norm_id}", headers=adm_headers).status_code == 200


def test_no_duplicate_same_status_notifications(db_session, citizen_session, officer_headers):
    from action_models import ActionNotificationLog
    from models import ComplaintStatusHistory

    client = TestClient(main.app)
    r = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Main road near Station Road has large potholes needing repair.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r.status_code == 201, r.text
    gid = r.json()["grievance_id"]

    # First transition to In Progress -> emits notification + history
    r1 = client.patch(
        f"/api/grievances/{gid}/status",
        headers=officer_headers,
        json={"status": "In Progress", "resolution_text": "Team scheduled."},
    )
    assert r1.status_code == 200, r1.text
    notif_cnt_1 = db_session.query(ActionNotificationLog).filter(ActionNotificationLog.grievance_id == gid).count()
    hist_cnt_1 = db_session.query(ComplaintStatusHistory).filter(ComplaintStatusHistory.grievance_id == gid).count()

    # Second update to the exact SAME status ("In Progress") -> zero duplicate notifications or history rows
    r2 = client.patch(
        f"/api/grievances/{gid}/status",
        headers=officer_headers,
        json={"status": "In Progress", "resolution_text": "Team scheduled."},
    )
    assert r2.status_code == 200, r2.text
    notif_cnt_2 = db_session.query(ActionNotificationLog).filter(ActionNotificationLog.grievance_id == gid).count()
    hist_cnt_2 = db_session.query(ComplaintStatusHistory).filter(ComplaintStatusHistory.grievance_id == gid).count()
    assert notif_cnt_2 == notif_cnt_1
    assert hist_cnt_2 == hist_cnt_1

    # Same for Proposed Resolved repeated twice
    r3 = client.patch(
        f"/api/grievances/{gid}/status",
        headers=officer_headers,
        json={"status": "Resolved", "resolution_text": "Repaired pothole."},
    )
    assert r3.status_code == 200, r3.text
    notif_cnt_3 = db_session.query(ActionNotificationLog).filter(ActionNotificationLog.grievance_id == gid).count()
    r4 = client.patch(
        f"/api/grievances/{gid}/status",
        headers=officer_headers,
        json={"status": "Resolved", "resolution_text": "Repaired pothole."},
    )
    assert r4.status_code == 200, r4.text
    notif_cnt_4 = db_session.query(ActionNotificationLog).filter(ActionNotificationLog.grievance_id == gid).count()
    assert notif_cnt_4 == notif_cnt_3
