import json
import ssl
import statistics
import time
import uuid
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import main
from llm_gateway import FALLBACK_MODEL_TAG, get_llm_gateway
from models import AuditLog
from agents.action_agent import ActionAgent
from agents.sla_predictor import SLAPredictor


@pytest.fixture(autouse=True)
def _reset_gateway_state(monkeypatch):
    gw = get_llm_gateway()
    gw.reset_state(clear_cache=True)
    monkeypatch.setenv("DEMO_ALLOW_PAST_SLA", "false")
    monkeypatch.setenv("GEMINI_RPM", "10")
    monkeypatch.setenv("GEMINI_TIMEOUT_SECONDS", "6.0")
    monkeypatch.setenv("GEMINI_CIRCUIT_OPEN_SECONDS", "60")
    monkeypatch.setenv("GEMINI_CB_FAILURE_THRESHOLD", "3")
    yield
    gw.reset_state(clear_cache=True)


def _new_citizen_headers(client: TestClient):
    phone = f"96{int(uuid.uuid4().hex[:8], 16) % 100000000:08d}"
    r = client.post(
        "/api/auth/signup",
        json={"name": "GW Test Citizen", "phone": phone, "password": "StrongPass#1"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, phone


@pytest.mark.parametrize(
    "mode",
    ["429", "timeout", "ssl_error", "malformed_json", "empty_response", "quota_mid_burst"],
)
def test_gateway_failure_modes_create_ticket_under_2s_with_correct_routing_and_audit(
    db_session, monkeypatch, mode
):
    """
    Phase 2 requirement:
    Mock 429, timeout, SSL error, malformed JSON, empty response, and quota exhausted mid-burst.
    For each: ticket must be created in under 2s with correct routing and audit log model='rule-based-fallback'.
    """
    gw = get_llm_gateway()
    client = TestClient(main.app)
    headers, _ = _new_citizen_headers(client)

    # Use short timeout override in test for timeout mode so test completes quickly (<2s)
    orig_reload = gw.reload_config
    if mode == "timeout":
        monkeypatch.setattr(
            gw,
            "reload_config",
            lambda: {**orig_reload(), "timeout_seconds": 0.4},
        )

    call_counter = {"n": 0}
    mock_client = MagicMock()

    def _side_effect(*args, **kwargs):
        call_counter["n"] += 1
        if mode == "429":
            raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")
        if mode == "timeout":
            time.sleep(1.5)
            return MagicMock(text="{}")
        if mode == "ssl_error":
            raise ssl.SSLError("SSL: CERTIFICATE_VERIFY_FAILED")
        if mode == "malformed_json":
            return MagicMock(text="NOT VALID JSON {{{ broken output")
        if mode == "empty_response":
            return MagicMock(text="")
        if mode == "quota_mid_burst":
            if call_counter["n"] == 1:
                return MagicMock(
                    text=json.dumps({
                        "original_text": "Large pothole near Station Road, Nanded.",
                        "description": "Large pothole near Station Road, Nanded.",
                        "category_id_suggestion": "C001",
                        "broad_location_taluka": "Nanded",
                        "broad_location_locality": "Station Road",
                        "urgency": "HIGH",
                        "detected_language": "en",
                        "ai_confidence": 0.92,
                    })
                )
            raise RuntimeError("429 RESOURCE_EXHAUSTED mid-burst")
        return MagicMock(text="")

    mock_client.models.generate_content.side_effect = _side_effect
    orig_intake_client = main.intake_agent.client
    main.intake_agent.client = mock_client

    try:
        if mode == "quota_mid_burst":
            # First call succeeds; second hits 429 mid-burst
            r1 = client.post(
                "/api/grievances",
                headers=headers,
                json={
                    "complaint_text": "Large pothole near Station Road, Nanded.",
                    "broad_location_taluka": "Nanded",
                    "broad_location_locality": "Station Road",
                },
            )
            assert r1.status_code == 201, r1.text

        t0 = time.perf_counter()
        res = client.post(
            "/api/grievances",
            headers=headers,
            json={
                "complaint_text": f"Drinking water pipeline leakage in Mukhed Main Market ({mode}).",
                "broad_location_taluka": "Mukhed",
                "broad_location_locality": f"Main Market {mode}",
            },
        )
        elapsed_s = time.perf_counter() - t0
    finally:
        main.intake_agent.client = orig_intake_client

    assert res.status_code == 201, res.text
    assert elapsed_s < 2.0, f"Mode {mode} took {elapsed_s:.2f}s (expected < 2.0s)"
    data = res.json()
    assert data["category_id"] == "C003"
    assert data["department_id"] == "D002"

    # Verify audit record with model="rule-based-fallback" and reason
    fb_audit = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.grievance_id == data["grievance_id"],
            AuditLog.model == FALLBACK_MODEL_TAG,
        )
        .first()
    )
    assert fb_audit is not None, f"Missing rule-based-fallback audit log for mode={mode}"
    assert "Reason:" in (fb_audit.reasoning or "")


