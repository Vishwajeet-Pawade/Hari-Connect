import base64
import uuid
from datetime import datetime

from fastapi.testclient import TestClient

import main
from action_models import ActionNotificationLog
from auth import AuthPrincipal, create_auth_session, hash_password
from models import AuditLog, InfoRequest, LiveGrievance, User


def test_ai_auto_info_requests_missing_location_and_photo_max2_no_repeats(db_session, citizen_session, officer_headers):
    client = TestClient(main.app)
    # Marathi pothole with NO specific locality (defaults to District Area) and NO photo -> AI creates LOCATION_TEXT + PHOTO (max 2)
    r = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "रस्त्यावर मोठा खड्डा पडला आहे, तातडीने दुरुस्त करा.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
        },
    )
    assert r.status_code == 201, r.text
    ticket = r.json()
    gid = ticket["grievance_id"]
    assert ticket["open_info_requests_count"] == 2

    reqs = client.get(f"/api/grievances/{gid}/info-requests", headers=citizen_session["headers"]).json()
    assert len(reqs) == 2
    assert {q["type"] for q in reqs} == {"LOCATION_TEXT", "PHOTO"}
    assert all(q["requested_by"] == "AI_SYSTEM" and q["status"] == "OPEN" for q in reqs)
    # Localized Marathi notes & notifications
    assert any("रस्ता" in (q["note"] or "") or "फोटो" in (q["note"] or "") for q in reqs)
    notifs = db_session.query(ActionNotificationLog).filter(ActionNotificationLog.grievance_id == gid).all()
    assert any(n.language == "mr" and ("अतिरिक्त माहिती" in (n.subject or "") or "अतिरिक्त माहिती" in (n.message_body or "")) for n in notifs)

    # Audit logs recorded for AI info requests
    ai_audits = db_session.query(AuditLog).filter(
        AuditLog.grievance_id == gid,
        AuditLog.tool_action == "INFO_REQUEST_CREATED",
        AuditLog.actor == "AI_SYSTEM",
    ).all()
    assert len(ai_audits) == 2

    # Officer sees open_info_requests_count ("Awaiting citizen" badge signal)
    off_detail = client.get(f"/api/grievances/{gid}", headers=officer_headers).json()
    assert off_detail["open_info_requests_count"] == 2


