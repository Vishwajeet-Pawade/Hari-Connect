"""Tests for Item 1: Unstaffed department supervisor alerts, status_note, citizen notice, and 6h re-alerts."""

from datetime import datetime, timedelta
import uuid

from fastapi.testclient import TestClient

import main
from action_models import ActionNotificationLog
from agents.action_agent import ActionAgent
from auth import hash_password
from models import AuditLog, LiveGrievance, User


def _signup_citizen(client: TestClient, idx: int = 1):
    phone = f"93{idx % 10}4{int(uuid.uuid4().hex[:6], 16) % 900000 + 100000:06d}"
    res = client.post(
        "/api/auth/signup",
        json={"name": f"NoOfficer Citizen {idx}", "phone": phone, "password": "StrongPass#1"},
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}, res.json()["user"], phone


def test_no_officer_alerts_all_supervisors_sets_status_note_and_multilingual_citizen_message(db_session, monkeypatch):
    monkeypatch.setattr(main.intake_agent, "client", None)
    client = TestClient(main.app)

    # Ensure two supervisor/admin users exist and department D005 has 0 active officers
    db_session.query(User).filter(User.department_id == "D005", User.role == "officer").delete()
    sup1_uname = f"sup_one_{uuid.uuid4().hex[:4]}"
    sup2_uname = f"sup_two_{uuid.uuid4().hex[:4]}"
    pw = "SupPass#123"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db_session.add_all([
        User(
            user_id=f"USR-SUP-{uuid.uuid4().hex[:6].upper()}",
            role="supervisor",
            name="District Supervisor One",
            username=sup1_uname,
            password_hash=hash_password(pw),
            is_active=True,
            created_by="PYTEST",
            created_at=now_str,
        ),
        User(
            user_id=f"USR-SUP-{uuid.uuid4().hex[:6].upper()}",
            role="supervisor",
            name="District Supervisor Two",
            username=sup2_uname,
            password_hash=hash_password(pw),
            is_active=True,
            created_by="PYTEST",
            created_at=now_str,
        ),
    ])
    db_session.commit()

    cit_hdr, _, phone = _signup_citizen(client, 1)

    # File English complaint routed to D005 (streetlights C009 -> D005)
    res_en = client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "complaint_text": "Streetlights not working on Station Road in Nanded",
            "category_id": "C009",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
            "citizen_contact": phone,
        },
    )
    assert res_en.status_code == 201, res_en.text
    t_en = res_en.json()
    gid_en = t_en["grievance_id"]
    assert t_en["department_id"] == "D005"
    assert t_en["status_note"] and "No officer is currently assigned" in t_en["status_note"]

    # (a) Every active supervisor received IN_APP and EMAIL alert + AuditLog recorded
    sup_inapp = db_session.query(ActionNotificationLog).filter(
        ActionNotificationLog.grievance_id == gid_en,
        ActionNotificationLog.recipient_role == "SUPERVISOR",
        ActionNotificationLog.channel == "IN_APP",
    ).all()
    sup_email = db_session.query(ActionNotificationLog).filter(
        ActionNotificationLog.grievance_id == gid_en,
        ActionNotificationLog.recipient_role == "SUPERVISOR",
        ActionNotificationLog.channel == "EMAIL",
    ).all()
    assert {r.recipient_address for r in sup_inapp} >= {sup1_uname, sup2_uname}
    assert len(sup_email) >= 2

    sup1_login = client.post("/api/auth/login", json={"identifier": sup1_uname, "password": pw, "login_type": "other"})
    assert sup1_login.status_code == 200, sup1_login.text
    sup1_notifs = client.get("/api/notifications", headers={"Authorization": f"Bearer {sup1_login.json()['token']}"})
    assert sup1_notifs.status_code == 200
    assert any(
        n["grievance_id"] == gid_en and n["kind"] == "SUPERVISOR_ALERT"
        for n in sup1_notifs.json()["notifications"]
    )

    audit_alert = db_session.query(AuditLog).filter(
        AuditLog.grievance_id == gid_en,
        AuditLog.tool_action == "NO_OFFICER_SUPERVISOR_ALERT",
    ).first()
    assert audit_alert is not None

    # (c) Citizen automatic message in English exact wording (visible in ActionNotificationLog + /api/notifications)
    expected_en = (
        "Your complaint is registered. No officer is currently assigned to this department. "
        "It has been forwarded to the supervisor and will be assigned as soon as possible."
    )
    cit_logs_en = db_session.query(ActionNotificationLog).filter(
        ActionNotificationLog.grievance_id == gid_en,
        ActionNotificationLog.recipient_role == "CITIZEN",
        ActionNotificationLog.language == "en",
    ).all()
    assert any(expected_en in row.message_body for row in cit_logs_en)

    cit_inapp = client.get("/api/notifications", headers=cit_hdr)
    assert cit_inapp.status_code == 200
    assert any(expected_en in (n.get("message") or "") for n in cit_inapp.json()["notifications"])

    # Marathi & Hindi citizen messages (distinct talukas so repeat detector doesn't merge them)
    for lang, txt, taluka, loc, expected_sub in [
        ("mr", "मुखेड बस स्टँडजवळ पथदिवे बंद आहेत", "Mukhed", "Bus Stand", "अधिकारी नियुक्त नाही"),
        ("hi", "देगलूर मुख्य बाजार में स्ट्रीटलाइट बंद है", "Degloor", "Main Market", "कोई अधिकारी नियुक्त नहीं"),
    ]:
        r_lang = client.post(
            "/api/grievances",
            headers=cit_hdr,
            json={
                "complaint_text": txt,
                "category_id": "C009",
                "broad_location_taluka": taluka,
                "broad_location_locality": loc,
            },
        )
        assert r_lang.status_code == 201, r_lang.text
        gid_l = r_lang.json()["grievance_id"]
        logs_l = db_session.query(ActionNotificationLog).filter(
            ActionNotificationLog.grievance_id == gid_l,
            ActionNotificationLog.recipient_role == "CITIZEN",
            ActionNotificationLog.language == lang,
        ).all()
        assert any(expected_sub in row.message_body for row in logs_l)


