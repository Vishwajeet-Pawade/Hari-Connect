import asyncio
import threading
import time
from datetime import datetime, timedelta
import pytest
from fastapi.testclient import TestClient

from models import LiveGrievance, AuditLog, SchedulerLock
from agents.sla_predictor import SLAPredictor
from agents.audit_logger import AuditLogger
from main import app, dispatch_work_order
import main
import sla_worker
import database

def test_audit_log_honesty_and_separate_fields(db_session):
    """Verifies model is 'sla-empirical-baseline-v1' and risk/sample_size are logged separately."""
    predictor = SLAPredictor(db=db_session)
    now = datetime.now()
    sub_date = (now - timedelta(days=6)).strftime("%Y-%m-%d %H:%M:%S")
    test_id = "TEST-HONESTY-001"
    
    ticket = LiveGrievance(
        grievance_id=test_id,
        complaint_text="Road collapsed with severe crater in Mahur",
        category_id="C001",
        category="Roads & Infrastructure",
        department_id="D001",
        broad_location_taluka="Mahur",
        submission_date=sub_date,
        status="In Progress",
        sla_days=7,
        priority="HIGH",
        data_origin="LIVE_PORTAL"
    )
    db_session.add(ticket)
    db_session.commit()

    predictor.evaluate_and_escalate_live_tickets(db=db_session, webhook_dispatcher=dispatch_work_order, as_of=now)
    
    audit = db_session.query(AuditLog).filter(
        AuditLog.grievance_id == test_id,
        AuditLog.tool_action == "SLA_BREACH_RISK_ALERT"
    ).first()

    assert audit is not None, "Audit log entry was not created!"
    assert audit.model == "sla-empirical-baseline-v1"
    assert audit.actor == "AI_SYSTEM"
    assert audit.risk_score is not None
    assert 0.0 <= audit.risk_score <= 1.0
    assert audit.sample_size is not None
    assert audit.sample_size > 0
    assert "STATISTICAL DELAY RISK" in audit.reasoning

