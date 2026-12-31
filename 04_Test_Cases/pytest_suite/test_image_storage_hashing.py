"""Tests for original-first E4/EXIF hashing, post-check compression, PDF passthrough, and auth guards."""

import base64
import hashlib
import io

from fastapi.testclient import TestClient
from PIL import Image

import main as app_main
from photo_evidence import verify_and_record_photo
from storage import store_media_with_hashes


def _large_png_data_url() -> tuple[str, bytes]:
    img = Image.new("RGB", (2000, 1200), color=(40, 90, 140))
    px = img.load()
    for y in range(1200):
        for x in range(2000):
            px[x, y] = (
                (x * 255) // 2000,
                (y * 255) // 1200,
                ((x + y) * 127) // 3200,
            )
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    raw = buf.getvalue()
    return f"data:image/png;base64,{base64.b64encode(raw).decode('ascii')}", raw


def test_original_hash_saved_before_compression_and_smaller_stored_file(monkeypatch):
    monkeypatch.delenv("S3_BUCKET", raising=False)
    data_url, raw_bytes = _large_png_data_url()
    res = store_media_with_hashes(data_url, grievance_id="GRV-COMP-1", compress=True)

    assert res["original_sha256"] == hashlib.sha256(raw_bytes).hexdigest()
    assert res["compressed"] is True
    assert res["stored_bytes"] < res["original_bytes"]
    assert res["stored_sha256"] != res["original_sha256"]
    assert res["url"].startswith("data:image/jpeg;base64,")


def test_pdf_not_compressed_and_old_url_passthrough(monkeypatch):
    monkeypatch.delenv("S3_BUCKET", raising=False)
    pdf_bytes = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
    pdf_url = f"data:application/pdf;base64,{base64.b64encode(pdf_bytes).decode('ascii')}"
    res = store_media_with_hashes(pdf_url, grievance_id="GRV-PDF-1", compress=True)
    assert res["compressed"] is False
    assert res["original_sha256"] == hashlib.sha256(pdf_bytes).hexdigest()
    assert res["stored_sha256"] == res["original_sha256"]

    old_url = "https://example-bucket.s3.ap-south-1.amazonaws.com/grievances/photos/OLD-1/evidence.jpg"
    res_old = store_media_with_hashes(old_url, grievance_id="OLD-1", compress=True)
    assert res_old["url"] == old_url
    assert res_old["original_sha256"] is None


def test_e4_records_both_original_and_stored_hashes_and_auth_required(db_session):
    data_url, raw_bytes = _large_png_data_url()
    pe = verify_and_record_photo(
        db_session,
        grievance_id="TEST-HASH-1",
        image_b64=data_url,
        exif_lat=19.1383,
        exif_lon=77.3210,
        exif_time="2026-12-30T10:00:00",
        expected_lat=19.1384,
        expected_lon=77.3211,
        submitted_at="2026-12-29T10:00:00",
        stored_sha256="a" * 64,
        stored_url="https://example.invalid/compressed.jpg",
    )
    assert pe["original_sha256"] == hashlib.sha256(raw_bytes).hexdigest()
    assert pe["stored_sha256"] == "a" * 64
    assert pe["sha256"] == pe["original_sha256"]

    # Reuse check still matches ORIGINAL hash even when stored hash differs
    pe2 = verify_and_record_photo(
        db_session,
        grievance_id="TEST-HASH-2",
        image_b64=data_url,
        exif_lat=19.1383,
        exif_lon=77.3210,
        exif_time="2026-12-30T11:00:00",
        expected_lat=19.1384,
        expected_lon=77.3211,
        submitted_at="2026-12-29T10:00:00",
        stored_sha256="b" * 64,
    )
    assert pe2["verdict"] == "SUSPICIOUS"
    assert any("REUSED_" in r for r in pe2["reasons"])

    # Unauthenticated callers cannot access resolution or FW photo endpoints (hash never bypasses login)
    client = TestClient(app_main.app)
    assert client.get("/api/grievances/TEST-HASH-1/resolution-photo").status_code == 401
    assert client.get("/api/grievances/TEST-HASH-1/field-worker-photo-requests").status_code == 401
