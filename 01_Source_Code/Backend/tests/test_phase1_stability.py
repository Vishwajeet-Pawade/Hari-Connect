import sqlite3
import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

import database
import main


def test_sqlite_wal_and_busy_timeout_enabled(db_session):
    """Verify SQLite WAL journal mode and busy_timeout >= 15000 ms are active."""
    conn = sqlite3.connect(database.DB_PATH)
    try:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    finally:
        conn.close()
    assert str(mode).lower() == "wal"

    raw_conn = database.engine.raw_connection()
    try:
        cur = raw_conn.cursor()
        timeout_val = cur.execute("PRAGMA busy_timeout;").fetchone()[0]
        cur.close()
    finally:
        raw_conn.close()
    assert int(timeout_val) >= 15000


def test_20_concurrent_grievance_submissions_all_201_unique_ids(db_session, monkeypatch):
    """
    Phase 1 Concurrency Proof:
    Submit 20 concurrent POST /api/grievances requests across 20 threads.
    All 20 must return HTTP 201 and receive 20 strictly unique grievance_id values.
    """
    monkeypatch.setenv("GEMINI_API_KEY", "your_disabled_key")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")
    if hasattr(main.intake_agent, "client"):
        orig_client = main.intake_agent.client
        main.intake_agent.client = None
    else:
        orig_client = None

    client = TestClient(main.app)
    tokens = []
    for idx in range(20):
        suffix = f"{(int(uuid.uuid4().hex[:6], 16) % 900000) + 100000:06d}"
        phone = f"98{idx:02d}{suffix}"
        res = client.post(
            "/api/auth/signup",
            json={"name": f"Concurrent Citizen {idx}", "phone": phone, "password": "StrongPass#1"},
        )
        assert res.status_code == 201, res.text
        tokens.append((res.json()["token"], idx, phone))

    talukas = ["Nanded", "Mukhed", "Degloor", "Kandhar", "Biloli", "Bhokar", "Loha", "Hadgaon", "Kinwat", "Mudkhed"]

    def _submit_one(item):
        tok, idx, phone = item
        local_client = TestClient(main.app)
        resp = local_client.post(
            "/api/grievances",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "complaint_text": f"Severe pothole #{idx} near Ward {idx} main intersection in {talukas[idx % len(talukas)]}.",
                "citizen_name": f"Concurrent Citizen {idx}",
                "citizen_contact": phone,
                "category_id": "C001",
                "broad_location_taluka": talukas[idx % len(talukas)],
                "broad_location_locality": f"Ward-{idx}-Zone-{uuid.uuid4().hex[:4]}",
            },
        )
        return resp.status_code, (resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp.text)

    try:
        with ThreadPoolExecutor(max_workers=20) as pool:
            outcomes = list(pool.map(_submit_one, tokens))
    finally:
        main.intake_agent.client = orig_client

    statuses = [o[0] for o in outcomes]
    assert all(s == 201 for s in statuses), f"Expected all 201, got statuses={statuses}, sample={[o for o in outcomes if o[0] != 201][:3]}"
    ids = [o[1]["grievance_id"] for o in outcomes]
    assert len(set(ids)) == 20, f"Expected 20 unique IDs, got {len(set(ids))}: {ids}"


def test_global_exception_handler_returns_json_with_retry_message(db_session, citizen_session, monkeypatch, caplog):
    """
    Phase 1 Task 2:
    Unhandled exceptions must never return a raw 500 text/HTML page.
    They must return JSON with a clear retry message and log the traceback.
    """
    def _boom(*args, **kwargs):
        raise RuntimeError("Simulated unexpected storage crash")

    monkeypatch.setattr(main.intake_agent, "process_intake", _boom)
    client = TestClient(main.app, raise_server_exceptions=False)
    with caplog.at_level("ERROR"):
        res = client.post(
            "/api/intake",
            headers=citizen_session["headers"],
            json={"text": "Water pipe leaked near station road", "language": "en"},
        )
    assert res.status_code == 500
    assert res.headers.get("content-type", "").startswith("application/json")
    body = res.json()
    assert body["error"] == "internal_server_error"
    assert "retry" in body["retry_message"].lower() or "try again" in body["detail"].lower()
    assert body.get("request_id")
    assert "Simulated unexpected storage crash" in caplog.text