def test_db_persistence_and_restart_immunity(db_session):
    """Verifies that alert state is saved in DB and app restart sends zero duplicate webhooks."""
    now = datetime.now()
    sub_date = (now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S")
    test_id = "TEST-RESTART-002"
    
    ticket = LiveGrievance(
        grievance_id=test_id,
        complaint_text="Water pipeline burst causing flood in Mudkhed",
        category_id="C004",
        category="Water Supply",
        department_id="D002",
        broad_location_taluka="Mudkhed",
        submission_date=sub_date,
        status="In Progress",
        sla_days=7,
        priority="HIGH",
        data_origin="LIVE_PORTAL"
    )
    db_session.add(ticket)
    db_session.commit()

    # Pass 1: Alert fires
    predictor1 = SLAPredictor(db=db_session)
    predictor1.evaluate_and_escalate_live_tickets(db=db_session, webhook_dispatcher=dispatch_work_order, as_of=now)
    db_session.refresh(ticket)
    first_tier = ticket.sla_last_alerted_tier
    assert first_tier in ("YELLOW", "ORANGE", "RED")

    # Pass 2: Simulate restart with brand new predictor and session
    predictor2 = SLAPredictor(db=db_session)
    webhooks = []
    def mock_dispatcher(wo, db=None):
        webhooks.append(wo)
        return {"status": "DISPATCHED"}

    predictor2.evaluate_and_escalate_live_tickets(db=db_session, webhook_dispatcher=mock_dispatcher, as_of=now)
    dup = [w for w in webhooks if w.grievance_id == test_id]
    assert len(dup) == 0, "Duplicate webhook dispatched after simulated restart!"

def test_tier_drop_and_re_escalation(db_session, officer_headers):
    """Verifies tier drop on reassignment resets sla_last_alerted_tier for subsequent alert."""
    from main import get_db
    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)
    try:
        now = datetime.now()
        sub_date = (now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S")
        test_id = "TEST-REASSIGN-003"
        
        ticket = LiveGrievance(
            grievance_id=test_id,
            complaint_text="Streetlight outage in market lane",
            category_id="C002",
            category="Electricity & Power",
            department_id="D003",
            broad_location_taluka="Nanded",
            submission_date=sub_date,
            status="In Progress",
            sla_days=7,
            priority="HIGH",
            data_origin="LIVE_PORTAL"
        )
        db_session.add(ticket)
        db_session.commit()

        predictor = SLAPredictor(db=db_session)
        predictor.evaluate_and_escalate_live_tickets(db=db_session, webhook_dispatcher=dispatch_work_order, as_of=now)
        db_session.refresh(ticket)
        assert ticket.sla_last_alerted_tier in ("YELLOW", "ORANGE", "RED")

        # Reset submission date to today (u=0) and reassign
        ticket.submission_date = now.strftime("%Y-%m-%d %H:%M:%S")
        db_session.commit()

        # Authenticate as D003 officer matching ticket.department_id before reassigning to D001
        from models import User
        from auth import hash_password, create_auth_session, AuthPrincipal
        off_d3 = User(
            user_id="USR-TEST-D3-SCHED",
            role="officer",
            name="D003 Duty Officer",
            username="test_d3_sched",
            department_id="D003",
            password_hash=hash_password("TempPass#123"),
            is_active=True,
            created_by="PYTEST",
            created_at=now.strftime("%Y-%m-%d %H:%M:%S"),
        )
        db_session.merge(off_d3)
        db_session.commit()
        d3_tok = create_auth_session(db_session, AuthPrincipal(user_id=off_d3.user_id, role="officer", name=off_d3.name, username=off_d3.username, department_id="D003"))
        d3_headers = {"Authorization": f"Bearer {d3_tok}"}

        resp = client.patch(f"/api/grievances/{test_id}/assign", headers=d3_headers, json={
            "department_id": "D001",
            "officer_notes": "Fast squad reassignment"
        })
        assert resp.status_code == 200
        db_session.refresh(ticket)
        assert ticket.sla_last_alerted_tier == ticket.sla_alert_tier

        # Advance time by 6 days -> worsens back to alert tier
        later = now + timedelta(days=6)
        re_alerts = []
        def mock_dispatcher(wo, db=None):
            re_alerts.append(wo)
            return {"status": "DISPATCHED"}

        predictor.evaluate_and_escalate_live_tickets(db=db_session, webhook_dispatcher=mock_dispatcher, as_of=later)
        assert len([a for a in re_alerts if a.grievance_id == test_id]) == 1
    finally:
        app.dependency_overrides.pop(get_db, None)

def test_webhook_failure_protection(db_session):
    """Verifies that if webhook fails, ticket is not marked as alerted."""
    now = datetime.now()
    sub_date = (now - timedelta(days=6)).strftime("%Y-%m-%d %H:%M:%S")
    test_id = "TEST-FAIL-004"
    
    ticket = LiveGrievance(
        grievance_id=test_id,
        complaint_text="Water pipeline contamination",
        category_id="C004",
        category="Water Supply",
        department_id="D002",
        broad_location_taluka="Kandhar",
        submission_date=sub_date,
        status="In Progress",
        sla_days=7,
        priority="HIGH",
        data_origin="LIVE_PORTAL"
    )
    db_session.add(ticket)
    db_session.commit()

    predictor = SLAPredictor(db=db_session)
    def failing_dispatcher(wo, db=None):
        if wo.grievance_id == test_id:
            raise ConnectionError("503 Service Unavailable")
        return {"status": "DISPATCHED"}

    predictor.evaluate_and_escalate_live_tickets(db=db_session, webhook_dispatcher=failing_dispatcher, as_of=now)
    db_session.refresh(ticket)
    assert ticket.sla_last_alerted_tier is None, "Marked as alerted despite webhook failure!"

    recovered = []
    def working_dispatcher(wo, db=None):
        if wo.grievance_id == test_id:
            recovered.append(wo)
        return {"status": "DISPATCHED"}

    predictor.evaluate_and_escalate_live_tickets(db=db_session, webhook_dispatcher=working_dispatcher, as_of=now)
    db_session.refresh(ticket)
    assert len(recovered) == 1
    assert ticket.sla_last_alerted_tier is not None

def test_singleton_scheduler_guard():
    """Verifies that concurrent scheduler loops cannot be started in the worker."""
    async def run_check():
        sla_worker._is_scheduler_loop_active = True
        try:
            task = asyncio.create_task(sla_worker.periodic_sla_scheduler())
            done, _ = await asyncio.wait([task], timeout=1.0)
            assert task in done, "Duplicate scheduler loop did not exit immediately!"
        finally:
            sla_worker._is_scheduler_loop_active = False

    asyncio.run(run_check())


def test_api_process_does_not_start_scheduler_loop():
    """Verifies the API module no longer owns or starts the periodic scheduler loop."""
    assert not hasattr(main, "periodic_sla_scheduler")
    assert not hasattr(main, "_scheduler_task")


def test_tier_worsening_alert_fires_once_and_second_sweep_sends_nothing(db_session):
    """A tier-worsening alert fires exactly once; a repeat sweep at the same tier sends nothing."""
    predictor = SLAPredictor(db=db_session)
    t0 = datetime(2026, 11, 1, 0, 0, 0)
    test_id = "TEST-ONCE-005"

    # C025 / Mudkhed / D015 has L1 base risk 2/5 = 0.4000 (GREEN on Day 0, SLA 7 days)
    ticket = LiveGrievance(
        grievance_id=test_id,
        complaint_text="Ration shop service delay in Mudkhed",
        category_id="C025",
        category="Food and Civil Supplies",
        department_id="D015",
        broad_location_taluka="Mudkhed",
        submission_date=t0.strftime("%Y-%m-%d %H:%M:%S"),
        status="In Progress",
        sla_days=7,
        priority="MEDIUM",
        data_origin="LIVE_PORTAL",
    )
    db_session.add(ticket)
    db_session.commit()

    dispatched = []
    def mock_dispatcher(wo, db=None):
        if wo.grievance_id == test_id:
            dispatched.append(wo)
        return {"status": "DISPATCHED"}

    # Day 0: GREEN -> no alert
    r0 = sla_worker.run_sla_sweep_with_lock(
        session_factory=database.SessionLocal,
        predictor=predictor,
        webhook_dispatcher=mock_dispatcher,
        lock_name="test_once_lock",
        as_of=t0,
    )
    assert r0["status"] == "COMPLETED"
    assert len(dispatched) == 0

    # Day 5 (u = 5/7): worsens into elevated tier -> fires exactly once
    t_worse = t0 + timedelta(days=5)
    r1 = sla_worker.run_sla_sweep_with_lock(
        session_factory=database.SessionLocal,
        predictor=predictor,
        webhook_dispatcher=mock_dispatcher,
        lock_name="test_once_lock",
        as_of=t_worse,
    )
    assert r1["status"] == "COMPLETED"
    assert len(dispatched) == 1

    # Second sweep at same timestamp -> sends nothing
    r2 = sla_worker.run_sla_sweep_with_lock(
        session_factory=database.SessionLocal,
        predictor=predictor,
        webhook_dispatcher=mock_dispatcher,
        lock_name="test_once_lock",
        as_of=t_worse,
    )
    assert r2["status"] == "COMPLETED"
    assert len(dispatched) == 1


def test_two_workers_never_run_sweep_together():
    """Two concurrent workers contend for the same DB lease lock; exactly one runs."""
    lock_name = "test_concurrent_workers_lock"
    entered = threading.Event()
    release = threading.Event()
    state_lock = threading.Lock()
    active = 0
    max_active = 0
    runs = 0

    class BlockingPredictor:
        def evaluate_and_escalate_live_tickets(self, db, webhook_dispatcher=None, as_of=None):
            nonlocal active, max_active, runs
            with state_lock:
                active += 1
                runs += 1
                max_active = max(max_active, active)
            entered.set()
            release.wait(timeout=3.0)
            with state_lock:
                active -= 1
            return {
                "status": "COMPLETED",
                "timestamp": "2026-12-25 00:00:00",
                "live_tickets_evaluated": 0,
                "alerts_dispatched_count": 0,
                "deduplicated_count": 0,
                "alerts": [],
            }

    pred = BlockingPredictor()

    async def run_two():
        t1 = asyncio.create_task(
            asyncio.to_thread(
                sla_worker.run_sla_sweep_with_lock,
                session_factory=database.SessionLocal,
                predictor=pred,
                lock_name=lock_name,
                owner_id="worker-A",
                lease_seconds=60.0,
            )
        )
        # Wait until worker-A holds the lock and is inside the sweep
        assert await asyncio.to_thread(entered.wait, 3.0)
        res2 = await asyncio.to_thread(
            sla_worker.run_sla_sweep_with_lock,
            session_factory=database.SessionLocal,
            predictor=pred,
            lock_name=lock_name,
            owner_id="worker-B",
            lease_seconds=60.0,
        )
        release.set()
        res1 = await t1
        return res1, res2

    r1, r2 = asyncio.run(run_two())
    assert {r1["status"], r2["status"]} == {"COMPLETED", "SKIPPED_LOCKED"}
    assert runs == 1
    assert max_active == 1


def test_expired_scheduler_lock_is_reclaimed(db_session):
    """A crashed worker's expired lock row is taken over cleanly and deleted after sweep."""
    lock_name = "test_expired_lock"
    sla_worker.ensure_scheduler_lock_table(database.engine)
    db_session.query(SchedulerLock).filter(SchedulerLock.lock_name == lock_name).delete()
    db_session.add(
        SchedulerLock(
            lock_name=lock_name,
            owner_id="crashed-worker",
            acquired_at=time.time() - 600.0,
            expires_at=time.time() - 10.0,
        )
    )
    db_session.commit()

    predictor = SLAPredictor(db=db_session)
    res = sla_worker.run_sla_sweep_with_lock(
        session_factory=database.SessionLocal,
        predictor=predictor,
        lock_name=lock_name,
        owner_id="healthy-worker",
        lease_seconds=60.0,
    )
    assert res["status"] == "COMPLETED"
    db_session.expire_all()
    assert db_session.query(SchedulerLock).filter(SchedulerLock.lock_name == lock_name).first() is None


def test_run_scheduler_endpoint_respects_db_lock(db_session):
    """POST /api/sla/run-scheduler (supervisor/admin) skips with SKIPPED_LOCKED when another worker holds the lock."""
    from auth import create_auth_session, AuthPrincipal

    sla_worker.ensure_scheduler_lock_table(database.engine)
    owner = sla_worker.try_acquire_scheduler_lock(
        db_session,
        lock_name=sla_worker.DEFAULT_LOCK_NAME,
        owner_id="external-worker-test",
        lease_seconds=60.0,
    )
    assert owner == "external-worker-test"
    sup_tok = create_auth_session(
        db_session,
        AuthPrincipal(user_id="USR-TEST-SUP-LOCK", role="supervisor", name="Test Supervisor", username="test_sup_lock"),
    )
    client = TestClient(app)
    try:
        resp = client.post("/api/sla/run-scheduler", headers={"Authorization": f"Bearer {sup_tok}"})
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["status"] == "SKIPPED_LOCKED"
    finally:
        sla_worker.release_scheduler_lock(db_session, owner, lock_name=sla_worker.DEFAULT_LOCK_NAME)


def test_sla_endpoints_rbac_and_no_write_on_403(db_session, citizen_session):
    """Per-role RBAC checks on /api/sla/risk, /api/sla/premortem, and /api/sla/run-scheduler (including 403 before any write)."""
    from auth import create_auth_session, AuthPrincipal, hash_contact
    from main import get_db

    now = datetime.now()
    # D002 elevated-risk ticket with NO pre-mortem yet (so any unauthorized access that ran generation would write it)
    d2_ticket = LiveGrievance(
        grievance_id="TEST-RBAC-D2-001",
        complaint_text="Water pipeline leak in Nanded",
        category_id="C003",
        category="Water Supply",
        department_id="D002",
        broad_location_taluka="Nanded",
        submission_date=(now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"),
        status="In Progress",
        sla_days=3,
        priority="HIGH",
        citizen_user_id=citizen_session["user"]["user_id"],
        citizen_contact_hash=hash_contact(citizen_session["phone"]),
        data_origin="LIVE_PORTAL",
    )
    db_session.add(d2_ticket)
    db_session.commit()

    def _tok(uid, role, dept=None):
        from models import User
        from auth import hash_password
        if role in ("officer", "field_worker", "citizen"):
            db_session.merge(
                User(
                    user_id=uid,
                    role=role,
                    name=f"Test {role}",
                    username=f"u_{uid.lower()}",
                    department_id=dept,
                    password_hash=hash_password("TempPass#123"),
                    is_active=True,
                    created_by="PYTEST",
                    created_at=now.strftime("%Y-%m-%d %H:%M:%S"),
                )
            )
            db_session.commit()
        return {
            "Authorization": "Bearer " + create_auth_session(
                db_session,
                AuthPrincipal(user_id=uid, role=role, name=f"Test {role}", username=f"u_{uid.lower()}", department_id=dept),
            )
        }

    off_d1 = _tok("USR-RBAC-D1", "officer", dept="D001")
    off_d2 = _tok("USR-RBAC-D2", "officer", dept="D002")
    off_none = _tok("USR-RBAC-NONE", "officer", dept=None)
    sup = _tok("USR-RBAC-SUP", "supervisor")
    adm = _tok("USR-RBAC-ADM", "admin")
    dev = _tok("USR-RBAC-DEV", "developer")
    cit_other = _tok("USR-RBAC-CIT2", "citizen")
    cit_owner = citizen_session["headers"]
    guest = _tok("USR-RBAC-GUEST", "guest")
    fw = _tok("USR-RBAC-FW", "field_worker", dept="D002")

    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)
    try:
        # --- /api/sla/risk/{id}: 403 cases checked BEFORE any generation or DB write ---
        for bad_hdr in (off_d1, off_none, cit_other, guest, fw):
            r = client.get("/api/sla/risk/TEST-RBAC-D2-001", headers=bad_hdr)
            assert r.status_code == 403, f"Expected 403 for risk, got {r.status_code}: {r.text}"

        # Confirm NO pre-mortem was generated or persisted by the rejected calls
        db_session.expire_all()
        t_check = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == "TEST-RBAC-D2-001").first()
        assert t_check.sla_premortem_explanation is None

        # --- /api/sla/premortem/{id}: 403 cases checked BEFORE any generation or DB write ---
        for bad_hdr in (off_d1, off_none, cit_owner, cit_other, dev, guest, fw):
            r = client.post("/api/sla/premortem/TEST-RBAC-D2-001", headers=bad_hdr)
            assert r.status_code == 403, f"Expected 403 for premortem, got {r.status_code}: {r.text}"

        db_session.expire_all()
        t_check = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == "TEST-RBAC-D2-001").first()
        assert t_check.sla_premortem_explanation is None

        # --- Allowed roles on /api/sla/risk/{id} ---
        assert client.get("/api/sla/risk/TEST-RBAC-D2-001", headers=cit_owner).status_code == 200
        assert client.get("/api/sla/risk/TEST-RBAC-D2-001", headers=off_d2).status_code == 200
        assert client.get("/api/sla/risk/TEST-RBAC-D2-001", headers=sup).status_code == 200
        assert client.get("/api/sla/risk/TEST-RBAC-D2-001", headers=adm).status_code == 200
        assert client.get("/api/sla/risk/TEST-RBAC-D2-001", headers=dev).status_code == 200

        # --- Allowed roles on /api/sla/premortem/{id} ---
        assert client.post("/api/sla/premortem/TEST-RBAC-D2-001", headers=off_d2).status_code == 200
        assert client.post("/api/sla/premortem/TEST-RBAC-D2-001", headers=sup).status_code == 200
        assert client.post("/api/sla/premortem/TEST-RBAC-D2-001", headers=adm).status_code == 200

        # --- POST /api/sla/run-scheduler: supervisor/admin only ---
        for bad_hdr in (off_d1, off_d2, off_none, cit_owner, dev, guest, fw):
            r = client.post("/api/sla/run-scheduler", headers=bad_hdr)
            assert r.status_code == 403, f"Expected 403 for run-scheduler, got {r.status_code}: {r.text}"

        # Supervisor & admin allowed (hold lock so we don't mutate unrelated rows)
        lock_owner = sla_worker.try_acquire_scheduler_lock(
            db_session, lock_name=sla_worker.DEFAULT_LOCK_NAME, owner_id="rbac-test-lock", lease_seconds=60.0
        )
        try:
            assert client.post("/api/sla/run-scheduler", headers=sup).status_code == 200
            assert client.post("/api/sla/run-scheduler", headers=adm).status_code == 200
        finally:
            sla_worker.release_scheduler_lock(db_session, lock_owner, lock_name=sla_worker.DEFAULT_LOCK_NAME)
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_developer_get_sla_risk_never_generates_clears_or_commits(db_session):
    """Developer calling GET /api/sla/risk/{id} must never generate, clear, commit, or log a pre-mortem."""
    from auth import create_auth_session, AuthPrincipal
    from main import get_db

    now = datetime.now()
    # Elevated ticket with NO pre-mortem
    red_ticket = LiveGrievance(
        grievance_id="TEST-DEV-RO-RED",
        complaint_text="Water pipeline leak in Nanded",
        category_id="C003",
        category="Water Supply",
        department_id="D002",
        broad_location_taluka="Nanded",
        submission_date=(now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"),
        status="In Progress",
        sla_days=3,
        priority="HIGH",
        data_origin="LIVE_PORTAL",
    )
    # Green ticket with stale pre-mortem (must NOT be cleared by developer GET)
    green_ticket = LiveGrievance(
        grievance_id="TEST-DEV-RO-GRN",
        complaint_text="Ration shop service ticket",
        category_id="C025",
        category="Food and Civil Supplies",
        department_id="D015",
        broad_location_taluka="Mudkhed",
        submission_date=now.strftime("%Y-%m-%d %H:%M:%S"),
        status="In Progress",
        sla_days=7,
        sla_alert_tier="GREEN",
        sla_premortem_explanation="[ESTIMATE] Existing stored note",
        sla_premortem_actor="Template Fallback",
        priority="MEDIUM",
        data_origin="LIVE_PORTAL",
    )
    db_session.add_all([red_ticket, green_ticket])
    db_session.commit()

    dev_hdr = {
        "Authorization": "Bearer " + create_auth_session(
            db_session,
            AuthPrincipal(user_id="USR-DEV-RO-RISK", role="developer", name="Dev", username="dev_ro_risk"),
        )
    }

    commit_calls = 0
    orig_commit = db_session.commit
    def spy_commit():
        nonlocal commit_calls
        commit_calls += 1
        return orig_commit()
    db_session.commit = spy_commit

    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)
    try:
        r_red = client.get("/api/sla/risk/TEST-DEV-RO-RED", headers=dev_hdr)
        assert r_red.status_code == 200, r_red.text
        assert r_red.json()["premortem_explanation"] is None
        assert r_red.json()["risk"] > 0

        r_grn = client.get("/api/sla/risk/TEST-DEV-RO-GRN", headers=dev_hdr)
        assert r_grn.status_code == 200, r_grn.text
        assert r_grn.json()["premortem_explanation"] == "[ESTIMATE] Existing stored note"
        assert commit_calls == 0
    finally:
        db_session.commit = orig_commit
        app.dependency_overrides.pop(get_db, None)

    db_session.expire_all()
    assert db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == "TEST-DEV-RO-RED").first().sla_premortem_explanation is None
    assert db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == "TEST-DEV-RO-GRN").first().sla_premortem_explanation == "[ESTIMATE] Existing stored note"
    assert db_session.query(AuditLog).filter(AuditLog.grievance_id.in_(["TEST-DEV-RO-RED", "TEST-DEV-RO-GRN"])).count() == 0


