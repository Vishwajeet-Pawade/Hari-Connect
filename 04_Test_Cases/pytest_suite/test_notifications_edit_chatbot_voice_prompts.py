"""Tests for chatbot photo/GPS prompts, citizen report editing, and bilateral citizen/officer notifications."""

import secrets
import uuid
from datetime import datetime

from fastapi.testclient import TestClient

import main
from action_models import ActionNotificationLog
from agents.chatbot_agent import ChatbotAgent
from auth import hash_contact, hash_password
from models import AuditLog, ComplaintStatusHistory, LiveGrievance, User


def _signup_citizen(client: TestClient, idx: int = 1):
    suffix = f"{(int(uuid.uuid4().hex[:6], 16) % 900000) + 100000:06d}"
    phone = f"97{idx % 10}1{suffix}"
    res = client.post(
        "/api/auth/signup",
        json={"name": f"Edit Citizen {idx}", "phone": phone, "password": "StrongPass#1"},
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}, res.json()["user"], phone


def _create_officer_and_login(client: TestClient, db_session, *, department_id: str):
    suffix = uuid.uuid4().hex[:6]
    uname = f"off_notif_{department_id.lower()}_{suffix}"
    pw = secrets.token_urlsafe(12)
    row = User(
        user_id=f"USR-OFF-{suffix.upper()}",
        role="officer",
        name=f"Officer {department_id}",
        username=uname,
        department_id=department_id,
        password_hash=hash_password(pw),
        is_active=True,
        created_by="PYTEST",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db_session.add(row)
    db_session.commit()
    res = client.post("/api/auth/login", json={"identifier": uname, "password": pw, "login_type": "officer"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}, res.json()["user"]


def _seed_live_ticket(
    db_session,
    *,
    citizen_user_id: str,
    citizen_phone: str,
    department_id: str = "D001",
    status: str = "In Progress",
    sensitive: bool = False,
):
    gid = f"GRV-EDIT-{uuid.uuid4().hex[:6].upper()}"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    row = LiveGrievance(
        grievance_id=gid,
        complaint_text="Big pothole near Station Road Nanded",
        original_text="Big pothole near Station Road Nanded",
        original_complaint_text="Big pothole near Station Road Nanded",
        detected_language="en",
        original_language="en",
        category_id="C001",
        category="Roads and Infrastructure",
        subcategory="Road Damage",
        department_id=department_id,
        broad_location_taluka="Nanded",
        broad_location_locality="Station Road",
        status=status,
        priority="HIGH",
        submission_date=now_str,
        citizen_user_id=citizen_user_id,
        citizen_contact_hash=hash_contact(citizen_phone),
        citizen_name="Edit Citizen",
        sensitive=sensitive,
        identity_hiding=sensitive,
    )
    db_session.add(row)
    db_session.commit()
    return row


def test_chatbot_asks_for_photo_and_gps_when_ready_non_sensitive(monkeypatch, db_session):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    agent = ChatbotAgent()

    for lang, msg, expected_word in [
        ("en", "Large pothole on Station Road near Bus Stand in Nanded", "GPS"),
        ("mr", "नांदेड स्टेशन रोड जवळ रस्त्यावर मोठा खड्डा पडला आहे", "फोटो"),
        ("hi", "नांदेड़ स्टेशन रोड के पास सड़क पर बड़ा गड्ढा है", "फोटो"),
    ]:
        res = agent.process_turn(
            session_id=f"sess-photo-gps-{lang}-{uuid.uuid4().hex[:4]}",
            user_message=msg,
            language=lang,
            db=db_session,
        )
        assert res["ready_for_confirmation"] is True
        assert expected_word in res["reply_text"]
        assert "GPS" in res["reply_text"]


def test_chatbot_omits_photo_and_gps_prompt_for_sensitive_case(monkeypatch, db_session):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    agent = ChatbotAgent()
    res = agent.process_turn(
        session_id=f"sess-sens-{uuid.uuid4().hex[:4]}",
        user_message="Child labor observed at a workshop near Degloor Naka in Nanded",
        language="en",
        db=db_session,
    )
    assert res["ready_for_confirmation"] is True
    assert "Photo" not in res["reply_text"]
    assert "GPS" not in res["reply_text"]


def test_citizen_edit_updates_ticket_and_notifies_officer_and_citizen_notifications(db_session):
    client = TestClient(main.app)
    cit1_hdr, cit1_user, cit1_phone = _signup_citizen(client, 1)
    cit2_hdr, _, _ = _signup_citizen(client, 2)
    off_d001_hdr, _ = _create_officer_and_login(client, db_session, department_id="D001")
    off_d002_hdr, _ = _create_officer_and_login(client, db_session, department_id="D002")

    ticket = _seed_live_ticket(
        db_session,
        citizen_user_id=cit1_user["user_id"],
        citizen_phone=cit1_phone,
        department_id="D001",
    )

    # 1. Non-owner cannot edit
    forbidden = client.patch(
        f"/api/grievances/{ticket.grievance_id}/edit",
        json={"complaint_text": "Unauthorized tamper attempt"},
        headers=cit2_hdr,
    )
    assert forbidden.status_code == 403

    # 2. Owner edits Marathi text, locality, photo & GPS on same grievance_id
    sample_photo = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    edit_res = client.patch(
        f"/api/grievances/{ticket.grievance_id}/edit",
        json={
            "complaint_text": "नांदेड शिवाजी नगर जवळ रस्त्यावर मोठा खड्डा आहे, कृपया लवकर दुरुस्त करा",
            "broad_location_locality": "Shivaji Nagar",
            "photo_url": sample_photo,
            "gps_latitude": 19.1522,
            "gps_longitude": 77.3118,
            "gps_address": "Shivaji Nagar, Nanded",
        },
        headers=cit1_hdr,
    )
    assert edit_res.status_code == 200, edit_res.text
    updated = edit_res.json()
    assert updated["grievance_id"] == ticket.grievance_id
    assert "शिवाजी नगर" in updated["original_text"]
    assert updated["broad_location_locality"] == "Shivaji Nagar"
    assert updated["photo_url"] == sample_photo
    assert abs(updated["gps_latitude"] - 19.1522) < 1e-4
    assert "Citizen edited report" in (updated["latest_citizen_update_summary"] or "")

    # 3. Audit log, status timeline, and officer ActionNotificationLog were recorded
    audit_row = db_session.query(AuditLog).filter(
        AuditLog.grievance_id == ticket.grievance_id,
        AuditLog.tool_action == "CITIZEN_REPORT_EDITED",
    ).first()
    assert audit_row is not None

    hist_row = db_session.query(ComplaintStatusHistory).filter(
        ComplaintStatusHistory.grievance_id == ticket.grievance_id,
        ComplaintStatusHistory.stage_name == "Citizen Modified Report",
    ).first()
    assert hist_row is not None

    notif_row = db_session.query(ActionNotificationLog).filter(
        ActionNotificationLog.grievance_id == ticket.grievance_id,
        ActionNotificationLog.recipient_role == "DEPARTMENT_OFFICER",
    ).first()
    assert notif_row is not None

    # 4. Officer D001 sees notification; Officer D002 does NOT
    d001_notifs = client.get("/api/notifications", headers=off_d001_hdr)
    assert d001_notifs.status_code == 200
    assert any(
        n["grievance_id"] == ticket.grievance_id and n["action"] == "CITIZEN_REPORT_EDITED"
        for n in d001_notifs.json()["notifications"]
    )

    d002_notifs = client.get("/api/notifications", headers=off_d002_hdr)
    assert d002_notifs.status_code == 200
    assert all(n["grievance_id"] != ticket.grievance_id for n in d002_notifs.json()["notifications"])

    # 5. Officer requests more details -> Citizen sees unread INFO_REQUEST notification -> Citizen responds -> Officer sees response
    req_res = client.post(
        f"/api/grievances/{ticket.grievance_id}/info-requests",
        json={"type": "DETAILS", "note": "Please clarify nearest landmark building."},
        headers=off_d001_hdr,
    )
    assert req_res.status_code == 201, req_res.text
    req_id = req_res.json()["id"]

    cit_notifs = client.get("/api/notifications", headers=cit1_hdr)
    assert cit_notifs.status_code == 200
    cit_body = cit_notifs.json()
    assert cit_body["unread_count"] >= 1
    assert any(
        n["grievance_id"] == ticket.grievance_id and n["kind"] == "INFO_REQUEST" and n["is_unread"] is True
        for n in cit_body["notifications"]
    )

    ans_res = client.post(
        f"/api/grievances/{ticket.grievance_id}/info-requests/{req_id}/respond",
        json={"action": "ANSWER", "details_text": "Opposite Government Medical College gate."},
        headers=cit1_hdr,
    )
    assert ans_res.status_code == 200, ans_res.text

    d001_after = client.get("/api/notifications", headers=off_d001_hdr)
    assert any(
        n["grievance_id"] == ticket.grievance_id and n["action"] == "INFO_REQUEST_ANSWERED"
        for n in d001_after.json()["notifications"]
    )


def test_citizen_edit_blocks_sensitive_media_and_closed_tickets(db_session):
    client = TestClient(main.app)
    cit_hdr, cit_user, cit_phone = _signup_citizen(client, 3)

    sens_ticket = _seed_live_ticket(
        db_session,
        citizen_user_id=cit_user["user_id"],
        citizen_phone=cit_phone,
        sensitive=True,
    )
    block_photo = client.patch(
        f"/api/grievances/{sens_ticket.grievance_id}/edit",
        json={"photo_url": "data:image/png;base64,AAAA"},
        headers=cit_hdr,
    )
    assert block_photo.status_code == 403

    closed_ticket = _seed_live_ticket(
        db_session,
        citizen_user_id=cit_user["user_id"],
        citizen_phone=cit_phone,
        status="Resolved",
    )
    block_closed = client.patch(
        f"/api/grievances/{closed_ticket.grievance_id}/edit",
        json={"complaint_text": "Trying to edit resolved ticket"},
        headers=cit_hdr,
    )
    assert block_closed.status_code == 400


def test_chatbot_tts_endpoint_returns_audio_or_offline_fallback(monkeypatch):
    import chatbot_routes

    client = TestClient(main.app)
    cit_hdr, _, _ = _signup_citizen(client, 9)

    class _FakeResp:
        status_code = 200
        content = b"ID3FAKE_MP3"

    class _FakeHttpClient:
        def __init__(self, *a, **kw):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def get(self, *a, **kw):
            return _FakeResp()

    monkeypatch.setattr(chatbot_routes.httpx, "Client", _FakeHttpClient)
    ok = client.post(
        "/api/chatbot/tts",
        json={"text": "नमस्कार! नांदेड तक्रार निवारण सहाय्यक.", "language": "mr"},
        headers=cit_hdr,
    )
    assert ok.status_code == 200
    assert ok.json()["available"] is True
    assert ok.json()["mime_type"] == "audio/mpeg"
    assert len(ok.json()["audio_base64"]) > 5

    class _BrokenHttpClient:
        def __init__(self, *a, **kw):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def get(self, *a, **kw):
            raise RuntimeError("offline")

    monkeypatch.setattr(chatbot_routes.httpx, "Client", _BrokenHttpClient)
    fallback = client.post(
        "/api/chatbot/tts",
        json={"text": "Test offline fallback", "language": "en"},
        headers=cit_hdr,
    )
    assert fallback.status_code == 200
    assert fallback.json()["available"] is False
