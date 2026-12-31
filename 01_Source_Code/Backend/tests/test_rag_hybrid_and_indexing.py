from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import main
from agents.rag_duplicate_agent import RAGDuplicateAgent, _compute_bm25_scores
from models import LiveGrievance


def test_resolved_ticket_auto_indexed_masked_and_sensitive_never_indexed(db_session, citizen_session, officer_headers):
    """Newly resolved non-sensitive tickets auto-index into ChromaDB with PII masked; sensitive ones never index."""
    fake_collection = MagicMock()
    fake_collection.count.return_value = 5
    orig_col = main.rag_agent.collection
    main.rag_agent.collection = fake_collection
    try:
        client = TestClient(main.app)
        # 1. Create a non-sensitive ticket containing inline phone PII in text
        r_create = client.post(
            "/api/grievances",
            headers=citizen_session["headers"],
            json={
                "complaint_text": "Severe pothole on Ward 7 College Road in Nanded, call Suresh 9823099988 immediately.",
                "citizen_name": "Suresh Kale",
                "citizen_contact": "9823099988",
                "category_id": "C001",
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "College Road",
            },
        )
        assert r_create.status_code == 201, r_create.text
        gid = r_create.json()["grievance_id"]

        # Transition via officer Proposed Resolved -> citizen confirm -> Resolved
        r_prop = client.patch(
            f"/api/grievances/{gid}/status",
            headers=officer_headers,
            json={"status": "Proposed Resolved", "resolution_text": "Filled pothole."},
        )
        assert r_prop.status_code == 200, r_prop.text
        assert fake_collection.upsert.call_count == 0

        r_conf = client.patch(
            f"/api/grievances/{gid}/status",
            headers=citizen_session["headers"],
            json={"status": "Resolved", "citizen_feedback": "Fixed properly"},
        )
        assert r_conf.status_code == 200, r_conf.text
        assert fake_collection.upsert.call_count == 1
        call_kwargs = fake_collection.upsert.call_args.kwargs
        assert call_kwargs["ids"] == [gid]
        indexed_doc = call_kwargs["documents"][0]
        assert "9823099988" not in indexed_doc
        assert "Ward 7" in indexed_doc or "College Road" in indexed_doc

        # 2. Sensitive ticket must NEVER be indexed even if index_resolved_ticket is called directly
        fake_collection.upsert.reset_mock()
        sens_ticket = LiveGrievance(
            grievance_id="GRV-SENS-9999",
            complaint_text="Confidential bribe demand complaint at tehsil office.",
            category_id="C028",
            category="Vigilance",
            subcategory="Bribery",
            department_id="D016",
            broad_location_taluka="Nanded",
            broad_location_locality="Secret Lane",
            status="Resolved",
            priority="HIGH",
            sla_days=5,
            sensitive=True,
            identity_hiding=True,
            policy_gate_status="HUMAN_REVIEW_REQUIRED",
        )
        assert main.rag_agent.index_resolved_ticket(sens_ticket, db=db_session) is False
        assert fake_collection.upsert.call_count == 0
    finally:
        main.rag_agent.collection = orig_col


def test_hybrid_bm25_boosts_exact_ward_and_road_match_and_keeps_empty_guard(db_session):
    """Hybrid BM25+vector ranks exact ward/road names first and respects empty-collection guard."""
    bm25_scores = _compute_bm25_scores(
        "Pothole in Ward 12 Vazirabad Station Road",
        [
            "Road surface damaged near generic rural highway",
            "Large pothole reported at Ward 12 Vazirabad Station Road junction",
        ],
    )
    assert bm25_scores[1] > bm25_scores[0]

    # Candidate 1 has slightly higher raw vector score, but Candidate 2 has exact Ward 12 + Vazirabad match
    mock_col = MagicMock()
    mock_col.count.return_value = 2
    mock_col.query.return_value = {
        "ids": [["HIST-GENERIC", "HIST-EXACT-WARD"]],
        "documents": [[
            "Road surface damaged near district highway area.",
            "Deep crater on Ward 12 Vazirabad Station Road blocking traffic.",
        ]],
        "metadatas": [[
            {"category_id": "C001", "category": "Roads", "taluka": "Nanded", "locality": "Highway", "status": "Resolved"},
            {"category_id": "C001", "category": "Roads", "taluka": "Nanded", "locality": "Ward 12 Vazirabad Station Road", "status": "Resolved"},
        ]],
        "distances": [[0.32, 0.38]],  # vector_sim 0.68 vs 0.62
    }

    orig_col = main.rag_agent.collection
    main.rag_agent.collection = mock_col
    try:
        hits = main.rag_agent.retrieve_similar_cases(
            "Repair pothole at Ward 12 Vazirabad Station Road",
            n_results=2,
            db=db_session,
        )
        assert len(hits) == 2
        assert hits[0]["grievance_id"] == "HIST-EXACT-WARD"
        assert hits[0]["bm25_score"] > hits[1]["bm25_score"]
        assert hits[0]["retrieval_mode"] == "hybrid"

        ev = main.rag_agent.compute_evidence(hits, "C001")
        assert ev["verdict"] in ("STRONG", "WEAK", "NO_PRECEDENT")

        # Empty-collection guard: must never invoke query()
        mock_col.query.reset_mock()
        mock_col.count.return_value = 0
        assert main.rag_agent.retrieve_similar_cases("Ward 12 pothole", n_results=3, db=db_session) == []
        mock_col.query.assert_not_called()
    finally:
        main.rag_agent.collection = orig_col


def test_chroma_server_mode_and_multiworker_embedded_guard(monkeypatch):
    """CHROMA_HOST uses HttpClient; multi-worker without CHROMA_HOST must raise RuntimeError."""
    import agents.rag_duplicate_agent as rag_mod

    fake_http_client = MagicMock()
    monkeypatch.setattr(rag_mod.chromadb, "HttpClient", fake_http_client)
    monkeypatch.setenv("CHROMA_HOST", "chroma")
    monkeypatch.setenv("CHROMA_PORT", "8000")
    monkeypatch.setenv("WEB_CONCURRENCY", "2")

    agent = RAGDuplicateAgent()
    fake_http_client.assert_called_once_with(host="chroma", port=8000, ssl=False)
    assert agent.client is fake_http_client.return_value

    monkeypatch.delenv("CHROMA_HOST", raising=False)
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    with pytest.raises(RuntimeError, match="Multiple workers cannot share embedded ChromaDB"):
        RAGDuplicateAgent()
