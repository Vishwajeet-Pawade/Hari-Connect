"""FastAPI routes for E4 photo evidence verification."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from auth import AuthPrincipal, require_roles
from access import ensure_ticket_access
from models import LiveGrievance, User
from photo_evidence import list_admin_officer_complaints, list_photo_evidence, verify_and_record_photo

router = APIRouter(prefix="/api", tags=["Photo Evidence (E4)"])


@router.get("/admin/officer-complaints")
def api_admin_officer_complaints(db: Session = Depends(get_db)):
    items = list_admin_officer_complaints(db)
    return {"count": len(items), "complaints": items}


class PhotoVerifyIn(BaseModel):
    image_b64: str
    role: str = "after"
    exif_lat: Optional[float] = None
    exif_lon: Optional[float] = None
    exif_time: Optional[str] = None
    expected_lat: Optional[float] = None
    expected_lon: Optional[float] = None
    submitted_at: Optional[str] = None


@router.post("/grievances/{grievance_id}/photo-evidence/verify")
def api_verify_photo(grievance_id: str, body: PhotoVerifyIn, db: Session = Depends(get_db)):
    try:
        return verify_and_record_photo(
            db,
            grievance_id=grievance_id,
            image_b64=body.image_b64,
            role=body.role,
            exif_lat=body.exif_lat,
            exif_lon=body.exif_lon,
            exif_time=body.exif_time,
            expected_lat=body.expected_lat,
            expected_lon=body.expected_lon,
            submitted_at=body.submitted_at,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid image payload: {e}")


@router.get("/grievances/{grievance_id}/photo-evidence")
def api_list_photo_evidence(grievance_id: str, db: Session = Depends(get_db)):
    return {"grievance_id": grievance_id, "records": list_photo_evidence(db, grievance_id)}


class FieldWorkerPhotoReqIn(BaseModel):
    field_worker_id: str
    dept_id: str
    requested_by_officer_id: str
    instruction: str = "Please visit the site and upload a live after-fix photo."


class FieldWorkerUploadIn(BaseModel):
    image_b64: str
    exif_lat: Optional[float] = None
    exif_lon: Optional[float] = None
    exif_time: Optional[str] = None
    expected_lat: Optional[float] = None
    expected_lon: Optional[float] = None
    submitted_at: Optional[str] = None


class OfficerVerifyPhotoIn(BaseModel):
    approve: bool
    note: str = ""


@router.get("/departments/{dept_id}/field-workers")
def api_list_dept_field_workers(dept_id: str, db: Session = Depends(get_db)):
    from models import User
    rows = db.query(User).filter(User.role == "field_worker", User.department_id == dept_id).all()
    return {
        "department_id": dept_id,
        "field_workers": [
            {"user_id": u.user_id, "username": u.username, "name": u.name, "department_id": u.department_id}
            for u in rows
        ],
    }


@router.post("/grievances/{grievance_id}/field-worker-photo-request")
def api_create_fw_photo_request(grievance_id: str, body: FieldWorkerPhotoReqIn, db: Session = Depends(get_db)):
    from datetime import datetime
    from sqlalchemy import text
    from photo_evidence import ensure_photo_evidence_table
    ensure_photo_evidence_table(db)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    res = db.execute(
        text(
            """
            INSERT INTO field_worker_photo_requests
              (grievance_id, dept_id, requested_by_officer_id, field_worker_id, instruction, status, created_at, updated_at)
            VALUES (:g, :d, :o, :fw, :i, 'REQUESTED', :c, :c)
            """
        ),
        {"g": grievance_id, "d": body.dept_id, "o": body.requested_by_officer_id, "fw": body.field_worker_id, "i": body.instruction, "c": now_str},
    )
    db.commit()
    return {"id": res.lastrowid, "grievance_id": grievance_id, "field_worker_id": body.field_worker_id, "status": "REQUESTED"}


@router.get("/field-worker/{field_worker_id}/photo-requests")
def api_list_fw_photo_requests(field_worker_id: str, db: Session = Depends(get_db)):
    import json
    from sqlalchemy import text
    from photo_evidence import ensure_photo_evidence_table
    ensure_photo_evidence_table(db)
    rows = db.execute(
        text(
            """
            SELECT id, grievance_id, dept_id, requested_by_officer_id, field_worker_id, instruction, verdict, reasons_json, status, created_at, updated_at
            FROM field_worker_photo_requests
            WHERE field_worker_id = :fw
            ORDER BY id DESC
            """
        ),
        {"fw": field_worker_id},
    ).fetchall()
    return {
        "field_worker_id": field_worker_id,
        "requests": [
            {
                "id": r[0],
                "grievance_id": r[1],
                "dept_id": r[2],
                "requested_by_officer_id": r[3],
                "field_worker_id": r[4],
                "instruction": r[5],
                "verdict": r[6],
                "reasons": json.loads(r[7] or "[]"),
                "status": r[8],
                "created_at": r[9],
                "updated_at": r[10],
            }
            for r in rows
        ],
    }


@router.post("/field-worker/photo-requests/{req_id}/upload")
def api_fw_upload_photo(req_id: int, body: FieldWorkerUploadIn, db: Session = Depends(get_db)):
    import json
    from datetime import datetime
    from sqlalchemy import text
    from photo_evidence import ensure_photo_evidence_table, record_officer_photo_warning
    ensure_photo_evidence_table(db)
    row = db.execute(
        text("SELECT grievance_id, field_worker_id FROM field_worker_photo_requests WHERE id = :id"),
        {"id": req_id},
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Photo request not found")
    gid, fw_id = row[0], row[1]

    # Always pull ticket's real GPS location & submission date from DB when omitted by client
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()
    exp_lat = body.expected_lat if body.expected_lat is not None else (getattr(ticket, "gps_latitude", None) if ticket else None)
    exp_lon = body.expected_lon if body.expected_lon is not None else (getattr(ticket, "gps_longitude", None) if ticket else None)
    sub_at = body.submitted_at if body.submitted_at is not None else (getattr(ticket, "submission_date", None) if ticket else None)

    try:
        pe = verify_and_record_photo(
            db,
            grievance_id=gid,
            image_b64=body.image_b64,
            role="after",
            exif_lat=body.exif_lat,
            exif_lon=body.exif_lon,
            exif_time=body.exif_time,
            expected_lat=exp_lat,
            expected_lon=exp_lon,
            submitted_at=sub_at,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid image payload: {e}")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if pe["verdict"] != "MATCHED":
        warning = record_officer_photo_warning(db, fw_id, gid, pe["verdict"], pe["reasons"])
        db.execute(
            text(
                """
                UPDATE field_worker_photo_requests
                SET photo_b64 = NULL, verdict = :v, reasons_json = :r, status = 'REJECTED', updated_at = :u
                WHERE id = :id
                """
            ),
            {"v": pe["verdict"], "r": json.dumps(pe["reasons"]), "u": now_str, "id": req_id},
        )
        db.commit()
        status_code = 400 if pe["verdict"] == "SUSPICIOUS" else 409
        reason_summary = "; ".join(pe["reasons"])
        detail_msg = (
            f"Photo rejected ({pe['verdict']}) and NOT stored: {reason_summary}. "
            f"{warning['warning_message']}"
        )
        return JSONResponse(
            status_code=status_code,
            content={
                "detail": detail_msg,
                "request_id": req_id,
                "grievance_id": gid,
                "verdict": pe["verdict"],
                "reasons": pe["reasons"],
                "evidence": pe,
                "warning": warning,
                "status": "REJECTED",
                "photo_stored": False,
            },
        )

    # Compress and store ONLY after E4 + EXIF/GPS verification + original hashing pass
    from storage import store_media_with_hashes
    try:
        stored = store_media_with_hashes(
            body.image_b64,
            grievance_id=gid,
            sensitive=False,
            strip_exif=False,
            scope="fw_after",
            compress=True,
        )
    except Exception:
        stored = {
            "url": body.image_b64,
            "original_sha256": pe["original_sha256"],
            "stored_sha256": pe["original_sha256"],
            "compressed": False,
        }

    stored_url = stored["url"]
    orig_hash = pe["original_sha256"]
    stored_hash = stored["stored_sha256"] or orig_hash
    pe["stored_sha256"] = stored_hash
    pe["stored_url"] = stored_url if stored_url and not stored_url.startswith("data:") else None

    if pe.get("record_id"):
        db.execute(
            text(
                "UPDATE photo_evidence_records SET stored_sha256 = :ss, stored_url = :su WHERE id = :rid"
            ),
            {"ss": stored_hash, "su": pe["stored_url"], "rid": pe["record_id"]},
        )

    db.execute(
        text(
            """
            UPDATE field_worker_photo_requests
            SET photo_b64 = :p, verdict = :v, reasons_json = :r,
                original_sha256 = :os, stored_sha256 = :ss,
                status = 'UPLOADED', updated_at = :u
            WHERE id = :id
            """
        ),
        {
            "p": stored_url,
            "v": pe["verdict"],
            "r": json.dumps(pe["reasons"]),
            "os": orig_hash,
            "ss": stored_hash,
            "u": now_str,
            "id": req_id,
        },
    )
    db.commit()
    return {
        "request_id": req_id,
        "grievance_id": gid,
        "evidence": pe,
        "warning": None,
        "status": "UPLOADED",
        "photo_stored": True,
        "original_sha256": orig_hash,
        "stored_sha256": stored_hash,
        "compressed": bool(stored.get("compressed")),
    }


@router.post("/field-worker/photo-requests/{req_id}/verify")
def api_officer_verify_fw_photo(
    req_id: int,
    body: OfficerVerifyPhotoIn,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "supervisor", "admin")),
):
    from datetime import datetime
    from sqlalchemy import text
    from photo_evidence import ensure_photo_evidence_table
    ensure_photo_evidence_table(db)
    row = db.execute(
        text("SELECT grievance_id, photo_b64, status FROM field_worker_photo_requests WHERE id = :id"),
        {"id": req_id},
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Photo request not found")
    gid, photo_b64, current_status = row[0], row[1], row[2]
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()
    if ticket:
        ensure_ticket_access(current_user, ticket, write=True)
    if body.approve and (not photo_b64 or current_status != "UPLOADED"):
        raise HTTPException(
            status_code=400,
            detail="Cannot approve or share a rejected or missing photo. Ask the field worker to upload a verified site photo.",
        )

    new_status = "VERIFIED" if body.approve else "REJECTED"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.execute(
        text("UPDATE field_worker_photo_requests SET status = :s, updated_at = :u WHERE id = :id"),
        {"s": new_status, "u": now_str, "id": req_id},
    )
    if body.approve and photo_b64:
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS resolution_photos (
                    grievance_id TEXT PRIMARY KEY,
                    photo_b64 TEXT NOT NULL,
                    source TEXT NOT NULL,
                    verified_by TEXT,
                    note TEXT,
                    updated_at TEXT NOT NULL
                )
                """
            )
        )
        db.execute(
            text(
                """
                INSERT INTO resolution_photos (grievance_id, photo_b64, source, verified_by, note, updated_at)
                VALUES (:g, :p, 'FIELD_WORKER_VERIFIED', :vb, :n, :u)
                ON CONFLICT(grievance_id) DO UPDATE SET
                    photo_b64 = excluded.photo_b64,
                    source = excluded.source,
                    verified_by = excluded.verified_by,
                    note = excluded.note,
                    updated_at = excluded.updated_at
                """
            ),
            {"g": gid, "p": photo_b64, "vb": current_user.name, "n": body.note or "", "u": now_str},
        )
    db.commit()
    return {"request_id": req_id, "grievance_id": gid, "status": new_status, "shared_with_citizen": bool(body.approve and photo_b64), "note": body.note}


