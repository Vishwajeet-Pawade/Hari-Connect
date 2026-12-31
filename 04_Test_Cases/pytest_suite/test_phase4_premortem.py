import re
import pytest
from unittest.mock import MagicMock
from datetime import datetime, timedelta

from models import LiveGrievance, AuditLog
from agents.sla_predictor import SLAPredictor

@pytest.fixture
def predictor():
    """Provides an initialized SLAPredictor instance."""
    return SLAPredictor()

def count_sentences(text: str) -> int:
    """Helper to count sentences ending with ., !, or ?."""
    sentences = [s.strip() for s in re.split(r'[.!?]+(?:\s+|$)', text) if s.strip()]
    return len(sentences)

def test_scope_green_and_yellow_skip_premortem(predictor):
    """
    User Requirement: Pre-mortem explanation is generated ONLY for Orange and Red tickets.
    Green and Yellow tickets must return premortem_generated = False.
    """
    # Test GREEN
    res_green = predictor.generate_premortem_explanation(
        risk=0.35,
        sample_size=20,
        breach_count=7,
        fallback_level="L3_category",
        days_elapsed=1.0,
        sla_days=7,
        tier="GREEN",
        category="Sanitation",
        taluka="Nanded",
        department_id="D002"
    )
    assert res_green["premortem_generated"] is False
    assert res_green["premortem_explanation"] is None
    assert "Orange and Red" in res_green["reason"]

    # Test YELLOW
    res_yellow = predictor.generate_premortem_explanation(
        risk=0.68,
        sample_size=15,
        breach_count=9,
        fallback_level="L3_category",
        days_elapsed=2.0,
        sla_days=7,
        tier="YELLOW",
        category="Water Supply",
        taluka="Kandhar",
        department_id="D001"
    )
    assert res_yellow["premortem_generated"] is False
    assert res_yellow["premortem_explanation"] is None
    assert "Orange and Red" in res_yellow["reason"]

def test_template_evidence_wording_and_safe_action(predictor):
    """
    Fixes 1 & 4:
    - Generic safe action: 'Review with the responsible department, confirm an assigned owner, and set an agreed completion date.'
    - Evidence-level wording: 'N resolved cases in this category' for L3, 'overall average of all resolved cases' for L4.
    - Avoids 'will likely breach' and avoids 'dispatch field inspection team'.
    """
    predictor.client = None

    # 1. Test L3 evidence level
    res_l3 = predictor.generate_premortem_explanation(
        risk=0.885,
        sample_size=17,
        breach_count=15,
        fallback_level="L3_category",
        days_elapsed=2.5,
        sla_days=7,
        tier="RED",
        category="Road Maintenance - Potholes",
        taluka="Bhokar",
        department_id="D003",
        grievance_id="TEST-L3-001"
    )
    exp_l3 = res_l3["premortem_explanation"]
    assert exp_l3.startswith("[ESTIMATE]")
    assert "17 resolved cases in this category" in exp_l3
    # 15 breaches out of 17 cases = 88.2% historical breach rate (never exceeds breach_count / sample_size)
    assert "88.2%" in exp_l3
    assert "has an elevated risk of delay" in exp_l3
    assert "Review with the responsible department (D003), confirm an assigned owner, and set an agreed completion date." in exp_l3
    assert "will likely breach" not in exp_l3
    assert "dispatch field inspection" not in exp_l3
    assert count_sentences(exp_l3) == 2

    # 2. Test L4 dataset prior evidence level
    res_l4 = predictor.generate_premortem_explanation(
        risk=0.765,
        sample_size=372,
        breach_count=240,
        fallback_level="L4_dataset_prior",
        days_elapsed=2.0,
        sla_days=7,
        tier="ORANGE",
        category="Rare Municipal License",
        taluka="Degloor",
        department_id="D005",
        grievance_id="TEST-L4-001"
    )
    exp_l4 = res_l4["premortem_explanation"]
    assert "the overall average of all resolved cases across the district" in exp_l4
    # 240 breaches out of 372 cases = 64.5% historical breach rate
    assert "64.5%" in exp_l4
    assert "Review with the responsible department (D005)" in exp_l4
    assert count_sentences(exp_l4) == 2

