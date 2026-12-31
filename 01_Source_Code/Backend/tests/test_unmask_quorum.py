import pytest
from fastapi.testclient import TestClient

import main as app_main


@pytest.fixture
def client():
    return TestClient(app_main.app)


def test_unmask_quorum_requires_majority_and_legal_conditions(client, db_session, admin_headers):
    adm_headers = admin_headers

    # Create All-Dept Supervisor, Dept Supervisor, and Officer
    all_sup = client.post(
        "/api/admin/officers",
        json={"name": "Quorum All-Sup", "role": "supervisor", "department_id": "__ALL__", "temporary_password": "SupPass123", "force_password_change": False},
        headers=adm_headers,
    )
    assert all_sup.status_code == 201
    all_sup_hdrs = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'identifier': all_sup.json()['username'], 'password': 'SupPass123'}).json()['token']}"}

    dept_sup = client.post(
        "/api/admin/officers",
        json={"name": "Quorum Dept-Sup", "role": "supervisor", "department_id": "D016", "temporary_password": "SupPass123", "force_password_change": False},
        headers=adm_headers,
    )
    assert dept_sup.status_code == 201
    dept_sup_hdrs = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'identifier': dept_sup.json()['username'], 'password': 'SupPass123'}).json()['token']}"}

    off_d16 = client.post(
        "/api/admin/officers",
        json={"name": "Quorum Officer", "role": "officer", "department_id": "D016", "temporary_password": "OffPass123", "force_password_change": False},
        headers=adm_headers,
    )
    assert off_d16.status_code == 201
    off_hdrs = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'identifier': off_d16.json()['username'], 'password': 'OffPass123'}).json()['token']}"}

    # Citizen files a sensitive bribery complaint anonymously
    c_res = client.post(
        "/api/auth/signup",
        json={"name": "Whistleblower Suresh", "phone": "9890055511", "password": "Password123"},
    )
    assert c_res.status_code == 201
    cit_hdrs = {"Authorization": f"Bearer {c_res.json()['token']}"}

    g_res = client.post(
        "/api/grievances",
        json={
            "complaint_text": "Inspector demanded Rs 3000 bribe at Nanded office.",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
            "identity_hiding": True,
        },
        headers=cit_hdrs,
    )
    assert g_res.status_code == 201
    gid = g_res.json()["grievance_id"]

    # 1. Officer & Dept Supervisor are blocked (403)
    assert client.get(f"/api/grievances/{gid}/unmask-quorum", headers=off_hdrs).status_code == 403
    assert client.get(f"/api/grievances/{gid}/unmask-quorum", headers=dept_sup_hdrs).status_code == 403

    # 2. Missing / invalid legal conditions -> 400
    bad_basis = client.post(
        f"/api/grievances/{gid}/unmask-vote",
        json={"vote": "APPROVE", "legal_basis": "CURIOSITY", "case_reference": "VIG-01", "justification": "Valid length justification text."},
        headers=adm_headers,
    )
    assert bad_basis.status_code == 400

    short_just = client.post(
        f"/api/grievances/{gid}/unmask-vote",
        json={"vote": "APPROVE", "legal_basis": "VIGILANCE_INQUIRY", "case_reference": "VIG-01", "justification": "Too short"},
        headers=adm_headers,
    )
    assert short_just.status_code == 400

    # 3. First vote (All-Dept Supervisor) -> still masked (1/2)
    v1 = client.post(
        f"/api/grievances/{gid}/unmask-vote",
        json={
            "vote": "APPROVE",
            "legal_basis": "VIGILANCE_INQUIRY",
            "case_reference": "VIG-2026-099",
            "justification": "Formal anti-corruption inquiry requires complainant statement.",
        },
        headers=all_sup_hdrs,
    )
    assert v1.status_code == 200, v1.text
    assert v1.json()["unmasked"] is False
    assert client.get(f"/api/grievances/{gid}", headers=adm_headers).json()["citizen_name"] == "[ANONYMOUS_CITIZEN]"

    # 4. Second vote (Admin) -> majority reached -> unmasked for Admin/All-Sup, still masked for Officer
    v2 = client.post(
        f"/api/grievances/{gid}/unmask-vote",
        json={
            "vote": "APPROVE",
            "legal_basis": "COURT_ORDER",
            "case_reference": "ORD-2026-12",
            "justification": "Magistrate directive for formal inquiry verification.",
        },
        headers=adm_headers,
    )
    assert v2.status_code == 200, v2.text
    assert v2.json()["unmasked"] is True
    assert v2.json()["revealed_citizen_name"] == "Whistleblower Suresh"
    assert v2.json()["revealed_citizen_contact"] == "9890055511"

    assert client.get(f"/api/grievances/{gid}", headers=adm_headers).json()["citizen_name"] == "Whistleblower Suresh"
    assert client.get(f"/api/grievances/{gid}", headers=off_hdrs).json()["citizen_name"] == "[ANONYMOUS_CITIZEN]"
