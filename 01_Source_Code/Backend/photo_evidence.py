"""
E4: Photo evidence verification (reused photo, EXIF GPS/time read BEFORE stripping,
location/time mismatch, and MATCHED / SUSPICIOUS / UNCERTAIN verdicts).
Missing metadata is NEVER treated as proof of cheating. AI alone never proves a repair.
"""

import base64
import hashlib
import io
import json
import math
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import text
from sqlalchemy.orm import Session


def requires_photo_proof(ticket: Any) -> bool:
    """
    Physical civic issues (roads, water, electricity, drain, garbage, streetlight)
    REQUIRE a real after-fix photo. Sensitive/privacy cases (child harassment,
    police, bribery, identity-hiding) do NOT require a photo.
    """
    if bool(getattr(ticket, "sensitive", False)) or bool(getattr(ticket, "identity_hiding", False)):
        return False
    dept = str(getattr(ticket, "department_id", "") or "").upper()
    if dept == "D016":
        return False
    physical_depts = {"D001", "D002", "D003", "D004", "D005", "D007", "D021"}
    if dept in physical_depts:
        return True
    # Also cover new/future policy departments handling physical civic issues
    cat_blob = " ".join([
        str(getattr(ticket, "category_id", "") or ""),
        str(getattr(ticket, "complaint_text", "") or ""),
        str(getattr(ticket, "original_text", "") or ""),
    ]).lower()
    return any(kw in cat_blob for kw in ("road", "pothole", "pipeline", "water leak", "drain", "sewer", "garbage", "streetlight", "electric pole"))


def ensure_photo_evidence_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS photo_evidence_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                grievance_id TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'after',
                sha256 TEXT NOT NULL,
                dhash TEXT,
                exif_lat REAL,
                exif_lon REAL,
                exif_time TEXT,
                verdict TEXT NOT NULL,
                reasons_json TEXT NOT NULL,
                needs_human_review INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS officer_photo_warnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                officer_id TEXT NOT NULL,
                grievance_id TEXT NOT NULL,
                verdict TEXT NOT NULL,
                reasons_json TEXT NOT NULL,
                escalated_to_admin INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS field_worker_photo_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                grievance_id TEXT NOT NULL,
                dept_id TEXT NOT NULL,
                requested_by_officer_id TEXT NOT NULL,
                field_worker_id TEXT NOT NULL,
                instruction TEXT,
                photo_b64 TEXT,
                verdict TEXT,
                reasons_json TEXT,
                status TEXT NOT NULL DEFAULT 'REQUESTED',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
    )
    # Idempotent migrations for original vs stored image hashes
    for tbl, col_def in (
        ("photo_evidence_records", "original_sha256 TEXT"),
        ("photo_evidence_records", "stored_sha256 TEXT"),
        ("photo_evidence_records", "stored_url TEXT"),
        ("field_worker_photo_requests", "original_sha256 TEXT"),
        ("field_worker_photo_requests", "stored_sha256 TEXT"),
    ):
        col_name = col_def.split()[0]
        try:
            cols = [r[1] for r in db.execute(text(f"PRAGMA table_info({tbl})")).fetchall()]
            if cols and col_name not in cols:
                db.execute(text(f"ALTER TABLE {tbl} ADD COLUMN {col_def}"))
        except Exception:
            pass
    db.commit()


def record_officer_photo_warning(
    db: Session,
    officer_id: str,
    grievance_id: str,
    verdict: str,
    reasons: List[str],
) -> Dict[str, Any]:
    """Track suspicious/uncertain photo attempts per officer; escalate to Admin after > 5 strikes."""
    ensure_photo_evidence_table(db)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    prev_count = db.execute(
        text("SELECT COUNT(*) FROM officer_photo_warnings WHERE officer_id = :o"),
        {"o": officer_id},
    ).scalar() or 0
    count = int(prev_count) + 1
    escalate = count > 5

    db.execute(
        text(
            """
            INSERT INTO officer_photo_warnings (officer_id, grievance_id, verdict, reasons_json, escalated_to_admin, created_at)
            VALUES (:o, :g, :v, :r, :e, :c)
            """
        ),
        {"o": officer_id, "g": grievance_id, "v": verdict, "r": json.dumps(reasons), "e": 1 if escalate else 0, "c": now_str},
    )
    db.commit()
    if escalate:
        from agents.audit_logger import AuditLogger
        AuditLogger.log(
            db=db,
            actor="AI_SYSTEM",
            grievance_id=grievance_id,
            tool_action="OFFICER_FAKE_PHOTO_ADMIN_COMPLAINT",
            policy_rule="E4_REPEATED_INVALID_PHOTO_ESCALATION",
            reasoning=f"Staff {officer_id} submitted {count} invalid/suspicious repair photos (>5 limit). Complaint escalated to Admin.",
            confidence=None,
            model="photo-evidence-guard-v1",
        )
        msg = f"Limit exceeded ({count} attempts). Complaint escalated to Admin for fake work."
    else:
        msg = f"Warning {count}/5: Upload a genuine repair photo taken at the site."
    return {"officer_id": officer_id, "warning_count": count, "escalated_to_admin": escalate, "warning_message": msg}