def test_gemini_mocked_llm_generation(predictor, db_session):
    """
    Tests valid Gemini LLM output handling:
    - Enforces [ESTIMATE] prefix
    - Enforces exactly 2 sentences
    - Sets actor to model name
    - Logs AI_SYSTEM audit entry with risk_score and sample_size
    """
    mock_response = MagicMock()
    mock_response.text = (
        "[ESTIMATE] Based on 24 resolved cases in this category showing an 82.5% delay rate and 3.0 days elapsed, "
        "this Road Repairs grievance has an elevated risk of delay. "
        "Recommended Action: Review with the responsible department (D003), confirm an assigned owner, and establish an agreed completion date."
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response
    predictor.client = mock_client
    predictor.gemini_model = "gemini-2.5-flash"

    res = predictor.generate_premortem_explanation(
        risk=0.825,
        sample_size=24,
        breach_count=19,
        fallback_level="L3_category",
        days_elapsed=3.0,
        sla_days=7,
        tier="RED",
        category="Road Repairs",
        taluka="Bhokar",
        department_id="D003",
        grievance_id="TEST-LLM-001",
        db=db_session
    )

    assert res["premortem_generated"] is True
    assert res["premortem_actor"] == "gemini-2.5-flash"
    assert res["premortem_explanation"].startswith("[ESTIMATE]")
    assert count_sentences(res["premortem_explanation"]) == 2

    # Check audit log written
    audit = db_session.query(AuditLog).filter(
        AuditLog.grievance_id == "TEST-LLM-001",
        AuditLog.tool_action == "SLA_PREMORTEM_EXPLANATION"
    ).first()
    assert audit is not None
    assert audit.actor == "AI_SYSTEM"
    assert audit.model == "gemini-2.5-flash"
    assert audit.risk_score == 0.825
    assert audit.sample_size == 24
    assert "Pre-mortem explanation" in audit.reasoning

def test_validation_discards_different_percentage(predictor):
    """
    Fix 3: If output contains a percentage different from the computed risk,
    discard it and use the template fallback.
    """
    # LLM hallucinates 99.0% instead of computed 82.5%
    mock_response = MagicMock()
    mock_response.text = (
        "[ESTIMATE] This ticket has a 99.0% chance of failure due to severe systemic backlog. "
        "Recommended Action: Review with the responsible department."
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response
    predictor.client = mock_client

    res = predictor.generate_premortem_explanation(
        risk=0.825,
        sample_size=20,
        breach_count=16,
        fallback_level="L3_category",
        days_elapsed=2.0,
        sla_days=7,
        tier="RED",
        category="Water Pipeline",
        taluka="Nanded",
        department_id="D001"
    )

    # Must be discarded and fallen back to template (16/20 = 80.0% historical breach rate)
    assert res["premortem_generated"] is True
    assert res["premortem_actor"] == "Template Fallback"
    assert "80.0%" in res["premortem_explanation"]
    assert "99.0%" not in res["premortem_explanation"]

def test_validation_discards_wrong_sentence_count(predictor):
    """
    Fix 3: If output is not exactly 2 sentences, discard it and use template.
    """
    # 3 sentences instead of 2
    mock_response = MagicMock()
    mock_response.text = (
        "[ESTIMATE] Delay risk is 82.5% for this grievance. "
        "This is caused by delayed parts. "
        "Recommended Action: Review with department."
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response
    predictor.client = mock_client

    res = predictor.generate_premortem_explanation(
        risk=0.825,
        sample_size=20,
        breach_count=16,
        fallback_level="L3_category",
        days_elapsed=2.0,
        sla_days=7,
        tier="RED",
        category="Water Pipeline",
        taluka="Nanded",
        department_id="D001"
    )

    assert res["premortem_generated"] is True
    assert res["premortem_actor"] == "Template Fallback"
    assert count_sentences(res["premortem_explanation"]) == 2

def test_validation_discards_deprioritise_or_close(predictor):
    """
    Fix 2 & 3: Never suggest rejecting, closing, or deprioritising a ticket.
    If LLM suggests this, discard it and use template.
    """
    mock_response = MagicMock()
    mock_response.text = (
        "[ESTIMATE] Based on 82.5% delay risk, this ticket is unresolvable within deadline. "
        "Recommended Action: We suggest closing and rejecting this ticket."
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response
    predictor.client = mock_client

    res = predictor.generate_premortem_explanation(
        risk=0.825,
        sample_size=20,
        breach_count=16,
        fallback_level="L3_category",
        days_elapsed=2.0,
        sla_days=7,
        tier="RED",
        category="Water Pipeline",
        taluka="Nanded",
        department_id="D001"
    )

    assert res["premortem_generated"] is True
    assert res["premortem_actor"] == "Template Fallback"
    assert "reject" not in res["premortem_explanation"].lower()
    assert "closing" not in res["premortem_explanation"].lower()

def test_validation_discards_unprovided_numbers(predictor):
    """
    Addition 1: Reject any number in the output that is not one of
    the provided facts (sample size, breach count, SLA days, days elapsed, risk %).
    """
    mock_client = MagicMock()
    # LLM hallucinates unprovided numbers "48" and "5"
    mock_client.models.generate_content.return_value.text = (
        "[ESTIMATE] Based on 20 resolved cases showing an 82.5% breach rate, 5 field teams are required within 48 hours. "
        "Recommended Action: Review with the responsible department (D001), confirm an assigned owner, and set an agreed completion date."
    )
    predictor.client = mock_client

    res = predictor.generate_premortem_explanation(
        risk=0.825,
        sample_size=20,
        breach_count=16,
        fallback_level="L3_category",
        days_elapsed=2.0,
        sla_days=7,
        tier="RED",
        category="Sanitation",
        taluka="Nanded",
        department_id="D001",
        grievance_id="GRV-TEST-001"
    )

    # Must be discarded and fallback to template because 48 and 5 were not provided facts (16/20 = 80.0%)
    assert res["premortem_generated"] is True
    assert res["premortem_actor"] == "Template Fallback"
    assert "48" not in res["premortem_explanation"]
    assert "5 field teams" not in res["premortem_explanation"]
    assert "80.0%" in res["premortem_explanation"]

def test_citizen_privacy_no_pii_or_complaint_sent_to_gemini(predictor):
    """
    Fix 5: Confirm that nothing about the citizen (name, contact, complaint text)
    is sent to Gemini.
    """
    captured_prompt = {}

    def mock_generate(model, contents):
        captured_prompt["prompt"] = contents
        mock_res = MagicMock()
        mock_res.text = (
            "[ESTIMATE] Based on 20 resolved cases in this category showing an 82.5% breach rate, delay risk is elevated. "
            "Recommended Action: Review with the responsible department (D001), confirm an assigned owner, and set an agreed completion date."
        )
        return mock_res

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = mock_generate
    predictor.client = mock_client

    # Even if hypothetical citizen info existed in ticket context:
    predictor.generate_premortem_explanation(
        risk=0.825,
        sample_size=20,
        breach_count=16,
        fallback_level="L3_category",
        days_elapsed=2.0,
        sla_days=7,
        tier="RED",
        category="Sanitation Drainage",
        taluka="Kandhar",
        department_id="D002",
        grievance_id="GRV-LIVE-SECRET-01"
    )

    prompt_text = captured_prompt.get("prompt", "")
    assert prompt_text != ""

    # Sensitive/PII checks
    citizen_pii_terms = [
        "Ramesh", "Suresh", "Patil", "Sharma", "9876543210", "contact", "citizen_name",
        "phone", "complaint_text", "citizen_contact", "confidential"
    ]
    for term in citizen_pii_terms:
        assert term.lower() not in prompt_text.lower(), f"Citizen PII or raw complaint term '{term}' leaked into prompt!"

    # Allowed technical context should be present
    assert "Sanitation Drainage" in prompt_text
    assert "Kandhar" in prompt_text
    assert "D002" in prompt_text
    assert "82.5%" in prompt_text

def test_api_premortem_endpoint_and_db_persistence(db_session, officer_headers):
    """
    Tests POST /api/sla/premortem/{id}:
    - Generates pre-mortem for Orange/Red live grievance
    - Persists sla_premortem_explanation and sla_premortem_actor in database
    """
    from fastapi.testclient import TestClient
    from main import app
    import main

    client = TestClient(app)

    ticket = LiveGrievance(
        grievance_id="TEST-LIVE-PM-01",
        complaint_text="Major drain overflow in Bhokar main market area.",
        category_id="C003",
        category="Sanitation - Drainage",
        department_id="D002",
        broad_location_taluka="Bhokar",
        broad_location_locality="Main Market",
        submission_date=(datetime.now() - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
        sla_days=7,
        status="In Progress",
        priority="HIGH"
    )
    db_session.add(ticket)
    db_session.commit()

    orig_client = main.sla_predictor.client
    main.sla_predictor.client = None
    try:
        from auth import create_auth_session, AuthPrincipal
        sup_tok = create_auth_session(db_session, AuthPrincipal(user_id="USR-TEST-SUP-PM1", role="supervisor", name="Test Supervisor", username="test_sup_pm1"))
        response = client.post("/api/sla/premortem/TEST-LIVE-PM-01", headers={"Authorization": f"Bearer {sup_tok}"})
        assert response.status_code == 200
        data = response.json()

        assert data["grievance_id"] == "TEST-LIVE-PM-01"
        assert data["label"] == "ESTIMATE"
        assert data["premortem_generated"] is True
        assert data["premortem_explanation"].startswith("[ESTIMATE]")
    finally:
        main.sla_predictor.client = orig_client

    db_session.expire_all()
    updated_ticket = db_session.query(LiveGrievance).filter(
        LiveGrievance.grievance_id == "TEST-LIVE-PM-01"
    ).first()
    assert updated_ticket.sla_premortem_explanation is not None
    assert updated_ticket.sla_premortem_explanation.startswith("[ESTIMATE]")
    assert updated_ticket.sla_premortem_actor is not None

def test_scheduler_generates_premortem_for_escalated_ticket(predictor, db_session):
    """
    Tests that evaluate_and_escalate_live_tickets automatically creates and attaches
    the pre-mortem explanation for Orange and Red tickets during regular execution.
    """
    predictor.client = None
    ticket = LiveGrievance(
        grievance_id="TEST-SCHED-PM-01",
        complaint_text="Severe water supply interruption for 3 days.",
        category_id="C001",
        category="Water Supply",
        department_id="D001",
        broad_location_taluka="Kandhar",
        submission_date=(datetime.now() - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
        sla_days=7,
        status="In Progress",
        priority="HIGH"
    )
    db_session.add(ticket)
    db_session.commit()

    result = predictor.evaluate_and_escalate_live_tickets(db=db_session)
    assert result["status"] == "COMPLETED"

    db_session.expire_all()
    evaluated = db_session.query(LiveGrievance).filter(
        LiveGrievance.grievance_id == "TEST-SCHED-PM-01"
    ).first()

    assert evaluated.sla_alert_tier in ("ORANGE", "RED")
    assert evaluated.sla_premortem_explanation is not None
    assert evaluated.sla_premortem_explanation.startswith("[ESTIMATE]")
    assert count_sentences(evaluated.sla_premortem_explanation) == 2
    assert evaluated.sla_premortem_actor in ("Template Fallback", "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.8-flash", "gemini-2.5-flash", predictor.gemini_model)
    assert "responsible department" in evaluated.sla_premortem_explanation.lower()
    assert "assigned owner" in evaluated.sla_premortem_explanation.lower()

def test_wording_category_name_and_submitted_today(predictor):
    """
    User Requirement:
    1. Show category name instead of category ID in the template and prompt.
    2. Write 'submitted today' when days elapsed is 0.
    """
    predictor.client = None  # Use template to test exact wording generation

    # Pass category_id='C001' and category='C001'
    res = predictor.generate_premortem_explanation(
        risk=0.885,
        sample_size=17,
        breach_count=15,
        fallback_level="L3_category",
        days_elapsed=0.0,
        sla_days=5,
        tier="RED",
        category="C001",
        category_id="C001",
        taluka="Bhokar",
        department_id="D001",
        grievance_id="TEST-WORDING-001"
    )

    exp = res["premortem_explanation"]
    assert exp.startswith("[ESTIMATE]")
    # Must show category name 'Roads and Infrastructure', NOT 'C001'
    assert "Roads and Infrastructure" in exp
    assert "C001" not in exp
    # Must write 'submitted today' when days_elapsed is 0
    assert "submitted today" in exp
    assert "0.0 days elapsed" not in exp
    assert count_sentences(exp) == 2

def test_sentence_word_limit_under_30_words(predictor):
    """Verifies candidate validation rejects LLM output where a sentence exceeds 30 words."""
    mock_client = MagicMock()
    # Sentence 1 has 38 words (exceeds 30-word limit)
    mock_client.models.generate_content.return_value.text = (
        "[ESTIMATE] Based on 20 resolved cases in this category showing an 82.5% breach rate and having been submitted today with a 7-day window, this complex grievance located in Nanded district exhibits an exceptionally elevated probability of substantial operational delays. "
        "Recommended Action: Review with the responsible department (D001), confirm an assigned owner, and set an agreed completion date."
    )
    predictor.client = mock_client

    res = predictor.generate_premortem_explanation(
        risk=0.825,
        sample_size=20,
        breach_count=16,
        fallback_level="L3_category",
        days_elapsed=0.0,
        sla_days=7,
        tier="RED",
        category="Sanitation",
        taluka="Nanded",
        department_id="D001",
        grievance_id="GRV-WORD-LIMIT-01"
    )

    # Must be discarded and fallback to template because Sentence 1 exceeded 30 words
    assert res["premortem_generated"] is True
    assert res["premortem_actor"] == "Template Fallback"

def test_premortem_cached_once_per_ticket_per_tier(db_session, predictor, officer_headers):
    """
    Item 1: Confirm the pre-mortem is generated once per ticket per tier and stored in the database.
    Opening the dashboard or calling the risk endpoint must never call Gemini again.
    """
    from fastapi.testclient import TestClient
    from main import app, get_db
    import main

    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)
    try:
        ticket = LiveGrievance(
            grievance_id="TEST-CACHE-ONCE-01",
            complaint_text="Sewer leak on main street",
            category_id="C003",
            category="Drainage and Flooding",
            department_id="D003",
            broad_location_taluka="Bhokar",
            submission_date=(datetime.now() - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
            sla_days=7,
            status="In Progress",
            priority="HIGH",
            sla_alert_tier="RED",
            sla_last_alerted_tier="RED",
            sla_premortem_explanation="[ESTIMATE] Cached explanation stored in database. Recommended Action: Review with D003.",
            sla_premortem_actor="gemini-2.5-flash"
        )
        # Populate generation facts matching current facts so premortem_matches_facts succeeds
        calc = predictor.calculate_sla(
            submission_date_str=ticket.submission_date,
            sla_days=ticket.sla_days,
            category_id=ticket.category_id,
            taluka=ticket.broad_location_taluka,
            department_id=ticket.department_id,
            sensitive=False
        )
        ticket.sla_risk_score = calc["risk"]
        ticket.sla_alert_tier = calc["alert_tier"]
        ticket.sla_premortem_risk = round(calc["risk"], 4)
        ticket.sla_premortem_sample_size = calc["sample_size"]
        ticket.sla_premortem_breach_count = calc["breach_count"]
        ticket.sla_premortem_days_elapsed = round(calc["days_elapsed"], 2)
        db_session.add(ticket)
        db_session.commit()

        from models import User
        from auth import hash_password, create_auth_session, AuthPrincipal
        off_d3 = User(
            user_id="USR-TEST-D3-CACHE",
            role="officer",
            name="D003 Cache Officer",
            username="test_d3_cache",
            department_id="D003",
            password_hash=hash_password("TempPass#123"),
            is_active=True,
            created_by="PYTEST",
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        db_session.merge(off_d3)
        db_session.commit()
        d3_tok = create_auth_session(db_session, AuthPrincipal(user_id=off_d3.user_id, role="officer", name=off_d3.name, username=off_d3.username, department_id="D003"))
        d3_headers = {"Authorization": f"Bearer {d3_tok}"}

        # 1. Calling risk endpoint GET /api/sla/risk/{id} returns cached explanation without calling Gemini
        res_risk = client.get("/api/sla/risk/TEST-CACHE-ONCE-01", headers=d3_headers)
        assert res_risk.status_code == 200
        assert res_risk.json()["premortem_explanation"] == "[ESTIMATE] Cached explanation stored in database. Recommended Action: Review with D003."

        # 2. Calling dashboard GET /api/grievances never calls Gemini and preserves pre-mortem
        res_dash = client.get("/api/grievances", headers=d3_headers)
        assert res_dash.status_code == 200
        t_dash = next(t for t in res_dash.json() if t["grievance_id"] == "TEST-CACHE-ONCE-01")
        assert t_dash["sla_premortem_explanation"] == "[ESTIMATE] Cached explanation stored in database. Recommended Action: Review with D003."

        # 3. Calling POST /api/sla/premortem/{id} for already-evaluated ticket returns cached DB explanation
        res_pm = client.post("/api/sla/premortem/TEST-CACHE-ONCE-01", headers=d3_headers)
        assert res_pm.status_code == 200
        assert res_pm.json()["premortem_explanation"] == "[ESTIMATE] Cached explanation stored in database. Recommended Action: Review with D003."
        assert res_pm.json()["premortem_actor"] == "gemini-2.5-flash"
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_premortem_regenerates_when_stored_facts_differ(db_session, predictor, officer_headers):
    """
    User Requirement: Regenerate the pre-mortem when the tier changes OR
    when the stored risk, sample size, breach count or days elapsed no longer match current facts.
    Store those facts next to the text.
    """
    from fastapi.testclient import TestClient
    from main import app, get_db

    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)
    try:
        # Ticket created with stale pre-mortem from earlier run (e.g. 6.5 days elapsed, 100% risk)
        ticket = LiveGrievance(
            grievance_id="TEST-STALE-FACTS-01",
            complaint_text="Garbage pile near chowk",
            category_id="C007",
            category="Sanitation and Waste",
            department_id="D003",
            broad_location_taluka="Nanded",
            submission_date=(datetime.now() - timedelta(hours=12)).strftime("%Y-%m-%d %H:%M:%S"), # ~0.5 days ago
            sla_days=4,
            status="In Progress",
            priority="HIGH",
            sla_alert_tier="ORANGE",
            sla_premortem_explanation="[ESTIMATE] Based on 13 resolved cases showing an 100.0% historical breach rate and 6.5 days elapsed out of the 4-day SLA window, this has elevated risk.",
            sla_premortem_actor="Template Fallback",
            sla_premortem_risk=1.0, # Stale risk!
            sla_premortem_sample_size=13,
            sla_premortem_breach_count=10,
            sla_premortem_days_elapsed=6.5 # Stale days elapsed!
        )
        db_session.add(ticket)
        db_session.commit()

        # Calling GET /api/sla/risk/TEST-STALE-FACTS-01 must detect mismatch and regenerate (D003 officer)
        from models import User
        from auth import hash_password, create_auth_session, AuthPrincipal
        db_session.merge(User(
            user_id="USR-TEST-D3-STALE",
            role="officer",
            name="D003 Officer",
            username="test_d3_stale",
            department_id="D003",
            password_hash=hash_password("TempPass#123"),
            is_active=True,
            created_by="PYTEST",
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ))
        db_session.commit()
        d3_tok = create_auth_session(db_session, AuthPrincipal(user_id="USR-TEST-D3-STALE", role="officer", name="D003 Officer", username="test_d3_stale", department_id="D003"))
        res = client.get("/api/sla/risk/TEST-STALE-FACTS-01", headers={"Authorization": f"Bearer {d3_tok}"})
        assert res.status_code == 200
        data = res.json()
        new_exp = data["premortem_explanation"]
        # The regenerated explanation must NOT have 6.5 days elapsed, but ~0.5 days
        assert "6.5 days elapsed" not in new_exp
        assert "0.5 days elapsed" in new_exp
        # Must NOT say 100.0% historical breach rate (10/13 = 76.9%)
        assert "100.0%" not in new_exp
        assert "76.9%" in new_exp
        # Database row must now store the new facts next to the text
        db_session.refresh(ticket)
        assert ticket.sla_premortem_sample_size == 13
        assert ticket.sla_premortem_breach_count == 10
        assert abs(ticket.sla_premortem_days_elapsed - 0.5) < 0.15
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_premortem_numbers_match_risk_endpoint_facts(db_session, predictor, officer_headers):
    """
    User Requirement: The numbers in the pre-mortem must match the risk endpoint's facts.
    (sample size, breach count / historical breach rate, SLA days, days elapsed).
    """
    from fastapi.testclient import TestClient
    from main import app, get_db

    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)
    try:
        # Ticket submitted 1 day ago in elevated risk tier (C007 Sanitation, ORANGE tier)
        ticket = LiveGrievance(
            grievance_id="TEST-NUM-MATCH-01",
            complaint_text="Waste pile overflowing",
            category_id="C007",
            category="Sanitation and Waste",
            department_id="D003",
            broad_location_taluka="Nanded",
            submission_date=(datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),
            sla_days=4,
            status="In Progress",
            priority="HIGH"
        )
        db_session.add(ticket)
        db_session.commit()

        from models import User
        from auth import hash_password, create_auth_session, AuthPrincipal
        db_session.merge(User(
            user_id="USR-TEST-D3-NUM",
            role="officer",
            name="D003 Officer",
            username="test_d3_num",
            department_id="D003",
            password_hash=hash_password("TempPass#123"),
            is_active=True,
            created_by="PYTEST",
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ))
        db_session.commit()
        d3_tok = create_auth_session(db_session, AuthPrincipal(user_id="USR-TEST-D3-NUM", role="officer", name="D003 Officer", username="test_d3_num", department_id="D003"))
        res = client.get("/api/sla/risk/TEST-NUM-MATCH-01", headers={"Authorization": f"Bearer {d3_tok}"})
        assert res.status_code == 200
        data = res.json()
        exp = data["premortem_explanation"]
        assert exp is not None

        sample_size = data["sample_size"]
        breach_count = data["breach_count"]
        sla_days = data["sla_days"]
        hist_rate = round(breach_count / sample_size * 100, 1)

        # Facts in explanation must match endpoint
        assert f"{sample_size} resolved cases" in exp
        assert f"{hist_rate:.1f}%" in exp
        assert f"{sla_days}-day SLA window" in exp
        assert "1.0 days elapsed" in exp
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_sla_breach_risk_cannot_show_when_elapsed_under_75(predictor):
    """
    User Requirement: sla_breach_risk cannot show when elapsed_ratio is under 0.75,
    even for tickets in RED or ORANGE tier.
    """
    now = datetime.now()
    # Ticket submitted 0.5 days ago with 4-day SLA window (ratio = 0.5 / 4 = 0.125 < 0.75)
    # in an elevated risk category (ORANGE / RED)
    sub_date = (now - timedelta(hours=12)).strftime("%Y-%m-%d %H:%M:%S")
    calc = predictor.calculate_sla(
        submission_date_str=sub_date,
        sla_days=4,
        category_id="C007", # High baseline delay risk
        taluka="Nanded",
        department_id="D003",
        sensitive=False
    )
    assert calc["alert_tier"] in ("ORANGE", "RED")
    assert calc["elapsed_ratio"] < 0.75
    # The old flag MUST be False!
    assert calc["sla_breach_risk"] is False

    # Conversely, when elapsed_ratio >= 0.75 (e.g. 3.2 days elapsed out of 4)
    sub_date_late = (now - timedelta(days=3, hours=5)).strftime("%Y-%m-%d %H:%M:%S")
    calc_late = predictor.calculate_sla(
        submission_date_str=sub_date_late,
        sla_days=4,
        category_id="C007",
        taluka="Nanded",
        department_id="D003",
        sensitive=False
    )
    assert calc_late["elapsed_ratio"] >= 0.75
    assert calc_late["sla_breach_risk"] is True


def test_historical_breach_rate_grammar_and_ceiling(predictor):
    """
    User Requirement:
    - Never print a breach rate above what breach_count / sample_size gives.
    - Fix 'an 100.0%' to 'a 100.0%' (a / an grammar).
    """
    # 1. 100.0% breach rate must use 'a 100.0%', not 'an 100.0%'
    res_100 = predictor.generate_premortem_explanation(
        risk=1.0,
        sample_size=10,
        breach_count=10, # 10/10 = 100.0%
        fallback_level="L3_category",
        days_elapsed=1.0,
        sla_days=4,
        tier="RED",
        category="Sanitation",
        taluka="Nanded",
        department_id="D003"
    )
    exp_100 = res_100["premortem_explanation"]
    assert "a 100.0% historical breach rate" in exp_100
    assert "an 100.0%" not in exp_100

    # 2. When risk is 1.0 (overdue), historical breach rate must remain 10/13 = 76.9%
    res_cap = predictor.generate_premortem_explanation(
        risk=1.0,
        sample_size=13,
        breach_count=10, # 10/13 = 76.9%
        fallback_level="L3_category",
        days_elapsed=6.5,
        sla_days=4,
        tier="RED",
        category="Sanitation",
        taluka="Nanded",
        department_id="D003"
    )
    exp_cap = res_cap["premortem_explanation"]
    assert "76.9% historical breach rate" in exp_cap
    assert "100.0% historical breach rate" not in exp_cap


def test_premortem_generated_at_ticket_creation(db_session, citizen_session):
    """
    User Requirement:
    Generate the real pre-mortem (with sample size, breach rate, days elapsed)
    at ticket creation for Orange/Red tickets, so new cards do not show the
    generic 'Based on historical empirical delay patterns' text.
    """
    from fastapi.testclient import TestClient
    from main import app

    client = TestClient(app)

    payload = {
        "complaint_text": "Massive deep potholes on Station Road near government hospital causing severe vehicular accidents.",
        "category_id": "C001",
        "broad_location_taluka": "Nanded",
        "broad_location_locality": "Station Road",
        "citizen_name": "Deepak Shinde",
        "citizen_contact": citizen_session["phone"],
        "priority": "HIGH"
    }

    res = client.post("/api/grievances", headers=citizen_session["headers"], json=payload)
    assert res.status_code == 201
    data = res.json()

    # Verify risk tier is elevated (ORANGE or RED for C001 in Nanded)
    assert data["sla_alert_tier"] in ("ORANGE", "RED")
    assert data["sla_premortem_explanation"] is not None
    assert data["sla_premortem_actor"] is not None

    exp = data["sla_premortem_explanation"]
    assert exp.startswith("[ESTIMATE]")
    # Must contain exact empirical facts: sample size, breach rate, submitted today
    assert f"{data['sla_sample_size']} resolved cases" in exp
    assert "historical breach rate" in exp
    assert "submitted today" in exp
    # Must NOT be the generic fallback text
    assert "Based on historical empirical delay patterns and elapsed SLA time" not in exp

    # Verify DB persistence
    gid = data["grievance_id"]
    db_session.expire_all()
    ticket = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()
    assert ticket is not None
    assert ticket.sla_premortem_explanation == exp
    assert ticket.sla_premortem_actor == data["sla_premortem_actor"]


def test_dispute_reopen_updates_policy_reasoning(db_session, citizen_session):
    """
    User Requirement:
    After a dispute reopens a ticket, update the policy reasoning text to say so.
    """
    from fastapi.testclient import TestClient
    from main import app

    client = TestClient(app)

    ticket = LiveGrievance(
        grievance_id="TEST-DISPUTE-REASON-01",
        complaint_text="Broken streetlight pole in front of bus station.",
        category_id="C002",
        category="Electricity & Lighting",
        department_id="D001",
        broad_location_taluka="Nanded",
        broad_location_locality="Bus Station",
        citizen_user_id=citizen_session["user"]["user_id"],
        submission_date="2026-11-20 10:00:00",
        resolution_date="2026-11-22 15:00:00",
        sla_days=3,
        status="Resolved",
        policy_gate_status="AUTO_ROUTED",
        policy_gate_reason="Routine non-sensitive streetlight repair auto-routed."
    )
    db_session.add(ticket)
    db_session.commit()

    dispute_msg = "Light was turned on for 1 hour then went dark again; wire is still exposed."
    res = client.patch(
        f"/api/grievances/{ticket.grievance_id}/status",
        headers=citizen_session["headers"],
        json={
            "status": "Disputed",
            "actor": "CITIZEN",
            "dispute_reason": dispute_msg
        }
    )
    assert res.status_code == 200
    data = res.json()

    assert data["status"] == "Reopened - Dispute Under Review"
    assert data["dispute_count"] == 1
    assert data["dispute_reason"] == dispute_msg
    assert data["policy_gate_status"] == "HUMAN_REVIEW_REQUIRED"
    assert "reopened & escalated due to citizen dispute" in data["policy_gate_reason"].lower()
    assert "Dispute #1" in data["policy_gate_reason"]
    assert dispute_msg in data["policy_gate_reason"]

    # Verify DB state
    db_session.expire_all()
    updated = db_session.query(LiveGrievance).filter(LiveGrievance.grievance_id == ticket.grievance_id).first()
    assert updated.status == "Reopened - Dispute Under Review"
    assert "reopened & escalated due to citizen dispute" in updated.policy_gate_reason.lower()


def test_child_safety_intake_classification_not_street_lighting(db_session):
    """
    User Requirement:
    Verify that the intake agent classifies 'child safety and protection concern near Bahadarpura school'
    as Women and Child Welfare (C018 / D018) and NEVER as Street Lighting and Electricity (C010 / D005).
    """
    from agents.intake_agent import IntakeAgent
    from agents.policy_gate_agent import PolicyGateAgent

    intake = IntakeAgent(db=db_session)
    policy = PolicyGateAgent(db=db_session)

    complaint_child = "child safety and protection concern near Bahadarpura school"
    res = intake.process_intake(text=complaint_child, db=db_session)

    # Must classify into Child Safety (C018), NOT Street Lighting (C010)
    assert res["category_id_suggestion"] == "C018"
    assert res["category_id_suggestion"] != "C010"
    assert "Women and Child Welfare" in res["category_name_suggestion"]
    assert "Child safety" in res["category_name_suggestion"]
    assert res["sensitive_flag"] is True
    assert res["identity_hiding_flag"] is True

    # Policy gate evaluation must route to D018 (District Child Protection Unit)
    policy_res = policy.evaluate(
        category_id=res["category_id_suggestion"],
        ai_confidence=res["ai_confidence"],
        complaint_text=complaint_child,
        citizen_name="Suresh Patil",
        citizen_contact="9876543210",
        db=db_session
    )
    assert policy_res["department_id"] == "D018"
    assert policy_res["department_id"] != "D005"
    assert policy_res["policy_gate_status"] == "HUMAN_REVIEW_REQUIRED"
    assert policy_res["masked_name"] == "[ANONYMOUS_CITIZEN]"

    # Conversely, verify that an actual electrical wire complaint correctly maps to C010 / D005
    complaint_wire = "Broken street light pole with open exposed electrical live wire near school ground"
    res_wire = intake.process_intake(text=complaint_wire, db=db_session)
    assert res_wire["category_id_suggestion"] == "C010"
    assert "Street Lighting and Electricity" in res_wire["category_name_suggestion"]


