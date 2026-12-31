from datetime import datetime, timedelta
import pytest
from fastapi.testclient import TestClient

import main as app_main
from action_models import ActionNotificationLog
from models import LiveGrievance


@pytest.fixture
def client():
    return TestClient(app_main.app)


def test_sla_extension_email_push_and_department_name(client, db_session, admin_headers):
    adm_headers = admin_headers

    off_res = client.post(
        "/api/admin/officers",
        json={
            "name": "Steel Extension Officer",
            "role": "officer",
            "department_id": "D001",
            "temporary_password": "OfficerPass123",
            "force_password_change": False,
        },
        headers=adm_headers,
    )
    assert off_res.status_code == 201, off_res.text

    off_login = client.post(
        "/api/auth/login",
        json={"identifier": off_res.json()["username"], "password": "OfficerPass123"},
    )
    assert off_login.status_code == 200, off_login.text
    off_user = off_login.json()["user"]
    assert off_user["department_id"] == "D001"
    assert off_user["department_name"], "department_name should be populated for officers"
    off_headers = {"Authorization": f"Bearer {off_login.json()['token']}"}

    me_res = client.get("/api/auth/me", headers=off_headers)
    assert me_res.status_code == 200
    assert me_res.json()["department_name"] == off_user["department_name"]

    # Citizen 1 with optional email + FCM push token
    c1 = client.post(
        "/api/auth/signup",
        json={
            "name": "Concerned Citizen",
            "phone": "9890098761",
            "email": "concerned@example.com",
            "password": "Password123",
        },
    )
    assert c1.status_code == 201, c1.text
    c1_id = c1.json()["user"]["user_id"]
    assert c1.json()["user"]["email"] == "concerned@example.com"
    h1 = {"Authorization": f"Bearer {c1.json()['token']}"}

    tok_res = client.post(
        "/api/auth/push-token",
        json={"fcm_token": "fcm-test-token-123456"},
        headers=h1,
    )
    assert tok_res.status_code == 200, tok_res.text

    prof_res = client.patch(
        "/api/auth/profile",
        json={"email": "updated.citizen@example.com"},
        headers=h1,
    )
    assert prof_res.status_code == 200, prof_res.text
    assert prof_res.json()["email"] == "updated.citizen@example.com"

    # Citizen 2 without email (unrelated citizen)
    c2 = client.post(
        "/api/auth/signup",
        json={"name": "Unrelated Citizen", "phone": "9890098762", "password": "Password123"},
    )
    assert c2.status_code == 201, c2.text
    c2_id = c2.json()["user"]["user_id"]
    assert c2.json()["user"]["email"] is None
    h2 = {"Authorization": f"Bearer {c2.json()['token']}"}

    t1 = client.post(
        "/api/grievances",
        json={
            "complaint_text": "Damaged iron culvert slab near Vazirabad road needs replacement.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
        },
        headers=h1,
    )
    assert t1.status_code == 201, t1.text
    g1_id = t1.json()["grievance_id"]

    t2 = client.post(
        "/api/grievances",
        json={
            "complaint_text": "Small pothole near Taroda Naka.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Taroda Naka",
        },
        headers=h2,
    )
    assert t2.status_code == 201, t2.text
    g2_id = t2.json()["grievance_id"]

    g1_before = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == g1_id).first()
    orig_due = g1_before.sla_due_date

    proposed_dt = (datetime.utcnow() + timedelta(days=10)).strftime("%Y-%m-%d")
    ext_req = client.post(
        f"/api/grievances/{g1_id}/sla-extension",
        json={
            "proposed_due_date": proposed_dt,
            "reason": "Unavailability of structural steel plates from supplier.",
        },
        headers=off_headers,
    )
    assert ext_req.status_code == 200, ext_req.text
    req_id = ext_req.json()["id"]
    assert ext_req.json()["status"] == "PENDING"

    pending_list = client.get("/api/sla-extensions?status=PENDING", headers=adm_headers)
    assert pending_list.status_code == 200
    assert any(r["id"] == req_id for r in pending_list.json())

    decide_res = client.post(
        f"/api/sla-extensions/{req_id}/decision",
        json={"decision": "APPROVED", "note": "Approved due to steel shortage."},
        headers=adm_headers,
    )
    assert decide_res.status_code == 200, decide_res.text
    assert decide_res.json()["status"] == "APPROVED"

    db_session.expire_all()
    g1_after = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == g1_id).first()
    assert g1_after.original_sla_due_date == orig_due
    assert str(g1_after.sla_due_date).startswith(proposed_dt)

    # Verify ONLY the concerned citizen (c1_id / g1_id) received the SLA extension notifications
    c1_logs = (
        db_session.query(ActionNotificationLog)
        .filter(ActionNotificationLog.grievance_id == g1_id)
        .all()
    )
    channels = {
        row.channel
        for row in c1_logs
        if "SLA" in (row.message_body or "") or "deadline" in (row.message_body or "").lower() or "SLA" in (row.subject or "")
    }
    assert "IN_APP" in channels
    assert "EMAIL" in channels
    assert "PUSH" in channels

    c2_ext_logs = (
        db_session.query(ActionNotificationLog)
        .filter(
            ActionNotificationLog.grievance_id == g2_id,
            ActionNotificationLog.recipient_address == c2_id,
        )
        .all()
    )
    assert not any("deadline" in (row.message_body or "").lower() for row in c2_ext_logs)