def test_circuit_breaker_opens_after_3_failures_and_templates_used_immediately(db_session, monkeypatch):
    """
    After 3 consecutive failures (429, timeout, SSL), circuit opens for 60s:
    - /api/health reports llm_state == 'open-circuit'
    - Subsequent calls skip Gemini immediately without invoking client
    - Pre-mortem and translation immediately use templates
    """
    gw = get_llm_gateway()
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED")
    orig_intake_client = main.intake_agent.client
    main.intake_agent.client = mock_client

    client = TestClient(main.app)
    headers, _ = _new_citizen_headers(client)

    try:
        breaker_cases = [
            ("Broken streetlight pole near Vishnupuri Nanded.", "Nanded", "Vishnupuri"),
            ("Water supply pipe burst near Mukhed Main Market.", "Mukhed", "Main Market"),
            ("Garbage pile uncollected near Degloor Bus Stand.", "Degloor", "Bus Stand"),
        ]
        for txt, tal, loc in breaker_cases:
            r = client.post(
                "/api/grievances",
                headers=headers,
                json={
                    "complaint_text": txt,
                    "broad_location_taluka": tal,
                    "broad_location_locality": loc,
                },
            )
            assert r.status_code == 201, r.text

        health = client.get("/api/health").json()
        assert health["llm_state"] == "open-circuit", health

        calls_at_open = mock_client.models.generate_content.call_count

        # Next submission must skip Gemini completely and still finish rapidly
        t0 = time.perf_counter()
        r_open = client.post(
            "/api/grievances",
            headers=headers,
            json={
                "complaint_text": "Overflowing garbage dump near Bus Stand Nanded.",
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "Bus Stand Area",
            },
        )
        elapsed_open = time.perf_counter() - t0
        assert r_open.status_code == 201, r_open.text
        assert elapsed_open < 1.0
        assert mock_client.models.generate_content.call_count == calls_at_open

        # Pre-mortem and translation must use templates immediately while circuit is open
        pred = SLAPredictor(db=db_session)
        pred.client = mock_client
        pm = pred.generate_premortem_explanation(
            risk=0.85,
            sample_size=20,
            breach_count=17,
            fallback_level="L3_category",
            days_elapsed=1.0,
            sla_days=5,
            tier="RED",
            category="Sanitation and Waste",
            taluka="Nanded",
            department_id="D004",
        )
        assert pm["premortem_actor"] == "Template Fallback"
        assert mock_client.models.generate_content.call_count == calls_at_open

        aa = ActionAgent()
        aa.client = mock_client
        msg_mr = aa.localize_message("Custom department inspection scheduled.", target_language="mr")
        assert msg_mr == "Custom department inspection scheduled."
        assert mock_client.models.generate_content.call_count == calls_at_open
    finally:
        main.intake_agent.client = orig_intake_client


