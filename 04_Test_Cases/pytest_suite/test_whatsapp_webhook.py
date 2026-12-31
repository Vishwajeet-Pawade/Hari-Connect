"""Mocked tests for WhatsApp Cloud API webhook (verification, HMAC sig, dedup, bg processing, media, TRACK)."""

import hashlib
import hmac
import json
from fastapi.testclient import TestClient

import main as app_main
import whatsapp_service as wa_svc


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def _wa_payload(messages):
    return {
        "object": "whatsapp_business_account",
        "entry": [{"changes": [{"value": {"messages": messages}}]}],
    }


def test_whatsapp_disabled_without_env(monkeypatch):
    for k in ("WHATSAPP_VERIFY_TOKEN", "WHATSAPP_APP_SECRET", "WHATSAPP_ACCESS_TOKEN", "WHATSAPP_PHONE_NUMBER_ID"):
        monkeypatch.delenv(k, raising=False)
    client = TestClient(app_main.app)
    r_get = client.get("/api/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token=t&hub.challenge=123")
    r_post = client.post("/api/webhooks/whatsapp", json=_wa_payload([]))
    assert r_get.status_code == 503
    assert r_post.status_code == 503


def test_whatsapp_get_challenge_and_verify_token(monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "my-verify-tok")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "my-app-secret")
    client = TestClient(app_main.app)

    ok = client.get("/api/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token=my-verify-tok&hub.challenge=987654")
    assert ok.status_code == 200
    assert ok.text == "987654"

    bad = client.get("/api/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=987654")
    assert bad.status_code == 403


def test_whatsapp_post_signature_and_duplicate_dedup(monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "tok")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "sec-123")
    monkeypatch.setattr(wa_svc, "process_whatsapp_messages_background", lambda msgs: None)
    client = TestClient(app_main.app)

    body = json.dumps(_wa_payload([{"id": "wamid.DUP1", "from": "919822001122", "type": "text", "text": {"body": "Hi"}}])).encode("utf-8")

    # Missing/bad signature -> 403
    assert client.post("/api/webhooks/whatsapp", content=body, headers={"Content-Type": "application/json"}).status_code == 403
    assert client.post(
        "/api/webhooks/whatsapp",
        content=body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": _sign(body, "wrong")},
    ).status_code == 403

    # Valid signature -> 200 fast, queued=1
    r1 = client.post(
        "/api/webhooks/whatsapp",
        content=body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": _sign(body, "sec-123")},
    )
    assert r1.status_code == 200
    assert r1.json()["queued"] == 1
    assert r1.json()["duplicates_ignored"] == 0

    # Duplicate message ID -> 200, queued=0, duplicates_ignored=1
    r2 = client.post(
        "/api/webhooks/whatsapp",
        content=body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": _sign(body, "sec-123")},
    )
    assert r2.status_code == 200
    assert r2.json()["queued"] == 0
    assert r2.json()["duplicates_ignored"] == 1


def test_whatsapp_missing_taluka_then_create_and_track(db_session, monkeypatch):
    sent = []
    monkeypatch.setattr(wa_svc, "send_whatsapp_text", lambda to, txt: sent.append((to, txt)) or {"status": "SENT", "sent": True})
    monkeypatch.setattr(
        wa_svc,
        "download_whatsapp_media_as_data_url",
        lambda mid, fallback_mime="image/jpeg": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
    )

    phone = "919877665544"
    # 1. Missing complaint + taluka -> asks user
    r_empty = wa_svc.process_whatsapp_message(db_session, {"id": "wamid.T1", "from": phone, "type": "location", "location": {"latitude": 19.138, "longitude": 77.321, "name": "Station Road"}})
    assert r_empty["status"] == "AWAITING_DETAILS"
    assert sent[-1][0] == phone

    # 2. Photo with caption missing taluka -> asks for taluka
    monkeypatch.setattr(
        wa_svc._chatbot_agent,
        "process_turn",
        lambda **kw: {
            "reply_text": "Please tell me your taluka.",
            "language": "en",
            "extracted_state": {"description": "Streetlight not working near Station Road", "taluka": ""},
            "ready_to_submit": False,
        },
    )
    r_photo = wa_svc.process_whatsapp_message(db_session, {"id": "wamid.T2", "from": phone, "type": "image", "image": {"id": "img-1", "caption": "Streetlight not working"}})
    assert r_photo["status"] == "AWAITING_DETAILS"
    assert "taluka" in r_photo["reply"].lower()

    # 3. User supplies taluka -> creates complaint reusing full pipeline & replies with ID/dept/deadline
    monkeypatch.setattr(
        wa_svc._chatbot_agent,
        "process_turn",
        lambda **kw: {
            "reply_text": "Ready.",
            "language": "en",
            "extracted_state": {"description": "Streetlight not working near Station Road", "taluka": "Nanded", "locality": "Station Road", "category_id": "C009"},
            "ready_to_submit": True,
        },
    )
    r_create = wa_svc.process_whatsapp_message(db_session, {"id": "wamid.T3", "from": phone, "type": "text", "text": {"body": "Nanded"}})
    assert r_create["status"] == "CREATED"
    gid = r_create["grievance_id"]
    assert gid in sent[-1][1]
    assert "Department:" in sent[-1][1]
    assert "Deadline:" in sent[-1][1]

    # 4. TRACK <id> from same phone returns status, department, deadline
    r_trk = wa_svc.process_whatsapp_message(db_session, {"id": "wamid.T4", "from": phone, "type": "text", "text": {"body": f"TRACK {gid}"}})
    assert r_trk["status"] == "TRACK_REPLIED"
    assert gid in r_trk["reply"]
    assert "Status:" in r_trk["reply"]

    # 5. TRACK <id> from a different phone is denied
    r_trk_other = wa_svc.process_whatsapp_message(db_session, {"id": "wamid.T5", "from": "919900000000", "type": "text", "text": {"body": f"TRACK {gid}"}})
    assert "Access denied" in r_trk_other["reply"]


def test_whatsapp_sensitive_bribery_drops_gps(db_session, monkeypatch):
    sent = []
    monkeypatch.setattr(wa_svc, "send_whatsapp_text", lambda to, txt: sent.append((to, txt)) or {"status": "SENT", "sent": True})
    monkeypatch.setattr(
        wa_svc._chatbot_agent,
        "process_turn",
        lambda **kw: {
            "reply_text": "Ready.",
            "language": "hi",
            "extracted_state": {"description": "अधिकारी प्रमाणपत्र के लिए रिश्वत मांग रहा है।", "taluka": "Nanded", "locality": "Secret Ward"},
            "ready_to_submit": True,
        },
    )
    phone = "919811009988"
    wa_svc.process_whatsapp_message(db_session, {"id": "wamid.S1", "from": phone, "type": "location", "location": {"latitude": 19.14, "longitude": 77.32, "name": "Secret"}})
    res = wa_svc.process_whatsapp_message(db_session, {"id": "wamid.S2", "from": phone, "type": "text", "text": {"body": "Nanded"}})
    assert res["status"] == "CREATED"
    from models import LiveGrievance
    t = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == res["grievance_id"]).first()
    assert t is not None
    assert t.sensitive is True
    assert t.gps_latitude is None
    assert t.gps_longitude is None
