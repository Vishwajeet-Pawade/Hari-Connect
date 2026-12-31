"""FastAPI webhook routes for WhatsApp Cloud API (disabled unless WHATSAPP_* env vars are set)."""

import hmac
import json
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from database import get_db
from whatsapp_service import (
    claim_message_id,
    extract_messages_from_webhook,
    get_whatsapp_config,
    is_whatsapp_webhook_configured,
    process_whatsapp_messages_background,
    verify_whatsapp_signature,
)

router = APIRouter(prefix="/api/webhooks", tags=["WhatsApp Webhook"])


@router.get("/whatsapp")
def verify_whatsapp_webhook(
    hub_mode: Optional[str] = Query(None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(None, alias="hub.challenge"),
):
    cfg = get_whatsapp_config()
    if not cfg["verify_token"]:
        raise HTTPException(status_code=503, detail="WhatsApp integration is disabled.")
    if hub_mode == "subscribe" and hub_verify_token and hmac.compare_digest(hub_verify_token, cfg["verify_token"]):
        return PlainTextResponse(content=hub_challenge or "", status_code=200)
    raise HTTPException(status_code=403, detail="Invalid WhatsApp verify token.")


@router.post("/whatsapp")
async def receive_whatsapp_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    x_hub_signature_256: Optional[str] = Header(None, alias="X-Hub-Signature-256"),
):
    if not is_whatsapp_webhook_configured():
        raise HTTPException(status_code=503, detail="WhatsApp integration is disabled.")

    raw_body = await request.body()
    if not verify_whatsapp_signature(raw_body, x_hub_signature_256):
        raise HTTPException(status_code=403, detail="Invalid X-Hub-Signature-256 signature.")

    try:
        payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload.")

    messages = extract_messages_from_webhook(payload)
    new_messages = []
    skipped = 0
    for msg in messages:
        mid = (msg.get("id") or "").strip()
        sender = (msg.get("from") or "").strip()
        if claim_message_id(db, mid, sender):
            new_messages.append(msg)
        else:
            skipped += 1

    if new_messages:
        background_tasks.add_task(process_whatsapp_messages_background, new_messages)

    return {"status": "ok", "queued": len(new_messages), "duplicates_ignored": skipped}
