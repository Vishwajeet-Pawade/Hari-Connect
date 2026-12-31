import os
import re
import sys
import json
import uuid
import base64
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any
import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

_backend_dir = os.path.dirname(os.path.abspath(__file__))
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

from database import get_db
from models import LiveGrievance, ChatSession
from auth import AuthPrincipal, require_roles
from access import ensure_ticket_access
from schemas import GrievanceCreate
from agents.chatbot_agent import ChatbotAgent
from receipt_generator import get_receipt_data

router = APIRouter(prefix="/api/chatbot", tags=["AI Citizen Chatbot"])
chatbot_agent = ChatbotAgent()

# ── Schemas ──────────────────────────────────────────────────────────────────
class ChatMessageRequest(BaseModel):
    session_id: Optional[str] = None
    message: str
    language: Optional[str] = None # mr | hi | en (detected when omitted)
    citizen_name: Optional[str] = None
    citizen_contact: Optional[str] = None
    citizen_taluka: Optional[str] = None
    citizen_district: Optional[str] = "Nanded"

class ChatConfirmRequest(BaseModel):
    session_id: str
    category_id: Optional[str] = "C001"
    problem_type: Optional[str] = "Civic Grievance"
    description: Optional[str] = ""
    original_text: Optional[str] = None
    taluka: Optional[str] = None
    locality: Optional[str] = None
    landmark: Optional[str] = None
    priority: Optional[str] = "MEDIUM"
    citizen_name: Optional[str] = None
    citizen_contact: Optional[str] = None
    photo_url: Optional[str] = None
    gps_latitude: Optional[float] = None
    gps_longitude: Optional[float] = None
    gps_address: Optional[str] = None
    incident_group_id: Optional[str] = None
    identity_hiding: Optional[bool] = False
    sms_whatsapp_opt_in: bool = True
    different_spot: bool = False

# ── Endpoints ────────────────────────────────────────────────────────────────

@router.post("/message")
def chat_message(
    payload: ChatMessageRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen"))
):
    """
    Multilingual AI Citizen Chatbot message turn:
    Requires authenticated citizen over HTTP; scopes chat session to citizen account.
    """
    sid = payload.session_id or f"CHAT-{uuid.uuid4().hex[:10].upper()}"
    auth_user = current_user if isinstance(current_user, AuthPrincipal) else None

    existing_sess = db.query(ChatSession).filter(ChatSession.session_id == sid).first()
    if existing_sess and auth_user:
        if existing_sess.citizen_user_id and existing_sess.citizen_user_id != auth_user.user_id:
            raise HTTPException(status_code=403, detail="Access denied: chat session belongs to another citizen.")
        if not existing_sess.citizen_user_id:
            existing_sess.citizen_user_id = auth_user.user_id
            db.commit()

    citizen_profile = {
        "name": auth_user.name if auth_user else payload.citizen_name,
        "contact": auth_user.phone if auth_user else payload.citizen_contact,
        "taluka": payload.citizen_taluka,
        "district": payload.citizen_district
    }

    try:
        turn_result = chatbot_agent.process_turn(
            session_id=sid,
            user_message=payload.message,
            language=payload.language,
            db=db,
            citizen_profile=citizen_profile
        )
        if auth_user:
            sess = db.query(ChatSession).filter(ChatSession.session_id == sid).first()
            if sess and not sess.citizen_user_id:
                sess.citizen_user_id = auth_user.user_id
                db.commit()
        return turn_result
    except HTTPException:
        raise
    except HTTPException:
        raise
    except Exception:
        logging.getLogger("samadhanai.chatbot").exception("Error in /api/chatbot/message")
        raise HTTPException(
            status_code=500,
            detail="The assistant hit a temporary error processing your message. Please retry in a moment."
        )


