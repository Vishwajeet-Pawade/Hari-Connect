"""
Inbound SMS Webhook Router for Offline / Zero-Signal Citizen Submissions.

Receives forwarded SMS payloads from an SMS gateway (MSG91/Twilio) or an
Android SMS-to-Webhook forwarder app (e.g., SMS Forwarder / MacroDroid):
  POST /api/webhooks/inbound-sms

Supports:
1. Compact structured SamadhanAI SMS packet:
   SMD1|<idem_key>|<cat_id>|<taluka>|<locality>|<lat,lng>|<ANON=0|1>|<complaint_text>
2. Plain free-text SMS from any keypad/feature phone (auto-triaged via IntakeAgent).

Deduplicates against browser offlineQueue.js auto-sync via idempotency_key.
"""

from __future__ import annotations

import os
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from auth import AuthPrincipal
from database import get_db
from models import AuditLog, LiveGrievance
from schemas import GrievanceCreate
from silence_service import get_idempotent_submission, save_idempotent_submission

router = APIRouter(prefix="/api/webhooks", tags=["Offline SMS Webhook"])


class SmsGatewayConfigOut(BaseModel):
    gateway_number: str
    protocol: str = "SMD1"
    secret_required: bool = False


def _parse_smd1_packet(raw_body: str) -> Optional[Dict[str, Any]]:
    text = (raw_body or "").strip()
    if not text.startswith("SMD1|"):
        return None
    parts = text.split("|", 7)
    # Pad missing segments if truncated
    while len(parts) < 8:
        parts.append("")
    _, idem_key, cat_id, taluka, locality, gps_raw, anon_raw, complaint_text = parts

    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None
    if "," in gps_raw:
        try:
            lat_s, lng_s = gps_raw.split(",", 1)
            gps_lat = float(lat_s.strip())
            gps_lng = float(lng_s.strip())
        except (ValueError, TypeError):
            gps_lat = None
            gps_lng = None

    anon_flag = anon_raw.strip().upper() in ("ANON=1", "1", "TRUE", "YES")
    clean_cat = cat_id.strip()
    if not clean_cat or clean_cat.upper() in ("AUTO", "NONE", "-"):
        clean_cat = None

    return {
        "idempotency_key": idem_key.strip() or None,
        "category_id": clean_cat,
        "taluka": taluka.strip() or "Nanded",
        "locality": locality.strip() or "District Area",
        "gps_latitude": gps_lat,
        "gps_longitude": gps_lng,
        "identity_hiding": anon_flag,
        "complaint_text": complaint_text.strip(),
    }


@router.get("/sms-config", response_model=SmsGatewayConfigOut)
def get_sms_gateway_config():
    """Publicly exposes the District SMS Gateway number (if configured in .env) for offline SMS links."""
    return SmsGatewayConfigOut(
        gateway_number=(os.getenv("SMS_GATEWAY_NUMBER") or "").strip(),
        protocol="SMD1",
        secret_required=bool((os.getenv("SMS_WEBHOOK_SECRET") or "").strip()),
    )