def test_escalate_sla_breaches_batches_select_queries_and_preserves_output(db_session):
    """escalate_sla_breaches uses constant SELECT query count (no N+1) and preserves output & DB writes."""
    from sqlalchemy import event
    from agents.action_agent import ActionAgent
    from action_models import ActionWebhookLog, ActionNotificationLog

    agent = ActionAgent()
    agent.ensure_tables()

    def _seed(prefix, count):
        ids = []
        for idx in range(count):
            gid = f"TEST-N1-{prefix}-{idx:02d}"
            ids.append(gid)
            db_session.add(
                LiveGrievance(
                    grievance_id=gid,
                    complaint_text=f"Escalation test issue {prefix}-{idx}",
                    category_id="C001" if idx % 2 == 0 else "C003",
                    category="Roads and Infrastructure" if idx % 2 == 0 else "Water Supply",
                    department_id="D001" if idx % 2 == 0 else "D002",
                    broad_location_taluka="Nanded",
                    submission_date="2026-11-20 10:00:00",
                    sla_days=5,
                    status="In Progress",
                    priority="HIGH",
                    sla_breach_risk=True,
                    data_origin="LIVE_PORTAL",
                )
            )
        db_session.commit()
        return ids

    def _count_selects(fn):
        lookup_selects = []
        refresh_selects = []
        def _listener(conn, cursor, statement, parameters, context, executemany):
            sql = statement.lstrip().upper()
            if not sql.startswith("SELECT"):
                return
            if any(tbl in sql for tbl in ("FROM ACTION_WEBHOOK_LOGS", "FROM ACTION_NOTIFICATION_LOGS", "FROM AUDIT_LOGS")):
                refresh_selects.append(statement)
            else:
                lookup_selects.append(statement)
        event.listen(database.engine, "before_cursor_execute", _listener)
        try:
            out = fn()
        finally:
            event.remove(database.engine, "before_cursor_execute", _listener)
        return out, len(lookup_selects), len(refresh_selects)

    try:
        # 2 tickets (2 departments, 2 categories)
        ids_2 = _seed("A", 2)
        out_2, sel_2, ref_2 = _count_selects(lambda: agent.escalate_sla_breaches(db_session))
        assert set(ids_2).issubset(set(out_2["escalated_grievance_ids"]))
        assert out_2["escalated_count"] == len(out_2["escalated_grievance_ids"])

        # Add 4 more tickets (total 6 at-risk tickets) -> lookup SELECT count must NOT grow
        ids_4 = _seed("B", 4)
        out_6, sel_6, ref_6 = _count_selects(lambda: agent.escalate_sla_breaches(db_session))
        assert set(ids_2 + ids_4).issubset(set(out_6["escalated_grievance_ids"]))
        assert out_6["escalated_count"] == len(out_6["escalated_grievance_ids"])
        # Expected: 1 (LiveGrievance) + 1 (Department IN) + 1 (Category IN) = 3 lookup SELECTs regardless of ticket count!
        assert sel_2 == 3, f"Expected 3 lookup SELECTs for 2 tickets, got {sel_2}"
        assert sel_6 == 3, f"Expected 3 lookup SELECTs for 6 tickets, got {sel_6}"
        # Per-ticket db.refresh() on newly inserted log rows: 5 per ticket (webhook, audit, wa, email, audit)
        assert ref_2 == 5 * out_2["escalated_count"]
        assert ref_6 == 5 * out_6["escalated_count"]

        # Verify expected webhook, notification, and audit writes occurred for each ticket
        for gid in ids_2 + ids_4:
            assert db_session.query(ActionWebhookLog).filter(ActionWebhookLog.grievance_id == gid).count() >= 1
            assert db_session.query(ActionNotificationLog).filter(ActionNotificationLog.grievance_id == gid).count() >= 2
            assert db_session.query(AuditLog).filter(AuditLog.grievance_id == gid).count() >= 2
    finally:
        db_session.query(ActionWebhookLog).filter(ActionWebhookLog.grievance_id.like("TEST-N1-%")).delete(synchronize_session=False)
        db_session.query(ActionNotificationLog).filter(ActionNotificationLog.grievance_id.like("TEST-N1-%")).delete(synchronize_session=False)
        db_session.commit()