def test_prompt_cache_and_startup_model_verification(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash")
    gw = get_llm_gateway()
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = MagicMock(text="Cached OK response")
    mock_client.models.list.return_value = [
        MagicMock(name="models/gemini-3.5-flash-lite"),
        MagicMock(name="models/gemini-3.5-flash"),
    ]
    for m, nm in zip(mock_client.models.list.return_value, ("models/gemini-3.5-flash-lite", "models/gemini-3.5-flash")):
        m.name = nm

    r1 = gw.generate_text("Identical prompt test", purpose="unit_cache", client_override=mock_client)
    r2 = gw.generate_text("Identical prompt test", purpose="unit_cache", client_override=mock_client)
    assert r1.ok and not r1.cached
    assert r2.ok and r2.cached
    assert mock_client.models.generate_content.call_count == 1

    monkeypatch.setattr(gw, "get_client", lambda force_reinit=False: mock_client)
    startup = gw.verify_models_on_startup(timeout_seconds=2.0)
    assert startup["checked"] is True
    assert "gemini-3.5-flash-lite" in startup["verified_models"]
    assert startup["missing_models"] == []


def test_30_submissions_in_60s_burst_zero_failures_and_latency_distribution(db_session, monkeypatch):
    """
    Phase 2 Burst Load Check:
    Run 30 ticket submissions within 60 seconds with GEMINI_RPM=10 configured.
    Verify 0 failures (all HTTP 201), 30 unique IDs, and report latency distribution.
    """
    gw = get_llm_gateway()
    gw.reset_state(clear_cache=True)
    monkeypatch.setenv("GEMINI_RPM", "10")

    def _burst_mock(model, contents):
        # Extract citizen complaint text from prompt so each submission keeps its distinct text
        import re as _re
        m = _re.search(r'"([^"]+)"', contents or "")
        orig = m.group(1) if m else "Road pothole burst test complaint"
        return MagicMock(
            text=json.dumps({
                "original_text": orig,
                "description": orig,
                "category_id_suggestion": "C001",
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "Station Road",
                "urgency": "MEDIUM",
                "detected_language": "en",
                "ai_confidence": 0.90,
            })
        )

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = _burst_mock
    orig_client = main.intake_agent.client
    main.intake_agent.client = mock_client

    client = TestClient(main.app)
    citizen_pool = [_new_citizen_headers(client)[0] for _ in range(30)]
    talukas = ["Nanded", "Mukhed", "Degloor", "Kandhar", "Biloli", "Bhokar"]
    issues = [
        ("pothole on main road", "C001"),
        ("water pipeline leaking", "C003"),
        ("garbage dump uncollected", "C007"),
        ("streetlight not working", "C009"),
        ("drainage gutter choked", "C008"),
    ]

    latencies_ms = []
    created_ids = []
    t_burst_start = time.perf_counter()
    try:
        for i in range(30):
            issue_txt, _cid = issues[i % len(issues)]
            tal = talukas[i % len(talukas)]
            t0 = time.perf_counter()
            r = client.post(
                "/api/grievances",
                headers=citizen_pool[i],
                json={
                    "complaint_text": f"Burst submission #{i}: {issue_txt} near Sector {i} Market in {tal}.",
                    "broad_location_taluka": tal,
                    "broad_location_locality": f"Sector-{i}-Block-{uuid.uuid4().hex[:4]}",
                },
            )
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            assert r.status_code == 201, f"Burst #{i} failed with {r.status_code}: {r.text}"
            created_ids.append(r.json()["grievance_id"])
    finally:
        main.intake_agent.client = orig_client

    total_burst_s = time.perf_counter() - t_burst_start
    sorted_lat = sorted(latencies_ms)
    p50 = statistics.median(sorted_lat)
    p95 = sorted_lat[min(len(sorted_lat) - 1, int(0.95 * len(sorted_lat)))]
    print(
        f"\n[Burst 30/60s] total={total_burst_s:.2f}s, failures=0/30, unique_ids={len(set(created_ids))}, "
        f"min={min(sorted_lat):.1f}ms, p50={p50:.1f}ms, p95={p95:.1f}ms, max={max(sorted_lat):.1f}ms"
    )
    assert total_burst_s < 60.0
    assert len(set(created_ids)) == 30