def test_shared_rag_instance_across_routers_and_empty_guards(db_session, citizen_session, monkeypatch):
    """
    Phase 1 Task 3:
    - main, mcp_routes, and chatbot_routes share one RAGDuplicateAgent & MultilingualEmbedder instance.
    - Empty categories, history, and empty ChromaDB collection never crash chatbot, intake, RAG, or grievance creation.
    """
    import mcp_routes
    import chatbot_routes
    from models import Category, GrievanceHistory

    assert main.rag_agent is mcp_routes.rag_agent
    assert main.rag_agent is chatbot_routes.chatbot_agent.rag_agent
    assert main.rag_agent.pipeline.embedder is mcp_routes.rag_agent.pipeline.embedder

    # Empty ChromaDB collection guard
    orig_collection = main.rag_agent.collection
    class _EmptyCollection:
        def count(self):
            return 0
        def query(self, *args, **kwargs):
            raise AssertionError("query() should not be called on an empty ChromaDB collection")

    main.rag_agent.collection = _EmptyCollection()
    try:
        assert main.rag_agent.retrieve_similar_cases("pothole on road", n_results=3, db=db_session) == []

        # Empty categories & history tables guard in isolated check
        orig_cats = db_session.query(Category).all()
        orig_hist = db_session.query(GrievanceHistory).all()
        try:
            db_session.query(Category).delete()
            db_session.query(GrievanceHistory).delete()
            db_session.commit()

            monkeypatch.setattr(main.intake_agent, "client", None)
            monkeypatch.setattr(chatbot_routes.chatbot_agent, "client", None)

            client = TestClient(main.app)
            r_chat = client.post(
                "/api/chatbot/message",
                headers=citizen_session["headers"],
                json={"message": "Station road pothole in Nanded", "language": "en"},
            )
            assert r_chat.status_code == 200, r_chat.text

            r_create = client.post(
                "/api/grievances",
                headers=citizen_session["headers"],
                json={
                    "complaint_text": "Broken water pipe in Mukhed Market",
                    "broad_location_taluka": "Mukhed",
                    "broad_location_locality": "Main Market",
                },
            )
            assert r_create.status_code == 201, r_create.text
            assert r_create.json()["policy_gate_status"] == "HUMAN_REVIEW_REQUIRED"
        finally:
            # Restore categories & history rows in temp DB
            from ingestion import ingest_csv_data
            ingest_csv_data(db_session, force_reload=True)
    finally:
        main.rag_agent.collection = orig_collection


def test_vague_and_nonsense_urgency_rule_based_independent_of_llm(db_session, monkeypatch):
    """
    Phase 1 Task 4:
    Even if an LLM model returns CRITICAL urgency and a non-fallback category for vague or nonsense text,
    urgency & priority scoring must remain rule-based MEDIUM and hold for human review.
    """
    monkeypatch.setenv("DEMO_ALLOW_PAST_SLA", "false")

    def _mock_llm_intake(*args, **kwargs):
        text = kwargs.get("text") or (args[0] if args else "")
        return {
            "original_text": text,
            "description": f"Emergency critical situation: {text}",
            "category_id_suggestion": "C024",
            "category_name_suggestion": "Animal Husbandry",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Main Ward",
            "urgency": "CRITICAL",
            "missing_details": [],
            "detected_language": "en",
            "ai_confidence": 0.95,
            "sensitive_flag": False,
            "identity_hiding_flag": False,
        }

    monkeypatch.setattr(main.intake_agent, "process_intake", _mock_llm_intake)
    client = TestClient(main.app)
    phone = f"97{int(uuid.uuid4().hex[:8], 16) % 100000000:08d}"
    r_su = client.post("/api/auth/signup", json={"name": "Vague Test Citizen", "phone": phone, "password": "StrongPass#1"})
    assert r_su.status_code == 201, r_su.text
    headers = {"Authorization": f"Bearer {r_su.json()['token']}"}

    for idx, txt in enumerate(("something happened help", "my cow ate a rocket")):
        res = client.post(
            "/api/grievances",
            headers=headers,
            json={"complaint_text": txt, "broad_location_taluka": "Nanded", "broad_location_locality": f"Main Ward {idx}"},
        )
        assert res.status_code == 201, res.text
        d = res.json()
        assert d["priority"] == "MEDIUM", f"Expected MEDIUM for '{txt}', got {d['priority']}"
        assert d["policy_gate_status"] == "HUMAN_REVIEW_REQUIRED"
        assert d["sla_breach_risk"] is False

    res_gib = client.post(
        "/api/grievances",
        headers=headers,
        json={"complaint_text": "asdf qwerty xyz", "broad_location_taluka": "Nanded", "broad_location_locality": "Main Ward 2"},
    )
    assert res_gib.status_code == 201, res_gib.text
    dg = res_gib.json()
    assert dg["status"] == "Flagged - Spam Review"
    assert dg["priority"] in ("LOW", "MEDIUM")
    assert dg["policy_gate_status"] == "HUMAN_REVIEW_REQUIRED"
    assert dg["sla_breach_risk"] is False