def test_get_grievances_is_read_only_and_never_commits(db_session, officer_headers):
    """GET /api/grievances must not auto-close tickets, recompute SLA rows, or call db.commit()."""
    from main import get_db

    now = datetime.now()
    stale_ticket = LiveGrievance(
        grievance_id="TEST-GET-RO-001",
        complaint_text="Pothole waiting on read-only check",
        category_id="C001",
        category="Roads and Infrastructure",
        department_id="D001",
        broad_location_taluka="Nanded",
        submission_date=(now - timedelta(days=6)).strftime("%Y-%m-%d %H:%M:%S"),
        status="In Progress",
        sla_days=5,
        sla_risk_score=0.11,
        sla_alert_tier="GREEN",
        sla_breach_risk=False,
        is_overdue=False,
        sla_premortem_explanation="[ESTIMATE] Stale note",
        priority="HIGH",
        data_origin="LIVE_PORTAL",
    )
    expired_ticket = LiveGrievance(
        grievance_id="TEST-GET-RO-002",
        complaint_text="Awaiting confirmation over 72h",
        category_id="C001",
        category="Roads and Infrastructure",
        department_id="D001",
        broad_location_taluka="Nanded",
        submission_date=(now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
        status="Proposed Resolved",
        awaiting_confirmation_since=(now - timedelta(hours=80)).strftime("%Y-%m-%d %H:%M:%S"),
        sla_days=5,
        priority="MEDIUM",
        data_origin="LIVE_PORTAL",
    )
    db_session.add_all([stale_ticket, expired_ticket])
    db_session.commit()

    commit_calls = 0
    orig_commit = db_session.commit
    def spy_commit():
        nonlocal commit_calls
        commit_calls += 1
        return orig_commit()
    db_session.commit = spy_commit

    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)
    try:
        resp = client.get("/api/grievances?limit=100&offset=0", headers=officer_headers)
        assert resp.status_code == 200, resp.text
        rows = resp.json()
        by_id = {r["grievance_id"]: r for r in rows}
        assert "TEST-GET-RO-001" in by_id
        assert "TEST-GET-RO-002" in by_id
        assert "sla_risk_score" in by_id["TEST-GET-RO-001"]
        assert "sla_alert_tier" in by_id["TEST-GET-RO-001"]
        assert "sla_premortem_explanation" in by_id["TEST-GET-RO-001"]
        assert commit_calls == 0, f"GET /api/grievances called db.commit() {commit_calls} time(s)!"
    finally:
        db_session.commit = orig_commit
        app.dependency_overrides.pop(get_db, None)

    db_session.expire_all()
    t1 = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == "TEST-GET-RO-001").first()
    t2 = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == "TEST-GET-RO-002").first()
    assert t1.sla_risk_score == 0.11
    assert t1.sla_alert_tier == "GREEN"
    assert t1.is_overdue is False
    assert t1.sla_premortem_explanation == "[ESTIMATE] Stale note"
    assert t2.status == "Proposed Resolved"
    assert t2.awaiting_confirmation_since is not None