def test_officer_info_request_citizen_gps_and_photo_answer_privacy_and_credibility_recheck(
    db_session, citizen_session, officer_headers, monkeypatch
):
    client = TestClient(main.app)
    r = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Garbage pile overflowing near Vazirabad Market Nanded",
            "category_id": "C006",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad Market",
        },
    )
    assert r.status_code == 201, r.text
    gid = r.json()["grievance_id"]
    orig_sla_due = r.json()["sla_due_date"]
    assert r.json()["department_id"] != "D001"

    # Officer of ANOTHER department (D001) gets 403 when listing or requesting info
    assert client.get(f"/api/grievances/{gid}/info-requests", headers=officer_headers).status_code == 403
    assert client.post(
        f"/api/grievances/{gid}/info-requests",
        headers=officer_headers,
        json={"type": "GPS", "note": "Pin site"},
    ).status_code == 403

    # Citizen cannot create officer info request (403)
    assert client.post(
        f"/api/grievances/{gid}/info-requests",
        headers=citizen_session["headers"],
        json={"type": "GPS", "note": "Pin site"},
    ).status_code == 403

    # Officer of the ticket's department creates a GPS request
    dept_id = r.json()["department_id"]
    dept_off = User(
        user_id=f"USR-OFF-INFO-{uuid.uuid4().hex[:6]}",
        role="officer",
        name="Sanitation Officer",
        username=f"san_off_{uuid.uuid4().hex[:6]}",
        department_id=dept_id,
        password_hash=hash_password("SanPass#123"),
        is_active=True,
        created_by="PYTEST",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db_session.add(dept_off)
    db_session.commit()
    dept_tok = create_auth_session(
        db_session,
        AuthPrincipal(
            user_id=dept_off.user_id,
            role="officer",
            name=dept_off.name,
            username=dept_off.username,
            department_id=dept_id,
        ),
    )
    dept_headers = {"Authorization": f"Bearer {dept_tok}"}

    r_gps_req = client.post(
        f"/api/grievances/{gid}/info-requests",
        headers=dept_headers,
        json={"type": "GPS", "note": "Please share exact pin location."},
    )
    assert r_gps_req.status_code == 201, r_gps_req.text
    gps_req_id = r_gps_req.json()["id"]

    # Other citizen cannot list or answer
    other_tok = create_auth_session(
        db_session,
        AuthPrincipal(user_id="USR-CIT-OTHER-INFO", role="citizen", name="Other", username="9811112233", phone="9811112233"),
    )
    other_headers = {"Authorization": f"Bearer {other_tok}"}
    assert client.get(f"/api/grievances/{gid}/info-requests", headers=other_headers).status_code == 403
    assert client.post(
        f"/api/grievances/{gid}/info-requests/{gps_req_id}/respond",
        headers=other_headers,
        json={"action": "ANSWER", "gps_latitude": 19.15, "gps_longitude": 77.31},
    ).status_code == 403

    # Citizen answers GPS request
    ans_gps = client.post(
        f"/api/grievances/{gid}/info-requests/{gps_req_id}/respond",
        headers=citizen_session["headers"],
        json={"action": "ANSWER", "gps_latitude": 19.1555, "gps_longitude": 77.3111, "gps_address": "Vazirabad Chowk"},
    )
    assert ans_gps.status_code == 200, ans_gps.text
    assert ans_gps.json()["info_request"]["status"] == "ANSWERED"
    assert ans_gps.json()["ticket"]["sla_due_date"] == orig_sla_due

    # Also test PHOTO request: oversized photo rejected, small photo accepted
    reqs = client.get(f"/api/grievances/{gid}/info-requests", headers=citizen_session["headers"]).json()
    photo_req = next(q for q in reqs if q["type"] == "PHOTO")

    oversized_b64 = base64.b64encode(b"x" * (6 * 1024 * 1024 + 256)).decode("ascii")
    r_big = client.post(
        f"/api/grievances/{gid}/info-requests/{photo_req['id']}/respond",
        headers=citizen_session["headers"],
        json={"action": "ANSWER", "photo_url": f"data:image/jpeg;base64,{oversized_b64}"},
    )
    assert r_big.status_code == 400

    small_png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode("ascii")
    r_ok_photo = client.post(
        f"/api/grievances/{gid}/info-requests/{photo_req['id']}/respond",
        headers=citizen_session["headers"],
        json={"action": "ANSWER", "photo_url": f"data:image/png;base64,{small_png_b64}"},
    )
    assert r_ok_photo.status_code == 200, r_ok_photo.text
    assert r_ok_photo.json()["info_request"]["status"] == "ANSWERED"

    # Assigned officer & admin see GPS and photo
    off_ticket = client.get(f"/api/grievances/{gid}", headers=dept_headers).json()
    assert abs(off_ticket["gps_latitude"] - 19.1555) < 1e-4
    assert off_ticket["photo_url"] is not None

    adm_tok = create_auth_session(db_session, AuthPrincipal(user_id="ENV-ADMIN", role="admin", name="Admin", username="adm_ir"))
    adm_ticket = client.get(f"/api/grievances/{gid}", headers={"Authorization": f"Bearer {adm_tok}"}).json()
    assert abs(adm_ticket["gps_latitude"] - 19.1555) < 1e-4
    assert adm_ticket["photo_url"] is not None

    # Privacy: community feed, receipt, developer view never expose photo/GPS
    feed = client.get("/api/grievances/community-feed", headers=citizen_session["headers"]).json()
    feed_row = next((t for t in feed if t["grievance_id"] == gid), None)
    if feed_row:
        assert feed_row["photo_url"] is None
        assert feed_row["gps_latitude"] is None
        assert feed_row["gps_longitude"] is None

    receipt = client.get(f"/api/complaints/{gid}/receipt", headers=citizen_session["headers"]).json()
    assert receipt["gps_latitude"] is None
    assert receipt["gps_longitude"] is None

    monkeypatch.setenv("DEV_USERNAME", "dev_ir_probe")
    monkeypatch.setenv("DEV_PASSWORD_HASH", hash_password("DevIr#123"))
    dev_tok = client.post("/api/auth/login", json={"identifier": "dev_ir_probe", "password": "DevIr#123"}).json()["token"]
    dev_ticket = client.get(f"/api/grievances/{gid}", headers={"Authorization": f"Bearer {dev_tok}"}).json()
    assert dev_ticket["photo_url"] is None
    assert dev_ticket["gps_latitude"] is None

    # Audit entries for officer request, citizen answers, and credibility recheck
    actions = [
        a.tool_action
        for a in db_session.query(AuditLog).filter(AuditLog.grievance_id == gid).all()
    ]
    assert "INFO_REQUEST_CREATED" in actions
    assert "INFO_REQUEST_ANSWERED" in actions
    assert "CREDIBILITY_RECHECK" in actions


def test_protected_ticket_blocks_gps_photo_and_decline_keeps_ticket_open(db_session, citizen_session):
    client = TestClient(main.app)
    r = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "तहसील अधिकारी प्रमाणपत्र के लिए रिश्वत मांग रहा है, मेरा फोन 9876543210 है।",
            "citizen_name": "Sunita Patil",
            "broad_location_taluka": "Mukhed",
        },
    )
    assert r.status_code == 201, r.text
    t = r.json()
    gid = t["grievance_id"]
    assert t["sensitive"] is True
    orig_priority = t["priority"]
    orig_status = t["status"]
    orig_sla = t["sla_due_date"]

    # AI never created GPS or PHOTO requests on protected ticket
    reqs = client.get(f"/api/grievances/{gid}/info-requests", headers=citizen_session["headers"]).json()
    assert all(q["type"] in ("LOCATION_TEXT", "DETAILS") for q in reqs)

    adm_tok = create_auth_session(db_session, AuthPrincipal(user_id="ENV-ADMIN", role="admin", name="Admin", username="adm_prot"))
    adm_headers = {"Authorization": f"Bearer {adm_tok}"}

    # Officer/Admin blocked from requesting GPS or PHOTO on protected ticket (403)
    assert client.post(
        f"/api/grievances/{gid}/info-requests",
        headers=adm_headers,
        json={"type": "GPS", "note": "Need GPS"},
    ).status_code == 403
    assert client.post(
        f"/api/grievances/{gid}/info-requests",
        headers=adm_headers,
        json={"type": "PHOTO", "note": "Need photo"},
    ).status_code == 403

    # Officer/Admin can request DETAILS on protected ticket
    r_det = client.post(
        f"/api/grievances/{gid}/info-requests",
        headers=adm_headers,
        json={"type": "DETAILS", "note": "Please share department office name only."},
    )
    assert r_det.status_code == 201, r_det.text
    det_req_id = r_det.json()["id"]

    # Citizen declines ("I can't provide this") -> DECLINED, ticket never closed/rejected, priority/SLA unchanged
    r_dec = client.post(
        f"/api/grievances/{gid}/info-requests/{det_req_id}/respond",
        headers=citizen_session["headers"],
        json={"action": "DECLINE"},
    )
    assert r_dec.status_code == 200, r_dec.text
    assert r_dec.json()["info_request"]["status"] == "DECLINED"
    assert r_dec.json()["ticket"]["status"] == orig_status
    assert r_dec.json()["ticket"]["priority"] == orig_priority
    assert r_dec.json()["ticket"]["sla_due_date"] == orig_sla

    dec_audit = db_session.query(AuditLog).filter(
        AuditLog.grievance_id == gid,
        AuditLog.tool_action == "INFO_REQUEST_DECLINED",
        AuditLog.actor == "CITIZEN",
    ).first()
    assert dec_audit is not None
