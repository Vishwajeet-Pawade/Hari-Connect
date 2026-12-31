import uuid
from fastapi.testclient import TestClient

import main
from auth import AuthPrincipal, create_auth_session
from models import AuditLog, LiveGrievance


def _role_headers(db_session, role: str, department_id: str | None = None):
    uid = f"USR-{role.upper()}-{uuid.uuid4().hex[:6]}"
    token = create_auth_session(
        db_session,
        AuthPrincipal(
            user_id=uid,
            role=role,
            name=f"Test {role.title()}",
            username=f"{role}_{uid.lower()}",
            department_id=department_id,
        ),
    )
    return {"Authorization": f"Bearer {token}"}


def test_supervisor_weekly_all_and_audit_log_exports_scoping_and_formats(
    db_session, officer_headers, citizen_session
):
    """
    Item 12:
    - Supervisor & Admin can download /api/reports/weekly/all (PDF) and
      /api/audit-logs/export (CSV & PDF) across all departments.
    - Officer on /api/reports/weekly/all gets 403; on /api/audit-logs/export
      officer gets strictly their own department's logs (or 403 if deptless).
    - Citizen, field_worker, and developer get 403 on audit log export.
    - Formula injection & protected PII in audit export are neutralized.
    """
    client = TestClient(main.app)
    sup_hdrs = _role_headers(db_session, "supervisor")
    adm_hdrs = _role_headers(db_session, "admin")
    fw_hdrs = _role_headers(db_session, "field_worker", department_id="D001")
    dev_hdrs = _role_headers(db_session, "developer")
    deptless_off_hdrs = _role_headers(db_session, "officer", department_id=None)

    # 1. Seed a D001 ticket, a D002 ticket, and a sensitive protected ticket + audit entries
    t1 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Open pothole hazard on Main Station Road Nanded.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert t1.status_code == 201, t1.text
    gid_d001 = t1.json()["grievance_id"]

    t2 = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Major water pipe leakage near Vazirabad Chowk Nanded.",
            "category_id": "C003",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
        },
    )
    assert t2.status_code == 201, t2.text
    gid_d002 = t2.json()["grievance_id"]

    # Insert an explicit formula-injection & protected phone entry in AuditLog
    g_sens = LiveGrievance(
        grievance_id=f"GRV-SENS-{uuid.uuid4().hex[:6]}",
        citizen_name="Secret Reporter",
        citizen_contact="9823009988",
        complaint_text="Corrupt demand for bribe money",
        category="Corruption & Bribery",
        category_id="C011",
        department_id="D016",
        priority="HIGH",
        sla_days=3,
        sla_due_date="2026-12-30",
        status="Pending Review",
        submission_date="2026-12-27 10:00:00",
        sensitive=True,
        identity_hiding=True,
    )
    db_session.add(g_sens)
    db_session.add(
        AuditLog(
            actor="AI_SYSTEM",
            grievance_id=gid_d001,
            tool_action="TEST_D001_CSV",
            policy_rule="TEST_RULE",
            reasoning="=SUM(1,2) formula check for D001 export",
            confidence=0.9,
            timestamp="2026-12-27 10:01:00",
        )
    )
    db_session.add(
        AuditLog(
            actor="AI_SYSTEM",
            grievance_id=g_sens.grievance_id,
            tool_action="TEST_SENS_MASK",
            policy_rule="SENSITIVE_HOLD",
            reasoning="Protected phone 9823009988 contacted office",
            confidence=0.9,
            timestamp="2026-12-27 10:02:00",
        )
    )
    db_session.commit()

    # 2. Weekly all-department report: supervisor & admin allowed; officer/citizen/field_worker forbidden
    for hdrs in (sup_hdrs, adm_hdrs):
        r_wk = client.get("/api/reports/weekly/all", headers=hdrs)
        assert r_wk.status_code == 200
        assert r_wk.headers["content-type"].startswith("application/pdf")
        assert r_wk.content.startswith(b"%PDF")

    for hdrs in (officer_headers, citizen_session["headers"], fw_hdrs):
        assert client.get("/api/reports/weekly/all", headers=hdrs).status_code == 403

    # 3. Audit log export RBAC & scoping
    for hdrs in (citizen_session["headers"], fw_hdrs, dev_hdrs, deptless_off_hdrs):
        assert client.get("/api/audit-logs/export?format=csv", headers=hdrs).status_code == 403

    # Invalid format returns 400
    assert client.get("/api/audit-logs/export?format=xml", headers=sup_hdrs).status_code == 400

    # Supervisor exports CSV across all departments + neutralizes formulas + masks sensitive PII
    r_sup_csv = client.get("/api/audit-logs/export?format=csv", headers=sup_hdrs)
    assert r_sup_csv.status_code == 200
    assert r_sup_csv.headers["content-type"].startswith("text/csv")
    csv_text = r_sup_csv.text
    assert gid_d001 in csv_text
    assert gid_d002 in csv_text
    assert "'=SUM(1,2)" in csv_text
    assert "9823009988" not in csv_text

    # Admin exports PDF cleanly
    r_adm_pdf = client.get("/api/audit-logs/export?format=pdf", headers=adm_hdrs)
    assert r_adm_pdf.status_code == 200
    assert r_adm_pdf.headers["content-type"].startswith("application/pdf")
    assert r_adm_pdf.content.startswith(b"%PDF")

    # D001 officer only exports their own D001 audit rows, never D002 or sensitive D016
    off_uid = client.get("/api/auth/me", headers=officer_headers).json()["user_id"]
    g_d001_row = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid_d001).first()
    g_d001_row.assigned_officer_id = off_uid
    db_session.commit()

    r_off_csv = client.get("/api/audit-logs/export?format=csv", headers=officer_headers)
    assert r_off_csv.status_code == 200
    assert gid_d001 in r_off_csv.text
    assert gid_d002 not in r_off_csv.text
    assert g_sens.grievance_id not in r_off_csv.text