def test_no_officer_alert_masks_sensitive_pii_and_never_fails_ticket_creation(db_session, monkeypatch):
    monkeypatch.setattr(main.intake_agent, "client", None)
    client = TestClient(main.app)
    cit_hdr, _, phone = _signup_citizen(client, 2)

    # Sensitive department D016 with 0 active officers
    db_session.query(User).filter(User.department_id == "D016", User.role == "officer").delete()
    db_session.commit()

    res_sens = client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "complaint_text": "Clerk Ramesh Patil demanded Rs 3000 bribe at Mukhed Tehsil office, call 9823012345.",
            "citizen_name": "Ramesh Patil",
            "citizen_contact": phone,
            "broad_location_taluka": "Mukhed",
            "broad_location_locality": "Secret Lane",
        },
    )
    assert res_sens.status_code == 201, res_sens.text
    s_data = res_sens.json()
    assert s_data["sensitive"] is True
    assert s_data["status_note"]

    sup_logs = db_session.query(ActionNotificationLog).filter(
        ActionNotificationLog.grievance_id == s_data["grievance_id"],
        ActionNotificationLog.recipient_role == "SUPERVISOR",
    ).all()
    assert len(sup_logs) >= 2
    for row in sup_logs:
        assert "Ramesh Patil" not in row.message_body
        assert "9823012345" not in row.message_body
        assert "Mukhed" not in row.message_body
        assert "Secret Lane" not in row.message_body
        assert "[REDACTED_TALUKA]" in row.message_body

    # Simulated failure inside no-officer handler must NEVER fail ticket creation
    monkeypatch.setattr(
        ActionAgent,
        "handle_no_active_officer_on_creation",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("Simulated notification failure")),
    )
    res_fail_safe = client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "complaint_text": "Streetlights broken near Cidco Nanded main chowk",
            "category_id": "C009",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "CIDCO",
        },
    )
    assert res_fail_safe.status_code == 201, res_fail_safe.text
    assert res_fail_safe.json().get("grievance_id")


def test_no_officer_realerts_every_6h_until_officer_assigned_and_skips_staffed_dept(db_session, monkeypatch):
    monkeypatch.setattr(main.intake_agent, "client", None)
    client = TestClient(main.app)
    cit_hdr, _, _ = _signup_citizen(client, 3)

    # Department D007 unstaffed -> creates initial no-officer alert
    db_session.query(User).filter(User.department_id == "D007", User.role == "officer").delete()
    db_session.commit()

    res = client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "complaint_text": "Gram panchayat office civic service pending in Mudkhed",
            "category_id": "C015",
            "broad_location_taluka": "Mudkhed",
            "broad_location_locality": "Village Centre",
        },
    )
    assert res.status_code == 201, res.text
    gid = res.json()["grievance_id"]
    assert res.json()["department_id"] == "D007"

    agent = ActionAgent()
    t0 = datetime.now()

    # Before 6h: must NOT re-alert
    before_6h = agent.realert_unassigned_department_tickets(db_session, now=t0 + timedelta(hours=3))
    assert gid not in before_6h["realerted_grievance_ids"]

    # After 6h: MUST re-alert
    after_6h = agent.realert_unassigned_department_tickets(db_session, now=t0 + timedelta(hours=6, minutes=5))
    assert gid in after_6h["realerted_grievance_ids"]
    realert_audit = db_session.query(AuditLog).filter(
        AuditLog.grievance_id == gid,
        AuditLog.tool_action == "NO_OFFICER_SUPERVISOR_REALERT",
    ).first()
    assert realert_audit is not None

    # Once an active officer exists for D007 -> no further re-alert and status_note clears
    db_session.add(
        User(
            user_id=f"USR-OFF-{uuid.uuid4().hex[:6].upper()}",
            role="officer",
            name="D007 Duty Officer",
            username=f"d007_off_{uuid.uuid4().hex[:4]}",
            department_id="D007",
            password_hash=hash_password("OffPass#123"),
            is_active=True,
            created_by="PYTEST",
            created_at=t0.strftime("%Y-%m-%d %H:%M:%S"),
        )
    )
    db_session.commit()

    after_12h = agent.realert_unassigned_department_tickets(db_session, now=t0 + timedelta(hours=12, minutes=10))
    assert gid not in after_12h["realerted_grievance_ids"]
    ticket_row = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()
    assert ticket_row.status_note is None

    # New ticket in now-staffed D007 must NOT trigger no-officer alert
    res_staffed = client.post(
        "/api/grievances",
        headers=cit_hdr,
        json={
            "complaint_text": "Gram panchayat record correction needed in Mudkhed",
            "category_id": "C015",
            "broad_location_taluka": "Mudkhed",
            "broad_location_locality": "Gram Panchayat",
        },
    )
    assert res_staffed.status_code == 201
    assert res_staffed.json()["status_note"] is None
    assert db_session.query(AuditLog).filter(
        AuditLog.grievance_id == res_staffed.json()["grievance_id"],
        AuditLog.tool_action == "NO_OFFICER_SUPERVISOR_ALERT",
    ).first() is None