def list_admin_officer_complaints(db: Session) -> List[Dict[str, Any]]:
    ensure_photo_evidence_table(db)
    rows = db.execute(
        text(
            """
            SELECT id, officer_id, grievance_id, verdict, reasons_json, escalated_to_admin, created_at
            FROM officer_photo_warnings
            WHERE escalated_to_admin = 1
            ORDER BY id DESC
            """
        )
    ).fetchall()
    return [
        {
            "id": r[0],
            "officer_id": r[1],
            "grievance_id": r[2],
            "verdict": r[3],
            "reasons": json.loads(r[4] or "[]"),
            "escalated_to_admin": bool(r[5]),
            "created_at": r[6],
        }
        for r in rows
    ]


def _decode_image_bytes(image_b64: str) -> bytes:
    raw = (image_b64 or "").strip()
    if "," in raw and raw.lower().startswith("data:"):
        raw = raw.split(",", 1)[1]
    return base64.b64decode(raw)


def _compute_dhash(img_bytes: bytes) -> Optional[str]:
    """8x8 difference hash using Pillow if available; None otherwise."""
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(img_bytes)).convert("L").resize((9, 8))
        pixels = list(img.getdata())
        bits = []
        for row in range(8):
            for col in range(8):
                left = pixels[row * 9 + col]
                right = pixels[row * 9 + col + 1]
                bits.append("1" if left > right else "0")
        return f"{int(''.join(bits), 2):016x}"
    except Exception:
        return None


def _hamming(h1: Optional[str], h2: Optional[str]) -> Optional[int]:
    if not h1 or not h2 or len(h1) != len(h2):
        return None
    try:
        return bin(int(h1, 16) ^ int(h2, 16)).count("1")
    except Exception:
        return None


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _dms_to_decimal(dms: Any, ref: Any) -> Optional[float]:
    try:
        def _val(x: Any) -> float:
            if isinstance(x, tuple) and len(x) == 2 and x[1]:
                return float(x[0]) / float(x[1])
            return float(x)
        deg, mins, secs = dms[0], dms[1], dms[2]
        dec = _val(deg) + _val(mins) / 60.0 + _val(secs) / 3600.0
        ref_str = str(ref or "").strip().upper()
        if ref_str in ("S", "W"):
            dec = -dec
        return dec
    except Exception:
        return None


def _extract_exif_gps_and_time(img_bytes: bytes) -> Tuple[Optional[float], Optional[float], Optional[str]]:
    """Read GPS coordinates and DateTimeOriginal BEFORE EXIF is stripped."""
    try:
        from PIL import Image, ExifTags
        img = Image.open(io.BytesIO(img_bytes))
        exif = img.getexif()
        if not exif:
            return None, None, None
        lat = lon = None
        dt_str = None
        for tag_id, val in exif.items():
            tag = ExifTags.TAGS.get(tag_id, tag_id)
            if tag in ("DateTimeOriginal", "DateTime") and val and not dt_str:
                dt_str = str(val).replace(":", "-", 2)
        gps_ifd = None
        try:
            gps_ifd = exif.get_ifd(0x8825)
        except Exception:
            gps_ifd = exif.get(34853)
        if gps_ifd and isinstance(gps_ifd, dict):
            gps_tags = {ExifTags.GPSTAGS.get(k, k): v for k, v in gps_ifd.items()}
            if "GPSLatitude" in gps_tags and "GPSLatitudeRef" in gps_tags:
                lat = _dms_to_decimal(gps_tags["GPSLatitude"], gps_tags["GPSLatitudeRef"])
            if "GPSLongitude" in gps_tags and "GPSLongitudeRef" in gps_tags:
                lon = _dms_to_decimal(gps_tags["GPSLongitude"], gps_tags["GPSLongitudeRef"])
        # DateTimeOriginal may live in the Exif sub-IFD (0x8769)
        if not dt_str:
            try:
                exif_ifd = exif.get_ifd(0x8769)
                if exif_ifd and isinstance(exif_ifd, dict):
                    for k, v in exif_ifd.items():
                        tag = ExifTags.TAGS.get(k, k)
                        if tag in ("DateTimeOriginal", "DateTimeDigitized", "DateTime") and v:
                            dt_str = str(v).replace(":", "-", 2)
                            break
            except Exception:
                pass
        return lat, lon, dt_str
    except Exception:
        return None, None, None


