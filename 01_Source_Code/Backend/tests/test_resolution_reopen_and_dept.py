import pytest
from fastapi.testclient import TestClient

import main as app_main


@pytest.fixture
def client():
    return TestClient(app_main.app)


def test_direct_resolve_citizen_reopen_escalate_and_custom_department(client, db_session):
    from auth import AuthPrincipal, create_auth_session
    # 1. Citizen files a ticket
    cit = client.post(
        "/api/auth/signup",
        json={"name": "Ramesh Shinde", "phone": "9890099887", "password": "Password123"},
    )
    assert cit.status_code == 201, cit.text
    cit_headers = {"Authorization": f"Bearer {cit.json()['token']}"}

    created = client.post(
        "/api/grievances",
        json={
            "complaint_text": "Main road streetlight is completely broken near Shivaji Chowk.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Shivaji Chowk",
            "priority": "MEDIUM",
        },
        headers=cit_headers,
    )
    assert created.status_code == 201, created.text
    gid = created.json()["grievance_id"]
    dept_id = created.json()["department_id"]

    # 2. Officer resolves directly -> status is "Resolved" (no confirmation prompt)
    adm_token = create_auth_session(
        db_session,
        AuthPrincipal(user_id="ENV-ADMIN", role="admin", name="Admin", username="admin"),
    )
    adm_headers = {"Authorization": f"Bearer {adm_token}"}

    off_res = client.post(
        "/api/admin/officers",
        json={
            "name": "Test Dept Officer",
            "department_id": dept_id,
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

    resolved = client.patch(
        f"/api/grievances/{gid}/status",
        json={"status": "Resolved", "actor": "HUMAN_OFFICER", "resolution_text": "Pole repaired."},
        headers=off_headers,
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "Resolved"

    # 3. Citizen reopens & escalates the Resolved case
    reopened = client.patch(
        f"/api/grievances/{gid}/status",
        json={"status": "Reopened", "actor": "CITIZEN", "dispute_reason": "Light still flickers off at night."},
        headers=cit_headers,
    )
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["status"] == "Reopened - Dispute Under Review"
    assert reopened.json()["priority"] in ("HIGH", "CRITICAL")
    assert reopened.json()["dispute_count"] >= 1

    # 4. Admin creates an officer with custom department_name
    custom_off = client.post(
        "/api/admin/officers",
        json={
            "name": "Custom Dept Officer",
            "department_id": "__CUSTOM__",
            "department_name": "Disaster Response Unit",
            "temporary_password": "OfficerPass123",
            "force_password_change": False,
        },
        headers=adm_headers,
    )
    assert custom_off.status_code == 201, custom_off.text
    assert custom_off.json()["department_id"].startswith("D")
