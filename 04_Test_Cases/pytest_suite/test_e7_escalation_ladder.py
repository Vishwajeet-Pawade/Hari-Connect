import secrets
import uuid
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import main
from action_models import ActionNotificationLog
from auth import AuthPrincipal, create_auth_session, hash_password
from escalation_models import EscalationHistory
from models import AuditLog, LiveGrievance, User
from policy_engine import activate_policy_version


def _role_headers(db_session, role: str, department_id: str | None = None):
    uid = f"USR-E7-{role.upper()}-{uuid.uuid4().hex[:6]}"
    uname = f"e7_{role}_{uid.lower()}"
    if role in ("officer", "field_worker", "supervisor", "senior"):
        db_session.add(
            User(
                user_id=uid,
                role=role,
                name=f"E7 {role.title()}",
                username=uname,
                department_id=department_id,
                password_hash=hash_password(secrets.token_urlsafe(12)),
                is_active=True,
                created_by="PYTEST",
                created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )
        )
        db_session.commit()
    token = create_auth_session(
        db_session,
        AuthPrincipal(
            user_id=uid,
            role=role,
            name=f"E7 {role.title()}",
            username=uname,
            department_id=department_id,
        ),
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def restore_v1_after_e7(db_session):
    yield
    from policy_router import _load_v1_csv_contents
    activate_policy_version(
        db_session,
        version_name="V1",
        activated_by="TEST_CLEANUP",
        csv_contents=_load_v1_csv_contents(),
        reevaluate_open=False,
        ensure_duty_officers=False,
    )
    main.sla_predictor.load_and_precompute()


def test_admin_only_simulated_clock_on_scheduler(db_session, citizen_session, officer_headers):
    client = TestClient(main.app)
    admin_hdrs = _role_headers(db_session, "admin")
    sup_hdrs = _role_headers(db_session, "supervisor")

    # Non-supervisors get 403
    assert client.post("/api/sla/run-scheduler", headers=citizen_session["headers"], json={}).status_code == 403
    assert client.post("/api/sla/run-scheduler", headers=officer_headers, json={}).status_code == 403

    # Supervisor allowed without as_of, but FORBIDDEN (403) when trying to use simulated clock `as_of`
    assert client.post("/api/sla/run-scheduler", headers=sup_hdrs).status_code == 200
    r_sup_sim = client.post(
        "/api/sla/run-scheduler",
        headers=sup_hdrs,
        json={"as_of": "2027-01-01T12:00:00"},
    )
    assert r_sup_sim.status_code == 403

    # Admin succeeds with simulated clock `as_of`
    r_adm = client.post(
        "/api/sla/run-scheduler",
        headers=admin_hdrs,
        json={"as_of": "2026-12-30T10:00:00"},
    )
    assert r_adm.status_code == 200, r_adm.text
    assert r_adm.json()["as_of"] == "2026-12-30 10:00:00"

    # Bad timestamp gives 400
    assert (
        client.post("/api/sla/run-scheduler", headers=admin_hdrs, json={"as_of": "not-a-date"}).status_code
        == 400
    )


def test_dispute_then_missed_deadlines_full_ladder_using_v4_escalation_hours(
    db_session, citizen_session
):
    client = TestClient(main.app)
    admin_hdrs = _role_headers(db_session, "admin")
    sup_hdrs = _role_headers(db_session, "supervisor")
    sen_hdrs = _role_headers(db_session, "senior")
    cit_hdrs = citizen_session["headers"]

    # Activate V4 (`C001` has `escalation_hours = "12|6"`, i.e., 12h supervisor, 6h senior)
    assert client.post("/api/admin/policy/activate", headers=admin_hdrs, json={"version": "V4"}).status_code == 200

    # Citizen files C001 pothole in Nanded
    r_create = client.post(
        "/api/grievances",
        headers=cit_hdrs,
        json={
            "complaint_text": "Deep pothole near Station Road bus stop Nanded.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
            "answers_json": {"landmark": "Bus Stop", "access_blocked": True, "days_seen": 5},
        },
    )
    assert r_create.status_code == 201, r_create.text
    t0 = r_create.json()
    gid = t0["grievance_id"]
    orig_sub_date = t0["submission_date"]
    orig_sla_due = t0["sla_due_date"]
    assert t0["escalation_hours"] == "12|6"
    assert t0["escalation_level"] == "OFFICER"

    # 1. Citizen raises a dispute -> advances ONE level: OFFICER -> SUPERVISOR (12h timer from now)
    r_disp = client.patch(
        f"/api/grievances/{gid}/status",
        headers=cit_hdrs,
        json={"status": "Disputed", "actor": "CITIZEN", "dispute_reason": "Pothole still open"},
    )
    assert r_disp.status_code == 200, r_disp.text
    t1 = r_disp.json()
    assert t1["escalation_level"] == "SUPERVISOR"
    assert t1["escalation_owner_role"] == "SUPERVISOR"
    # Never reset overall age or erase older deadline
    assert t1["submission_date"] == orig_sub_date
    assert t1["sla_due_date"] == orig_sla_due
    assert t1["level_due_at"] is not None
    sup_due_dt = datetime.strptime(t1["level_due_at"], "%Y-%m-%d %H:%M:%S")

    # Notify new owner (SUPERVISOR)
    sup_notifs = (
        db_session.query(ActionNotificationLog)
        .filter(ActionNotificationLog.grievance_id == gid, ActionNotificationLog.recipient_role == "SUPERVISOR")
        .all()
    )
    assert len(sup_notifs) >= 1

    # 2. Scheduler BEFORE supervisor timer expires does NOT advance again
    before_sup = (sup_due_dt - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S")
    client.post("/api/sla/run-scheduler", headers=admin_hdrs, json={"as_of": before_sup})
    esc1 = client.get(f"/api/grievances/{gid}/escalation", headers=sup_hdrs).json()
    assert esc1["escalation_level"] == "SUPERVISOR"
    assert len(esc1["history"]) == 1

    # 3. Miss SUPERVISOR deadline (as_of = sup_due_dt + 1h) -> advances SUPERVISOR -> SENIOR (6h timer from as_of)
    after_sup_dt = sup_due_dt + timedelta(hours=1)
    r_s2 = client.post(
        "/api/sla/run-scheduler",
        headers=admin_hdrs,
        json={"as_of": after_sup_dt.strftime("%Y-%m-%dT%H:%M:%S")},
    )
    assert r_s2.status_code == 200
    assert any(tr["grievance_id"] == gid and tr["to_level"] == "SENIOR" for tr in r_s2.json()["ladder_transitions"])

    # Senior notification written
    sen_notifs = (
        db_session.query(ActionNotificationLog)
        .filter(ActionNotificationLog.grievance_id == gid, ActionNotificationLog.recipient_role == "SENIOR")
        .all()
    )
    assert len(sen_notifs) >= 1

    # Calling again at same as_of processes trigger ONCE (0 duplicate transitions)
    r_s2_dup = client.post(
        "/api/sla/run-scheduler",
        headers=admin_hdrs,
        json={"as_of": after_sup_dt.strftime("%Y-%m-%dT%H:%M:%S")},
    )
    assert not any(tr["grievance_id"] == gid for tr in r_s2_dup.json()["ladder_transitions"])

    esc2 = client.get(f"/api/grievances/{gid}/escalation", headers=sen_hdrs).json()
    assert esc2["escalation_level"] == "SENIOR"
    assert esc2["escalation_owner_role"] == "SENIOR"
    assert esc2["original_submission_date"] == orig_sub_date
    assert esc2["original_sla_due_date"] == orig_sla_due
    expected_sen_due = (after_sup_dt + timedelta(hours=6)).strftime("%Y-%m-%d %H:%M:%S")
    assert esc2["level_due_at"] == expected_sen_due
    assert len(esc2["history"]) == 2
    assert esc2["history"][0]["trigger_key"] == "DISPUTE_1"
    assert esc2["history"][1]["trigger_key"] == "MISSED_DEADLINE_SUPERVISOR"

    # 4. Miss SENIOR deadline (as_of = expected_sen_due + 1h) -> SENIOR -> HUMAN_INTERVENTION
    after_sen_dt = after_sup_dt + timedelta(hours=7)
    r_s3 = client.post(
        "/api/sla/run-scheduler",
        headers=admin_hdrs,
        json={"as_of": after_sen_dt.strftime("%Y-%m-%dT%H:%M:%S")},
    )
    assert r_s3.status_code == 200
    assert any(tr["grievance_id"] == gid and tr["to_level"] == "HUMAN_INTERVENTION" for tr in r_s3.json()["ladder_transitions"])

    esc3 = client.get(f"/api/grievances/{gid}/escalation", headers=cit_hdrs).json()
    assert esc3["escalation_level"] == "HUMAN_INTERVENTION"
    assert esc3["human_intervention_flagged"] is True
    assert esc3["original_submission_date"] == orig_sub_date
    assert esc3["original_sla_due_date"] == orig_sla_due
    assert len(esc3["history"]) == 3
    assert esc3["history"][2]["to_level"] == "HUMAN_INTERVENTION"
    assert esc3["history"][2]["previous_deadline"] == expected_sen_due


def test_missed_sla_from_officer_level_starts_default_24h_timer_and_preserves_history(db_session):
    client = TestClient(main.app)
    admin_hdrs = _role_headers(db_session, "admin")

    gid = f"TEST-E7-MISSED-{uuid.uuid4().hex[:6]}"
    db_session.add(
        LiveGrievance(
            grievance_id=gid,
            complaint_text="Overdue street drain block in Biloli",
            category_id="C008",
            category="Drainage and Flooding",
            department_id="D003",
            broad_location_taluka="Biloli",
            broad_location_locality="Main Road",
            submission_date="2026-12-20 08:00:00",
            sla_due_date="2026-12-22 08:00:00",
            sla_days=2,
            escalation_hours="24|12",
            escalation_level="OFFICER",
            status="In Progress",
            policy_gate_status="AUTO_ROUTED",
        )
    )
    db_session.commit()

    # Run scheduler after officer SLA deadline (2026-12-22 08:00:00) -> advances OFFICER -> SUPERVISOR with +24h
    sim_dt = datetime(2026, 12, 22, 10, 0, 0)
    r = client.post(
        "/api/sla/run-scheduler",
        headers=admin_hdrs,
        json={"as_of": sim_dt.strftime("%Y-%m-%dT%H:%M:%S")},
    )
    assert r.status_code == 200
    assert any(tr["grievance_id"] == gid and tr["to_level"] == "SUPERVISOR" for tr in r.json()["ladder_transitions"])

    db_session.expire_all()
    tk = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()
    assert tk.submission_date == "2026-12-20 08:00:00"
    assert tk.sla_due_date == "2026-12-22 08:00:00"
    assert tk.escalation_level == "SUPERVISOR"
    assert tk.level_due_at == "2026-12-23 10:00:00"


def test_e7_supervisor_and_senior_logins_queue_ownership_notifications_and_status_update(
    db_session, citizen_session
):
    client = TestClient(main.app)
    cit_hdrs = citizen_session["headers"]
    admin_hdrs = _role_headers(db_session, "admin")
    pw = "DemoEscalationPass#1"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    suffix = uuid.uuid4().hex[:4]

    # Create active D001 officer, supervisor, and senior officer logins and sign in via /api/auth/login
    accounts = [
        (f"USR-TEST-OFF-{suffix}", "officer", f"test_off_{suffix}", "D001", "Test D001 Officer"),
        (f"USR-TEST-SUP-{suffix}", "supervisor", f"demo_supervisor_{suffix}", None, "District Grievance Supervisor"),
        (f"USR-TEST-SEN-{suffix}", "senior", f"demo_senior_{suffix}", None, "Senior District Officer"),
    ]
    for uid, role, uname, dept, disp_name in accounts:
        db_session.add(
            User(
                user_id=uid,
                role=role,
                name=disp_name,
                username=uname,
                department_id=dept,
                password_hash=hash_password(pw),
                is_active=True,
                created_by="PYTEST",
                created_at=now_str,
            )
        )
    db_session.commit()

    def _login_hdrs(uname: str):
        r_login = client.post("/api/auth/login", json={"identifier": uname, "password": pw, "login_type": "other"})
        assert r_login.status_code == 200, r_login.text
        return {"Authorization": f"Bearer {r_login.json()['token']}"}

    off_hdrs = _login_hdrs(accounts[0][2])
    sup_hdrs = _login_hdrs(accounts[1][2])
    sen_hdrs = _login_hdrs(accounts[2][2])

    # File D001 ticket -> starts at OFFICER level
    r_create = client.post(
        "/api/grievances",
        headers=cit_hdrs,
        json={
            "complaint_text": "Deep crater on Vazirabad main road causing traffic jam.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Vazirabad",
        },
    )
    assert r_create.status_code == 201, r_create.text
    gid = r_create.json()["grievance_id"]

    # Queue ownership at OFFICER level: officer sees it; supervisor and senior do NOT
    assert any(t["grievance_id"] == gid for t in client.get("/api/grievances", headers=off_hdrs).json())
    assert not any(t["grievance_id"] == gid for t in client.get("/api/grievances", headers=sup_hdrs).json())
    assert not any(t["grievance_id"] == gid for t in client.get("/api/grievances", headers=sen_hdrs).json())

    # Citizen disputes -> escalates OFFICER -> SUPERVISOR
    r_disp = client.patch(
        f"/api/grievances/{gid}/status",
        headers=cit_hdrs,
        json={"status": "Disputed", "actor": "CITIZEN", "dispute_reason": "Road still not repaired"},
    )
    assert r_disp.status_code == 200, r_disp.text
    sup_due_str = r_disp.json()["level_due_at"]

    # Supervisor sees case in queue & notification inbox; officer and senior do NOT see it in queue
    assert not any(t["grievance_id"] == gid for t in client.get("/api/grievances", headers=off_hdrs).json())
    assert any(t["grievance_id"] == gid for t in client.get("/api/grievances", headers=sup_hdrs).json())
    assert not any(t["grievance_id"] == gid for t in client.get("/api/grievances", headers=sen_hdrs).json())

    sup_notifs = client.get("/api/notifications", headers=sup_hdrs)
    assert sup_notifs.status_code == 200
    assert any(n["grievance_id"] == gid and n["kind"] == "ESCALATION_ALERT" for n in sup_notifs.json()["notifications"])

    # Supervisor can update ticket status from reused officer screen API
    r_sup_upd = client.patch(
        f"/api/grievances/{gid}/status",
        headers=sup_hdrs,
        json={"status": "In Progress", "actor": "HUMAN_OFFICER", "resolution_text": "Supervisor inspecting site."},
    )
    assert r_sup_upd.status_code == 200, r_sup_upd.text
    assert r_sup_upd.json()["status"] == "In Progress"

    # Miss supervisor deadline -> escalates SUPERVISOR -> SENIOR
    sup_due_dt = datetime.strptime(sup_due_str, "%Y-%m-%d %H:%M:%S")
    r_sched = client.post(
        "/api/sla/run-scheduler",
        headers=admin_hdrs,
        json={"as_of": (sup_due_dt + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S")},
    )
    assert r_sched.status_code == 200
    assert any(tr["grievance_id"] == gid and tr["to_level"] == "SENIOR" for tr in r_sched.json()["ladder_transitions"])

    # Senior sees case in queue & notifications; officer and supervisor no longer see it in queue
    assert not any(t["grievance_id"] == gid for t in client.get("/api/grievances", headers=off_hdrs).json())
    assert not any(t["grievance_id"] == gid for t in client.get("/api/grievances", headers=sup_hdrs).json())
    assert any(t["grievance_id"] == gid for t in client.get("/api/grievances", headers=sen_hdrs).json())

    sen_notifs = client.get("/api/notifications", headers=sen_hdrs)
    assert sen_notifs.status_code == 200
    assert any(n["grievance_id"] == gid and n["kind"] == "ESCALATION_ALERT" for n in sen_notifs.json()["notifications"])

    # Senior officer can inspect reused officer screen endpoints and resolve the ticket
    assert client.get(f"/api/grievances/{gid}", headers=sen_hdrs).status_code == 200
    assert client.get(f"/api/grievances/{gid}/evidence", headers=sen_hdrs).status_code == 200
    assert client.get(f"/api/sla/risk/{gid}", headers=sen_hdrs).status_code == 200
    assert client.get("/api/audit-logs?limit=10", headers=sen_hdrs).status_code == 200

    r_sen_res = client.patch(
        f"/api/grievances/{gid}/status",
        headers=sen_hdrs,
        json={"status": "Resolved", "actor": "HUMAN_OFFICER", "resolution_text": "Resolved by Senior District Officer."},
    )
    assert r_sen_res.status_code == 200, r_sen_res.text
    assert r_sen_res.json()["status"] == "Resolved"

    # seed_demo script includes demo_supervisor and demo_senior
    import inspect
    import seed_demo as seed_mod
    src = inspect.getsource(seed_mod.seed_demo)
    assert "demo_supervisor" in src and "demo_senior" in src
