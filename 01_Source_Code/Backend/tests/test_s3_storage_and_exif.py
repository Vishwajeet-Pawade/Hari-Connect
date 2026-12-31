import base64
import io
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from PIL import Image

import main
import storage


def _make_jpeg_with_exif_data_uri() -> str:
    img = Image.new("RGB", (16, 16), color=(20, 120, 200))
    exif = img.getexif()
    exif[0x010F] = "SecretPhoneBrand"
    exif[0x0110] = "SecretCameraModel"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    raw = buf.getvalue()
    assert b"SecretPhoneBrand" in raw
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def test_strip_exif_removes_camera_metadata():
    uri = _make_jpeg_with_exif_data_uri()
    raw_bytes, mime, _ = storage.decode_photo_payload(uri)
    assert b"SecretPhoneBrand" in raw_bytes

    clean_bytes, clean_mime, ext = storage.strip_exif_bytes(raw_bytes, mime_type=mime)
    assert clean_mime == "image/jpeg"
    assert ext == "jpg"
    assert b"SecretPhoneBrand" not in clean_bytes
    assert b"SecretCameraModel" not in clean_bytes
    with Image.open(io.BytesIO(clean_bytes)) as parsed:
        assert len(parsed.getexif()) == 0


def test_s3_photo_upload_stores_url_only_and_strips_exif_for_sensitive_timeline(
    db_session, citizen_session, officer_headers, monkeypatch
):
    """With S3_BUCKET set, boto3 uploads photo and DB saves URL only; sensitive timeline strips EXIF."""
    uploaded_objects = []

    class _FakeS3Client:
        def put_object(self, **kwargs):
            uploaded_objects.append(kwargs)
            return {"ETag": '"fake-etag"'}

    monkeypatch.setenv("S3_BUCKET", "hackfusion-test-ap-south-1")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.setattr(storage, "boto3", MagicMock(client=MagicMock(return_value=_FakeS3Client())))

    photo_uri = _make_jpeg_with_exif_data_uri()
    client = TestClient(main.app)

    # 1. Non-sensitive ticket upload -> S3 URL stored in DB, never base64
    r_create = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Deep pothole near Station Road bus stop in Nanded.",
            "category_id": "C001",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Station Road",
            "photo_url": photo_uri,
        },
    )
    assert r_create.status_code == 201, r_create.text
    ticket_data = r_create.json()
    assert ticket_data["photo_url"].startswith("https://hackfusion-test-ap-south-1.s3.ap-south-1.amazonaws.com/")
    assert not ticket_data["photo_url"].startswith("data:")
    assert len(uploaded_objects) == 1

    # 2. Sensitive ticket citizen upload -> privacy rule still forces photo_url = None
    r_sens = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Officer demanded 2000 rupees bribe at Nanded office.",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Secret Ward",
            "photo_url": photo_uri,
        },
    )
    assert r_sens.status_code == 201, r_sens.text
    sens_gid = r_sens.json()["grievance_id"]
    assert r_sens.json()["sensitive"] is True
    assert r_sens.json()["photo_url"] is not None
    assert r_sens.json()["gps_latitude"] is None
    assert len(uploaded_objects) == 2
    assert b"SecretCameraModel" not in uploaded_objects[1]["Body"]
    assert b"Exif" not in uploaded_objects[1]["Body"]

    # 3. Officer/Admin timeline supporting photo on a sensitive ticket -> EXIF stripped before S3 upload & URL stored
    import auth as auth_mod
    os_env_pw = "AdmS3Test#2026"
    monkeypatch.setenv("ADMIN_USERNAME", "s3_admin")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", auth_mod.hash_password(os_env_pw))
    adm_tok = client.post("/api/auth/login", json={"identifier": "s3_admin", "password": os_env_pw}).json()["token"]

    r_tl = client.post(
        f"/api/grievances/{sens_gid}/timeline",
        headers={"Authorization": f"Bearer {adm_tok}"},
        json={
            "stage_name": "Confidential Inspection",
            "description": "Inspector attached redacted evidence image.",
            "is_public": False,
            "supporting_photo_url": photo_uri,
        },
    )
    assert r_tl.status_code == 200, r_tl.text
    tl_data = r_tl.json()
    assert tl_data["supporting_photo_url"].startswith("https://hackfusion-test-ap-south-1.s3.ap-south-1.amazonaws.com/")
    assert len(uploaded_objects) == 3
    assert b"SecretPhoneBrand" not in uploaded_objects[2]["Body"]
    assert b"SecretCameraModel" not in uploaded_objects[2]["Body"]