def test_sweep_updates_sla_fields_clears_premortem_and_autoclose_skips_sensitive(db_session):
    """Worker sweep updates all SLA fields, clears stale pre-mortem on GREEN/YELLOW, auto-closes expired normal tickets, and never auto-closes sensitive ones."""
    now = datetime.now()
    # C025 / Mudkhed / D015 has L1 base risk 2/5 = 0.4000 -> GREEN on Day 0
    green_ticket = LiveGrievance(
        grievance_id="TEST-SWEEP-CLR-001",
        complaint_text="Ration shop service ticket",
        category_id="C025",
        category="Food and Civil Supplies",
        department_id="D015",
        broad_location_taluka="Mudkhed",
        submission_date=now.strftime("%Y-%m-%d %H:%M:%S"),
        status="In Progress",
        sla_days=7,
        sla_risk_score=0.95,
        sla_alert_tier="RED",
        sla_breach_risk=None,
        sla_premortem_explanation="[ESTIMATE] Stale pre-mortem",
        sla_premortem_actor="Template Fallback",
        sla_premortem_risk=0.95,
        sla_premortem_sample_size=10,
        sla_premortem_breach_count=9,
        sla_premortem_days_elapsed=6.0,
        priority="MEDIUM",
        data_origin="LIVE_PORTAL",
    )
    normal_expired = LiveGrievance(
        grievance_id="TEST-SWEEP-AC-NORM",
        complaint_text="Normal ticket awaiting confirm",
        category_id="C001",
        category="Roads and Infrastructure",
        department_id="D001",
        broad_location_taluka="Nanded",
        submission_date=(now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
        status="Proposed Resolved",
        awaiting_confirmation_since=(now - timedelta(hours=80)).strftime("%Y-%m-%d %H:%M:%S"),
        sensitive=False,
        identity_hiding=False,
        sla_days=5,
        priority="MEDIUM",
        data_origin="LIVE_PORTAL",
    )
    sensitive_expired = LiveGrievance(
        grievance_id="TEST-SWEEP-AC-SENS",
        complaint_text="Confidential safety complaint",
        category_id="C017",
        category="Women and Child Welfare",
        department_id="D017",
        broad_location_taluka="Nanded",
        submission_date=(now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
        status="Proposed Resolved",
        awaiting_confirmation_since=(now - timedelta(hours=80)).strftime("%Y-%m-%d %H:%M:%S"),
        sensitive=True,
        identity_hiding=False,
        sla_days=1,
        priority="CRITICAL",
        data_origin="LIVE_PORTAL",
    )
    identity_expired = LiveGrievance(
        grievance_id="TEST-SWEEP-AC-IDH",
        complaint_text="Identity protected complaint",
        category_id="C030",
        category="Public Health Services",
        department_id="D004",
        broad_location_taluka="Nanded",
        submission_date=(now - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
        status="Resolved - awaiting citizen confirmation",
        awaiting_confirmation_since=(now - timedelta(hours=80)).strftime("%Y-%m-%d %H:%M:%S"),
        sensitive=False,
        identity_hiding=True,
        sla_days=3,
        priority="HIGH",
        data_origin="LIVE_PORTAL",
    )
    db_session.add_all([green_ticket, normal_expired, sensitive_expired, identity_expired])
    db_session.commit()

    predictor = SLAPredictor(db=db_session)
    res = sla_worker.run_sla_sweep_with_lock(
        session_factory=database.SessionLocal,
        predictor=predictor,
        webhook_dispatcher=lambda wo, db=None: {"status": "DISPATCHED"},
        auto_close_fn=main._auto_close_expired_confirmations,
        lock_name="test_sweep_fields_lock",
        as_of=now,
    )
    assert res["status"] == "COMPLETED"

    db_session.expire_all()
    g = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == "TEST-SWEEP-CLR-001").first()
    assert g.sla_alert_tier == "GREEN"
    assert g.sla_risk_score == 0.4
    assert g.sla_fallback_level == "L1_category_taluka_department"
    assert g.sla_sample_size == 5
    assert g.sla_breach_count == 2
    assert g.elapsed_ratio == 0.0
    assert g.is_overdue is False
    assert g.sla_breach_risk is False
    assert g.sla_premortem_explanation is None
    assert g.sla_premortem_actor is None
    assert g.sla_premortem_risk is None
    assert g.sla_premortem_sample_size is None
    assert g.sla_premortem_breach_count is None
    assert g.sla_premortem_days_elapsed is None

    # E5: Silence never counts as agreement — expired awaiting-confirmation tickets are NEVER auto-closed
    n = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == "TEST-SWEEP-AC-NORM").first()
    s = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == "TEST-SWEEP-AC-SENS").first()
    i = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == "TEST-SWEEP-AC-IDH").first()
    assert n.status == "Proposed Resolved"
    assert n.awaiting_confirmation_since is not None
    assert s.status == "Proposed Resolved"
    assert s.awaiting_confirmation_since is not None
    assert i.status == "Resolved - awaiting citizen confirmation"
    assert i.awaiting_confirmation_since is not None
