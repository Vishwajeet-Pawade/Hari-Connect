import pytest
from fastapi.testclient import TestClient

import main as app_main


@pytest.fixture
def client():
    return TestClient(app_main.app)


def test_departmental_vs_all_dept_supervisor_and_officer_password_change(client, db_session, admin_headers):
    adm_headers = admin_headers

    # 1. Admin creates Departmental Supervisor (D001) and All-Department Supervisor
    dept_sup_res = client.post(
        "/api/admin/officers",
        json={
            "name": "PWD Dept Supervisor",
            "role": "supervisor",
            "department_id": "D001",
            "temporary_password": "SupPass123",
            "force_password_change": False,
        },
        headers=adm_headers,
    )
    assert dept_sup_res.status_code == 201, dept_sup_res.text
    assert dept_sup_res.json()["role"] == "supervisor"
    assert dept_sup_res.json()["department_id"] == "D001"

    all_sup_res = client.post(
        "/api/admin/officers",
        json={
            "name": "District All-Dept Supervisor",
            "role": "supervisor",
            "department_id": "__ALL__",
            "temporary_password": "SupPass123",
            "force_password_change": False,
        },
        headers=adm_headers,
    )
    assert all_sup_res.status_code == 201, all_sup_res.text
    assert all_sup_res.json()["role"] == "supervisor"
    assert all_sup_res.json()["department_id"] is None

    dept_sup_login = client.post(
        "/api/auth/login",
        json={"identifier": dept_sup_res.json()["username"], "password": "SupPass123"},
    )
    assert dept_sup_login.status_code == 200
    dept_sup_headers = {"Authorization": f"Bearer {dept_sup_login.json()['token']}"}

    all_sup_login = client.post(
        "/api/auth/login",
        json={"identifier": all_sup_res.json()["username"], "password": "SupPass123"},
    )
    assert all_sup_login.status_code == 200
    all_sup_headers = {"Authorization": f"Bearer {all_sup_login.json()['token']}"}

    # 2. Departmental Supervisor can create Officer & Field Worker in D001, blocked for D002
    off_d1 = client.post(
        "/api/admin/officers",
        json={
            "name": "D001 Officer By Sup",
            "role": "officer",
            "department_id": "D001",
            "temporary_password": "OfficerPass123",
            "force_password_change": False,
        },
        headers=dept_sup_headers,
    )
    assert off_d1.status_code == 201, off_d1.text

    fw_d1 = client.post(
        "/api/admin/officers",
        json={
            "name": "D001 Worker By Sup",
            "role": "field_worker",
            "department_id": "D001",
            "temporary_password": "WorkerPass123",
            "force_password_change": False,
        },
        headers=dept_sup_headers,
    )
    assert fw_d1.status_code == 201, fw_d1.text

    off_d2_blocked = client.post(
        "/api/admin/officers",
        json={
            "name": "D002 Officer Blocked",
            "role": "officer",
            "department_id": "D002",
            "temporary_password": "OfficerPass123",
            "force_password_change": False,
        },
        headers=dept_sup_headers,
    )
    assert off_d2_blocked.status_code == 403

    # 3. All-Department Supervisor can create Officer & Field Worker in any dept, but cannot create another supervisor
    fw_d2_ok = client.post(
        "/api/admin/officers",
        json={
            "name": "D002 Worker By All-Sup",
            "role": "field_worker",
            "department_id": "D002",
            "temporary_password": "WorkerPass123",
            "force_password_change": False,
        },
        headers=all_sup_headers,
    )
    assert fw_d2_ok.status_code == 201, fw_d2_ok.text

    sup_by_sup_blocked = client.post(
        "/api/admin/officers",
        json={
            "name": "Unauthorized Sup",
            "role": "supervisor",
            "department_id": "D002",
            "temporary_password": "SupPass123",
        },
        headers=all_sup_headers,
    )
    assert sup_by_sup_blocked.status_code == 403

    # Departmental Supervisor's officer list only contains D001 staff (never D002)
    dept_sup_list = client.get("/api/admin/officers", headers=dept_sup_headers)
    assert dept_sup_list.status_code == 200
    assert all(row["department_id"] == "D001" for row in dept_sup_list.json())

    # 4. Citizen files a D001 and a D002 ticket; verify departmental supervisor isolation
    c1 = client.post(
        "/api/auth/signup",
        json={"name": "Sup Scope Citizen", "phone": "9890077711", "password": "Password123"},
    )
    assert c1.status_code == 201
    ch = {"Authorization": f"Bearer {c1.json()['token']}"}

    t_d1 = client.post(
        "/api/grievances",
        json={
            "complaint_text": "Broken road divider near Station Road.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
        headers=ch,
    )
    assert t_d1.status_code == 201
    g1_id = t_d1.json()["grievance_id"]

    t_d2 = client.post(
        "/api/grievances",
        json={
            "complaint_text": "No drinking water supply in Cidco Nanded.",
            "category_id": "C004",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Cidco",
        },
        headers=ch,
    )
    assert t_d2.status_code == 201
    assert t_d2.json()["department_id"] != "D001"
    g2_id = t_d2.json()["grievance_id"]

    assert client.get(f"/api/grievances/{g1_id}", headers=dept_sup_headers).status_code == 200
    assert client.get(f"/api/grievances/{g2_id}", headers=dept_sup_headers).status_code == 403
    assert client.get(f"/api/grievances/{g1_id}", headers=all_sup_headers).status_code == 200
    assert client.get(f"/api/grievances/{g2_id}", headers=all_sup_headers).status_code == 200

    # 5. Officer self-service password change later on
    off_uname = off_d1.json()["username"]
    off_login = client.post("/api/auth/login", json={"identifier": off_uname, "password": "OfficerPass123"})
    assert off_login.status_code == 200
    off_headers = {"Authorization": f"Bearer {off_login.json()['token']}"}

    pw_change = client.post(
        "/api/auth/change-password",
        json={"current_password": "OfficerPass123", "new_password": "NewOfficerPass456"},
        headers=off_headers,
    )
    assert pw_change.status_code == 200, pw_change.text

    new_login = client.post("/api/auth/login", json={"identifier": off_uname, "password": "NewOfficerPass456"})
    assert new_login.status_code == 200
