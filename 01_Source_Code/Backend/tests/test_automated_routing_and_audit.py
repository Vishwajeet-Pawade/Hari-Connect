import pytest
from fastapi.testclient import TestClient

import main as app_main


@pytest.fixture
def client():
    return TestClient(app_main.app)


def test_least_loaded_round_robin_routing_and_reassignment_audit(client, db_session):
    from auth import AuthPrincipal, create_auth_session
    from models import Department, User
    adm_token = create_auth_session(
        db_session,
        AuthPrincipal(user_id="ENV-ADMIN", role="admin", name="Admin", username="admin"),
    )
    adm_headers = {"Authorization": f"Bearer {adm_token}"}

    # Create a brand new department so no pre-existing demo officers interfere
    off1_res = client.post(
        "/api/admin/officers",
        json={
            "name": "Alpha Officer",
            "department_id": "D991",
            "temporary_password": "OfficerPass123",
            "force_password_change": False,
        },
        headers=adm_headers,
    )
    if off1_res.status_code == 404:
        if not db_session.query(Department).filter(Department.department_id == "D991").first():
            db_session.add(Department(
                department_id="D991",
                department_name="Smart Routing Test Dept",
                service_scope="Test",
                jurisdiction_type="District",
                is_real_contact=False,
            ))
            db_session.commit()
        off1_res = client.post(
            "/api/admin/officers",
            json={
                "name": "Alpha Officer",
                "department_id": "D991",
                "temporary_password": "OfficerPass123",
                "force_password_change": False,
            },
            headers=adm_headers,
        )
    assert off1_res.status_code == 201, off1_res.text
    dept_id = off1_res.json()["department_id"]
    off1_id = off1_res.json()["user_id"]

    off2_res = client.post(
        "/api/admin/officers",
        json={
            "name": "Beta Officer",
            "department_id": dept_id,
            "temporary_password": "OfficerPass123",
            "force_password_change": False,
        },
        headers=adm_headers,
    )
    assert off2_res.status_code == 201, off2_res.text
    off2_id = off2_res.json()["user_id"]

    # Create a category mapped to this custom dept or assign 2 tickets to dept_id
    cit = client.post(
        "/api/auth/signup",
        json={"name": "Routing Citizen", "phone": "9890077665", "password": "Password123"},
    )
    assert cit.status_code == 201, cit.text
    cit_headers = {"Authorization": f"Bearer {cit.json()['token']}"}

    t1 = client.post(
        "/api/grievances",
        json={
            "complaint_text": "Street drain blocked near main market lane 1.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Market Lane 1",
        },
        headers=cit_headers,
    )
    assert t1.status_code == 201, t1.text
    gid1 = t1.json()["grievance_id"]

    # Reassign t1 into our 2-officer test department -> should pick Alpha or Beta (0 load)
    r1 = client.patch(
        f"/api/grievances/{gid1}/assign",
        json={"department_id": dept_id, "officer_notes": "Routing to test dept"},
        headers=adm_headers,
    )
    assert r1.status_code == 200, r1.text
    first_off_id = r1.json()["assigned_officer_id"]
    assert first_off_id in (off1_id, off2_id)

    # Second ticket reassigned to same dept -> should pick the OTHER officer (load 0 vs 1)
    t2 = client.post(
        "/api/grievances",
        json={
            "complaint_text": "Water pipe leak near bus stand gate 2.",
            "category_id": "C002",
            "broad_location_taluka": "Biloli",
            "broad_location_locality": "Bus Stand",
        },
        headers=cit_headers,
    )
    assert t2.status_code == 201, t2.text
    gid2 = t2.json()["grievance_id"]

    r2 = client.patch(
        f"/api/grievances/{gid2}/assign",
        json={"department_id": dept_id, "officer_notes": "Routing 2nd ticket"},
        headers=adm_headers,
    )
    assert r2.status_code == 200, r2.text
    second_off_id = r2.json()["assigned_officer_id"]
    assert second_off_id in (off1_id, off2_id)
    assert second_off_id != first_off_id

    # Now log in as the first officer and reassign gid1 within the same dept
    first_uname = off1_res.json()["username"] if first_off_id == off1_id else off2_res.json()["username"]
    off_login = client.post(
        "/api/auth/login",
        json={"identifier": first_uname, "password": "OfficerPass123"},
    )
    assert off_login.status_code == 200, off_login.text
    off_headers = {"Authorization": f"Bearer {off_login.json()['token']}"}

    re_res = client.patch(
        f"/api/grievances/{gid1}/assign",
        json={"department_id": dept_id, "officer_notes": "Passing to colleague"},
        headers=off_headers,
    )
    assert re_res.status_code == 200, re_res.text
    assert re_res.json()["assigned_officer_id"] == second_off_id
    assert re_res.json()["reassignment_count"] >= 2

    # Verify audit log recorded OFFICER_REASSIGNED_CASE for tracking lazy/bouncing workers
    logs = client.get(f"/api/audit-logs?grievance_id={gid1}", headers=adm_headers)
    assert logs.status_code == 200, logs.text
    actions = [l["tool_action"] for l in logs.json()]
    assert "OFFICER_REASSIGNED_CASE" in actions
