"""Tests for E4: photo evidence verification (reused, missing metadata, matched)."""

import base64
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from models import Base
from photo_evidence import verify_and_record_photo


def _make_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine)()


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def test_matched_photo_with_consistent_metadata():
    db = _make_db()
    res = verify_and_record_photo(
        db,
        grievance_id="GRV-E4-001",
        image_b64=_b64(b"unique-repair-photo-bytes-1"),
        exif_lat=19.1383,
        exif_lon=77.3210,
        exif_time="2026-12-30T10:00:00",
        expected_lat=19.1385,
        expected_lon=77.3211,
        submitted_at="2026-12-29T10:00:00",
    )
    assert res["verdict"] == "MATCHED"
    assert res["needs_human_review"] is False


def test_reused_photo_flagged_suspicious():
    db = _make_db()
    img = _b64(b"same-photo-bytes-reused-everywhere")
    verify_and_record_photo(db, "GRV-E4-A", img, exif_lat=19.13, exif_lon=77.32, exif_time="2026-12-30T10:00:00", expected_lat=19.13, expected_lon=77.32, submitted_at="2026-12-29T10:00:00")
    res = verify_and_record_photo(db, "GRV-E4-B", img, exif_lat=19.13, exif_lon=77.32, exif_time="2026-12-30T11:00:00", expected_lat=19.13, expected_lon=77.32, submitted_at="2026-12-29T10:00:00")
    assert res["verdict"] == "SUSPICIOUS"
    assert res["needs_human_review"] is True
    assert any("REUSED_PHOTO" in r for r in res["reasons"])


def test_missing_metadata_is_uncertain_not_cheating():
    db = _make_db()
    res = verify_and_record_photo(db, "GRV-E4-C", _b64(b"no-exif-photo-bytes"))
    assert res["verdict"] == "UNCERTAIN"
    assert res["needs_human_review"] is True
    assert any("not proof of cheating" in r for r in res["reasons"])


