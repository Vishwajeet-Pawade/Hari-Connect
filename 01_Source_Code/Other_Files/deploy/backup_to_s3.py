"""
Daily backup of SamadhanAI SQLite database, ChromaDB vector directory, and uploads
to a private AWS S3 bucket using the EC2 IAM instance role (or local AWS creds).
"""

from __future__ import annotations

import datetime
import os
import shutil
import sqlite3
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Optional

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

try:
    import boto3
except ImportError:
    boto3 = None


def _resolve_path(raw: Optional[str], default_rel: str, backend_dir: Path) -> Path:
    val = (raw or default_rel).strip()
    p = Path(val)
    if p.is_absolute():
        return p
    return (backend_dir / p).resolve()


def _snapshot_sqlite(db_path: Path, dest_path: Path) -> bool:
    if not db_path.exists():
        return False
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    src_conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=30.0)
    dst_conn = sqlite3.connect(str(dest_path))
    try:
        src_conn.backup(dst_conn)
        row = dst_conn.execute("PRAGMA integrity_check").fetchone()
        if not row or row[0] != "ok":
            raise RuntimeError(f"SQLite backup integrity_check failed: {row}")
    finally:
        dst_conn.close()
        src_conn.close()
    return True


def create_backup_archive(
    archive_path: Path,
    db_path: Path,
    chroma_path: Path,
    uploads_dir: Path,
) -> dict:
    """Create a .tar.gz containing hot SQLite snapshot, ChromaDB, and uploads."""
    included = []
    with tempfile.TemporaryDirectory(prefix="samadhan_stage_") as stage_raw:
        stage_dir = Path(stage_raw)

        db_dest = stage_dir / "sqlite" / db_path.name
        if _snapshot_sqlite(db_path, db_dest):
            included.append("sqlite")

        if chroma_path.exists():
            shutil.copytree(chroma_path, stage_dir / "chroma_db", dirs_exist_ok=True)
            included.append("chroma_db")

        uploads_dest = stage_dir / "uploads"
        if uploads_dir.exists():
            shutil.copytree(uploads_dir, uploads_dest, dirs_exist_ok=True)
        else:
            uploads_dest.mkdir(parents=True, exist_ok=True)
        included.append("uploads")

        archive_path.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive_path, "w:gz") as tar:
            for item in sorted(stage_dir.iterdir()):
                tar.add(item, arcname=item.name)

    return {
        "archive_path": str(archive_path),
        "size_bytes": archive_path.stat().st_size,
        "included": included,
    }


def upload_archive_to_s3(
    archive_path: Path,
    bucket: str,
    prefix: str,
    region: str = "ap-south-1",
    s3_client=None,
) -> dict:
    """Upload archive cleanly to private S3 bucket with AES256 server-side encryption."""
    clean_bucket = (bucket or "").strip()
    if not clean_bucket or clean_bucket.startswith("your_"):
        raise RuntimeError("S3_BACKUP_BUCKET is not configured.")

    if s3_client is None:
        if boto3 is None:
            raise RuntimeError("boto3 is required for S3 backups.")
        s3_client = boto3.client("s3", region_name=region)

    clean_prefix = (prefix or "samadhan-backups").strip().strip("/")
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    date_part = now_utc.strftime("%Y-%m-%d")
    ts_key = f"{clean_prefix}/{date_part}/{archive_path.name}"
    latest_key = f"{clean_prefix}/latest.tar.gz"

    extra = {"ServerSideEncryption": "AES256"}
    s3_client.upload_file(str(archive_path), clean_bucket, ts_key, ExtraArgs=extra)
    s3_client.upload_file(str(archive_path), clean_bucket, latest_key, ExtraArgs=extra)

    return {
        "bucket": clean_bucket,
        "timestamped_key": ts_key,
        "latest_key": latest_key,
        "size_bytes": archive_path.stat().st_size,
    }


def run_backup(backend_dir: Optional[Path] = None, s3_client=None) -> dict:
    repo_root = Path(__file__).resolve().parent.parent
    bdir = backend_dir or (repo_root / "backend")
    env_file = bdir / ".env"
    if load_dotenv is not None and env_file.exists():
        load_dotenv(env_file, override=False)

    db_path = _resolve_path(os.getenv("DB_PATH"), "./grievance.db", bdir)
    chroma_path = _resolve_path(os.getenv("CHROMA_PATH"), "./chroma_db", bdir)
    uploads_dir = _resolve_path(os.getenv("UPLOADS_DIR"), "./uploads", bdir)
    bucket = (os.getenv("S3_BACKUP_BUCKET") or os.getenv("S3_BUCKET") or "").strip()
    prefix = (os.getenv("S3_BACKUP_PREFIX") or "samadhan-backups").strip()
    region = (os.getenv("AWS_REGION") or "ap-south-1").strip() or "ap-south-1"

    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    with tempfile.TemporaryDirectory(prefix="samadhan_s3_bak_") as tmp_raw:
        archive_path = Path(tmp_raw) / f"samadhan-backup-{stamp}.tar.gz"
        pack_info = create_backup_archive(archive_path, db_path, chroma_path, uploads_dir)
        upload_info = upload_archive_to_s3(
            archive_path=archive_path,
            bucket=bucket,
            prefix=prefix,
            region=region,
            s3_client=s3_client,
        )
    return {**pack_info, **upload_info}


if __name__ == "__main__":
    try:
        res = run_backup()
        print(
            f"[Backup] Uploaded s3://{res['bucket']}/{res['timestamped_key']} "
            f"({res['size_bytes']} bytes, parts={','.join(res['included'])})"
        )
    except Exception as exc:
        print(f"[Backup] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
