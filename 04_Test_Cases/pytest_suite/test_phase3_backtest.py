import os
from pathlib import Path
from datetime import datetime
import pytest
from fastapi.testclient import TestClient

from agents.sla_predictor import SLAPredictor
from main import app

def test_backtest_time_split_integrity():
    """Verifies strict 75/25 time-split with zero ID overlap and chronological ordering."""
    predictor = SLAPredictor()
    predictor.load_and_precompute()
    
    resolved = list(predictor.resolved_records.values())
    resolved.sort(key=lambda x: predictor._parse_date(x["submission_date"]))
    
    total = len(resolved)
    assert total == 496, f"Expected 496 resolved cases, got {total}"
    
    n_train = int(total * 0.75)
    train = resolved[:n_train]
    test = resolved[n_train:]
    
    assert len(train) == 372
    assert len(test) == 124
    
    train_ids = {c["grievance_id"] for c in train}
    test_ids = {c["grievance_id"] for c in test}
    
    # Assert zero overlap
    overlap = train_ids.intersection(test_ids)
    assert len(overlap) == 0, f"Data leakage detected! Found {len(overlap)} overlapping IDs between train and test."
    
    # Assert strict chronological ordering: train is strictly older than or equal to test
    max_train_date = max(predictor._parse_date(c["submission_date"]) for c in train)
    min_test_date = min(predictor._parse_date(c["submission_date"]) for c in test)
    assert max_train_date <= min_test_date, f"Time split inversion: max train {max_train_date} > min test {min_test_date}"

def test_backtest_no_data_leakage_and_train_priors():
    """Verifies that lookup tables and percentiles are derived strictly from the train set."""
    predictor = SLAPredictor()
    results = predictor.run_backtest(train_ratio=0.75, save_results=False)
    
    assert results["status"] == "COMPLETED"
    summary = results["data_summary"]
    
    assert summary["train_cases_count"] == 372
    assert summary["test_cases_count"] == 124
    assert summary["train_breach_rate"] == 0.6559
    assert summary["test_breach_rate"] == 0.6452
    
    # Check that cutoffs were computed from train set
    cutoffs = results["train_percentile_cutoffs"]["standard"]
    assert cutoffs["YELLOW"] == 0.6667
    assert cutoffs["ORANGE"] == 0.8125
    assert cutoffs["RED"] == 0.8667

def test_backtest_metrics_and_lead_time():
    """Verifies empirical metrics, confusion matrix, ROC-AUC, bootstrap CIs, and average warning lead time."""
    predictor = SLAPredictor()
    results = predictor.run_backtest(train_ratio=0.75, enable_smoothing=False, save_results=True)
    
    perf = results["predictive_model_performance"]["standard_empirical"]
    cm = perf["confusion_matrix"]
    
    # Confusion matrix must sum to 124 test cases
    assert cm["TP"] + cm["FP"] + cm["TN"] + cm["FN"] == 124
    assert cm["TP"] == 24
    assert cm["FP"] == 8
    assert cm["TN"] == 36
    assert cm["FN"] == 56
    
    # Precision, recall, F1, and ROC-AUC checks
    assert perf["precision"] == 0.7500 # 75.0%
    assert perf["recall"] == 0.3000    # 30.0%
    assert perf["f1_score"] == 0.4286
    assert 0.50 <= perf["roc_auc"] <= 0.60
    
    # 95% Bootstrap Confidence Intervals
    assert "precision_95_ci" in perf
    assert perf["precision_95_ci"][0] < perf["precision"] < perf["precision_95_ci"][1]
    assert "recall_95_ci" in perf
    assert perf["recall_95_ci"][0] < perf["recall"] < perf["recall_95_ci"][1]

    # Warning lead time check: provides > 2 full days of early notice
    assert perf["avg_warning_lead_time_days"] == 2.04
    assert perf["min_lead_time_days"] >= 1
    assert perf["max_lead_time_days"] <= 15
    assert perf["alerts_per_week"] < 1.5

def test_backtest_tier_breach_rates():
    """Verifies empirical breach rate table by tier on the test set."""
    predictor = SLAPredictor()
    results = predictor.run_backtest(train_ratio=0.75, save_results=False)
    
    tier_data = results["breach_rate_by_tier_test_set"]
    assert tier_data["overall_test_breach_rate"] == 0.6452
    
    tiers = tier_data["tiers"]
    total_test_count = sum(t["ticket_count"] for t in tiers.values())
    total_test_breaches = sum(t["breaches"] for t in tiers.values())
    
    assert total_test_count == 124
    assert total_test_breaches == 80
    
    # RED tier breach rate must be highest (>80%)
    assert tiers["RED"]["actual_breach_rate"] > 0.80

