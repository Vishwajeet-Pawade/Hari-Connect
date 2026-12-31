"""Tests for <6MB image/PDF attachment rules, anonymous/SMS intake toggles, and citizen Phone+OTP login."""

import base64
import secrets
import uuid
from datetime import datetime

from fastapi.testclient import TestClient

import main
from action_models import ActionNotificationLog
from auth import hash_password
from models import User


def _signup_citizen(client: TestClient, idx: int = 1):
    suffix = f"{(int(uuid.uuid4().hex[:6], 16) % 900000) + 100000:06d}"
    phone = f"96{idx % 10}2{suffix}"
    res = client.post(
        "/api/auth/signup",
        json={"name": f"Toggle Citizen {idx}", "phone": phone, "password": "StrongPass#1"},
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}, res.json()["user"], phone


def test_attachment_accepts_pdf_and_rejects_oversize_or_disallowed_mime(db_session):
    client = TestClient(main.app)
    hdr, _, phone = _signup_citizen(client, 1)

    small_pdf_b64 = base64.b64encode(b"%PDF-1.4\n%test\n%%EOF").decode("ascii")
    ok_res = client.post(
        "/api/grievances",
        headers=hdr,
        json={
            "complaint_text": "Large broken water pipe near Degloor Naka in Nanded",
            "citizen_name": "Toggle Citizen 1",
            "citizen_contact": phone,
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Degloor Naka",
            "photo_url": f"data:application/pdf;base64,{small_pdf_b64}",
        },
    )
    assert ok_res.status_code == 201, ok_res.text
    assert ok_res.json()["photo_url"].startswith("data:application/pdf;base64,")

    oversize_b64 = base64.b64encode(b"A" * (6 * 1024 * 1024)).decode("ascii")
    too_big = client.post(
        "/api/grievances",
        headers=hdr,
        json={
            "complaint_text": "Large broken water pipe near Degloor Naka in Nanded",
            "citizen_name": "Toggle Citizen 1",
            "citizen_contact": phone,
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Degloor Naka",
            "photo_url": f"data:application/pdf;base64,{oversize_b64}",
        },
    )
    assert too_big.status_code == 400
    assert "6 MB" in too_big.text

    bad_mime = client.post(
        "/api/grievances",
        headers=hdr,
        json={
            "complaint_text": "Large broken water pipe near Degloor Naka in Nanded",
            "citizen_name": "Toggle Citizen 1",
            "citizen_contact": phone,
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Degloor Naka",
            "photo_url": "data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==",
        },
    )
    assert bad_mime.status_code == 400


def test_file_anonymously_and_sms_whatsapp_opt_in_toggles(db_session):
    client = TestClient(main.app)
    hdr, _, phone = _signup_citizen(client, 2)

    # 1. File Anonymously + SMS/WhatsApp Opt-Out
    anon_res = client.post(
        "/api/grievances",
        headers=hdr,
        json={
            "complaint_text": "Streetlight failure on Station Road near Ward 4 in Nanded",
            "citizen_name": "Toggle Citizen 2",
            "citizen_contact": phone,
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
            "identity_hiding": True,
            "sms_whatsapp_opt_in": False,
            "photo_url": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
            "gps_latitude": 19.15,
            "gps_longitude": 77.31,
        },
    )
    assert anon_res.status_code == 201, anon_res.text
    anon_ticket = anon_res.json()
    assert anon_ticket["identity_hiding"] is True
    assert anon_ticket["sms_whatsapp_opt_in"] is False
    assert anon_ticket["citizen_name"] == "[ANONYMOUS_CITIZEN]"
    assert anon_ticket["photo_url"] is not None
    assert anon_ticket["gps_latitude"] is None

    wa_logs_opt_out = db_session.query(ActionNotificationLog).filter(
        ActionNotificationLog.grievance_id == anon_ticket["grievance_id"],
        ActionNotificationLog.channel == "WHATSAPP",
    ).all()
    assert len(wa_logs_opt_out) == 0

    # 2. Chatbot confirm forwards identity_hiding and sms_whatsapp_opt_in=True
    chat_res = client.post(
        "/api/chatbot/confirm",
        headers=hdr,
        json={
            "session_id": f"CHAT-TOGGLE-{uuid.uuid4().hex[:6]}",
            "description": "Overflowing garbage bin near Hospital Chowk in Nanded",
            "original_text": "Overflowing garbage bin near Hospital Chowk in Nanded",
            "taluka": "Nanded",
            "locality": "Hospital Chowk",
            "identity_hiding": False,
            "sms_whatsapp_opt_in": True,
        },
    )
    assert chat_res.status_code == 200, chat_res.text
    cid = chat_res.json()["grievance_id"]
    wa_logs_opt_in = db_session.query(ActionNotificationLog).filter(
        ActionNotificationLog.grievance_id == cid,
        ActionNotificationLog.channel == "WHATSAPP",
    ).all()
    assert len(wa_logs_opt_in) >= 1


def test_citizen_phone_otp_request_verify_replay_and_role_guard(db_session):
    client = TestClient(main.app)

    # 1. Officer phone cannot use citizen OTP login
    off_phone = f"95{(int(uuid.uuid4().hex[:6], 16) % 90000000) + 10000000:08d}"
    off_row = User(
        user_id=f"USR-OFF-{uuid.uuid4().hex[:6].upper()}",
        role="officer",
        name="OTP Officer",
        phone=off_phone,
        username=f"off_otp_{uuid.uuid4().hex[:4]}",
        department_id="D001",
        password_hash=hash_password(secrets.token_urlsafe(12)),
        is_active=True,
        created_by="PYTEST",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db_session.add(off_row)
    db_session.commit()

    blocked_req = client.post("/api/auth/citizen/otp/request", json={"phone": off_phone})
    assert blocked_req.status_code == 403

    # 2. Brand-new citizen phone OTP flow + auto account provisioning
    new_phone = f"94{(int(uuid.uuid4().hex[:6], 16) % 90000000) + 10000000:08d}"
    req_res = client.post(
        "/api/auth/citizen/otp/request",
        json={"phone": new_phone, "name": "OTP Citizen"},
    )
    assert req_res.status_code == 200, req_res.text
    otp_code = req_res.json()["demo_otp"]
    assert len(otp_code) == 6

    # Wrong OTP returns 401
    bad_verify = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": new_phone, "otp": "000000" if otp_code != "000000" else "111111"},
    )
    assert bad_verify.status_code == 401

    # Valid OTP logs in & creates citizen account
    ok_verify = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": new_phone, "otp": otp_code, "name": "OTP Citizen"},
    )
    assert ok_verify.status_code == 200, ok_verify.text
    body = ok_verify.json()
    assert body["user"]["role"] == "citizen"
    assert body["user"]["name"] == "OTP Citizen"

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.status_code == 200
    assert me.json()["phone"] == new_phone

    # OTP cannot be replayed
    replay = client.post(
        "/api/auth/citizen/otp/verify",
        json={"phone": new_phone, "otp": otp_code},
    )
    assert replay.status_code == 401


def test_login_handles_non_ascii_identifier_without_500(db_session):
    client = TestClient(main.app)
    res = client.post(
        "/api/auth/login",
        json={"identifier": "राहुल_पाटील", "password": "SomePassword#123", "login_type": "citizen"},
    )
    assert res.status_code == 401
