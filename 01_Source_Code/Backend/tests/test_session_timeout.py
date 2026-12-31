from datetime import datetime, timedelta
import pytest
from fastapi.testclient import TestClient

import main as app_main
from models import AuthSession
from auth import _hash_token


@pytest.fixture
def client():
    return TestClient(app_main.app)


def test_session_defaults_to_30_minutes_and_expires_after_idle(client, db_session):
    cit = client.post(
        "/api/auth/signup",
        json={"name": "Session Test User", "phone": "9890044332", "password": "Password123"},
    )
    assert cit.status_code == 201, cit.text
    token = cit.json()["token"]

    sess = db_session.query(AuthSession).filter(AuthSession.token_hash == _hash_token(token)).first()
    assert sess is not None
    created_dt = datetime.strptime(sess.created_at, "%Y-%m-%d %H:%M:%S")
    exp_dt = datetime.strptime(sess.expires_at, "%Y-%m-%d %H:%M:%S")
    diff_min = (exp_dt - created_dt).total_seconds() / 60.0
    assert 29.0 <= diff_min <= 31.0

    # Simulate 31 minutes of inactivity
    sess.expires_at = (datetime.now() - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S")
    db_session.commit()

    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401
