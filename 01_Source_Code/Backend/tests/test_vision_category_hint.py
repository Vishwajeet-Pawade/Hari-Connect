import base64
import io
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from PIL import Image

import llm_gateway
import main


def _make_jpeg_data_uri() -> str:
    img = Image.new("RGB", (16, 16), color=(40, 100, 180))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _make_pdf_data_uri() -> str:
    raw = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:application/pdf;base64,{b64}"


def test_vision_hint_suggested_but_never_auto_applied(db_session, citizen_session, monkeypatch):
    """Photo at intake produces photo_category_hint_* without auto-applying category_id_suggestion."""
    client = TestClient(main.app)
    photo_uri = _make_jpeg_data_uri()

    monkeypatch.setattr(main.intake_agent, "client", MagicMock())
    seen_purposes = []

    def _fake_generate_text(**kwargs):
        purpose = kwargs.get("purpose", "")
        seen_purposes.append(purpose)
        if purpose == "intake_vision_category_hint":
            return SimpleNamespace(
                ok=True,
                parsed_json={
                    "category_id": "C006",
                    "reason": "Photo depicts damaged streetlight pole wiring.",
                },
                model_used="gemini-3.5-flash-lite",
                fallback_reason=None,
            )
        return SimpleNamespace(
            ok=True,
            parsed_json={
                "original_text": "Big pothole on Station Road Nanded",
                "description": "Large pothole on Station Road in Nanded.",
                "translation_note": "English input",
                "category_id_suggestion": "C001",
                "category_name_suggestion": "Roads - Pothole",
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "Station Road",
                "urgency": "HIGH",
                "missing_details": [],
                "detected_language": "en",
                "ai_confidence": 0.92,
                "sensitive_flag": False,
                "identity_hiding_flag": False,
            },
            model_used="gemini-3.5-flash-lite",
            fallback_reason=None,
        )

    fake_gw = llm_gateway.get_llm_gateway()
    monkeypatch.setattr(fake_gw, "generate_text", _fake_generate_text)

    # 1) Text + photo: text category stays C001 while photo hint is C006 (confirm-only)
    r = client.post(
        "/api/intake",
        headers=citizen_session["headers"],
        json={
            "text": "Big pothole on Station Road Nanded",
            "language": "en",
            "photo_url": photo_uri,
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["category_id_suggestion"] == "C001"
    assert body["photo_category_hint_id"] == "C006"
    assert body["photo_category_hint_name"]
    assert "streetlight" in (body["photo_category_hint_reason"] or "").lower()
    assert "intake_vision_category_hint" in seen_purposes

    # 2) Photo-only intake preview: photo hint returned, category_id_suggestion remains None
    r_photo_only = client.post(
        "/api/intake",
        headers=citizen_session["headers"],
        json={
            "language": "en",
            "photo_url": photo_uri,
        },
    )
    assert r_photo_only.status_code == 200, r_photo_only.text
    body_only = r_photo_only.json()
    assert body_only["category_id_suggestion"] is None
    assert body_only["photo_category_hint_id"] == "C006"


def test_vision_hint_skips_silently_when_gemini_fails_or_unconfigured(
    db_session, citizen_session, monkeypatch
):
    """Gemini Vision error or offline client must never break /api/intake."""
    client = TestClient(main.app)
    photo_uri = _make_jpeg_data_uri()

    # Case A: Gemini client is unconfigured (offline)
    monkeypatch.setattr(main.intake_agent, "client", None)
    r_off = client.post(
        "/api/intake",
        headers=citizen_session["headers"],
        json={
            "text": "Water pipe leaking near Mukhed bus stand",
            "language": "en",
            "photo_url": photo_uri,
        },
    )
    assert r_off.status_code == 200, r_off.text
    assert r_off.json()["photo_category_hint_id"] is None

    # Case B: Vision call raises / fails mid-request
    monkeypatch.setattr(main.intake_agent, "client", MagicMock())
    fake_gw = llm_gateway.get_llm_gateway()

    def _failing_vision(**kwargs):
        if kwargs.get("purpose") == "intake_vision_category_hint":
            raise RuntimeError("Simulated Gemini Vision 503 failure")
        return SimpleNamespace(
            ok=False,
            parsed_json=None,
            model_used="FALLBACK",
            fallback_reason="simulated_error",
        )

    monkeypatch.setattr(fake_gw, "generate_text", _failing_vision)
    r_err = client.post(
        "/api/intake",
        headers=citizen_session["headers"],
        json={
            "text": "Streetlight off in Degloor market",
            "language": "en",
            "photo_url": photo_uri,
        },
    )
    assert r_err.status_code == 200, r_err.text
    assert r_err.json()["photo_category_hint_id"] is None


def test_vision_hint_skips_silently_on_sensitive_bribery_or_pdf(
    db_session, citizen_session, monkeypatch
):
    """Sensitive / bribery / identity-hiding complaints and PDF attachments never invoke Vision."""
    client = TestClient(main.app)
    photo_uri = _make_jpeg_data_uri()
    pdf_uri = _make_pdf_data_uri()

    monkeypatch.setattr(main.intake_agent, "client", MagicMock())
    vision_calls = []
    fake_gw = llm_gateway.get_llm_gateway()

    def _spy_generate_text(**kwargs):
        if kwargs.get("purpose") == "intake_vision_category_hint":
            vision_calls.append(kwargs)
            return SimpleNamespace(
                ok=True,
                parsed_json={"category_id": "C001", "reason": "Should never run"},
                model_used="gemini-3.5-flash-lite",
                fallback_reason=None,
            )
        return SimpleNamespace(
            ok=False,
            parsed_json=None,
            model_used="FALLBACK",
            fallback_reason="fallback",
        )

    monkeypatch.setattr(fake_gw, "generate_text", _spy_generate_text)

    # 1. Bribery / sensitive text with photo
    r_bribe = client.post(
        "/api/intake",
        headers=citizen_session["headers"],
        json={
            "text": "तलाठी ने काम के लिए 5000 रुपये की रिश्वत मांगी है, नांदेड।",
            "language": "hi",
            "photo_url": photo_uri,
        },
    )
    assert r_bribe.status_code == 200, r_bribe.text
    assert r_bribe.json()["photo_category_hint_id"] is None

    # 2. Identity-hiding anonymous photo-only intake
    r_anon = client.post(
        "/api/intake",
        headers=citizen_session["headers"],
        json={
            "language": "en",
            "photo_url": photo_uri,
            "identity_hiding": True,
        },
    )
    assert r_anon.status_code == 200, r_anon.text
    assert r_anon.json()["photo_category_hint_id"] is None

    # 3. Explicit sensitive flag
    r_sens = client.post(
        "/api/intake",
        headers=citizen_session["headers"],
        json={
            "text": "Urgent complaint in Nanded ward",
            "language": "en",
            "photo_url": photo_uri,
            "sensitive": True,
        },
    )
    assert r_sens.status_code == 200, r_sens.text
    assert r_sens.json()["photo_category_hint_id"] is None

    # 4. PDF attachment instead of image
    r_pdf = client.post(
        "/api/intake",
        headers=citizen_session["headers"],
        json={
            "text": "Road pothole complaint on Station Road Nanded",
            "language": "en",
            "photo_url": pdf_uri,
        },
    )
    assert r_pdf.status_code == 200, r_pdf.text
    assert r_pdf.json()["photo_category_hint_id"] is None

    assert len(vision_calls) == 0
