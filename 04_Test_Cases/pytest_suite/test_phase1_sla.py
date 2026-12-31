import pytest
from datetime import datetime
from agents.sla_predictor import SLAPredictor

def test_phase1_resolved_only_statistics(db_session):
    """Verifies that only resolved cases with valid completion dates are used to compile empirical stats."""
    predictor = SLAPredictor(db=db_session)
    
    assert predictor.total_resolved == 496, f"Expected 496 resolved cases, got {predictor.total_resolved}"
    assert predictor.total_breached == 324, f"Expected 324 breaches, got {predictor.total_breached}"
    assert abs(predictor.overall_breach_rate - 0.6532) < 0.001, f"Expected ~0.6532, got {predictor.overall_breach_rate}"

def test_phase1_fallback_chain_hierarchy(db_session):
    """Verifies the 4-level fallback chain with minimum sample size N >= 5."""
    predictor = SLAPredictor(db=db_session)
    
    # 1. Level 1: Category + Taluka + Department (C025, Mudkhed, D015 has N=5)
    r1 = predictor.get_historical_risk(category_id="C025", taluka="Mudkhed", department_id="D015")
    assert r1["fallback_level_used"] == "L1_category_taluka_department"
    assert r1["sample_size"] == 5
    assert r1["breach_count"] == 2
    assert r1["base_risk"] == 0.4000

    # 2. Level 3: Category only (when specific taluka/dept has < 5 cases)
    r3 = predictor.get_historical_risk(category_id="C001", taluka="Himayatnagar", department_id="D001")
    assert r3["fallback_level_used"] == "L3_category"
    assert r3["sample_size"] == 17
    assert r3["breach_count"] == 13
    assert r3["base_risk"] == round(13 / 17, 4)

    # 3. Level 4: Dataset prior for unseen category
    r4 = predictor.get_historical_risk(category_id="UNSEEN_CAT_999", taluka="UnknownTaluka", department_id="UnknownDept")
    assert r4["fallback_level_used"] == "L4_dataset_prior"
    assert r4["sample_size"] == 496
    assert abs(r4["base_risk"] - 0.6532) < 0.001

def test_phase1_hand_verification_grv_00156(db_session):
    """Exact hand-check verification for ticket GRV-00156 (C025, Mudkhed, D015)."""
    predictor = SLAPredictor(db=db_session)
    res = predictor.get_historical_risk(category_id="C025", taluka="Mudkhed", department_id="D015")
    
    assert res["sample_size"] == 5
    assert res["breach_count"] == 2
    assert res["base_risk"] == 0.4000 # Exactly 2 / 5

def test_phase1_monotonic_time_elapsed_escalation(db_session):
    """Verifies that risk strictly never decreases as time elapses."""
    predictor = SLAPredictor(db=db_session)
    
    u_values = [0.0, 0.25, 0.50, 0.75, 1.0, 1.25, 1.50]
    risks = []
    
    for u in u_values:
        sub_date = "2026-11-20 00:00:00"
        sla_days = 10
        # Simulated as_of date: sub_date + u * sla_days
        as_of = datetime(2026, 11, 20) + (datetime(2026, 11, 30) - datetime(2026, 11, 20)) * u
        calc = predictor.calculate_sla(
            submission_date_str=sub_date,
            sla_days=sla_days,
            category_id="C025",
            taluka="Mudkhed",
            department_id="D015",
            as_of=as_of
        )
        risks.append(calc["risk"])
        
    for i in range(len(risks) - 1):
        assert risks[i] <= risks[i+1], f"Risk decreased from {risks[i]} to {risks[i+1]} at u={u_values[i+1]}"
    
    assert risks[0] == 0.4000 # u=0: base risk
    assert risks[4] == 1.0000 # u=1.0: deadline reached
    assert risks[6] == 1.0000 # u=1.5: overdue capped at 1.0
