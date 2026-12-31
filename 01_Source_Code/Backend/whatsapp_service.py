"""
WhatsApp Cloud API webhook service (disabled unless WHATSAPP_* env vars are set).
Reuses existing ChatbotAgent, create_grievance_internal, storage/EXIF privacy rules,
and ticket lookup/masking logic.
"""

import base64
import hashlib
import hmac
import json
import logging
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from access import verify_guest_ticket_access
from agents.chatbot_agent import ChatbotAgent
from auth import hash_contact
from database import SessionLocal
from models import ChatSession, Department, LiveGrievance
from schemas import GrievanceCreate

logger = logging.getLogger("samadhanai.whatsapp")
_chatbot_agent = ChatbotAgent()

_TRACK_RE = re.compile(r"^\s*TRACK\s+([A-Z0-9-]+)\s*$", re.IGNORECASE)
_UNSPECIFIED_TALUKAS = {"", "unknown", "none", "null", "n/a", "not specified", "unspecified"}


def get_whatsapp_config() -> Dict[str, str]:
    return {
        "verify_token": (os.getenv("WHATSAPP_VERIFY_TOKEN") or "").strip(),
        "app_secret": (os.getenv("WHATSAPP_APP_SECRET") or "").strip(),
        "access_token": (os.getenv("WHATSAPP_ACCESS_TOKEN") or "").strip(),
        "phone_number_id": (os.getenv("WHATSAPP_PHONE_NUMBER_ID") or "").strip(),
        "api_version": (os.getenv("WHATSAPP_API_VERSION") or "v21.0").strip(),
    }


def is_whatsapp_webhook_configured() -> bool:
    cfg = get_whatsapp_config()
    return bool(cfg["verify_token"] and cfg["app_secret"])


def is_whatsapp_send_configured() -> bool:
    cfg = get_whatsapp_config()
    return bool(cfg["access_token"] and cfg["phone_number_id"])


