import pytest
from fastapi.testclient import TestClient

import main as app_main


@pytest.fixture
def client():
    return TestClient(app_main.app)


def test_citizen_update_profile_and_change_password(client):
    signup = client.post(
        "/api/auth/signup",
        json={
            "name": "Asha Patil",
            "phone": "9890011223",
            "password": "Password123",
        },
    )
    assert signup.status_code == 201, signup.text
    token = signup.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Update name and phone
    upd = client.patch(
        "/api/auth/profile",
        json={"name": "Asha Deshmukh", "phone": "9890011224"},
        headers=headers,
    )
    assert upd.status_code == 200, upd.text
    body = upd.json()
    assert body["name"] == "Asha Deshmukh"
    assert body["phone"] == "9890011224"
    assert body["username"] == "9890011224"

    # /api/auth/me reflects updated session
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["name"] == "Asha Deshmukh"
    assert me.json()["phone"] == "9890011224"

    # Change password works
    pw = client.post(
        "/api/auth/change-password",
        json={"current_password": "Password123", "new_password": "NewPassword123"},
        headers=headers,
    )
    assert pw.status_code == 200, pw.text

    # Login with new phone + new password works
    login = client.post(
        "/api/auth/login",
        json={"identifier": "9890011224", "password": "NewPassword123"},
    )
    assert login.status_code == 200, login.text


def test_guest_cannot_update_profile(client):
    g = client.post("/api/auth/guest")
    assert g.status_code == 200
    token = g.json()["token"]
    res = client.patch(
        "/api/auth/profile",
        json={"name": "Guest Hack"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 403