@router.post("/inbound-sms")
async def receive_inbound_sms(
    request: Request,
    db: Session = Depends(get_db),
    x_sms_webhook_secret: Optional[str] = Header(default=None),
    secret: Optional[str] = Query(default=None),
):
    """
    Convert an inbound offline SMS (structured SMD1|... or plain text) into a real
    SamadhanAI grievance ticket with full AI triage, routing, SLA, and deduplication.
    """
    expected_secret = (os.getenv("SMS_WEBHOOK_SECRET") or "").strip()
    if expected_secret:
        provided = (x_sms_webhook_secret or secret or "").strip()
        if provided != expected_secret:
            raise HTTPException(status_code=401, detail="Invalid SMS webhook secret.")

    # Parse JSON or form-encoded body (compatible with SMS Forwarder, MacroDroid, Twilio, MSG91)
    payload_dict: Dict[str, Any] = {}
    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        try:
            raw_json = await request.json()
            if isinstance(raw_json, dict):
                payload_dict = raw_json
        except Exception:
            payload_dict = {}
    else:
        try:
            form = await request.form()
            payload_dict = dict(form)
        except Exception:
            payload_dict = {}

    sender = str(
        payload_dict.get("from")
        or payload_dict.get("sender")
        or payload_dict.get("From")
        or payload_dict.get("mobile")
        or ""
    ).strip()
    raw_body = str(
        payload_dict.get("body")
        or payload_dict.get("message")
        or payload_dict.get("text")
        or payload_dict.get("Body")
        or payload_dict.get("content")
        or ""
    ).strip()

    if not raw_body:
        raise HTTPException(status_code=400, detail="SMS body/message is required.")

    parsed = _parse_smd1_packet(raw_body)
    from main import create_grievance_internal, intake_agent

    if parsed:
        idem_key = parsed["idempotency_key"]
        complaint_text = parsed["complaint_text"]
        if not complaint_text:
            raise HTTPException(status_code=400, detail="Complaint text inside SMD1 packet is empty.")
        cat_id = parsed["category_id"]
        taluka = parsed["taluka"]
        locality = parsed["locality"]
        gps_lat = parsed["gps_latitude"]
        gps_lng = parsed["gps_longitude"]
        anon = parsed["identity_hiding"]
    else:
        # Plain free-text SMS (e.g., from a keypad/feature phone) -> auto-triage via IntakeAgent
        idem_key = None
        anon = False
        gps_lat = None
        gps_lng = None
        triage = intake_agent.process_intake(text=raw_body, language_hint="en", db=db)
        complaint_text = (triage.get("description") or raw_body).strip()
        cat_id = triage.get("category_id_suggestion")
        taluka = triage.get("taluka_suggestion") or "Nanded"
        locality = triage.get("locality_suggestion") or "District Area"

    # Idempotency check (prevents duplicate if browser offlineQueue also syncs later)
    if idem_key:
        cached = get_idempotent_submission(db, idem_key, "sms_webhook")
        if cached and cached.get("grievance_id"):
            existing = (
                db.query(LiveGrievance)
                .filter(LiveGrievance.grievance_id == cached["grievance_id"])
                .first()
            )
            if existing:
                return {
                    "ok": True,
                    "deduplicated": True,
                    "grievance_id": existing.grievance_id,
                    "status": existing.status,
                    "department_id": existing.department_id,
                    "source": "OFFLINE_SMS",
                }

    principal = AuthPrincipal(
        user_id=f"sms:{sender[-10:] if sender else 'unknown'}",
        username=f"sms_{sender[-10:] if sender else 'unknown'}",
        role="citizen",
        name="Anonymous" if anon else "SMS Citizen",
        phone="" if anon else sender,
    )

    grievance_payload = GrievanceCreate(
        complaint_text=complaint_text,
        citizen_name="Anonymous" if anon else (f"SMS Citizen ({sender[-4:]})" if len(sender) >= 4 else "SMS Citizen"),
        citizen_contact="" if anon else sender,
        category_id=cat_id,
        broad_location_taluka=taluka,
        broad_location_locality=locality,
        identity_hiding=anon,
        gps_latitude=gps_lat,
        gps_longitude=gps_lng,
        sms_whatsapp_opt_in=True,
        idempotency_key=idem_key,
    )

    created = create_grievance_internal(
        payload=grievance_payload,
        db=db,
        current_user=principal,
        data_origin="OFFLINE_SMS",
    )

    gid = getattr(created, "grievance_id", None) or (
        created.get("grievance_id") if isinstance(created, dict) else None
    )

    if idem_key and gid:
        save_idempotent_submission(
            db,
            idem_key,
            "sms_webhook",
            gid,
            {"grievance_id": gid},
        )

    if gid:
        try:
            db.add(
                AuditLog(
                    grievance_id=gid,
                    actor="OFFLINE_SMS_WEBHOOK",
                    action="OFFLINE_SMS_CONVERTED",
                    details=(
                        f"Converted offline SMS ({'SMD1' if parsed else 'FREE_TEXT'}) into live grievance "
                        f"(sender={'REDACTED' if anon else (sender[-4:] or 'unknown')})."
                    ),
                )
            )
            db.commit()
        except Exception:
            db.rollback()

    return {
        "ok": True,
        "deduplicated": False,
        "grievance_id": gid,
        "status": getattr(created, "status", None),
        "department_id": getattr(created, "department_id", None),
        "priority": getattr(created, "priority", None),
        "source": "OFFLINE_SMS",
    }