@router.get("/session/{session_id}")
def get_chat_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "admin", "supervisor"))
):
    """Retrieves conversation history and accumulated state for a session."""
    session = db.query(ChatSession).filter(ChatSession.session_id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")

    if current_user.role == "citizen":
        if not session.citizen_user_id or session.citizen_user_id != current_user.user_id:
            raise HTTPException(status_code=403, detail="Access denied: chat session belongs to another citizen.")
    elif current_user.role == "officer":
        if not session.grievance_id:
            raise HTTPException(status_code=403, detail="Access denied: unsubmitted chat session is private to the citizen.")
        ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == session.grievance_id).first()
        if not ticket:
            raise HTTPException(status_code=403, detail="Access denied: linked ticket not accessible.")
        ensure_ticket_access(current_user, ticket)

    try:
        collected = json.loads(session.collected_data_json or "{}")
        messages = json.loads(session.messages_json or "[]")
    except Exception:
        collected = {}
        messages = []

    return {
        "session_id": session.session_id,
        "language": session.language,
        "is_submitted": session.is_submitted,
        "grievance_id": session.grievance_id,
        "state": collected,
        "messages": messages,
        "created_at": session.created_at,
        "updated_at": session.updated_at
    }


@router.post("/confirm")
def confirm_complaint(
    payload: ChatConfirmRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen"))
):
    """
    Explicit Citizen Confirmation & Submission:
    Delegates directly to create_grievance_internal so sensitivity guard, priority scorer,
    PolicyGate, SLA predictor, repeat-stars, ActionAgent, and audit logs all execute consistently.
    """
    from main import create_grievance_internal

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    auth_user = current_user if isinstance(current_user, AuthPrincipal) else None

    chat_sess = db.query(ChatSession).filter(ChatSession.session_id == payload.session_id).first()
    if chat_sess and auth_user and chat_sess.citizen_user_id and chat_sess.citizen_user_id != auth_user.user_id:
        raise HTTPException(status_code=403, detail="Access denied: chat session belongs to another citizen.")

    orig_body = (payload.original_text or "").strip()
    desc_body = (payload.description or "").strip()
    complaint_body = orig_body or desc_body
    if not complaint_body:
        raise HTTPException(status_code=400, detail="Complaint description is required.")

    eff_taluka = (payload.taluka or "").strip()
    eff_locality = (payload.locality or payload.landmark or payload.gps_address or "").strip()
    placeholder_locs = {"unknown", "none", "null", "n/a", "not specified", "unspecified"}
    if not eff_taluka or eff_taluka.lower() in placeholder_locs:
        raise HTTPException(status_code=400, detail="Taluka is required before confirming complaint.")
    if not eff_locality or eff_locality.lower() in placeholder_locs:
        raise HTTPException(status_code=400, detail="Locality or landmark is required before confirming complaint.")

    grievance_payload = GrievanceCreate(
        complaint_text=complaint_body,
        citizen_name=auth_user.name if auth_user else payload.citizen_name,
        citizen_contact=auth_user.phone if auth_user else payload.citizen_contact,
        category_id=payload.category_id,
        district="Nanded",
        broad_location_taluka=eff_taluka,
        broad_location_locality=eff_locality,
        priority=payload.priority,
        photo_url=payload.photo_url,
        gps_latitude=payload.gps_latitude,
        gps_longitude=payload.gps_longitude,
        gps_address=payload.gps_address,
        identity_hiding=bool(payload.identity_hiding),
        sms_whatsapp_opt_in=bool(payload.sms_whatsapp_opt_in),
        different_spot=bool(payload.different_spot),
    )

    result = create_grievance_internal(
        payload=grievance_payload,
        db=db,
        current_user=auth_user,
        data_origin="AI_CHATBOT",
        detected_lang_override=chat_sess.language if chat_sess else None,
        incident_group_override=payload.incident_group_id,
        english_description_override=desc_body or None,
        original_text_override=orig_body or None,
    )

    if isinstance(result, JSONResponse):
        rep_data = json.loads(result.body.decode("utf-8"))
        gid = rep_data.get("grievance_id")
        receipt_data = get_receipt_data(db, gid) if gid else {}
        if chat_sess and gid:
            chat_sess.is_submitted = True
            chat_sess.grievance_id = gid
            chat_sess.updated_at = now_str
            db.commit()
        return {
            "status": "REPEAT",
            "repeat_detected": True,
            "grievance_id": gid,
            "message": rep_data.get("message", f"Already registered as {gid}."),
            "receipt": receipt_data,
            "ticket": rep_data,
        }

    def _tget(obj, key, default=None):
        return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)

    live_ticket = result
    gid = _tget(live_ticket, "grievance_id")
    if chat_sess and gid:
        chat_sess.is_submitted = True
        chat_sess.grievance_id = gid
        chat_sess.updated_at = now_str
        db.commit()

    receipt_data = get_receipt_data(db, gid) if gid else {}
    other_cnt = int(_tget(live_ticket, "other_reporters_count", 0) or 0)
    return {
        "status": "SUCCESS",
        "repeat_detected": False,
        "grievance_id": gid,
        "other_reporters_count": other_cnt,
        "pipeline_timings": _tget(live_ticket, "pipeline_timings"),
        "message": f"Your complaint has been officially registered with ID {gid}.",
        "receipt": receipt_data,
        "ticket": {
            "grievance_id": gid,
            "status": _tget(live_ticket, "status"),
            "category": _tget(live_ticket, "category"),
            "department_id": _tget(live_ticket, "department_id"),
            "department_name": _tget(live_ticket, "department_name"),
            "data_origin": _tget(live_ticket, "data_origin"),
            "taluka": _tget(live_ticket, "broad_location_taluka"),
            "submission_date": _tget(live_ticket, "submission_date"),
            "sla_due_date": _tget(live_ticket, "sla_due_date"),
            "sla_breach_risk": _tget(live_ticket, "sla_breach_risk"),
            "incident_group_id": _tget(live_ticket, "incident_group_id"),
            "suggested_incident_id": _tget(live_ticket, "suggested_incident_id"),
            "other_reporters_count": other_cnt,
        }
    }