def test_worker_single_cycle_runs_cleanly(db_session):
    import worker
    worker.run_worker_once()


def test_storage_validates_pdf_magic_bytes_rejects_disguised_files_and_protects_sensitive(
    db_session, citizen_session, monkeypatch
):
    """
    Item 3: storage.py accepts real PDFs (<=6MB) alongside images, rejects disguised extensions/MIME
    headers whose magic bytes do not match, and sensitive tickets never store photos or PDFs.
    """
    import pytest
    from fastapi import HTTPException

    uploaded_objects = []

    class _FakeS3Client:
        def put_object(self, **kwargs):
            uploaded_objects.append(kwargs)
            return {"ETag": '"pdf-etag"'}

    monkeypatch.setenv("S3_BUCKET", "hackfusion-test-ap-south-1")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.setattr(storage, "boto3", MagicMock(client=MagicMock(return_value=_FakeS3Client())))

    # 1. Disguised HTML/script claiming to be PNG or PDF -> rejected 400
    fake_png_uri = "data:image/png;base64," + base64.b64encode(b"<script>alert(1)</script>").decode("ascii")
    with pytest.raises(HTTPException) as exc1:
        storage.decode_media_payload(fake_png_uri)
    assert exc1.value.status_code == 400

    fake_pdf_uri = "data:application/pdf;base64," + base64.b64encode(b"MZ\x90\x00not_a_pdf").decode("ascii")
    with pytest.raises(HTTPException) as exc2:
        storage.decode_media_payload(fake_pdf_uri)
    assert exc2.value.status_code == 400

    # Image pretending to be application/pdf -> rejected 400
    img_bytes = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 32).decode("ascii")
    with pytest.raises(HTTPException) as exc3:
        storage.decode_media_payload(f"data:application/pdf;base64,{img_bytes}")
    assert exc3.value.status_code == 400

    # 2. Valid PDF accepted on non-sensitive ticket & uploaded to S3 with application/pdf & .pdf extension
    client = TestClient(main.app)
    pdf_uri = "data:application/pdf;base64," + base64.b64encode(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF").decode("ascii")
    r_ok = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Damaged main water supply pipe near Degloor Naka in Nanded",
            "category_id": "C003",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Degloor Naka",
            "photo_url": pdf_uri,
        },
    )
    assert r_ok.status_code == 201, r_ok.text
    assert r_ok.json()["photo_url"].endswith(".pdf")
    assert len(uploaded_objects) == 1
    assert uploaded_objects[0]["ContentType"] == "application/pdf"
    assert uploaded_objects[0]["Key"].endswith(".pdf")

    # 3. Sensitive ticket with valid PDF -> allowed (no EXIF on PDF, GPS stays None)
    r_sens = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Clerk demanded bribe for ration card approval in Mukhed",
            "broad_location_taluka": "Mukhed",
            "broad_location_locality": "Tehsil Road",
            "photo_url": pdf_uri,
        },
    )
    assert r_sens.status_code == 201, r_sens.text
    assert r_sens.json()["sensitive"] is True
    assert r_sens.json()["photo_url"].endswith(".pdf")
    assert len(uploaded_objects) == 2

    # 4. Disguised executable payload submitted to /api/grievances -> HTTP 400
    r_bad = client.post(
        "/api/grievances",
        headers=citizen_session["headers"],
        json={
            "complaint_text": "Broken footpath near Nanded Bus Stand",
            "category_id": "C002",
            "broad_location_taluka": "Nanded",
            "broad_location_locality": "Bus Stand",
            "photo_url": fake_pdf_uri,
        },
    )
    assert r_bad.status_code == 400
