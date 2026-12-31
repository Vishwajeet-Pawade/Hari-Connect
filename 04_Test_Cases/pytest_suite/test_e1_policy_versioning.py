import json
import secrets
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main
from action_models import ActionWebhookLog
from auth import AuthPrincipal, create_auth_session, hash_password
from models import AuditLog, ComplaintStatusHistory, GrievanceHistory, InfoRequest, LiveGrievance, User
from policy_engine import (
    PolicyValidationError,
    activate_policy_version,
    get_active_version_name,
    get_policy_root_dir,
    load_policy_csv_texts_from_dir,
    validate_field_answers,
)
from policy_models import CaseFieldAnswer, PolicyVersion, PolicyWorkOrder

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _role_headers(db_session, role: str, department_id: str | None = None):
    uid = f"USR-E1-{role.upper()}-{uuid.uuid4().hex[:6]}"
    uname = f"e1_{role}_{uid.lower()}"
    if role in ("officer", "field_worker"):
        db_session.add(
            User(
                user_id=uid,
                role=role,
                name=f"E1 {role.title()}",
                username=uname,
                department_id=department_id or "D001",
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
            name=f"E1 {role.title()}",
            username=uname,
            department_id=department_id,
        ),
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def restore_v1_after_test(db_session):
    """Restores baseline V1 policy after each E1 test so the shared test session stays deterministic."""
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


def test_admin_only_policy_activation_and_invalid_v3_all_or_nothing_rollback(
    db_session, citizen_session, officer_headers
):
    client = TestClient(main.app)
    admin_hdrs = _role_headers(db_session, "admin")
    sup_hdrs = _role_headers(db_session, "supervisor")

    # 1. Non-admin roles cannot activate policy versions
    for hdrs in (citizen_session["headers"], officer_headers, sup_hdrs):
        resp = client.post("/api/admin/policy/activate", headers=hdrs, json={"version": "V2"})
        assert resp.status_code == 403, resp.text

    # 2. Admin activates V2 cleanly
    act_v2 = client.post("/api/admin/policy/activate", headers=admin_hdrs, json={"version": "V2"})
    assert act_v2.status_code == 200, act_v2.text
    assert act_v2.json()["version_name"] == "V2"
    assert act_v2.json()["categories_count"] == 40
    assert get_active_version_name(db_session) == "V2"

    # 3. Try all 4 invalid_V3 files in separate tests; each must fail with file/row/cause and keep V2 active
    policy_root = get_policy_root_dir()
    v3_base = load_policy_csv_texts_from_dir(policy_root / "V3")
    invalid_expected = {
        "duplicate_id.csv": ("grievance_category_master.csv", 52, "Duplicate category_id"),
        "unknown_department.csv": ("grievance_category_master.csv", 9, "D999"),
        "unknown_field.csv": ("grievance_category_master.csv", 8, "floor_number"),
        "unsafe_closure.csv": ("grievance_category_master.csv", 18, "auto_resolution_allowed=True"),
    }

    for inv_name, (exp_file, exp_row, exp_substr) in invalid_expected.items():
        bad_payload = dict(v3_base)
        bad_payload["grievance_category_master.csv"] = (
            policy_root / "invalid_V3" / inv_name
        ).read_text(encoding="utf-8-sig")

        r = client.post(
            "/api/admin/policy/activate",
            headers=admin_hdrs,
            json={"version_name": f"BAD-{inv_name}", "csv_contents": bad_payload},
        )
        assert r.status_code == 400, f"Expected 400 for {inv_name}, got {r.status_code}: {r.text}"
        err = r.json()
        assert err["file"] == exp_file
        assert err["row"] == exp_row
        assert exp_substr in err["cause"]
        # Old V2 stays active with zero partial mutations
        assert get_active_version_name(db_session) == "V2"
        active_info = client.get("/api/policy/active").json()
        assert active_info["version_name"] == "V2"
        assert active_info["categories_count"] == 40

    # 4. Also reject policy_cases.csv if passed inside csv_contents, and reject non-positive deadlines
    bad_cases_payload = dict(v3_base)
    bad_cases_payload["policy_cases.csv"] = "test_id,state\n1,NEW\n"
    r_cases = client.post(
        "/api/admin/policy/activate",
        headers=admin_hdrs,
        json={"version_name": "BAD-CASES", "csv_contents": bad_cases_payload},
    )
    assert r_cases.status_code == 400
    assert r_cases.json()["file"] == "policy_cases.csv"
    assert get_active_version_name(db_session) == "V2"

    # Reject non-positive deadline in local_rules.csv via multipart file upload endpoint too
    bad_lr = v3_base["local_rules.csv"].replace(",1,False", ",0,False", 1)
    r_up = client.post(
        "/api/admin/policy/activate-files",
        headers=admin_hdrs,
        data={"version_name": "BAD-LR"},
        files={
            "department_directory": ("department_directory.csv", v3_base["department_directory.csv"].encode("utf-8"), "text/csv"),
            "grievance_category_master": ("grievance_category_master.csv", v3_base["grievance_category_master.csv"].encode("utf-8"), "text/csv"),
            "local_rules": ("local_rules.csv", bad_lr.encode("utf-8"), "text/csv"),
            "fields": ("fields.csv", v3_base["fields.csv"].encode("utf-8"), "text/csv"),
        },
    )
    assert r_up.status_code == 400
    assert r_up.json()["file"] == "local_rules.csv"
    assert get_active_version_name(db_session) == "V2"


def test_open_case_reevaluation_v1_v2_v3_v4_no_duplicate_work_orders_and_closed_untouched(
    db_session, citizen_session
):
    client = TestClient(main.app)
    admin_hdrs = _role_headers(db_session, "admin")
    cit_hdrs = citizen_session["headers"]

    hist_count_before = db_session.query(GrievanceHistory).count()
    assert hist_count_before == 800

    # 1. Lodge open C001 pothole in Nanded under V1 (dept D001, sla=5d)
    r_open = client.post(
        "/api/grievances",
        headers=cit_hdrs,
        json={
            "complaint_text": "Large deep pothole on Station Road Nanded near railway crossing.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
        },
    )
    assert r_open.status_code == 201, r_open.text
    open_ticket = r_open.json()
    gid = open_ticket["grievance_id"]
    orig_sub_date = open_ticket["submission_date"]
    orig_v1_due = open_ticket["sla_due_date"]
    assert open_ticket["original_sla_due_date"] == orig_v1_due
    assert open_ticket["department_id"] == "D001"
    assert open_ticket["sla_days"] == 5

    # Seed a closed ticket and an open Hadgaon C001 ticket (to verify local_rules + closed preservation)
    closed_gid = f"TEST-CLOSED-{uuid.uuid4().hex[:6]}"
    db_session.add(
        LiveGrievance(
            grievance_id=closed_gid,
            complaint_text="Old repaired pothole in Nanded",
            category_id="C001",
            category="Roads and Infrastructure",
            department_id="D001",
            broad_location_taluka="Nanded",
            broad_location_locality="Vazirabad",
            submission_date="2026-12-01 10:00:00",
            resolution_date="2026-12-03 10:00:00",
            sla_due_date="2026-12-06 10:00:00",
            sla_days=5,
            status="Closed",
            policy_version="V1",
        )
    )
    hadgaon_gid = f"TEST-HADGAON-{uuid.uuid4().hex[:6]}"
    db_session.add(
        LiveGrievance(
            grievance_id=hadgaon_gid,
            complaint_text="Pothole near bus stand Hadgaon",
            category_id="C001",
            category="Roads and Infrastructure",
            department_id="D001",
            broad_location_taluka="Hadgaon",
            broad_location_locality="Bus Stand",
            submission_date="2026-12-20 09:00:00",
            sla_due_date="2026-12-25 09:00:00",
            sla_days=5,
            status="In Progress",
            policy_gate_status="AUTO_ROUTED",
            policy_version="V1",
        )
    )
    db_session.commit()

    # 2. Activate V2 at runtime -> C001 Nanded moves to D021 (4d); C001 Hadgaon local rule keeps D001, 3d, require_review=True
    r_v2 = client.post("/api/admin/policy/activate", headers=admin_hdrs, json={"version": "V2"})
    assert r_v2.status_code == 200, r_v2.text

    db_session.expire_all()
    t_open = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()
    assert t_open.grievance_id == gid
    assert t_open.submission_date == orig_sub_date
    assert t_open.department_id == "D021"
    assert t_open.assigned_officer_id is not None
    assert t_open.assigned_officer_name and "Road Inspection Cell" in t_open.assigned_officer_name
    assert t_open.sla_days == 4
    expected_v2_due = (datetime.strptime(orig_sub_date, "%Y-%m-%d %H:%M:%S") + timedelta(days=4)).strftime("%Y-%m-%d %H:%M:%S")
    assert t_open.sla_due_date == expected_v2_due
    assert t_open.original_sla_due_date == orig_v1_due
    assert t_open.original_sla_due_date != t_open.sla_due_date
    assert json.loads(t_open.missing_invalid_fields)[0]["field_id"] == "landmark"

    # Every active department (including specialist D021..D028) must have an active duty officer
    from models import Department
    all_depts = {d.department_id for d in db_session.query(Department).all()}
    staffed_depts = {
        u.department_id
        for u in db_session.query(User).filter(User.role == "officer", User.is_active == True).all()  # noqa: E712
    }
    assert all_depts.issubset(staffed_depts)

    # Simulate an already-unassigned open case in D021 (e.g. from an earlier activation before fix)
    unassigned_gid = f"TEST-UNASSIGNED-{uuid.uuid4().hex[:6]}"
    db_session.add(
        LiveGrievance(
            grievance_id=unassigned_gid,
            complaint_text="Unassigned pothole already in D021",
            category_id="C001",
            category="Roads and Infrastructure",
            department_id="D021",
            broad_location_taluka="Nanded",
            broad_location_locality="Shivaji Nagar",
            submission_date="2026-12-21 10:00:00",
            sla_due_date="2026-12-25 10:00:00",
            sla_days=4,
            status="In Progress",
            policy_gate_status="AUTO_ROUTED",
            policy_version="V2",
            assigned_officer_id=None,
            assigned_officer_name=None,
        )
    )
    db_session.commit()

    # Citizen My Complaints, Citizen Track, Officer Queue/Detail, and Admin views must all match current V2 dept name & deadline
    duty_off = db_session.query(User).filter(User.user_id == t_open.assigned_officer_id).first()
    assert duty_off is not None
    off_token = create_auth_session(
        db_session,
        AuthPrincipal(
            user_id=duty_off.user_id,
            role=duty_off.role,
            name=duty_off.name,
            username=duty_off.username,
            department_id=duty_off.department_id,
        ),
    )
    off_hdrs = {"Authorization": f"Bearer {off_token}"}

    cit_list_item = next(x for x in client.get("/api/grievances", headers=cit_hdrs).json() if x["grievance_id"] == gid)
    cit_detail = client.get(f"/api/grievances/{gid}", headers=cit_hdrs).json()
    cit_track = client.get(f"/api/grievances/track/{gid}", headers=cit_hdrs).json()
    off_list_item = next(x for x in client.get("/api/grievances", headers=off_hdrs).json() if x["grievance_id"] == gid)
    off_detail = client.get(f"/api/grievances/{gid}", headers=off_hdrs).json()
    adm_list_item = next(x for x in client.get("/api/grievances", headers=admin_hdrs).json() if x["grievance_id"] == gid)
    adm_detail = client.get(f"/api/grievances/{gid}", headers=admin_hdrs).json()
    adm_officers = client.get("/api/admin/officers", headers=admin_hdrs).json()
    d021_off_row = next(o for o in adm_officers if o["user_id"] == duty_off.user_id)
    assert d021_off_row["department_name"] == "Road Inspection Cell"

    for payload in (cit_list_item, cit_detail, cit_track, off_list_item, off_detail, adm_list_item, adm_detail):
        assert payload["department_id"] == "D021"
        assert payload["department_name"] == "Road Inspection Cell"
        assert payload["sla_due_date"] == expected_v2_due
        assert payload["sla_days"] == 4
    assert cit_track["sla_deadline"] == expected_v2_due
    for p in (cit_list_item, cit_detail, off_list_item, off_detail, adm_list_item, adm_detail):
        assert p["original_sla_due_date"] == orig_v1_due

    esc_v2 = client.get(f"/api/grievances/{gid}/escalation", headers=cit_hdrs).json()
    assert esc_v2["original_sla_due_date"] == orig_v1_due
    assert esc_v2["revised_sla_due_date"] == expected_v2_due
    assert esc_v2["current_sla_due_date"] == expected_v2_due

    t_had = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == hadgaon_gid).first()
    assert t_had.department_id == "D001"
    assert t_had.sla_days == 3
    assert t_had.local_rule_applied is True
    assert t_had.policy_gate_status == "HUMAN_REVIEW_REQUIRED"
    assert t_had.sla_due_date == "2026-12-23 09:00:00"

    # Closed case is strictly untouched
    t_closed = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == closed_gid).first()
    assert t_closed.department_id == "D001"
    assert t_closed.sla_due_date == "2026-12-06 10:00:00"
    assert t_closed.policy_version == "V1"

    wo_count_v2 = db_session.query(PolicyWorkOrder).filter(PolicyWorkOrder.grievance_id == gid).count()
    case_count_after_v2 = db_session.query(LiveGrievance).count()

    # Re-activating V2 again must create ZERO duplicate cases or work orders, AND must repair unassigned D021 case
    r_v2_again = client.post("/api/admin/policy/activate", headers=admin_hdrs, json={"version": "V2"})
    assert r_v2_again.status_code == 200
    assert db_session.query(LiveGrievance).count() == case_count_after_v2
    assert db_session.query(PolicyWorkOrder).filter(PolicyWorkOrder.grievance_id == gid).count() == wo_count_v2
    db_session.expire_all()
    t_repaired = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == unassigned_gid).first()
    assert t_repaired.assigned_officer_id is not None
    assert t_repaired.assigned_officer_name and "Road Inspection Cell" in t_repaired.assigned_officer_name

    # 3. Citizen answers V2 `landmark` field; now missing_fields == []
    r_ans = client.post(
        f"/api/policy/grievances/{gid}/answers",
        headers=cit_hdrs,
        json={"answers_json": {"landmark": "Railway Crossing Gate 2"}},
    )
    assert r_ans.status_code == 200, r_ans.text
    assert r_ans.json()["missing_fields"] == []

    # 4. Activate V3 -> `landmark` stays answered so V3 asks ONLY for `access_blocked`, SLA becomes 2d, evidence_mode=before_after
    r_v3 = client.post("/api/admin/policy/activate", headers=admin_hdrs, json={"version": "V3"})
    assert r_v3.status_code == 200, r_v3.text
    v3_fields = client.get(f"/api/policy/grievances/{gid}/fields", headers=cit_hdrs).json()
    assert v3_fields["policy_version"] == "V3"
    assert v3_fields["evidence_mode"] == "before_after"
    assert v3_fields["missing_fields"] == ["access_blocked"]
    assert v3_fields["answers"]["landmark"] == "Railway Crossing Gate 2"

    # 5. Activate V4 -> escalation_hours=12|6, sla=3d from ORIGINAL submission_date, missing asks ONLY access_blocked & days_seen
    r_v4 = client.post("/api/admin/policy/activate", headers=admin_hdrs, json={"version": "V4"})
    assert r_v4.status_code == 200, r_v4.text
    v4_fields = client.get(f"/api/policy/grievances/{gid}/fields", headers=cit_hdrs).json()
    assert v4_fields["policy_version"] == "V4"
    assert v4_fields["escalation_hours"] == "12|6"
    assert v4_fields["missing_fields"] == ["access_blocked", "days_seen"]

    db_session.expire_all()
    t_v4 = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()
    expected_v4_due = (datetime.strptime(orig_sub_date, "%Y-%m-%d %H:%M:%S") + timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S")
    assert t_v4.sla_due_date == expected_v4_due
    assert t_v4.original_sla_due_date == orig_v1_due
    assert t_v4.submission_date == orig_sub_date
    esc_v4 = client.get(f"/api/grievances/{gid}/escalation", headers=cit_hdrs).json()
    assert esc_v4["original_sla_due_date"] == orig_v1_due
    assert esc_v4["revised_sla_due_date"] == expected_v4_due

    # Legacy DB row fallback: even if original_sla_due_date was NULL before migration, AuditLog recovers V1 deadline
    t_v4.original_sla_due_date = None
    db_session.commit()
    esc_legacy = client.get(f"/api/grievances/{gid}/escalation", headers=cit_hdrs).json()
    assert esc_legacy["original_sla_due_date"] == orig_v1_due
    assert esc_legacy["revised_sla_due_date"] == expected_v4_due
    assert db_session.query(GrievanceHistory).count() == 800

    # Policy versions log recorded V1 + V2 + V2 + V3 + V4
    ver_log = client.get("/api/policy/versions", headers=admin_hdrs).json()
    assert ver_log["active_version"] == "V4"
    assert len(ver_log["versions"]) >= 4


def test_field_type_validation_evidence_mode_and_affected_sites_narrowing(
    db_session, citizen_session
):
    client = TestClient(main.app)
    admin_hdrs = _role_headers(db_session, "admin")
    cit_hdrs = citizen_session["headers"]

    # Activate V3 first (`affected_sites` range is 1..500; C002 uses evidence_mode=before_after)
    assert client.post("/api/admin/policy/activate", headers=admin_hdrs, json={"version": "V3"}).status_code == 200

    png_1x1 = (
        "data:image/png;base64,"
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    )
    r_c2 = client.post(
        "/api/grievances",
        headers=cit_hdrs,
        json={
            "complaint_text": "Broken footpath tiles near Market Chowk Nanded.",
            "category_id": "C002",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Market Chowk",
            "photo_url": png_1x1,
            "answers_json": {"affected_sites": 250, "access_blocked": True},
        },
    )
    assert r_c2.status_code == 201, r_c2.text
    gid = r_c2.json()["grievance_id"]
    assert json.loads(r_c2.json()["missing_invalid_fields"]) == []

    # Under V3, C002 evidence_mode='before_after' rejects resolving without an after-fix verification photo
    d001_hdrs = _role_headers(db_session, "officer", department_id="D001")
    r_fail = client.patch(
        f"/api/grievances/{gid}/status",
        headers=d001_hdrs,
        json={"status": "Resolved", "resolution_text": "Repaired footpath."},
    )
    assert r_fail.status_code == 400
    assert "before_after" in r_fail.text

    # Passing EXIF-less supporting_photo_url triggers E4 UNCERTAIN hold (409) instead of silently accepting
    r_uncertain = client.patch(
        f"/api/grievances/{gid}/status",
        headers=d001_hdrs,
        json={
            "status": "Proposed Resolved",
            "resolution_text": "Repaired footpath tiles with verification photo.",
            "supporting_photo_url": png_1x1,
        },
    )
    assert r_uncertain.status_code == 409, r_uncertain.text
    assert "UNCERTAIN" in r_uncertain.text

    # Activate V4 -> narrows affected_sites to 1..100, so existing open ticket with 250 becomes invalid on re-evaluation
    open_c2 = client.post(
        "/api/grievances",
        headers=cit_hdrs,
        json={
            "complaint_text": "Sidewalk slabs cracked outside Loha College Gate.",
            "category_id": "C002",
            "broad_location_taluka": "Loha",
            "broad_location_locality": "Loha College Gate",
            "answers_json": {"affected_sites": 250},
        },
    )
    assert open_c2.status_code == 201
    gid_narrow = open_c2.json()["grievance_id"]

    assert client.post("/api/admin/policy/activate", headers=admin_hdrs, json={"version": "V4"}).status_code == 200
    fields_v4 = client.get(f"/api/policy/grievances/{gid_narrow}/fields", headers=cit_hdrs).json()
    assert "affected_sites" in fields_v4["invalid_fields"]
    assert "1..100" in fields_v4["field_errors"]["affected_sites"]

    # Boolean vs integer strict type check in validate_field_answers
    fdefs = {
        "affected_sites": {"field_id": "affected_sites", "prompt": "Count", "field_type": "integer", "constraint": "1..100"},
        "recurring": {"field_id": "recurring", "prompt": "Recurring", "field_type": "boolean", "constraint": ""},
        "impact": {"field_id": "impact", "prompt": "Impact", "field_type": "enum", "constraint": "single|street|area|district"},
        "landmark": {"field_id": "landmark", "prompt": "Landmark", "field_type": "text", "constraint": ""},
    }
    res = validate_field_answers(
        "affected_sites|recurring|impact|landmark",
        {"affected_sites": True, "recurring": "maybe", "impact": "unknown", "landmark": "   "},
        fdefs,
    )
    assert set(res["invalid_fields"]) == {"affected_sites", "recurring", "impact", "landmark"}


def test_scripts_check_policy_batch_evaluator():
    from scripts.check_policy import evaluate_policy_version_cases

    for ver in ("V2", "V3", "V4"):
        rep = evaluate_policy_version_cases(ver, limit=25)
        assert rep["version"] == ver
        assert rep["total_cases"] == 25
        assert rep["demo_date"] == "2026-12-29"
        if ver == "V4":
            assert any(k in rep["escalation_windows"] for k in ("12|6", "48|24"))


def test_admin_only_policy_preview_impact_read_only_and_filter(db_session, restore_v1_after_test):
    client = TestClient(main.app)
    cit_hdrs = _role_headers(db_session, "citizen")
    off_hdrs = _role_headers(db_session, "officer", department_id="D001")
    sup_hdrs = _role_headers(db_session, "supervisor")
    dev_hdrs = _role_headers(db_session, "developer")
    admin_hdrs = _role_headers(db_session, "admin")

    # Seed one open D001 ticket (C001 Nanded -> changes in V2) and one closed D001 ticket (untouched)
    open_gid = f"PREV-OPEN-{uuid.uuid4().hex[:6]}"
    closed_gid = f"PREV-CLOSED-{uuid.uuid4().hex[:6]}"
    db_session.add_all([
        LiveGrievance(
            grievance_id=open_gid,
            complaint_text="Deep pothole near Nanded Station",
            category_id="C001",
            category="Roads and Infrastructure",
            department_id="D001",
            broad_location_taluka="Nanded",
            broad_location_locality="Station Road",
            submission_date="2026-12-20 10:00:00",
            sla_due_date="2026-12-25 10:00:00",
            sla_days=5,
            status="In Progress",
            policy_gate_status="AUTO_ROUTED",
            policy_version="V1",
        ),
        LiveGrievance(
            grievance_id=closed_gid,
            complaint_text="Already closed road work",
            category_id="C001",
            category="Roads and Infrastructure",
            department_id="D001",
            broad_location_taluka="Nanded",
            broad_location_locality="Vazirabad",
            submission_date="2026-12-10 10:00:00",
            sla_due_date="2026-12-15 10:00:00",
            sla_days=5,
            status="Closed",
            policy_gate_status="AUTO_ROUTED",
            policy_version="V1",
        ),
    ])
    db_session.commit()

    # Non-admins strictly get 403 on preview endpoints
    for hdrs in (cit_hdrs, off_hdrs, sup_hdrs, dev_hdrs):
        assert client.post("/api/admin/policy/preview", headers=hdrs, json={"version": "V2"}).status_code == 403
        assert (
            client.post(
                "/api/admin/policy/preview-files",
                headers=hdrs,
                data={"version_name": "V2"},
                files={
                    "department_directory": ("department_directory.csv", b"a", "text/csv"),
                    "grievance_category_master": ("grievance_category_master.csv", b"b", "text/csv"),
                    "local_rules": ("local_rules.csv", b"c", "text/csv"),
                    "fields": ("fields.csv", b"d", "text/csv"),
                },
            ).status_code
            == 403
        )

    pv_before = db_session.query(PolicyVersion).count()
    wo_before = db_session.query(PolicyWorkOrder).count()
    ir_before = db_session.query(InfoRequest).count()
    al_before = db_session.query(AuditLog).count()

    # Invalid uploaded CSV fails validation with 400 and writes ZERO rows (not even REJECTED log)
    v2_files = load_policy_csv_texts_from_dir(get_policy_root_dir() / "V2")
    bad_files = dict(v2_files)
    bad_files["fields.csv"] = "field_id,prompt,type,constraint\nf1,Bad,invalidtype,\n"
    r_bad = client.post(
        "/api/admin/policy/preview-files",
        headers=admin_hdrs,
        data={"version_name": "V2-BAD"},
        files={
            "department_directory": ("department_directory.csv", bad_files["department_directory.csv"].encode("utf-8"), "text/csv"),
            "grievance_category_master": ("grievance_category_master.csv", bad_files["grievance_category_master.csv"].encode("utf-8"), "text/csv"),
            "local_rules": ("local_rules.csv", bad_files["local_rules.csv"].encode("utf-8"), "text/csv"),
            "fields": ("fields.csv", bad_files["fields.csv"].encode("utf-8"), "text/csv"),
        },
    )
    assert r_bad.status_code == 400
    assert r_bad.json()["file"] == "fields.csv"

    # Valid V2 preview (All departments)
    r_prev = client.post("/api/admin/policy/preview", headers=admin_hdrs, json={"version": "V2"})
    assert r_prev.status_code == 200, r_prev.text
    pv = r_prev.json()
    assert pv["read_only"] is True
    assert pv["active_version"] == "V1"
    changed_ids = {c["grievance_id"] for c in pv["changed_cases"]}
    assert open_gid in changed_ids
    assert closed_gid not in changed_ids
    item = next(c for c in pv["changed_cases"] if c["grievance_id"] == open_gid)
    assert item["old_department_name"] == "Public Works Department"
    assert item["new_department_name"] == "Road Inspection Cell"
    assert item["old_sla_due_date"] == "2026-12-25 10:00:00"
    assert item["new_sla_due_date"] == "2026-12-24 10:00:00"
    assert any(q["field_id"] == "landmark" for q in item["new_questions"])

    # Filter by current department: D001 includes open_gid, D002 excludes it
    r_prev_d1 = client.post("/api/admin/policy/preview", headers=admin_hdrs, json={"version": "V2", "department_id": "D001"})
    assert r_prev_d1.status_code == 200
    assert open_gid in {c["grievance_id"] for c in r_prev_d1.json()["changed_cases"]}

    r_prev_d2 = client.post("/api/admin/policy/preview", headers=admin_hdrs, json={"version": "V2", "department_id": "D002"})
    assert r_prev_d2.status_code == 200
    assert open_gid not in {c["grievance_id"] for c in r_prev_d2.json()["changed_cases"]}

    # Multipart preview-files works for valid V2 CSVs too
    r_prev_files = client.post(
        "/api/admin/policy/preview-files",
        headers=admin_hdrs,
        data={"version_name": "V2-UPLOAD", "department_id": "D001"},
        files={
            "department_directory": ("department_directory.csv", v2_files["department_directory.csv"].encode("utf-8"), "text/csv"),
            "grievance_category_master": ("grievance_category_master.csv", v2_files["grievance_category_master.csv"].encode("utf-8"), "text/csv"),
            "local_rules": ("local_rules.csv", v2_files["local_rules.csv"].encode("utf-8"), "text/csv"),
            "fields": ("fields.csv", v2_files["fields.csv"].encode("utf-8"), "text/csv"),
        },
    )
    assert r_prev_files.status_code == 200, r_prev_files.text
    assert open_gid in {c["grievance_id"] for c in r_prev_files.json()["changed_cases"]}

    # Strictly zero DB writes occurred across all preview calls
    db_session.expire_all()
    t_still_v1 = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == open_gid).first()
    assert t_still_v1.department_id == "D001"
    assert t_still_v1.sla_due_date == "2026-12-25 10:00:00"
    assert t_still_v1.policy_version == "V1"
    assert get_active_version_name(db_session) == "V1"
    assert db_session.query(PolicyVersion).count() == pv_before
    assert db_session.query(PolicyWorkOrder).count() == wo_before
    assert db_session.query(InfoRequest).count() == ir_before
    assert db_session.query(AuditLog).count() == al_before
