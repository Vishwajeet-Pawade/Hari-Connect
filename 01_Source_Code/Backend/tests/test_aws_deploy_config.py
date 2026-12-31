import sys
import tarfile
from pathlib import Path

from fastapi.testclient import TestClient

import main
from receipt_generator import resolve_tracking_url

DEPLOY_DIR = Path(__file__).resolve().parent.parent.parent / "deploy"
if str(DEPLOY_DIR) not in sys.path:
    sys.path.insert(0, str(DEPLOY_DIR))

from backup_to_s3 import create_backup_archive, upload_archive_to_s3  # noqa: E402


def test_cors_origins_uses_env_and_strips_wildcard(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://app.amplifyapp.com/, *, https://custom.gov.in")
    monkeypatch.setenv("FRONTEND_ORIGIN", "https://app.amplifyapp.com")
    monkeypatch.delenv("PUBLIC_TRACKING_URL", raising=False)
    origins = main.get_allowed_cors_origins()
    assert origins == ["https://app.amplifyapp.com", "https://custom.gov.in"]


def test_public_tracking_url_setting_overrides_localhost(monkeypatch):
    monkeypatch.setenv("PUBLIC_TRACKING_URL", "https://main.d123.amplifyapp.com/")
    url = resolve_tracking_url("GRV-LIVE-0042", base_url="http://127.0.0.1:8000")
    assert url == "https://main.d123.amplifyapp.com/track/GRV-LIVE-0042"

    monkeypatch.setenv("PUBLIC_TRACKING_URL", "https://main.d123.amplifyapp.com/track/")
    url2 = resolve_tracking_url("GRV-LIVE-0042", base_url="http://127.0.0.1:8000")
    assert url2 == "https://main.d123.amplifyapp.com/track/GRV-LIVE-0042"


def test_health_endpoint_ok():
    client = TestClient(main.app)
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"


def test_daily_s3_backup_archives_sqlite_chroma_and_uploads(tmp_path):
    import sqlite3

    db_path = tmp_path / "grievance.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT);")
    conn.execute("INSERT INTO items (name) VALUES ('pothole-1');")
    conn.commit()
    conn.close()

    chroma_dir = tmp_path / "chroma_db"
    chroma_dir.mkdir()
    (chroma_dir / "chroma.sqlite3").write_bytes(b"chroma-marker")

    uploads_dir = tmp_path / "uploads"
    uploads_dir.mkdir()
    (uploads_dir / "proof.jpg").write_bytes(b"jpeg-bytes")

    archive_path = tmp_path / "out" / "backup.tar.gz"
    info = create_backup_archive(archive_path, db_path, chroma_dir, uploads_dir)
    assert archive_path.exists()
    assert set(info["included"]) == {"sqlite", "chroma_db", "uploads"}

    with tarfile.open(archive_path, "r:gz") as tar:
        names = set(tar.getnames())
    assert "sqlite/grievance.db" in names
    assert "chroma_db/chroma.sqlite3" in names
    assert "uploads/proof.jpg" in names

    uploaded = []

    class FakeS3:
        def upload_file(self, Filename, Bucket, Key, ExtraArgs=None):
            uploaded.append((Filename, Bucket, Key, ExtraArgs))

    res = upload_archive_to_s3(
        archive_path=archive_path,
        bucket="samadhan-private-backups",
        prefix="ec2-prod",
        region="ap-south-1",
        s3_client=FakeS3(),
    )
    assert res["bucket"] == "samadhan-private-backups"
    assert len(uploaded) == 2
    assert all(call[3] == {"ServerSideEncryption": "AES256"} for call in uploaded)
    assert uploaded[1][2] == "ec2-prod/latest.tar.gz"
