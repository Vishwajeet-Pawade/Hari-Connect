import pytest
from fastapi.testclient import TestClient

import main as app_main
from action_models import ActionNotificationLog


@pytest.fixture
def client():
    return TestClient(app_main.app)


def test_cluster_bulk_update_and_officer_notification(client, db_session, admin_headers):
    adm_headers = admin_headers

    off_res = client.post(
        "/api/admin/officers",
        json={
            "name": "Cluster Officer",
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

    c1 = client.post(
        "/api/auth/signup",
        json={"name": "Cluster Citizen 1", "phone": "9890012311", "password": "Password123"},
    )
    c2 = client.post(
        "/api/auth/signup",
        json={"name": "Cluster Citizen 2", "phone": "9890012312", "password": "Password123"},
    )
    h1 = {"Authorization": f"Bearer {c1.json()['token']}"}
    h2 = {"Authorization": f"Bearer {c2.json()['token']}"}

    t1 = client.post(
        "/api/grievances",
        json={
            "complaint_text": "Large pothole near Nanded Bus Stand main gate.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Bus Stand",
        },
        headers=h1,
    )
    t2 = client.post(
        "/api/grievances",
        json={
            "complaint_text": "Deep pothole outside Nanded Bus Stand entrance.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Bus Stand",
        },
        headers=h2,
    )
    assert t1.status_code == 201 and t2.status_code == 201
    gid1 = t1.json()["grievance_id"]
    gid2 = t2.json()["grievance_id"]
    group_id = f"INC-TEST-{gid1}"

    # Ensure both are linked to the same cluster
    client.post(f"/api/grievances/{gid1}/confirm-group", json={"incident_group_id": group_id}, headers=off_headers)
    client.post(f"/api/grievances/{gid2}/confirm-group", json={"incident_group_id": group_id}, headers=off_headers)

    # Officer notification includes cluster tag
    notifs = client.get("/api/notifications", headers=off_headers)
    assert notifs.status_code == 200
    titles = [n.get("title", "") for n in notifs.json().get("notifications", [])]
    assert any(group_id in title for title in titles)

    # Bulk update cluster -> Resolved
    bulk = client.post(
        f"/api/clusters/{group_id}/bulk-update",
        json={"status": "Resolved", "resolution_text": "Bus stand pothole resurfaced."},
        headers=off_headers,
    )
    assert bulk.status_code == 200, bulk.text
    body = bulk.json()
    assert body["updated_count"] == 2
    assert set(body["updated_ids"]) == {gid1, gid2}

    # Both citizens received individual notifications
    for gid in (gid1, gid2):
        n_rows = db_session.query(ActionNotificationLog).filter(ActionNotificationLog.grievance_id == gid).all()
        assert len(n_rows) >= 1