def test_field_worker_fake_gps_and_reused_photos_are_rejected_and_warned(db_session, citizen_session):
    """End-to-end API test: fake/Google, GPS-mismatched, and reused photos are never stored and warn the worker."""
    import io
    import secrets
    import uuid
    from datetime import datetime
    from fastapi.testclient import TestClient
    from PIL import Image
    import main as app_main
    from auth import hash_password
    from models import LiveGrievance, User

    client = TestClient(app_main.app)
    suffix = uuid.uuid4().hex[:6]
    off_pw = secrets.token_urlsafe(12)
    fw_pw = secrets.token_urlsafe(12)
    off_id = f"USR-E4-OFF-{suffix.upper()}"
    fw_id = f"USR-E4-FW-{suffix.upper()}"
    off_uname = f"e4_off_{suffix}"
    fw_uname = f"e4_fw_{suffix}"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    db_session.add(User(
        user_id=off_id,
        role="officer",
        name="E4 Duty Officer",
        username=off_uname,
        department_id="D005",
        password_hash=hash_password(off_pw),
        is_active=True,
        created_by="PYTEST",
        created_at=now_str,
    ))
    db_session.add(User(
        user_id=fw_id,
        role="field_worker",
        name="E4 Field Worker",
        username=fw_uname,
        department_id="D005",
        password_hash=hash_password(fw_pw),
        is_active=True,
        created_by="PYTEST",
        created_at=now_str,
    ))
    gid = f"TEST-E4-{suffix.upper()}"
    db_session.add(LiveGrievance(
        grievance_id=gid,
        submission_date="2026-12-29 10:00:00",
        category_id="C009",
        department_id="D005",
        broad_location_taluka="Nanded",
        broad_location_locality="Station Road",
        complaint_text="Streetlight not working near Station Road.",
        status="In Progress",
        priority="MEDIUM",
        sla_days=5,
        gps_latitude=19.1383,
        gps_longitude=77.3210,
        citizen_user_id=citizen_session["user"]["user_id"],
    ))
    db_session.commit()

    off_login = client.post("/api/auth/login", json={"identifier": off_uname, "password": off_pw, "login_type": "officer"})
    assert off_login.status_code == 200, off_login.text
    off_headers = {"Authorization": f"Bearer {off_login.json()['token']}"}

    def _png_b64(seed):
        img = Image.new("RGB", (64, 64), color=(10, 20, 30))
        px = img.load()
        for y in range(64):
            for x in range(64):
                v = ((x * (seed + 3) + y * (seed + 7)) ^ (x * y + seed * 13)) % 256
                px[x, y] = (v, (v + seed * 41) % 256, (v * 3 + seed * 17) % 256)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return f"data:image/png;base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"

    # Officer creates photo request
    req_res = client.post(
        f"/api/grievances/{gid}/field-worker-photo-request",
        json={"dept_id": "D005", "requested_by_officer_id": off_id, "field_worker_id": fw_id},
        headers=off_headers,
    )
    assert req_res.status_code == 200, req_res.text
    req_id = req_res.json()["id"]

    # 1. Google/EXIF-less image -> REJECTED (409), NOT stored, Warning 1/5
    r1 = client.post(f"/api/field-worker/photo-requests/{req_id}/upload", json={"image_b64": _png_b64(1)})
    assert r1.status_code == 409, r1.text
    assert r1.json()["status"] == "REJECTED"
    assert r1.json()["photo_stored"] is False
    assert r1.json()["warning"]["warning_count"] == 1
    assert "Warning 1/5" in r1.json()["warning"]["warning_message"]

    # Officer cannot see photo_b64 or approve it
    lst1 = client.get(f"/api/grievances/{gid}/field-worker-photo-requests", headers=off_headers)
    assert lst1.status_code == 200, lst1.text
    assert lst1.json()["requests"][0]["photo_b64"] is None
    assert lst1.json()["requests"][0]["status"] == "REJECTED"
    bad_ver = client.post(
        f"/api/field-worker/photo-requests/{req_id}/verify",
        json={"approve": True, "note": "must fail"},
        headers=off_headers,
    )
    assert bad_ver.status_code == 400

    # 2. Wrong GPS (> 1 km away from ticket's DB GPS 19.1383, 77.3210) -> REJECTED (400), NOT stored, Warning 2/5
    r2 = client.post(
        f"/api/field-worker/photo-requests/{req_id}/upload",
        json={
            "image_b64": _png_b64(2),
            "exif_lat": 18.5204,
            "exif_lon": 73.8567,
            "exif_time": "2026-12-30T10:00:00",
        },
    )
    assert r2.status_code == 400, r2.text
    assert r2.json()["verdict"] == "SUSPICIOUS"
    assert r2.json()["photo_stored"] is False
    assert r2.json()["warning"]["warning_count"] == 2
    assert any("GPS_MISMATCH" in x for x in r2.json()["reasons"])

    # 3. Genuine photo matching ticket's DB GPS & timestamp after submission -> ACCEPTED (200)
    good_b64 = _png_b64(3)
    r3 = client.post(
        f"/api/field-worker/photo-requests/{req_id}/upload",
        json={
            "image_b64": good_b64,
            "exif_lat": 19.1384,
            "exif_lon": 77.3211,
            "exif_time": "2026-12-30T12:00:00",
        },
    )
    assert r3.status_code == 200, r3.text
    assert r3.json()["status"] == "UPLOADED"
    assert r3.json()["photo_stored"] is True
    assert r3.json()["original_sha256"]
    assert r3.json()["stored_sha256"]

    lst3 = client.get(f"/api/grievances/{gid}/field-worker-photo-requests", headers=off_headers)
    assert lst3.status_code == 200
    assert lst3.json()["requests"][0]["photo_b64"].startswith("data:image/")

    # 4. Reusing that exact photo on another ticket -> REJECTED (400), NOT stored, Warning 3/5
    gid2 = f"TEST-E4B-{suffix.upper()}"
    db_session.add(LiveGrievance(
        grievance_id=gid2,
        submission_date="2026-12-29 10:00:00",
        category_id="C009",
        department_id="D005",
        broad_location_taluka="Nanded",
        broad_location_locality="ITI",
        complaint_text="Another streetlight complaint.",
        status="In Progress",
        priority="MEDIUM",
        sla_days=5,
        gps_latitude=19.1383,
        gps_longitude=77.3210,
        citizen_user_id=citizen_session["user"]["user_id"],
    ))
    db_session.commit()
    req2_res = client.post(
        f"/api/grievances/{gid2}/field-worker-photo-request",
        json={"dept_id": "D005", "requested_by_officer_id": off_id, "field_worker_id": fw_id},
        headers=off_headers,
    )
    req2_id = req2_res.json()["id"]
    r4 = client.post(
        f"/api/field-worker/photo-requests/{req2_id}/upload",
        json={
            "image_b64": good_b64,
            "exif_lat": 19.1384,
            "exif_lon": 77.3211,
            "exif_time": "2026-12-30T13:00:00",
        },
    )
    assert r4.status_code == 400, r4.text
    assert r4.json()["verdict"] == "SUSPICIOUS"
    assert r4.json()["photo_stored"] is False
    assert r4.json()["warning"]["warning_count"] == 3
    assert any("REUSED_" in x for x in r4.json()["reasons"])