def test_backtest_baseline_comparisons():
    """Verifies comparison against Category-Only, Naive 1-day rule, and Always-Breach baseline."""
    predictor = SLAPredictor()
    results = predictor.run_backtest(train_ratio=0.75, save_results=False)
    
    baselines = results["baseline_comparisons"]
    
    # Category-only baseline
    assert "category_only_baseline" in baselines
    cat_base = baselines["category_only_baseline"]
    assert cat_base["precision"] == 0.7500
    assert cat_base["recall"] == 0.3000
    assert "finding" in cat_base
    
    # Naive baseline
    naive = baselines["naive_one_day_rule"]
    assert naive["avg_warning_lead_time_days"] == 1.00
    assert naive["recall"] == 1.0000
    assert naive["precision"] == 0.8791
    assert "timing_explanation" in naive
    
    # Always predict breach baseline
    always = baselines["always_predict_breach"]
    assert always["recall"] == 1.0000
    assert always["precision"] == 0.6452
    assert always["alerts_per_week"] > 3.0

    # Test fallback level distribution (reflects L1/L2 shrinkage update from origin/main)
    dist = results["test_fallback_level_distribution"]
    assert dist["L1_category_taluka_department"] == 4
    assert dist["L2_category_taluka"] == 0
    assert dist["L3_category"] == 114
    assert dist["L4_dataset_prior"] == 6
    assert "explanation" in dist

def test_backtest_api_endpoint_and_json_persistence(officer_headers, db_session):
    """Verifies GET /api/sla/backtest is developer-only (403 for officer) and persists JSON on disk."""
    from auth import AuthPrincipal, create_auth_session
    dev_tok = create_auth_session(db_session, AuthPrincipal(user_id="ENV-DEV", role="developer", name="Dev", username="dev"))
    dev_headers = {"Authorization": f"Bearer {dev_tok}"}

    client = TestClient(app)
    assert client.get("/api/sla/backtest", headers=officer_headers).status_code == 403
    resp = client.get("/api/sla/backtest", headers=dev_headers)
    assert resp.status_code == 200
    data = resp.json()
    
    assert data["status"] == "COMPLETED"
    assert data["disclaimer"] == "Estimate based on 124 test cases from synthetic data; not a guarantee."
    assert "breach_rate_by_tier_test_set" in data
    assert "lead_time_clarification" in data
    assert "data_summary" in data
    assert "predictive_model_performance" in data
    assert "baseline_comparisons" in data
    
    # Verify file saved to the isolated temp path (never the real backend/backtest_results.json)
    temp_json_path = Path(os.environ["BACKTEST_RESULTS_PATH"])
    assert temp_json_path.exists(), "Temp backtest JSON was not created on disk!"
    assert temp_json_path.stat().st_size > 500


def test_backtest_cache_force_recompute_and_atomic_write(db_session, tmp_path, monkeypatch):
    """Caches backtest by (train_ratio, enable_smoothing), bypasses on force_recompute=true, and writes atomically."""
    import main
    from auth import AuthPrincipal, create_auth_session
    dev_tok = create_auth_session(db_session, AuthPrincipal(user_id="ENV-DEV", role="developer", name="Dev", username="dev"))
    dev_headers = {"Authorization": f"Bearer {dev_tok}"}

    temp_out = tmp_path / "bt_atomic.json"
    monkeypatch.setenv("BACKTEST_RESULTS_PATH", str(temp_out))
    main.sla_predictor._backtest_cache.clear()

    write_calls = []
    orig_replace = os.replace
    def spy_replace(src, dst):
        write_calls.append((str(src), str(dst)))
        return orig_replace(src, dst)
    monkeypatch.setattr(os, "replace", spy_replace)

    client = TestClient(app)
    r1 = client.get("/api/sla/backtest?train_ratio=0.75&enable_smoothing=false", headers=dev_headers)
    assert r1.status_code == 200
    assert len(write_calls) == 1
    assert write_calls[0][1] == str(temp_out)
    assert temp_out.exists()
    ts1 = r1.json()["timestamp"]

    # Repeat same params -> cache hit, no recompute / no disk write
    r2 = client.get("/api/sla/backtest?train_ratio=0.75&enable_smoothing=false", headers=dev_headers)
    assert r2.status_code == 200
    assert len(write_calls) == 1
    assert r2.json()["timestamp"] == ts1

    # Different enable_smoothing -> separate cache key, recomputes & writes atomically
    r3 = client.get("/api/sla/backtest?train_ratio=0.75&enable_smoothing=true", headers=dev_headers)
    assert r3.status_code == 200
    assert len(write_calls) == 2

    # Different train_ratio -> separate cache key, recomputes & writes atomically
    r4 = client.get("/api/sla/backtest?train_ratio=0.80&enable_smoothing=false", headers=dev_headers)
    assert r4.status_code == 200
    assert len(write_calls) == 3

    # force_recompute=true -> bypasses cache and rewrites atomically
    r5 = client.get("/api/sla/backtest?train_ratio=0.75&enable_smoothing=false&force_recompute=true", headers=dev_headers)
    assert r5.status_code == 200
    assert len(write_calls) == 4

    # No stray .tmp files left behind
    stray = [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
    assert stray == []