class ChatTTSRequest(BaseModel):
    text: str
    language: Optional[str] = "mr"


def _split_tts_chunks(text: str, max_len: int = 180) -> List[str]:
    clean = re.sub(r"\s+", " ", (text or "").replace("*", "").replace("_", "").replace("#", "")).strip()
    if not clean:
        return []
    parts = re.split(r"(?<=[।.!?])\s+", clean)
    chunks: List[str] = []
    cur = ""
    for part in parts:
        part = part.strip()
        if not part:
            continue
        while len(part) > max_len:
            cut = part[:max_len].rfind(" ")
            if cut < 40:
                cut = max_len
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(part[:cut].strip())
            part = part[cut:].strip()
        if not cur:
            cur = part
        elif len(cur) + 1 + len(part) <= max_len:
            cur = f"{cur} {part}"
        else:
            chunks.append(cur)
            cur = part
    if cur:
        chunks.append(cur)
    return chunks[:8]


@router.post("/tts")
def synthesize_chatbot_tts(
    payload: ChatTTSRequest,
    current_user: AuthPrincipal = Depends(require_roles("citizen", "guest", "officer", "admin", "developer")),
):
    """Generates MP3 audio for assistant replies in Marathi/Hindi/English with graceful fallback if offline."""
    lang = (payload.language or "mr").strip().lower()
    tl = lang if lang in ("mr", "hi", "en") else "en"
    chunks = _split_tts_chunks(payload.text)
    if not chunks:
        return {"available": False, "audio_base64": None}

    audio_bytes = bytearray()
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        with httpx.Client(timeout=4.0, follow_redirects=True) as client:
            for chunk in chunks:
                resp = client.get(
                    "https://translate.google.com/translate_tts",
                    params={"ie": "UTF-8", "tl": tl, "client": "tw-ob", "q": chunk},
                    headers=headers,
                )
                if resp.status_code != 200 or not resp.content:
                    return {"available": False, "audio_base64": None}
                audio_bytes.extend(resp.content)
    except Exception:
        return {"available": False, "audio_base64": None}

    if not audio_bytes:
        return {"available": False, "audio_base64": None}
    return {
        "available": True,
        "mime_type": "audio/mpeg",
        "language": tl,
        "audio_base64": base64.b64encode(bytes(audio_bytes)).decode("ascii"),
    }