def verify_whatsapp_signature(
    raw_body: bytes,
    signature_header: Optional[str],
    app_secret: Optional[str] = None,
) -> bool:
    """Validate Meta X-Hub-Signature-256 header using HMAC-SHA256."""
    secret = (app_secret if app_secret is not None else get_whatsapp_config()["app_secret"]).strip()
    if not secret or not signature_header:
        return False
    sig = signature_header.strip()
    if not sig.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def ensure_whatsapp_tables(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS whatsapp_processed_messages (
                message_id TEXT PRIMARY KEY,
                sender_phone TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
    )
    db.commit()


def claim_message_id(db: Session, message_id: str, sender_phone: str = "") -> bool:
    """Atomically claim a WhatsApp message ID. Returns False if already processed."""
    if not message_id:
        return False
    ensure_whatsapp_tables(db)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    existing = db.execute(
        text("SELECT 1 FROM whatsapp_processed_messages WHERE message_id = :mid"),
        {"mid": message_id},
    ).fetchone()
    if existing:
        return False
    try:
        db.execute(
            text(
                "INSERT INTO whatsapp_processed_messages (message_id, sender_phone, created_at) "
                "VALUES (:mid, :sp, :ts)"
            ),
            {"mid": message_id, "sp": hash_contact(sender_phone) or "", "ts": now_str},
        )
        db.commit()
        return True
    except Exception:
        db.rollback()
        return False


def _wa_session_id(from_phone: str) -> str:
    digest = hashlib.sha256((from_phone or "").encode("utf-8")).hexdigest()[:12].upper()
    return f"WA-{digest}"


def send_whatsapp_text(to_phone: str, text_body: str) -> Dict[str, Any]:
    """Send a reply via Meta WhatsApp Cloud API when configured; no-op simulated otherwise."""
    cfg = get_whatsapp_config()
    if not is_whatsapp_send_configured():
        logger.info("[WhatsApp] Send skipped (WHATSAPP_ACCESS_TOKEN / PHONE_NUMBER_ID not set).")
        return {"status": "SIMULATED_UNCONFIGURED", "sent": False}
    url = f"https://graph.facebook.com/{cfg['api_version']}/{cfg['phone_number_id']}/messages"
    try:
        resp = httpx.post(
            url,
            headers={
                "Authorization": f"Bearer {cfg['access_token']}",
                "Content-Type": "application/json",
            },
            json={
                "messaging_product": "whatsapp",
                "to": to_phone,
                "type": "text",
                "text": {"body": (text_body or "")[:4096]},
            },
            timeout=10.0,
        )
        ok = 200 <= resp.status_code < 300
        return {"status": "SENT" if ok else f"FAILED_{resp.status_code}", "sent": ok}
    except Exception as exc:
        logger.warning("[WhatsApp] Send failed: %s", exc)
        return {"status": "FAILED_NETWORK", "sent": False}


def download_whatsapp_media_as_data_url(media_id: str, fallback_mime: str = "image/jpeg") -> Optional[str]:
    """Fetch media metadata + bytes from Meta Graph API and return a base64 data URL."""
    cfg = get_whatsapp_config()
    if not media_id or not is_whatsapp_send_configured():
        return None
    headers = {"Authorization": f"Bearer {cfg['access_token']}"}
    try:
        meta_url = f"https://graph.facebook.com/{cfg['api_version']}/{media_id}"
        meta_resp = httpx.get(meta_url, headers=headers, timeout=10.0)
        if meta_resp.status_code != 200:
            return None
        meta = meta_resp.json() or {}
        dl_url = meta.get("url")
        mime = (meta.get("mime_type") or fallback_mime).split(";")[0].strip()
        if not dl_url:
            return None
        bin_resp = httpx.get(dl_url, headers=headers, timeout=15.0)
        if bin_resp.status_code != 200:
            return None
        b64 = base64.b64encode(bin_resp.content).decode("ascii")
        return f"data:{mime};base64,{b64}"
    except Exception as exc:
        logger.warning("[WhatsApp] Media download failed for %s: %s", media_id, exc)
        return None


def _load_wa_pending_media(db: Session, sid: str) -> Dict[str, Any]:
    sess = db.query(ChatSession).filter(ChatSession.session_id == sid).first()
    if not sess or not sess.collected_data_json:
        return {}
    try:
        data = json.loads(sess.collected_data_json)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_wa_state(db: Session, sid: str, state: Dict[str, Any], is_submitted: bool = False, grievance_id: Optional[str] = None) -> None:
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sess = db.query(ChatSession).filter(ChatSession.session_id == sid).first()
    if not sess:
        sess = ChatSession(
            session_id=sid,
            messages_json=json.dumps([]),
            collected_data_json=json.dumps(state),
            language="en",
            is_submitted=is_submitted,
            grievance_id=grievance_id,
            created_at=now_str,
            updated_at=now_str,
        )
        db.add(sess)
    else:
        sess.collected_data_json = json.dumps(state)
        sess.is_submitted = is_submitted
        if grievance_id is not None:
            sess.grievance_id = grievance_id
        sess.updated_at = now_str
    db.commit()


def _tget(obj: Any, key: str, default: Any = None) -> Any:
    return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)


def _format_department_name(db: Session, dept_id: Optional[str]) -> str:
    if not dept_id:
        return "Unassigned"
    name = db.query(Department.department_name).filter(Department.department_id == dept_id).scalar()
    return name or dept_id


def _handle_track_command(db: Session, from_phone: str, grievance_id: str) -> str:
    gid = grievance_id.strip().upper()
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()
    if not ticket:
        return f"Ticket {gid} not found. Please check the ID and try again."
    digits = re.sub(r"\D", "", from_phone or "")
    last4 = digits[-4:] if len(digits) >= 4 else ""
    sender_hash = hash_contact(from_phone)
    owns = bool(sender_hash and ticket.citizen_contact_hash and sender_hash == ticket.citizen_contact_hash)
    if not owns and not (last4 and verify_guest_ticket_access(ticket, last4, db)):
        return f"Access denied for {gid}. Please send TRACK from the registered WhatsApp number."
    dept_name = _format_department_name(db, ticket.department_id)
    due = ticket.sla_due_date or "Pending"
    return (
        f"Ticket: {ticket.grievance_id}\n"
        f"Status: {ticket.status}\n"
        f"Department: {dept_name}\n"
        f"Deadline: {due}"
    )


