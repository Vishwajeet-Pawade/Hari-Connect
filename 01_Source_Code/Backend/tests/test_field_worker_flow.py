import pytest
from fastapi.testclient import TestClient

import main as app_main


@pytest.fixture
def client():
    return TestClient(app_main.app)


def test_field_worker_creation_dispatch_photo_and_officer_notification(client, db_session):
    from auth import AuthPrincipal, create_auth_session
    adm_token = create_auth_session(
        db_session,
        AuthPrincipal(user_id="ENV-ADMIN", role="admin", name="Admin", username="admin"),
    )
    adm_headers = {"Authorization": f"Bearer {adm_token}"}

    # 1. Admin creates a field_worker directly
    fw_admin = client.post(
        "/api/admin/officers",
        json={
            "name": "Admin Field Worker",
            "role": "field_worker",
            "department_id": "D001",
            "temporary_password": "WorkerPass123",
            "force_password_change": False,
        },
        headers=adm_headers,
    )
    assert fw_admin.status_code == 201, fw_admin.text
    assert fw_admin.json()["role"] == "field_worker"

    # 2. Officer in D001 creates another field_worker in their own department
    off_res = client.post(
        "/api/admin/officers",
        json={
            "name": "D001 Officer",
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
    off_headers = {"Authorization": f"Bearer {off_login.json()['token']}"}

    fw_off = client.post(
        "/api/officer/field-workers",
        json={
            "name": "Officer Created Worker",
            "department_id": "D002",  # ignored for officer; forced to D001
            "temporary_password": "WorkerPass123",
            "force_password_change": False,
        },
        headers=off_headers,
    )
    assert fw_off.status_code == 201, fw_off.text
    assert fw_off.json()["role"] == "field_worker"
    assert fw_off.json()["department_id"] == "D001"
    fw_id = fw_off.json()["user_id"]

    # 3. Citizen files a D001 grievance and Officer dispatches it to the field worker
    cit = client.post(
        "/api/auth/signup",
        json={"name": "Field Flow Citizen", "phone": "9890055443", "password": "Password123"},
    )
    assert cit.status_code == 201, cit.text
    cit_headers = {"Authorization": f"Bearer {cit.json()['token']}"}

    t = client.post(
        "/api/grievances",
        json={
            "complaint_text": "Deep pothole near Station Road bus stop.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
        headers=cit_headers,
    )
    assert t.status_code == 201, t.text
    gid = t.json()["grievance_id"]

    disp = client.post(
        f"/api/grievances/{gid}/dispatch-worker",
        json={"field_worker_id": fw_id, "note": "Inspect and patch pothole"},
        headers=off_headers,
    )
    assert disp.status_code == 200, disp.text
    assert disp.json()["assigned_field_worker_id"] == fw_id
    assert disp.json()["status"] == "In Progress"

    # 4. Field worker logs in, updates profile, uploads site photo milestone
    fw_login = client.post(
        "/api/auth/login",
        json={"identifier": fw_off.json()["username"], "password": "WorkerPass123"},
    )
    assert fw_login.status_code == 200, fw_login.text
    fw_headers = {"Authorization": f"Bearer {fw_login.json()['token']}"}

    prof = client.patch(
        "/api/auth/profile",
        json={"name": "Rajesh Field Worker"},
        headers=fw_headers,
    )
    assert prof.status_code == 200, prof.text
    assert prof.json()["name"] == "Rajesh Field Worker"

    tl = client.post(
        f"/api/grievances/{gid}/timeline",
        json={
            "new_status": "Proposed Resolved",
            "stage_name": "Work Completed",
            "description": "Pothole filled and compacted.",
            "supporting_photo_url": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
            "updated_by": "Rajesh Field Worker",
            "updated_by_role": "FIELD_WORKER",
            "is_public": True,
        },
        headers=fw_headers,
    )
    assert tl.status_code in (200, 201), tl.text

    # 5. Connected Officer receives FIELD_WORKER_UPDATE notification
    notifs = client.get("/api/notifications", headers=off_headers)
    assert notifs.status_code == 200, notifs.text
    fw_notifs = [
        n for n in notifs.json().get("notifications", [])
        if n.get("kind") == "FIELD_WORKER_UPDATE" and n.get("grievance_id") == gid
    ]
    assert len(fw_notifs) >= 1
    assert "site photo" in fw_notifs[0]["title"].lower()