def verify_and_record_photo(
    db: Session,
    grievance_id: str,
    image_b64: str,
    role: str = "after",
    exif_lat: Optional[float] = None,
    exif_lon: Optional[float] = None,
    exif_time: Optional[str] = None,
    expected_lat: Optional[float] = None,
    expected_lon: Optional[float] = None,
    submitted_at: Optional[str] = None,
    stored_sha256: Optional[str] = None,
    stored_url: Optional[str] = None,
) -> Dict[str, Any]:
    ensure_photo_evidence_table(db)
    img_bytes = _decode_image_bytes(image_b64)
    original_sha256 = hashlib.sha256(img_bytes).hexdigest()
    sha256 = original_sha256
    dhash = _compute_dhash(img_bytes)

    # Read EXIF before stripping; caller-supplied metadata used as fallback in tests
    e_lat, e_lon, e_time = _extract_exif_gps_and_time(img_bytes)
    lat = exif_lat if exif_lat is not None else e_lat
    lon = exif_lon if exif_lon is not None else e_lon
    cap_time = exif_time if exif_time is not None else e_time

    reasons: List[str] = []
    suspicious = False
    uncertain = False

    # 1. Reused photo check (exact original SHA-256 or perceptual dHash across other grievances)
    existing = db.execute(
        text(
            """
            SELECT grievance_id, sha256, dhash, original_sha256
            FROM photo_evidence_records
            WHERE grievance_id != :g
            """
        ),
        {"g": grievance_id},
    ).fetchall()
    for other_gid, other_sha, other_dhash, other_orig_sha in existing:
        if other_sha == original_sha256 or (other_orig_sha and other_orig_sha == original_sha256):
            suspicious = True
            reasons.append(f"REUSED_PHOTO: identical image previously used in {other_gid}")
            break
        dist = _hamming(dhash, other_dhash)
        if dist is not None and dist <= 6:
            suspicious = True
            reasons.append(f"REUSED_SIMILAR_PHOTO: visually similar (dhash dist={dist}) to {other_gid}")
            break

    # 2. Location mismatch check
    if lat is not None and lon is not None and expected_lat is not None and expected_lon is not None:
        dist_km = _haversine_km(lat, lon, expected_lat, expected_lon)
        if dist_km > 1.0:
            suspicious = True
            reasons.append(f"GPS_MISMATCH: photo is {dist_km:.2f} km from grievance location")
    elif lat is None or lon is None:
        uncertain = True
        reasons.append("MISSING_GPS_METADATA: not proof of cheating; requires human review")

    # 3. Time mismatch check
    if cap_time and submitted_at:
        try:
            t_cap = datetime.fromisoformat(cap_time.replace("Z", "").replace(" ", "T"))
            t_sub = datetime.fromisoformat(submitted_at.replace("Z", "").replace(" ", "T"))
            if t_cap < t_sub:
                suspicious = True
                reasons.append("TIME_BEFORE_SUBMISSION: photo timestamp is earlier than grievance submission")
        except Exception:
            uncertain = True
            reasons.append("UNPARSABLE_TIMESTAMP: requires human review")
    elif not cap_time:
        uncertain = True
        reasons.append("MISSING_TIME_METADATA: not proof of cheating; requires human review")

    if suspicious:
        verdict = "SUSPICIOUS"
    elif uncertain:
        verdict = "UNCERTAIN"
    else:
        verdict = "MATCHED"
        reasons.append("METADATA_CONSISTENT: GPS, timestamp, and uniqueness checks passed")

    needs_human_review = verdict != "MATCHED"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    final_stored_sha = stored_sha256 or original_sha256
    cur = db.execute(
        text(
            """
            INSERT INTO photo_evidence_records
              (grievance_id, role, sha256, original_sha256, stored_sha256, stored_url, dhash, exif_lat, exif_lon, exif_time, verdict, reasons_json, needs_human_review, created_at)
            VALUES (:g, :r, :s, :os, :ss, :su, :d, :lat, :lon, :tm, :v, :rj, :hr, :c)
            """
        ),
        {
            "g": grievance_id,
            "r": role,
            "s": sha256,
            "os": original_sha256,
            "ss": final_stored_sha,
            "su": stored_url,
            "d": dhash,
            "lat": lat,
            "lon": lon,
            "tm": cap_time,
            "v": verdict,
            "rj": json.dumps(reasons),
            "hr": 1 if needs_human_review else 0,
            "c": now_str,
        },
    )
    db.commit()

    return {
        "record_id": cur.lastrowid,
        "grievance_id": grievance_id,
        "role": role,
        "sha256": sha256,
        "original_sha256": original_sha256,
        "stored_sha256": final_stored_sha,
        "stored_url": stored_url,
        "dhash": dhash,
        "verdict": verdict,
        "reasons": reasons,
        "needs_human_review": needs_human_review,
        "note": "AI alone never proves a repair.",
    }


def list_photo_evidence(db: Session, grievance_id: str) -> List[Dict[str, Any]]:
    ensure_photo_evidence_table(db)
    rows = db.execute(
        text(
            """
            SELECT id, grievance_id, role, sha256, dhash, exif_lat, exif_lon, exif_time, verdict, reasons_json, needs_human_review, created_at
            FROM photo_evidence_records WHERE grievance_id = :g ORDER BY id DESC
            """
        ),
        {"g": grievance_id},
    ).fetchall()
    return [
        {
            "id": r[0],
            "grievance_id": r[1],
            "role": r[2],
            "sha256": r[3],
            "dhash": r[4],
            "exif_lat": r[5],
            "exif_lon": r[6],
            "exif_time": r[7],
            "verdict": r[8],
            "reasons": json.loads(r[9] or "[]"),
            "needs_human_review": bool(r[10]),
            "created_at": r[11],
        }
        for r in rows
    ]