@router.get("/grievances/{grievance_id}/field-worker-photo-requests")
def api_list_grievance_fw_photo_requests(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "supervisor", "admin", "field_worker")),
):
    import json
    from sqlalchemy import text
    from photo_evidence import ensure_photo_evidence_table
    ensure_photo_evidence_table(db)
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if ticket:
        ensure_ticket_access(current_user, ticket, write=False)
    rows = db.execute(
        text(
            """
            SELECT id, grievance_id, dept_id, requested_by_officer_id, field_worker_id,
                   instruction, photo_b64, verdict, reasons_json, status, created_at, updated_at
            FROM field_worker_photo_requests
            WHERE grievance_id = :g
            ORDER BY id DESC
            """
        ),
        {"g": grievance_id},
    ).fetchall()
    fw_ids = list({r[4] for r in rows if r[4]})
    fw_names = {}
    if fw_ids:
        for u in db.query(User).filter(User.user_id.in_(fw_ids)).all():
            fw_names[u.user_id] = u.name
    return {
        "grievance_id": grievance_id,
        "requests": [
            {
                "id": r[0],
                "grievance_id": r[1],
                "dept_id": r[2],
                "requested_by_officer_id": r[3],
                "field_worker_id": r[4],
                "field_worker_name": fw_names.get(r[4], r[4]),
                "instruction": r[5],
                "photo_b64": r[6] if r[9] in ("UPLOADED", "VERIFIED") else None,
                "verdict": r[7],
                "reasons": json.loads(r[8] or "[]"),
                "status": r[9],
                "created_at": r[10],
                "updated_at": r[11],
            }
            for r in rows
        ],
    }


@router.get("/grievances/{grievance_id}/resolution-photo")
def api_get_resolution_photo(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "supervisor", "admin")),
):
    from sqlalchemy import text
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Grievance not found")
    ensure_ticket_access(current_user, ticket, write=False)
    if bool(getattr(ticket, "sensitive", False)) or bool(getattr(ticket, "identity_hiding", False)):
        return {"grievance_id": grievance_id, "photo_b64": None}
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS resolution_photos (
                grievance_id TEXT PRIMARY KEY,
                photo_b64 TEXT NOT NULL,
                source TEXT NOT NULL,
                verified_by TEXT,
                note TEXT,
                updated_at TEXT NOT NULL
            )
            """
        )
    )
    row = db.execute(
        text("SELECT photo_b64, source, verified_by, note, updated_at FROM resolution_photos WHERE grievance_id = :g"),
        {"g": grievance_id},
    ).fetchone()
    if not row:
        return {"grievance_id": grievance_id, "photo_b64": None}
    return {
        "grievance_id": grievance_id,
        "photo_b64": row[0],
        "source": row[1],
        "verified_by": row[2],
        "note": row[3],
        "updated_at": row[4],
    }