def extract_messages_from_webhook(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract normalized message dicts from a Meta WhatsApp Cloud API webhook payload."""
    out: List[Dict[str, Any]] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            val = change.get("value") or {}
            for msg in val.get("messages") or []:
                if isinstance(msg, dict) and msg.get("id"):
                    out.append(msg)
    return out


def _extract_incoming_fields(msg: Dict[str, Any]) -> Tuple[str, str, str, Optional[str], Optional[str], Optional[Dict[str, Any]]]:
    msg_type = (msg.get("type") or "").strip().lower()
    text_body = ""
    photo_url = None
    audio_b64 = None
    location_data = None

    if msg_type == "text":
        text_body = ((msg.get("text") or {}).get("body") or "").strip()
    elif msg_type == "image":
        img_obj = msg.get("image") or {}
        text_body = (img_obj.get("caption") or "").strip()
        if img_obj.get("id"):
            photo_url = download_whatsapp_media_as_data_url(
                img_obj["id"],
                fallback_mime=img_obj.get("mime_type") or "image/jpeg",
            )
    elif msg_type == "audio":
        aud_obj = msg.get("audio") or {}
        if aud_obj.get("id"):
            audio_b64 = download_whatsapp_media_as_data_url(
                aud_obj["id"],
                fallback_mime=aud_obj.get("mime_type") or "audio/ogg",
            )
    elif msg_type == "location":
        loc = msg.get("location") or {}
        location_data = {
            "lat": loc.get("latitude"),
            "lon": loc.get("longitude"),
            "address": loc.get("address") or loc.get("name") or "",
        }
    elif msg_type == "interactive":
        inter = msg.get("interactive") or {}
        br = inter.get("button_reply") or inter.get("list_reply") or {}
        text_body = (br.get("title") or br.get("id") or "").strip()

    return msg_type, text_body, (msg.get("from") or "").strip(), photo_url, audio_b64, location_data


def process_whatsapp_message(db: Session, msg: Dict[str, Any]) -> Dict[str, Any]:
    """Process a single WhatsApp message reusing chatbot, intake, storage, and ticket pipeline."""
    msg_id = (msg.get("id") or "").strip()
    from_phone = (msg.get("from") or "").strip()
    if not msg_id or not from_phone:
        return {"status": "IGNORED", "reason": "missing_id_or_sender"}

    msg_type, text_body, from_phone, photo_url, audio_b64, location_data = _extract_incoming_fields(msg)

    # 1. TRACK <GRV-...> command
    m_track = _TRACK_RE.match(text_body) if text_body else None
    if m_track:
        reply = _handle_track_command(db, from_phone, m_track.group(1))
        send_whatsapp_text(from_phone, reply)
        return {"status": "TRACK_REPLIED", "grievance_id": m_track.group(1).upper(), "reply": reply}

    sid = _wa_session_id(from_phone)
    state = _load_wa_pending_media(db, sid)

    # Persist any incoming media/location into the session draft
    if photo_url:
        state["wa_photo_url"] = photo_url
    if audio_b64:
        state["wa_audio_b64"] = audio_b64
    if location_data:
        state["wa_gps_lat"] = location_data.get("lat")
        state["wa_gps_lon"] = location_data.get("lon")
        state["wa_gps_address"] = location_data.get("address") or ""

    # Voice-only note with no text -> submit directly through existing voice pipeline
    if msg_type == "audio" and audio_b64 and not text_body:
        taluka = (state.get("taluka") or "").strip()
        if not taluka or taluka.lower() in _UNSPECIFIED_TALUKAS:
            _save_wa_state(db, sid, state)
            reply = "Voice note received. Please reply with your taluka to register the complaint."
            send_whatsapp_text(from_phone, reply)
            return {"status": "AWAITING_TALUKA", "reply": reply}
        from main import create_grievance_internal
        payload = GrievanceCreate(
            complaint_text="",
            audio_base64=audio_b64,
            broad_location_taluka=taluka,
            broad_location_locality=state.get("locality") or "District Area",
            citizen_name="WhatsApp Citizen",
            citizen_contact=from_phone,
            photo_url=state.get("wa_photo_url"),
            gps_latitude=state.get("wa_gps_lat"),
            gps_longitude=state.get("wa_gps_lon"),
            gps_address=state.get("wa_gps_address") or "",
            sms_whatsapp_opt_in=True,
        )
        created = create_grievance_internal(payload=payload, db=db, data_origin="WHATSAPP")
        gid = _tget(created, "grievance_id")
        _save_wa_state(db, sid, {}, is_submitted=True, grievance_id=gid)
        dept_name = _tget(created, "department_name") or _format_department_name(db, _tget(created, "department_id"))
        due = _tget(created, "sla_due_date") or "Pending"
        reply = (
            f"Complaint registered!\n"
            f"ID: {gid}\n"
            f"Department: {dept_name}\n"
            f"Deadline: {due}"
        )
        send_whatsapp_text(from_phone, reply)
        return {"status": "CREATED", "grievance_id": gid, "reply": reply}

    # Photo-only or location-only message without complaint text yet
    if not text_body:
        _save_wa_state(db, sid, state)
        if photo_url:
            reply = "Photo received. Please describe your complaint and mention your taluka."
        elif location_data:
            reply = "Location received. Please describe your complaint and mention your taluka."
        else:
            reply = "Please send your complaint text, voice note, photo, or location along with your taluka."
        send_whatsapp_text(from_phone, reply)
        return {"status": "AWAITING_DETAILS", "reply": reply}

    # 2. Multi-turn extraction via existing ChatbotAgent
    turn = _chatbot_agent.process_turn(
        session_id=sid,
        user_message=text_body,
        language=None,
        db=db,
        citizen_profile={"name": "WhatsApp Citizen", "contact": from_phone, "district": "Nanded"},
    )
    extracted = dict(turn.get("extracted_state") or {})
    # Preserve any attached media/location across turns
    for k in ("wa_photo_url", "wa_audio_b64", "wa_gps_lat", "wa_gps_lon", "wa_gps_address"):
        if k in state and state[k] is not None:
            extracted[k] = state[k]

    desc = (extracted.get("description") or "").strip()
    taluka = (extracted.get("taluka") or "").strip()
    has_desc = bool(desc)
    has_taluka = bool(taluka and taluka.lower() not in _UNSPECIFIED_TALUKAS)
    ready = bool(turn.get("ready_to_submit")) or (has_desc and has_taluka)

    if not ready or not has_desc or not has_taluka:
        _save_wa_state(db, sid, extracted)
        if not has_desc and not has_taluka:
            reply = turn.get("reply_text") or "Please share your complaint details and taluka."
        elif not has_desc:
            reply = turn.get("reply_text") or "Please describe your complaint issue."
        else:
            reply = turn.get("reply_text") or "Please reply with your taluka to register the complaint."
        send_whatsapp_text(from_phone, reply)
        return {"status": "AWAITING_DETAILS", "reply": reply}

    # 3. Create grievance via existing pipeline (reuses privacy, EXIF stripping, GPS drop, policy gate, SLA, dept routing)
    from main import create_grievance_internal
    payload = GrievanceCreate(
        complaint_text=desc,
        original_text=text_body,
        category_id=extracted.get("category_id") or None,
        broad_location_taluka=taluka,
        broad_location_locality=(extracted.get("locality") or "District Area").strip(),
        citizen_name="WhatsApp Citizen",
        citizen_contact=from_phone,
        photo_url=extracted.get("wa_photo_url"),
        audio_base64=extracted.get("wa_audio_b64"),
        gps_latitude=extracted.get("wa_gps_lat"),
        gps_longitude=extracted.get("wa_gps_lon"),
        gps_address=extracted.get("wa_gps_address") or "",
        sms_whatsapp_opt_in=True,
    )
    created = create_grievance_internal(
        payload=payload,
        db=db,
        data_origin="WHATSAPP",
        detected_lang_override=turn.get("language") or None,
        original_text_override=text_body,
    )
    gid = _tget(created, "grievance_id")
    dept_name = _tget(created, "department_name") or _format_department_name(db, _tget(created, "department_id"))
    due = _tget(created, "sla_due_date") or "Pending"
    _save_wa_state(db, sid, {}, is_submitted=True, grievance_id=gid)

    if _tget(created, "repeat_detected"):
        reply = (
            f"Already registered as {gid}.\n"
            f"Department: {dept_name}\n"
            f"Deadline: {due}"
        )
    else:
        reply = (
            f"Complaint registered!\n"
            f"ID: {gid}\n"
            f"Department: {dept_name}\n"
            f"Deadline: {due}"
        )
    send_whatsapp_text(from_phone, reply)
    return {"status": "CREATED", "grievance_id": gid, "department": dept_name, "deadline": due, "reply": reply}


def process_whatsapp_messages_background(messages: List[Dict[str, Any]]) -> None:
    """Background task runner using an isolated DB session."""
    db = SessionLocal()
    try:
        for msg in messages:
            try:
                process_whatsapp_message(db, msg)
            except Exception:
                logger.exception("[WhatsApp] Failed processing message %s", msg.get("id"))
    finally:
        db.close()
