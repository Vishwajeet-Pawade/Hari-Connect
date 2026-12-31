import os
import re
import json
import uuid
import time
import random
import sqlite3
import logging
import base64
import hashlib
import hmac
import secrets
import asyncio
from datetime import datetime, timedelta
from contextlib import asynccontextmanager, ExitStack
from typing import List, Optional, Dict, Any

from fastapi import FastAPI, Body, Depends, HTTPException, Header, Query, Request, BackgroundTasks, status, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import desc, func, or_
from sqlalchemy.exc import IntegrityError

import database
from database import engine, Base, get_db, SessionLocal
from models import (
    Category, Department, GrievanceHistory, LiveGrievance,
    AuditLog, Reminder, User, AuthSession, ComplaintStatusHistory, IdCounter, InfoRequest,
    CitizenOTP
)
import policy_models  # noqa: F401
import escalation_models  # noqa: F401
from policy_engine import (
    build_snapshot_from_db,
    evaluate_case_under_policy,
    sync_case_field_answers_and_followups,
    validate_resolution_evidence,
)
from escalation_engine import advance_escalation_level, parse_as_of_datetime, resolve_original_sla_due_date
from action_models import ActionWebhookLog, ActionNotificationLog
from schemas import (
    CategoryBase, DepartmentBase, GrievanceCreate, GrievanceOut,
    AssignRequest, StatusUpdateRequest, SchedulerRunRequest, ConfirmGroupRequest, SpamResubmitRequest,
    WorkOrderRequest, AuditLogOut, IntakeRequest, IntakeResponse,
    CitizenSignupRequest, LoginRequest, CitizenOTPRequest, CitizenOTPVerifyRequest,
    AuthUserOut, AuthSessionOut, ChangePasswordRequest, UpdateProfileRequest,
    OfficerCreateRequest, OfficerUpdateRequest, OfficerResetPasswordRequest,
    OfficerStatusToggleRequest, OfficerAccountOut, DispatchWorkerRequest, ClusterBulkUpdateRequest,
    SlaExtensionCreateRequest, SlaExtensionDecisionRequest, PushTokenRequest,
    VoiceCleanupRequest, VoiceCleanupResponse,
    SLARiskOut, PreMortemResponse,
    InfoRequestCreate, InfoRequestRespond, InfoRequestOut,
    CitizenEditReportRequest, SimilarOpenPrecheckRequest
)
from auth import (
    AuthPrincipal, hash_password, verify_password, normalize_contact,
    contact_lookup_candidates, hash_contact, check_login_lockout, record_login_failure,
    clear_login_failures, authenticate_env_role, create_auth_session, revoke_token,
    revoke_user_sessions, get_current_user, require_roles, mask_ticket_for_developer,
    create_guest_session,
)
from access import (
    SUPERVISOR_ROLES,
    ensure_ticket_access,
    ensure_department_access,
    filter_tickets_for_user,
    verify_guest_ticket_access,
    format_guest_tracking_view,
)
from routing import select_officer_for_ticket
from sla_extensions import SlaExtensionRequest, parse_due_date_input, serialize_extension_row
from fcm_service import send_fcm_push
from rate_limit import rate_limit_ip, rate_limit_user_and_ip
from ingestion import ingest_csv_data
from agents import (
    IntakeAgent, RAGDuplicateAgent, get_shared_rag_agent, PolicyGateAgent,
    SLAPredictor, AuditLogger
)
from agents.priority_scorer import PriorityScorer, compute_priority, resolve_rule_based_urgency, is_vague_or_nonsense_text
from agents.sensitivity_guard import assess_sensitivity, has_bribery_signal, resolve_corruption_category
from agents.spam_guard import evaluate_spam_and_abuse
from agents.incident_extractor import extract_structured_incident
from agents.policy_gate_agent import extract_self_intro_names
from agents.incident_matcher import count_other_group_reporters
from access import (
    filter_tickets_for_user,
    verify_guest_ticket_access,
    format_guest_tracking_view,
)
from routing import select_officer_for_ticket
from sla_extensions import SlaExtensionRequest, parse_due_date_input, serialize_extension_row
from fcm_service import send_fcm_push
from agents.tracer import get_tracer
from agents.gemini_config import get_gemini_model
from llm_gateway import get_llm_gateway, FALLBACK_MODEL_TAG

# Initialize AI Agents (using single shared RAG/embedder instance across routers)
intake_agent = IntakeAgent()
rag_agent = get_shared_rag_agent()
policy_agent = PolicyGateAgent()
sla_predictor = SLAPredictor()
priority_scorer = PriorityScorer()

_PRIORITY_LADDER = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]


def _bump_priority_one_level(current: Optional[str]) -> str:
    cur = (current or "MEDIUM").strip().upper()
    if cur in _PRIORITY_LADDER:
        idx = _PRIORITY_LADDER.index(cur)
        return _PRIORITY_LADDER[min(len(_PRIORITY_LADDER) - 1, idx + 1)]
    return "HIGH"


def _parse_dt(dt_str: Optional[str]) -> Optional[datetime]:
    if not dt_str:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(str(dt_str).split(".")[0], fmt)
        except ValueError:
            pass
    return None


def _is_sla_passed(sla_due_date_str: Optional[str]) -> bool:
    if os.getenv("DEMO_ALLOW_PAST_SLA", "false").strip().lower() in ("1", "true", "yes", "on"):
        return True
    due_dt = _parse_dt(sla_due_date_str)
    if not due_dt:
        return False
    return datetime.now() > due_dt


def _notify_supervisor_five_stars(db: Session, ticket: LiveGrievance) -> None:
    try:
        from agents.action_agent import ActionAgent
        action_agent = ActionAgent()
        action_agent.ensure_tables()
        dept_obj = db.query(Department).filter(Department.department_id == ticket.department_id).first()
        cat_obj = db.query(Category).filter(Category.category_id == ticket.category_id).first()
        assignee = (cat_obj.default_assignee if cat_obj and cat_obj.default_assignee else "Department Supervisor")
        action_agent.send_status_notifications(
            db, ticket, dept_obj, assignee=assignee, event_type="SLA_ESCALATION", language=ticket.original_language or "en"
        )
    except Exception as e:
        print(f"[SupervisorEscalation] Note for {ticket.grievance_id}: {e}")


def _auto_close_expired_confirmations(db: Session) -> None:
    """E5: 72-hour auto-close REMOVED. Silence is never confirmation.
    Instead, sends deduplicated reminders (24h) and flags urgent silent cases (72h) for human review.
    """
    from silence_service import process_silent_confirmations
    process_silent_confirmations(db)

def ensure_schema_migrations():
    """Safely adds additive columns/tables across SQLite and PostgreSQL if not already present."""
    from sqlalchemy import inspect as sa_inspect, text
    active_engine = database.engine
    is_sqlite = database.is_sqlite_url(database.SQLALCHEMY_DATABASE_URL)
    try:
        Base.metadata.create_all(bind=active_engine, checkfirst=True)
        from action_models import Base as ActionBase
        ActionBase.metadata.create_all(bind=active_engine, checkfirst=True)

        inspector = sa_inspect(active_engine)
        bool_default_false = "0" if is_sqlite else "FALSE"

        def _add_missing_columns(table_name: str, cols_spec: List[tuple]):
            if not inspector.has_table(table_name):
                return
            existing = {c["name"] for c in inspector.get_columns(table_name)}
            with active_engine.begin() as conn:
                for col_name, sqlite_t, pg_t in cols_spec:
                    if col_name not in existing:
                        col_type = sqlite_t if is_sqlite else pg_t
                        conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type};"))

        _add_missing_columns(
            "live_grievances",
            [
                ("sla_risk_score", "FLOAT", "DOUBLE PRECISION"),
                ("sla_alert_tier", "TEXT DEFAULT 'GREEN'", "VARCHAR DEFAULT 'GREEN'"),
                ("sla_last_alerted_tier", "TEXT", "VARCHAR"),
                ("sla_fallback_level", "TEXT", "VARCHAR"),
                ("sla_sample_size", "INTEGER", "INTEGER"),
                ("sla_breach_count", "INTEGER", "INTEGER"),
                ("elapsed_ratio", "FLOAT", "DOUBLE PRECISION"),
                ("sla_premortem_explanation", "TEXT", "TEXT"),
                ("sla_premortem_actor", "TEXT", "VARCHAR"),
                ("sla_premortem_risk", "FLOAT", "DOUBLE PRECISION"),
                ("sla_premortem_sample_size", "INTEGER", "INTEGER"),
                ("sla_premortem_breach_count", "INTEGER", "INTEGER"),
                ("sla_premortem_days_elapsed", "FLOAT", "DOUBLE PRECISION"),
                ("is_overdue", f"BOOLEAN DEFAULT {bool_default_false}", f"BOOLEAN DEFAULT {bool_default_false}"),
                ("vote_count", "INTEGER DEFAULT 0", "INTEGER DEFAULT 0"),
                ("original_text", "TEXT", "TEXT"),
                ("detected_language", "VARCHAR", "VARCHAR"),
                ("spam_flagged", f"BOOLEAN DEFAULT {bool_default_false}", f"BOOLEAN DEFAULT {bool_default_false}"),
                ("spam_reason", "TEXT", "TEXT"),
                ("spam_rules", "TEXT", "TEXT"),
                ("abusive_language_flag", f"BOOLEAN DEFAULT {bool_default_false}", f"BOOLEAN DEFAULT {bool_default_false}"),
                ("sms_whatsapp_opt_in", "BOOLEAN DEFAULT 1", "BOOLEAN DEFAULT TRUE"),
                ("status_note", "TEXT", "TEXT"),
                ("last_no_officer_alert_at", "VARCHAR", "VARCHAR"),
                ("assigned_officer_id", "VARCHAR", "VARCHAR"),
                ("assigned_officer_name", "VARCHAR", "VARCHAR"),
                ("assigned_field_worker_id", "VARCHAR", "VARCHAR"),
                ("assigned_field_worker_name", "VARCHAR", "VARCHAR"),
                ("reassignment_count", "INTEGER DEFAULT 0", "INTEGER DEFAULT 0"),
                ("policy_version", "VARCHAR DEFAULT 'V1'", "VARCHAR DEFAULT 'V1'"),
                ("required_fields", "TEXT", "TEXT"),
                ("answers_json", "TEXT", "TEXT"),
                ("missing_invalid_fields", "TEXT", "TEXT"),
                ("evidence_mode", "VARCHAR", "VARCHAR"),
                ("escalation_hours", "VARCHAR DEFAULT '24|12'", "VARCHAR DEFAULT '24|12'"),
                ("local_rule_applied", f"BOOLEAN DEFAULT {bool_default_false}", f"BOOLEAN DEFAULT {bool_default_false}"),
                ("escalation_level", "VARCHAR DEFAULT 'OFFICER'", "VARCHAR DEFAULT 'OFFICER'"),
                ("escalation_owner_role", "VARCHAR", "VARCHAR"),
                ("escalation_owner_id", "VARCHAR", "VARCHAR"),
                ("escalation_owner_name", "VARCHAR", "VARCHAR"),
                ("level_due_at", "VARCHAR", "VARCHAR"),
                ("human_intervention_flagged", f"BOOLEAN DEFAULT {bool_default_false}", f"BOOLEAN DEFAULT {bool_default_false}"),
                ("original_sla_due_date", "VARCHAR", "VARCHAR"),
            ],
        )
        _add_missing_columns(
            "categories",
            [
                ("required_fields", "TEXT", "TEXT"),
                ("evidence_mode", "VARCHAR", "VARCHAR"),
                ("escalation_hours", "VARCHAR DEFAULT '24|12'", "VARCHAR DEFAULT '24|12'"),
                ("policy_version", "VARCHAR DEFAULT 'V1'", "VARCHAR DEFAULT 'V1'"),
            ],
        )
        _add_missing_columns(
            "audit_logs",
            [
                ("risk_score", "FLOAT", "DOUBLE PRECISION"),
                ("sample_size", "INTEGER", "INTEGER"),
            ],
        )
        _add_missing_columns(
            "complaint_status_history",
            [("supporting_photo_url", "TEXT", "TEXT")],
        )
        _add_missing_columns(
            "chat_sessions",
            [("citizen_user_id", "VARCHAR", "VARCHAR")],
        )
        _add_missing_columns(
            "users",
            [
                ("must_change_password", f"BOOLEAN DEFAULT {bool_default_false}", f"BOOLEAN DEFAULT {bool_default_false}"),
                ("last_assigned_at", "VARCHAR", "VARCHAR"),
                ("email", "VARCHAR", "VARCHAR"),
                ("fcm_token", "VARCHAR", "VARCHAR"),
            ],
        )
        SlaExtensionRequest.__table__.create(bind=active_engine, checkfirst=True)
        from unmask_quorum import IdentityUnmaskVote
        IdentityUnmaskVote.__table__.create(bind=active_engine, checkfirst=True)
    except Exception as e:
        print(f"[Migration] Note: {e}")

def dispatch_sla_escalation_via_action_agent(request: WorkOrderRequest, db: Session) -> Dict[str, Any]:
    """Routes 15-minute SLA scheduler escalations through ActionAgent so webhook and notification logs are written."""
    from agents.action_agent import ActionAgent
    act_agent = ActionAgent()
    act_agent.ensure_tables()
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == request.grievance_id).first()
    if not ticket:
        return dispatch_work_order(request, db=db)

    dept_obj = db.query(Department).filter(Department.department_id == (request.department_id or ticket.department_id)).first()
    cat_obj = db.query(Category).filter(Category.category_id == ticket.category_id).first()
    assignee_name = (
        (cat_obj.default_assignee if cat_obj and cat_obj.default_assignee else None)
        or (f"{dept_obj.department_name} - Duty Officer" if dept_obj else "Department Supervisor")
    )
    eff_lang = (getattr(ticket, "detected_language", None) or getattr(ticket, "original_language", None) or "en").strip().lower()

    wh_row = act_agent.dispatch_department_webhook(
        db=db,
        ticket=ticket,
        dept_obj=dept_obj,
        action_type=request.action_type or "SLA_ESCALATION_DISPATCH",
        assignee=assignee_name,
    )
    notif_rows = act_agent.send_status_notifications(
        db=db,
        ticket=ticket,
        dept_obj=dept_obj,
        assignee=assignee_name,
        event_type="SLA_ESCALATION",
        language=eff_lang,
        allow_llm=False,
    )
    return {
        "status": "DISPATCHED",
        "webhook_log_id": wh_row.webhook_log_id if wh_row else None,
        "notifications_sent": len(notif_rows),
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: create tables, ingest CSV data dynamically, index RAG
    print("[Startup] Initializing SQLite database tables...")
    Base.metadata.create_all(bind=engine)
    from action_models import Base as ActionBase
    ActionBase.metadata.create_all(bind=engine)
    ensure_schema_migrations()
    
    db = SessionLocal()
    try:
        print("[Startup] Dynamically ingesting CSVs from /data...")
        ingest_csv_data(db, force_reload=False)
        print("[Startup] Indexing RAG ChromaDB collection...")
        rag_agent.index_history_if_needed(db, max_records=800)
    finally:
        db.close()

    # Verify configured Gemini primary/fallback models on startup (non-fatal if offline)
    if not os.getenv("PYTEST_CURRENT_TEST"):
        get_llm_gateway().verify_models_on_startup(timeout_seconds=5.0)

    # SLA scheduler runs in the standalone worker process (backend/sla_worker.py), not inside the API process.
    yield

    print("[Shutdown] Application stopping...")

app = FastAPI(
    title="District Grievance AI Portal",
    version="4.0.0",
    description="Standalone District Grievance AI system with dynamic CSV ingestion, multi-agent pipeline, and full auditability.",
    lifespan=lifespan
)

logger = logging.getLogger("samadhanai")


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler so no endpoint returns a raw 500 HTML/text page."""
    request_id = uuid.uuid4().hex[:10]
    logger.exception(
        "Unhandled server exception [%s] on %s %s",
        request_id,
        request.method,
        request.url.path,
        exc_info=exc,
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_server_error",
            "detail": "Something went wrong while processing your request. Please try again in a moment.",
            "retry_message": "Our system hit a temporary issue. Please retry your request shortly.",
            "request_id": request_id,
        },
    )

# Restrict CORS to configured frontend origin(s) from .env (no wildcard '*')
def get_allowed_cors_origins() -> List[str]:
    origins: List[str] = []
    seen = set()
    for env_key in ("CORS_ORIGINS", "FRONTEND_ORIGIN", "PUBLIC_TRACKING_URL"):
        raw = (os.getenv(env_key) or "").strip()
        for part in raw.split(","):
            origin = part.strip().rstrip("/")
            if not origin or origin == "*":
                continue
            if origin not in seen:
                seen.add(origin)
                origins.append(origin)
    if origins:
        return origins
    return ["http://localhost:5173", "http://127.0.0.1:5173", "https://hackfusion.amplify.app"]


app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_cors_origins(),
    allow_origin_regex=r"^https://([a-zA-Z0-9-]+\.)?(amplifyapp\.com|amplify\.app)$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Idempotency-Key", "X-MCP-Service-Token", "Accept"],
)

# -------------------------------------------------------------
# REST Endpoints
# -------------------------------------------------------------

@app.get("/api/categories", response_model=List[CategoryBase])
def get_categories(db: Session = Depends(get_db)):
    """Dynamically returns all categories from SQLite (never hardcoded)."""
    return db.query(Category).all()

@app.get("/api/departments", response_model=List[DepartmentBase])
def get_departments(db: Session = Depends(get_db)):
    """Dynamically returns all departments from SQLite (never hardcoded)."""
    return db.query(Department).all()

@app.get("/api/grievances/history")
def get_grievance_history(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    taluka: Optional[str] = None,
    category_id: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin", "supervisor", "developer"))
):
    """Retrieves historical grievances from mock_grievance_history table (dept-scoped for officers)."""
    query = db.query(GrievanceHistory)
    if isinstance(current_user, AuthPrincipal) and current_user.role == "officer":
        if not current_user.department_id:
            return {"total": 0, "limit": limit, "offset": offset, "items": []}
        query = query.filter(GrievanceHistory.department_id == current_user.department_id)
    if taluka:
        query = query.filter(GrievanceHistory.broad_location_taluka.ilike(f"%{taluka}%"))
    if category_id:
        query = query.filter(GrievanceHistory.category_id == category_id)
    if status:
        query = query.filter(GrievanceHistory.status.ilike(status))
    
    total = query.count()
    items = query.order_by(GrievanceHistory.submission_date.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": items
    }

def _attach_original_sla_dates(db: Session, records: List[Any]) -> None:
    """Populate transient `original_sla_due_date` read-only for rows missing it after prior policy updates."""
    missing = [r for r in records if r is not None and not getattr(r, "original_sla_due_date", None)]
    for r in missing:
        resolved = resolve_original_sla_due_date(db, r)
        if resolved:
            setattr(r, "original_sla_due_date", resolved)


def _load_protected_user_names(db: Session, records: List[Any]) -> Dict[str, str]:
    """Batch-load real User.name values for protected tickets (read-only, single IN query)."""
    user_ids = {
        r.citizen_user_id
        for r in records
        if r is not None
        and (getattr(r, "sensitive", False) or getattr(r, "identity_hiding", False))
        and getattr(r, "citizen_user_id", None)
    }
    if not user_ids:
        return {}
    rows = db.query(User.user_id, User.name).filter(User.user_id.in_(user_ids)).all()
    return {uid: name for uid, name in rows if uid and name}


def _load_department_name_map(db: Session) -> Dict[str, str]:
    rows = db.query(Department.department_id, Department.department_name).all()
    return {did: dname for did, dname in rows if did and dname}


def _attach_department_names(db: Session, records: List[Any]) -> None:
    rows = [r for r in records if r is not None]
    dept_ids = {getattr(r, "department_id", None) for r in rows if getattr(r, "department_id", None)}
    if not dept_ids:
        return
    dmap = {
        did: dname
        for did, dname in (
            db.query(Department.department_id, Department.department_name)
            .filter(Department.department_id.in_(dept_ids))
            .all()
        )
        if did and dname
    }
    for r in rows:
        did = getattr(r, "department_id", None)
        if did and did in dmap:
            setattr(r, "department_name", dmap[did])


def _with_department_name(
    data: Dict[str, Any],
    dept_name_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    did = data.get("department_id")
    if dept_name_map and did:
        data["department_name"] = dept_name_map.get(did)
    elif did and not data.get("department_name"):
        data["department_name"] = None
    return data


def _serialize_grievance_out(
    db: Session,
    record: Any,
    *,
    dept_name_map: Optional[Dict[str, str]] = None,
    apply_developer_mask: bool = False,
) -> Dict[str, Any]:
    dmap = dept_name_map if dept_name_map is not None else _load_department_name_map(db)
    data = GrievanceOut.model_validate(record).model_dump()
    _with_department_name(data, dmap)
    if apply_developer_mask:
        return mask_ticket_for_developer(data)
    return data


def _serialize_officer_out(
    db: Session,
    officer: User,
    *,
    dept_name_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    dmap = dept_name_map if dept_name_map is not None else _load_department_name_map(db)
    data = OfficerAccountOut.model_validate(officer).model_dump()
    if data.get("department_id"):
        data["department_name"] = dmap.get(data["department_id"])
    return data


def _sanitize_protected_ticket_for_display(
    record: Any,
    user_name_map: Dict[str, str],
    dept_name_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Return a GrievanceOut dict with cross-script name masking applied for sensitive/anonymous tickets (no DB write)."""
    data = GrievanceOut.model_validate(record).model_dump()
    _with_department_name(data, dept_name_map)
    if not (data.get("sensitive") or data.get("identity_hiding")):
        return data

    # Gather every known name alias (stored citizen_name, linked User.name, and self-intros across all text fields)
    alias_sources = [
        data.get("citizen_name"),
        user_name_map.get(data.get("citizen_user_id") or ""),
    ]
    extracted = extract_self_intro_names(
        data.get("original_text"),
        data.get("original_complaint_text"),
        data.get("complaint_text"),
        data.get("ai_summary"),
    )
    extra_names = [n for n in (*alias_sources, *extracted) if n]
    loc = data.get("broad_location_locality")
    contact = data.get("citizen_contact")

    for field_name in ("complaint_text", "original_text", "original_complaint_text"):
        val = data.get(field_name)
        if val:
            data[field_name] = policy_agent.mask_pii(
                val,
                citizen_name=None,
                citizen_contact=contact,
                locality=loc,
                extra_names=extra_names,
            )["masked_text"]

    summary_val = data.get("ai_summary")
    if summary_val and not summary_val.startswith("Confidential "):
        data["ai_summary"] = policy_agent.mask_pii(
            summary_val,
            citizen_name=None,
            citizen_contact=contact,
            locality=loc,
            extra_names=extra_names,
        )["masked_text"]

    data["citizen_name"] = "[ANONYMOUS_CITIZEN]"
    data["citizen_contact"] = "[CONFIDENTIAL_PROTECTED]"
    return data


@app.get("/api/grievances", response_model=List[GrievanceOut])
def get_live_grievances(
    status: Optional[str] = None,
    department_id: Optional[str] = None,
    priority: Optional[str] = None,
    taluka: Optional[str] = None,
    district: Optional[str] = None,
    location: Optional[str] = None,
    policy_status: Optional[str] = None,
    limit: Optional[int] = Query(None, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "field_worker", "admin", "supervisor", "senior", "developer"))
):
    """Retrieves live grievances scoped strictly by role with pagination (read-only; citizen sees all own tickets; developer/protected masked)."""
    query = filter_tickets_for_user(db.query(LiveGrievance), current_user)
    if getattr(current_user, "role", None) in ("officer", "field_worker") and getattr(current_user, "department_id", None):
        try:
            from sqlalchemy import text as _sa_text
            _dept = current_user.department_id.strip()
            _rows = db.execute(
                _sa_text("SELECT DISTINCT grievance_id FROM grievance_tasks WHERE owner_dept = :o"),
                {"o": _dept},
            ).fetchall()
            linked_gids = {r[0] for r in _rows if r[0]}
            if linked_gids:
                base_clause = query.whereclause
                if base_clause is not None:
                    query = db.query(LiveGrievance).filter(
                        or_(base_clause, LiveGrievance.grievance_id.in_(linked_gids))
                    )
                else:
                    query = query.filter(LiveGrievance.grievance_id.in_(linked_gids))
        except Exception as _lt_err:
            print(f"[E3] read-only linked task lookup skipped: {_lt_err}")
    if status:
        st_clean = status.strip()
        if st_clean.lower() == "reopened":
            query = query.filter(LiveGrievance.status.ilike("Reopened%"))
        else:
            query = query.filter(LiveGrievance.status.ilike(st_clean))
    if department_id:
        query = query.filter(LiveGrievance.department_id == department_id.strip().upper())
    if priority:
        query = query.filter(LiveGrievance.priority.ilike(priority.strip()))
    if taluka:
        query = query.filter(LiveGrievance.broad_location_taluka.ilike(f"%{taluka}%"))
    if district:
        query = query.filter(LiveGrievance.district.ilike(f"%{district}%"))
    if location:
        query = query.filter(
            (LiveGrievance.broad_location_taluka.ilike(f"%{location}%")) |
            (LiveGrievance.broad_location_locality.ilike(f"%{location}%")) |
            (LiveGrievance.district.ilike(f"%{location}%"))
        )
    if policy_status:
        query = query.filter(LiveGrievance.policy_gate_status == policy_status)
    query = query.order_by(desc(LiveGrievance.submission_date), desc(LiveGrievance.grievance_id))
    if offset:
        query = query.offset(offset)
    if limit is not None:
        query = query.limit(limit)
    records = query.all()
    
    _attach_open_info_request_counts(db, records)
    _attach_other_reporters_counts(db, records, current_user)
    _attach_citizen_update_hints(db, records)
    _attach_original_sla_dates(db, records)
    user_name_map = _load_protected_user_names(db, records)
    dept_name_map = _load_department_name_map(db)
    sanitized = [_sanitize_protected_ticket_for_display(r, user_name_map, dept_name_map) for r in records]
    if current_user.role == "developer":
        return [mask_ticket_for_developer(d) for d in sanitized]
    return sanitized

@app.get("/api/grievances/community-feed", response_model=List[GrievanceOut])
def get_community_feed(
    taluka: Optional[str] = None,
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "guest", "officer", "admin", "developer"))
):
    """Feature D: Returns top most-voted non-sensitive open grievances in the citizen's area/taluka (never exposes PII, photo, or GPS)."""
    query = db.query(LiveGrievance).filter(
        LiveGrievance.status.notin_(["Resolved", "Closed", "Flagged - Spam Review"]),
        LiveGrievance.spam_flagged.isnot(True),
        LiveGrievance.sensitive.isnot(True),
        LiveGrievance.identity_hiding.isnot(True),
        LiveGrievance.policy_gate_status != "HUMAN_REVIEW_REQUIRED"
    )
    if taluka and taluka.lower() != "all":
        query = query.filter(LiveGrievance.broad_location_taluka.ilike(f"%{taluka}%"))

    rows = query.order_by(desc(LiveGrievance.vote_count), desc(LiveGrievance.submission_date)).limit(limit).all()
    dept_name_map = _load_department_name_map(db)
    sanitized = []
    for r in rows:
        item = GrievanceOut.model_validate(r).model_dump()
        _with_department_name(item, dept_name_map)
        item["photo_url"] = None
        item["gps_latitude"] = None
        item["gps_longitude"] = None
        item["gps_address"] = None
        item["citizen_name"] = None
        item["citizen_contact"] = None
        item["citizen_user_id"] = None
        sanitized.append(item)
    return sanitized

@app.get("/api/grievances/guest-track")
def guest_track_grievance(
    grievance_id: str = Query(..., min_length=3),
    phone_last4: str = Query(..., min_length=4, max_length=10),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("guest", "citizen", "officer", "admin", "developer")),
):
    """
    Read-only guest ticket tracking endpoint requiring Ticket ID + exact last 4 phone digits.
    Returns strictly public status & sanitized timeline without citizen PII, complaint text, photo, or GPS.
    """
    cleaned_digits = re.sub(r"\D", "", (phone_last4 or "").strip())
    if len(cleaned_digits) != 4:
        raise HTTPException(status_code=400, detail="Please enter the exact last 4 digits of the registered phone number.")

    norm_gid = grievance_id.strip().upper()
    record = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == norm_gid).first()
    if not record or not verify_guest_ticket_access(record, cleaned_digits, db):
        raise HTTPException(
            status_code=403,
            detail="Ticket ID not found or last 4 phone digits do not match.",
        )

    timeline_events = (
        db.query(ComplaintStatusHistory)
        .filter(
            ComplaintStatusHistory.grievance_id == record.grievance_id,
            ComplaintStatusHistory.is_public.is_(True),
        )
        .order_by(ComplaintStatusHistory.id.asc())
        .all()
    )
    dept_name = (
        db.query(Department.department_name)
        .filter(Department.department_id == record.department_id)
        .scalar()
        if record.department_id
        else None
    )
    return format_guest_tracking_view(record, timeline_events, department_name=dept_name)


@app.get("/api/grievances/track/{grievance_id}")
def track_grievance_by_id(
    grievance_id: str,
    phone_last4: Optional[str] = Query(None, description="Last 4 digits of citizen phone for guest tracking"),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("guest", "citizen", "officer", "field_worker", "admin", "supervisor", "developer")),
    _rl: None = Depends(rate_limit_user_and_ip("track", per_ip=120, per_user=60)),
):
    """
    Restricted ticket tracking endpoint:
    - Guest: requires ticket ID + matching last 4 digits of phone; returns status & timeline only (zero PII).
    - Citizen / Officer / Admin: enforces ensure_ticket_access and returns sanitized tracking view.
    """
    record = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Grievance not found")

    if current_user.role == "guest":
        if not phone_last4 or not verify_guest_ticket_access(record, phone_last4, db=db):
            raise HTTPException(status_code=403, detail="Invalid ticket ID or phone verification digits.")
    else:
        ensure_ticket_access(current_user, record)

    events = (
        db.query(ComplaintStatusHistory)
        .filter(ComplaintStatusHistory.grievance_id == grievance_id)
        .order_by(ComplaintStatusHistory.id.asc())
        .all()
    )
    dept_name = (
        db.query(Department.department_name)
        .filter(Department.department_id == record.department_id)
        .scalar()
        if record.department_id
        else None
    )
    return format_guest_tracking_view(record, events, department_name=dept_name)

@app.get("/api/grievances/{grievance_id}", response_model=GrievanceOut)
def get_grievance_by_id(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "supervisor", "senior", "admin", "developer"))
):
    """Retrieves a single live grievance by ID (scoped by role)."""
    _auto_close_expired_confirmations(db)
    record = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not record:
        if current_user.role == "citizen":
            raise HTTPException(status_code=404, detail="Grievance not found")
        # Check history table as fallback for officer/admin/developer
        hist = db.query(GrievanceHistory).filter(GrievanceHistory.grievance_id == grievance_id).first()
        if hist:
            if (current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id)) and (not current_user.department_id or hist.department_id != current_user.department_id):
                raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another department.")
            return hist
        raise HTTPException(status_code=404, detail="Grievance not found")

    if current_user.role == "citizen":
        ch = hash_contact(current_user.phone)
        owns = (record.citizen_user_id == current_user.user_id) or (ch and record.citizen_contact_hash == ch)
        if not owns:
            raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another citizen.")
    elif current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id):
        ensure_ticket_access(current_user, record, write=False)
    _attach_open_info_request_counts(db, [record])
    _attach_other_reporters_counts(db, [record], current_user)
    _attach_citizen_update_hints(db, [record])
    _attach_original_sla_dates(db, [record])
    user_name_map = _load_protected_user_names(db, [record])
    dept_name_map = _load_department_name_map(db)
    sanitized = _sanitize_protected_ticket_for_display(record, user_name_map, dept_name_map)
    if current_user.role == "developer":
        return mask_ticket_for_developer(sanitized)
    from unmask_quorum import is_quorum_voter, is_ticket_unmasked
    if (sanitized.get("sensitive") or sanitized.get("identity_hiding")) and is_quorum_voter(current_user.role, current_user.department_id) and is_ticket_unmasked(db, record.grievance_id):
        u_row = db.query(User).filter(User.user_id == record.citizen_user_id).first() if record.citizen_user_id else None
        sanitized["citizen_name"] = (u_row.name if u_row and u_row.name else None) or (None if record.citizen_name in (None, "", "Anonymous", "[ANONYMOUS_CITIZEN]") else record.citizen_name) or "[UNMASKED_BY_QUORUM]"
        sanitized["citizen_contact"] = (u_row.phone if u_row and u_row.phone else None) or record.citizen_contact or "[UNAVAILABLE]"
    return sanitized

@app.get("/api/grievances/{grievance_id}/evidence")
def get_grievance_evidence(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "supervisor", "senior", "admin", "developer"))
):
    """
    Read-only evidence inspection endpoint.
    Retrieves top similar past cases, evidence verdict, predicted delay reason, and explainable priority breakdown.
    Does NOT write anything to the database.
    """
    record = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not record:
        record = db.query(GrievanceHistory).filter(GrievanceHistory.grievance_id == grievance_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Grievance not found")
    if current_user.role == "officer" and isinstance(record, LiveGrievance):
        ensure_ticket_access(current_user, record)
    elif current_user.role == "officer" and isinstance(record, GrievanceHistory):
        ensure_department_access(current_user, record.department_id)

    complaint_text = record.complaint_text or ""
    category_id = record.category_id or "C001"
    sla_days = getattr(record, "sla_days", 7) or 7
    sensitive = getattr(record, "sensitive", False) or False

    # 1. Retrieve top 3 similar past cases
    similar_raw = rag_agent.retrieve_similar_cases(complaint_text, n_results=3, db=db)
    similar_cases = []
    for c in similar_raw:
        snippet_raw = str(c.get("complaint_text") or "")
        snippet = snippet_raw[:160]
        similar_cases.append({
            "id": c.get("grievance_id"),
            "grievance_id": c.get("grievance_id"),
            "category": c.get("category", ""),
            "subcategory": c.get("subcategory", ""),
            "similarity": round(float(c.get("similarity", 0.0)), 3),
            "days_to_resolve": c.get("days_to_resolve"),
            "citizen_feedback": c.get("citizen_feedback") or "Not provided",
            "resolution_actor": c.get("resolution_actor") or "OFFICER",
            "status": c.get("status") or "Resolved",
            "snippet": snippet,
        })

    # 2. Compute evidence verdict
    evidence_data = rag_agent.compute_evidence(similar_raw, category_id)

    # 3. Predict SLA delay
    delay_pred = sla_predictor.predict_delay(category_id, sla_days, db)

    # 4. Explainable priority breakdown
    cat_obj = db.query(Category).filter(Category.category_id == category_id).first()
    cat_default_priority = cat_obj.default_priority if cat_obj else "MEDIUM"
    if evidence_data.get("verdict") in ("WEAK", "NO_PRECEDENT"):
        eff_start_severity = "MEDIUM"
    else:
        eff_start_severity = cat_default_priority or "MEDIUM"

    priority_res = priority_scorer.score(
        category_default_priority=eff_start_severity,
        urgency="MEDIUM",
        sensitive=sensitive,
        complaint_text=complaint_text,
        duplicate_count=0
    )

    return {
        "grievance_id": grievance_id,
        "similar_cases": similar_cases,
        "evidence": {
            "verdict": evidence_data.get("verdict"),
            "score": evidence_data.get("score"),
            "reasons": evidence_data.get("reasons", []),
            "agree_count": evidence_data.get("agree_count", 0),
            "failed_count": evidence_data.get("failed_count", 0),
            "median_days": evidence_data.get("median_days")
        },
        "predicted_delay_reason": delay_pred.get("reason"),
        "priority_details": {
            "parts": priority_res.get("parts"),
            "reasons": priority_res.get("reasons"),
            "score": priority_res.get("score"),
            "label": priority_res.get("label")
        }
    }

@app.post("/api/grievances/{grievance_id}/vote")
def upvote_grievance(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "field_worker", "admin", "supervisor", "senior"))
):
    """Feature D: Citizens upvote non-sensitive public complaints they also face."""
    record = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Grievance not found")
    if current_user.role == "officer" and isinstance(record, LiveGrievance):
        ensure_ticket_access(current_user, record)
    elif current_user.role == "officer" and isinstance(record, GrievanceHistory):
        ensure_department_access(current_user, record.department_id)
    if record.sensitive or record.identity_hiding or record.policy_gate_status == "HUMAN_REVIEW_REQUIRED":
        raise HTTPException(status_code=403, detail="Protected/sensitive grievances cannot be upvoted publicly.")
    record.vote_count = (record.vote_count or 0) + 1
    db.commit()
    db.refresh(record)
    return {
        "status": "VOTED",
        "grievance_id": record.grievance_id,
        "vote_count": record.vote_count,
        "message": "Vote recorded successfully."
    }

@app.post("/api/intake", response_model=IntakeResponse)
def analyze_intake(
    request: IntakeRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "admin", "developer"))
):
    """
    Intake Agent endpoint:
    Accepts text or voice (Marathi/Hindi/English), extracts structured JSON draft:
    description, category suggestion, taluka, locality, urgency, missing details.
    """
    try:
        res = intake_agent.process_intake(
            text=request.text,
            audio_base64=request.audio_base64,
            language_hint=request.language,
            db=db,
            photo_url=request.photo_url,
            sensitive=request.sensitive,
            identity_hiding=request.identity_hiding,
        )
        if res.get("_fallback_reason"):
            get_llm_gateway().record_fallback_audit(
                db=db,
                grievance_id=None,
                tool_action="INTAKE_LLM_FALLBACK",
                reason=res["_fallback_reason"],
            )
        return IntakeResponse(**res)
    except ValueError as ve:
        raise HTTPException(status_code=422, detail=str(ve))


@app.post("/api/voice/cleanup", response_model=VoiceCleanupResponse)
def cleanup_voice_transcript(
    request: VoiceCleanupRequest,
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "admin", "developer"))
):
    """
    Cleans obvious speech-recognition word errors in the selected language via Gemini (GEMINI_MODEL)
    without adding facts; on any failure returns the raw transcript. Never stores audio.
    """
    raw = (request.transcript or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail="Transcript text is required.")
    res = intake_agent.cleanup_voice_transcript(raw, language=request.language)
    return VoiceCleanupResponse(**res)

@app.post("/api/grievances/precheck-open-similar")
def precheck_similar_open_complaint(
    payload: SimilarOpenPrecheckRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen")),
):
    """
    Read-only pre-submit check for logged-in citizen:
    If the same citizen already has an open complaint in the same category and taluka,
    returns a warning payload with its ID (never auto-blocking and preserving identity redaction).
    """
    taluka_clean = (payload.broad_location_taluka or "").strip()
    cat_id_clean = (payload.category_id or "").strip()
    cat_name_clean = (payload.category or "").strip()
    if not taluka_clean or taluka_clean.lower() in {"unknown", "none", "null", "n/a", "not specified", "unspecified"}:
        return {"has_similar_open": False, "match": None}
    if not cat_id_clean and not cat_name_clean:
        return {"has_similar_open": False, "match": None}

    ch = hash_contact(current_user.phone)
    if current_user.user_id and ch:
        owner_filter = or_(
            LiveGrievance.citizen_user_id == current_user.user_id,
            LiveGrievance.citizen_contact_hash == ch,
        )
    elif current_user.user_id:
        owner_filter = (LiveGrievance.citizen_user_id == current_user.user_id)
    elif ch:
        owner_filter = (LiveGrievance.citizen_contact_hash == ch)
    else:
        return {"has_similar_open": False, "match": None}

    closed_statuses = ("Resolved", "Closed", "AUTO_RESOLVED", "Rejected - Spam")
    q = db.query(LiveGrievance).filter(
        owner_filter,
        LiveGrievance.status.notin_(closed_statuses),
        func.lower(func.coalesce(LiveGrievance.broad_location_taluka, "")) == taluka_clean.lower(),
    )

    # Resolve category filter cleanly against category_id and Category master names
    if cat_id_clean:
        cat_row = db.query(Category).filter(Category.category_id == cat_id_clean).first()
        if cat_row and cat_row.category:
            sibling_ids = [
                r[0]
                for r in db.query(Category.category_id).filter(func.lower(Category.category) == cat_row.category.lower()).all()
            ]
            q = q.filter(
                or_(
                    LiveGrievance.category_id.in_(sibling_ids or [cat_id_clean]),
                    func.lower(func.coalesce(LiveGrievance.category, "")) == cat_row.category.lower(),
                )
            )
        else:
            q = q.filter(LiveGrievance.category_id == cat_id_clean)
    else:
        matching_ids = [
            r[0]
            for r in db.query(Category.category_id).filter(Category.category.ilike(f"%{cat_name_clean}%")).all()
        ]
        if matching_ids:
            q = q.filter(
                or_(
                    LiveGrievance.category_id.in_(matching_ids),
                    LiveGrievance.category.ilike(f"%{cat_name_clean}%"),
                )
            )
        else:
            q = q.filter(LiveGrievance.category.ilike(f"%{cat_name_clean}%"))

    cand = q.order_by(desc(LiveGrievance.submission_date), desc(LiveGrievance.grievance_id)).first()
    if not cand:
        return {"has_similar_open": False, "match": None}

    is_protected = bool(payload.identity_hiding or payload.sensitive or cand.sensitive or cand.identity_hiding)
    dept_name = (
        db.query(Department.department_name).filter(Department.department_id == cand.department_id).scalar()
        if cand.department_id
        else None
    )
    return {
        "has_similar_open": True,
        "match": {
            "grievance_id": cand.grievance_id,
            "status": cand.status,
            "category_id": cand.category_id,
            "category": cand.category,
            "department_id": cand.department_id,
            "department_name": dept_name,
            "broad_location_taluka": cand.broad_location_taluka,
            "broad_location_locality": "[REDACTED_LOCALITY]" if is_protected else cand.broad_location_locality,
            "sensitive": is_protected,
        },
    }


@app.post("/api/grievances", response_model=GrievanceOut, status_code=status.HTTP_201_CREATED)
def create_grievance(
    payload: GrievanceCreate,
    background_tasks: BackgroundTasks,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen"))
):
    """Full Agent Pipeline Execution (authenticated citizen). Supports Idempotency-Key."""
    from silence_service import get_idempotent_submission, save_idempotent_submission
    idem_key = (
        getattr(payload, "idempotency_key", None)
        or request.headers.get("Idempotency-Key")
        or ""
    ).strip()
    if idem_key:
        cached = get_idempotent_submission(db, idem_key, getattr(current_user, "user_id", None))
        if cached and cached.get("grievance_id"):
            existing_row = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == cached["grievance_id"]).first()
            if existing_row:
                return existing_row
            return cached
    created = create_grievance_internal(
        payload=payload,
        db=db,
        current_user=current_user,
        data_origin="LIVE_PORTAL"
    )
    if idem_key and created is not None:
        gid = getattr(created, "grievance_id", None) or (created.get("grievance_id") if isinstance(created, dict) else None)
        if gid:
            save_idempotent_submission(
                db,
                idem_key,
                getattr(current_user, "user_id", None),
                gid,
                {"grievance_id": gid},
            )
    # E2: Detect & audit prompt injection without blocking the genuine complaint or granting permissions
    _inj_t0 = time.perf_counter()
    try:
        from injection_guard import detect_prompt_injection, log_injection_attempt
        gid = getattr(created, "grievance_id", None) or (created.get("grievance_id") if isinstance(created, dict) else None)
        inj = detect_prompt_injection(f"{payload.complaint_text or ''} {getattr(payload, 'original_text', None) or ''}")
        if gid and inj.get("detected"):
            log_injection_attempt(db, gid, inj, source="INTAKE")
    except Exception:
        pass
    _inj_ms = round((time.perf_counter() - _inj_t0) * 1000.0, 2)
    if created is not None:
        _pt = getattr(created, "pipeline_timings", None)
        if isinstance(_pt, dict):
            _pt["injection_guard_ms"] = _inj_ms
    return created


def allocate_next_grievance_id() -> str:
    """
    Concurrency-safe grievance ID allocator supporting both SQLite (BEGIN IMMEDIATE)
    and PostgreSQL (transactional table lock + UPSERT) via id_counters table.
    """
    if not database.is_sqlite_url(database.SQLALCHEMY_DATABASE_URL):
        from sqlalchemy import text
        with database.engine.begin() as conn:
            conn.execute(
                text("CREATE TABLE IF NOT EXISTS id_counters (counter_name VARCHAR PRIMARY KEY, next_val INTEGER NOT NULL);")
            )
            conn.execute(text("LOCK TABLE id_counters IN EXCLUSIVE MODE;"))
            row = conn.execute(
                text("SELECT next_val FROM id_counters WHERE counter_name = 'live_grievance';")
            ).fetchone()
            counter_next = int(row[0]) if row else 1

            gids = conn.execute(
                text("SELECT grievance_id FROM live_grievances WHERE grievance_id LIKE 'GRV-LIVE-%';")
            ).fetchall()
            max_existing = 0
            for (gid,) in gids:
                try:
                    num = int(str(gid).split("-")[-1])
                    if num > max_existing:
                        max_existing = num
                except (ValueError, IndexError):
                    pass

            allocated = max(counter_next, max_existing + 1)
            conn.execute(
                text(
                    "INSERT INTO id_counters (counter_name, next_val) VALUES ('live_grievance', :nxt) "
                    "ON CONFLICT (counter_name) DO UPDATE SET next_val = EXCLUDED.next_val;"
                ),
                {"nxt": allocated + 1},
            )
            return f"GRV-LIVE-{allocated:04d}"

    db_file = database.DB_PATH
    for attempt in range(10):
        conn = None
        try:
            conn = sqlite3.connect(db_file, timeout=30.0, isolation_level=None)
            cur = conn.cursor()
            cur.execute("PRAGMA busy_timeout=15000;")
            cur.execute("BEGIN IMMEDIATE;")
            cur.execute(
                "CREATE TABLE IF NOT EXISTS id_counters (counter_name TEXT PRIMARY KEY, next_val INTEGER NOT NULL);"
            )
            cur.execute("SELECT next_val FROM id_counters WHERE counter_name = 'live_grievance';")
            row = cur.fetchone()
            counter_next = int(row[0]) if row else 1

            cur.execute("SELECT grievance_id FROM live_grievances WHERE grievance_id LIKE 'GRV-LIVE-%';")
            max_existing = 0
            for (gid,) in cur.fetchall():
                try:
                    num = int(str(gid).split("-")[-1])
                    if num > max_existing:
                        max_existing = num
                except (ValueError, IndexError):
                    pass

            allocated = max(counter_next, max_existing + 1)
            cur.execute(
                "INSERT INTO id_counters (counter_name, next_val) VALUES ('live_grievance', ?) "
                "ON CONFLICT(counter_name) DO UPDATE SET next_val = excluded.next_val;",
                (allocated + 1,),
            )
            cur.execute("COMMIT;")
            return f"GRV-LIVE-{allocated:04d}"
        except sqlite3.OperationalError as err:
            if conn is not None:
                try:
                    conn.execute("ROLLBACK;")
                except Exception:
                    pass
            if "locked" in str(err).lower() or "busy" in str(err).lower():
                time.sleep(0.01 * (attempt + 1) + random.uniform(0.0, 0.01))
                continue
            raise
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    raise RuntimeError("Failed to allocate unique grievance ID after retries.")


_VALID_INFO_REQUEST_TYPES = {"LOCATION_TEXT", "GPS", "PHOTO", "DETAILS"}
_GENERIC_LOCALITY_VALUES = {
    "", "district area", "main ward area", "nanded", "unknown",
    "central area", "specified area", "not specified", "null", "none",
}
_PHYSICAL_INFRA_CATS = {"C001", "C002", "C003", "C004", "C005", "C006", "C007", "C008", "C009", "C010"}
_PHYSICAL_INFRA_KEYWORDS = (
    "pothole", "road", "streetlight", "street light", "lamp", "garbage",
    "waste", "sanitation", "drain", "water leak", "pipeline", "leak",
)


def _validate_photo_size_or_400(photo_str: Optional[str]) -> None:
    if not photo_str:
        return
    raw = str(photo_str).strip()
    if not raw or raw.lower().startswith(("http://", "https://")):
        return
    from storage import decode_media_payload
    decode_media_payload(raw)


def _is_generic_locality(loc: Optional[str]) -> bool:
    return (loc or "").strip().lower() in _GENERIC_LOCALITY_VALUES


def _is_physical_infra(category_id: Optional[str], category_name: Optional[str], subcategory_name: Optional[str], text: Optional[str]) -> bool:
    if (category_id or "").strip().upper() in _PHYSICAL_INFRA_CATS:
        return True
    blob = f"{category_name or ''} {subcategory_name or ''} {text or ''}".lower()
    return any(kw in blob for kw in _PHYSICAL_INFRA_KEYWORDS)


def _attach_open_info_request_counts(db: Session, records: List[LiveGrievance]) -> None:
    gids = [r.grievance_id for r in records if getattr(r, "grievance_id", None)]
    if not gids:
        return
    open_rows = (
        db.query(InfoRequest.grievance_id)
        .filter(InfoRequest.grievance_id.in_(gids), InfoRequest.status == "OPEN")
        .all()
    )
    counts: dict = {}
    for (gid,) in open_rows:
        counts[gid] = counts.get(gid, 0) + 1
    for r in records:
        setattr(r, "open_info_requests_count", counts.get(r.grievance_id, 0))


def _attach_other_reporters_counts(
    db: Session,
    records: List[LiveGrievance],
    current_user: Optional[AuthPrincipal] = None,
) -> None:
    """Batch-attaches count-only other_reporters_count per ticket without N+1 queries or PII."""
    actor_uid = current_user.user_id if isinstance(current_user, AuthPrincipal) else None
    actor_ch = hash_contact(current_user.phone) if isinstance(current_user, AuthPrincipal) and current_user.phone else None

    target_groups = {
        getattr(r, "incident_group_id", None) or getattr(r, "suggested_incident_id", None)
        for r in records
        if not getattr(r, "sensitive", False) and not getattr(r, "identity_hiding", False)
    }
    target_groups.discard(None)
    if not target_groups:
        for r in records:
            setattr(r, "other_reporters_count", 0)
        return

    group_list = list(target_groups)
    rows = (
        db.query(
            LiveGrievance.grievance_id,
            LiveGrievance.incident_group_id,
            LiveGrievance.suggested_incident_id,
            LiveGrievance.citizen_user_id,
            LiveGrievance.citizen_contact_hash,
        )
        .filter(
            (LiveGrievance.incident_group_id.in_(group_list))
            | (LiveGrievance.suggested_incident_id.in_(group_list)),
            LiveGrievance.sensitive.isnot(True),
            LiveGrievance.identity_hiding.isnot(True),
            LiveGrievance.status != "Flagged - Spam Review",
            LiveGrievance.spam_flagged.isnot(True),
        )
        .all()
    )

    by_group: Dict[str, List[tuple]] = {}
    for gid, inc_gid, sug_gid, uid, chash in rows:
        for g in {inc_gid, sug_gid}:
            if g and g in target_groups:
                by_group.setdefault(g, []).append((gid, uid, chash))

    for r in records:
        if getattr(r, "sensitive", False) or getattr(r, "identity_hiding", False):
            setattr(r, "other_reporters_count", 0)
            continue
        grp_id = getattr(r, "incident_group_id", None) or getattr(r, "suggested_incident_id", None)
        if not grp_id:
            setattr(r, "other_reporters_count", 0)
            continue
        ex_gid = getattr(r, "grievance_id", None)
        ex_uid = actor_uid or getattr(r, "citizen_user_id", None)
        ex_ch = actor_ch or getattr(r, "citizen_contact_hash", None)
        others = set()
        for gid, uid, chash in by_group.get(grp_id, []):
            if ex_gid and gid == ex_gid:
                continue
            if ex_uid and uid and uid == ex_uid:
                continue
            if ex_ch and chash and chash == ex_ch:
                continue
            others.add(uid or chash or gid)
        setattr(r, "other_reporters_count", len(others))


_CITIZEN_UPDATE_ACTIONS = (
    "INFO_REQUEST_ANSWERED",
    "INFO_REQUEST_DECLINED",
    "CITIZEN_REPORT_EDITED",
    "CITIZEN_SPAM_RESUBMIT_CLEARED",
    "CITIZEN_DISPUTE_REOPEN",
)


def _attach_citizen_update_hints(db: Session, records: list) -> None:
    """Batch-loads latest citizen edit or info-response summary onto GrievanceOut rows."""
    if not records:
        return
    gids = [getattr(r, "grievance_id", None) for r in records if getattr(r, "grievance_id", None)]
    for r in records:
        setattr(r, "latest_citizen_update_at", None)
        setattr(r, "latest_citizen_update_summary", None)
    if not gids:
        return
    logs = (
        db.query(AuditLog)
        .filter(
            AuditLog.grievance_id.in_(gids),
            AuditLog.tool_action.in_(_CITIZEN_UPDATE_ACTIONS),
        )
        .order_by(AuditLog.log_id.desc())
        .all()
    )
    latest_by_gid: Dict[str, AuditLog] = {}
    for log in logs:
        if log.grievance_id and log.grievance_id not in latest_by_gid:
            latest_by_gid[log.grievance_id] = log
    for r in records:
        log = latest_by_gid.get(getattr(r, "grievance_id", None))
        if log:
            setattr(r, "latest_citizen_update_at", log.timestamp)
            setattr(r, "latest_citizen_update_summary", log.reasoning)


def _notify_department_officer(
    db: Session,
    ticket: LiveGrievance,
    subject: str,
    body: str,
) -> None:
    """Records an officer-facing notification log when a citizen modifies or responds to a ticket."""
    try:
        from agents.action_agent import ActionAgent

        ActionAgent().ensure_tables()
        dept_obj = db.query(Department).filter(Department.department_id == ticket.department_id).first()
        recipient = dept_obj.contact_email_demo if dept_obj and dept_obj.contact_email_demo else (ticket.department_id or "OFFICER")
        db.add(
            ActionNotificationLog(
                grievance_id=ticket.grievance_id,
                channel="IN_APP",
                recipient_role="DEPARTMENT_OFFICER",
                recipient_address=recipient,
                language="en",
                subject=subject,
                message_body=body,
                delivery_status="DELIVERED",
                created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )
        )
        db.commit()
    except Exception as notif_err:
        print(f"[CitizenUpdateNotify] Non-fatal officer notification error: {notif_err}")
        db.rollback()


def _create_info_request_with_notify(
    db: Session,
    ticket: LiveGrievance,
    requested_by: str,
    req_type: str,
    note: str,
    actor: str,
    policy_rule: str,
    action_agent=None,
) -> InfoRequest:
    from agents.action_agent import ActionAgent

    agent = action_agent or ActionAgent()
    agent.ensure_tables()
    eff_lang = (ticket.detected_language or ticket.original_language or "en").strip().lower()
    localized_note = agent.localize_message(note, eff_lang) or note
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    req_row = InfoRequest(
        grievance_id=ticket.grievance_id,
        requested_by=requested_by,
        type=req_type,
        note=localized_note,
        status="OPEN",
        created_at=now_str,
    )
    db.add(req_row)
    db.commit()
    db.refresh(req_row)

    AuditLogger.log(
        db=db,
        actor=actor,
        grievance_id=ticket.grievance_id,
        tool_action="INFO_REQUEST_CREATED",
        policy_rule=policy_rule,
        reasoning=f"Created {req_type} info request (#{req_row.id}) by {requested_by}: {note}",
        confidence=None,
    )
    try:
        dept_obj = db.query(Department).filter(Department.department_id == ticket.department_id).first()
        agent.send_info_request_notifications(
            db=db,
            ticket=ticket,
            req_type=req_type,
            note=note,
            dept_obj=dept_obj,
            language=eff_lang,
        )
    except Exception as notif_err:
        print(f"[InfoRequest] Notification note: {notif_err}")
    return req_row


def _create_auto_info_requests(
    db: Session,
    ticket: LiveGrievance,
    intake_data: dict,
    action_agent=None,
) -> List[InfoRequest]:
    existing_all = db.query(InfoRequest).filter(InfoRequest.grievance_id == ticket.grievance_id).all()
    open_ai_count = sum(1 for r in existing_all if r.status == "OPEN" and r.requested_by == "AI_SYSTEM")
    existing_types = {r.type for r in existing_all}
    if open_ai_count >= 2:
        return []

    is_protected = bool(ticket.sensitive or ticket.identity_hiding)
    has_gps = bool(ticket.gps_latitude is not None and ticket.gps_longitude is not None)
    missing_details_str = " ".join(str(x) for x in (intake_data.get("missing_details") or [])).lower()
    cred_reasons_str = " ".join(str(x) for x in (intake_data.get("credibility_reasons") or [])).lower()
    missing_loc = (
        _is_generic_locality(ticket.broad_location_locality)
        or (
            not has_gps
            and any(k in f"{missing_details_str} {cred_reasons_str}" for k in ("location", "landmark", "street", "road", "address"))
            and _is_generic_locality(ticket.broad_location_locality)
        )
    )
    if "location" in cred_reasons_str and not has_gps:
        missing_loc = True

    planned: List[tuple] = []
    if missing_loc:
        if is_protected:
            planned.append((
                "LOCATION_TEXT",
                "Please clarify only the general taluka or broad area (no exact home address needed).",
            ))
        else:
            planned.append((
                "LOCATION_TEXT" if _is_generic_locality(ticket.broad_location_locality) else "GPS",
                (
                    "Please specify the exact street, landmark, or area for this complaint."
                    if _is_generic_locality(ticket.broad_location_locality)
                    else "Please tag the GPS location of the issue site if possible."
                ),
            ))

    if (
        not ticket.photo_url
        and not is_protected
        and _is_physical_infra(ticket.category_id, ticket.category, ticket.subcategory, ticket.complaint_text)
    ):
        planned.append((
            "PHOTO",
            "Please attach a photo of the physical issue (max 6 MB) to help field inspection.",
        ))

    created: List[InfoRequest] = []
    for req_type, note in planned:
        if open_ai_count >= 2:
            break
        if req_type in existing_types:
            continue
        if is_protected and req_type in ("GPS", "PHOTO"):
            continue
        row = _create_info_request_with_notify(
            db=db,
            ticket=ticket,
            requested_by="AI_SYSTEM",
            req_type=req_type,
            note=note,
            actor="AI_SYSTEM",
            policy_rule="AI_AUTO_INFO_REQUEST",
            action_agent=action_agent,
        )
        created.append(row)
        existing_types.add(req_type)
        open_ai_count += 1
    return created


def create_grievance_internal(
    payload: GrievanceCreate,
    db: Session,
    current_user: Optional[AuthPrincipal] = None,
    data_origin: str = "LIVE_PORTAL",
    detected_lang_override: Optional[str] = None,
    incident_group_override: Optional[str] = None,
    english_description_override: Optional[str] = None,
    original_text_override: Optional[str] = None,
):
    """
    Shared Full Agent Pipeline Execution:
    1. Validate photo size limit (max ~6 MB decoded)
    2. Intake structured normalization
    3. Category master lookup & sensitivity/identity_hiding extraction
    4. RAG retrieval of top-3 historical cases as evidence
    5. Sensitivity safety net + multi-factor PriorityScorer
    6. Incident matching & duplicate clustering (skipped if sensitive)
    7. Repeat-complaint stars check (same citizen + unresolved match)
    8. Policy Gate enforcement + SLA prediction + initial status
    9. LiveGrievance persistence (photo/GPS masked if sensitive)
    10. Audit logs + Autonomous ActionAgent + ComplaintStatusHistory
    """
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _pipeline_t0 = time.perf_counter()
    _stage_timings: Dict[str, Any] = {
        "spam_guard_ms": 0.0,
        "injection_guard_ms": 0.0,
        "policy_pii_ms": 0.0,
        "rag_cluster_ms": 0.0,
        "sla_premortem_ms": 0.0,
        "webhook_alerts_ms": 0.0,
        "total_ms": 0.0,
        "measured": True,
    }
    # Photo evidence size limit check (max ~6 MB decoded)
    _validate_photo_size_or_400(payload.photo_url)

    new_id = allocate_next_grievance_id()

    complaint_raw = (payload.complaint_text or "").strip()
    has_audio_payload = bool(payload.audio_base64 and len(str(payload.audio_base64).strip()) > 50)
    owner_user_id = current_user.user_id if isinstance(current_user, AuthPrincipal) else None
    eff_citizen_name = (
        payload.citizen_name or (current_user.name if isinstance(current_user, AuthPrincipal) else "") or ""
    ).strip() or None
    eff_citizen_contact = (
        payload.citizen_contact or (current_user.phone if isinstance(current_user, AuthPrincipal) else "") or ""
    ).strip() or None
    contact_hash = hash_contact(eff_citizen_contact)

    # Step 0 (BEFORE Gemini): Layered deterministic spam & abuse detection
    # Skip pre-intake spam check only if raw text is empty AND audio_base64 was supplied for transcription.
    _spam_t0 = time.perf_counter()
    spam_res = {"is_spam": False, "rules_fired": [], "reason": "", "abusive_flag": False, "abusive_terms": [], "sensitivity_protected": False}
    if not (has_audio_payload and not complaint_raw):
        cat_hint_row = (
            db.query(Category).filter(Category.category_id == payload.category_id).first()
            if payload.category_id else None
        )
        cat_sensitive_hint = bool(cat_hint_row and cat_hint_row.sensitive) or bool(payload.sensitive)
        spam_res = evaluate_spam_and_abuse(
            complaint_raw,
            db=db,
            citizen_user_id=owner_user_id,
            citizen_contact_hash=contact_hash,
            category_sensitive=cat_sensitive_hint,
        )
    _stage_timings["spam_guard_ms"] = round((time.perf_counter() - _spam_t0) * 1000.0, 2)

    if spam_res["is_spam"]:
        # Spam is NEVER deleted: create ticket with status="Flagged - Spam Review" and skip Gemini
        stored_text = complaint_raw if complaint_raw else "[EMPTY_SUBMISSION]"
        cat_obj_spam = (
            db.query(Category).filter(Category.category_id == payload.category_id).first()
            if payload.category_id else None
        )
        spam_cat_id = cat_obj_spam.category_id if cat_obj_spam else "C029"
        spam_cat_name = cat_obj_spam.category if cat_obj_spam else "District Coordination"
        spam_subcat = cat_obj_spam.subcategory if cat_obj_spam else "Spam Review Queue"
        spam_dept_id = cat_obj_spam.responsible_department_id if cat_obj_spam else "D020"
        spam_taluka = (payload.broad_location_taluka or "").strip() or "Unspecified"
        spam_locality = (payload.broad_location_locality or "").strip() or "Unspecified"
        spam_sla_days = cat_obj_spam.sla_days if cat_obj_spam else 7
        spam_due = (datetime.now() + timedelta(days=spam_sla_days)).strftime("%Y-%m-%d %H:%M:%S")

        spam_ticket = LiveGrievance(
            grievance_id=new_id,
            complaint_text=stored_text,
            category_id=spam_cat_id,
            category=spam_cat_name,
            subcategory=spam_subcat,
            department_id=spam_dept_id,
            district=(payload.district or "Nanded").strip(),
            broad_location_taluka=spam_taluka,
            broad_location_locality=spam_locality,
            submission_date=now_str,
            status="Flagged - Spam Review",
            priority="LOW",
            sla_days=spam_sla_days,
            sensitive=False,
            identity_hiding=False,
            resolution_actor="HUMAN_OFFICER_QUEUED",
            ai_auto_closed=False,
            data_origin=data_origin,
            citizen_name=eff_citizen_name,
            citizen_contact=eff_citizen_contact,
            citizen_user_id=owner_user_id,
            citizen_contact_hash=contact_hash,
            original_language=detected_lang_override or "en",
            original_complaint_text=stored_text,
            original_text=stored_text,
            detected_language=detected_lang_override or "en",
            ai_summary=f"Flagged for Spam Review ({', '.join(spam_res['rules_fired'])}): {spam_res['reason']}",
            sentiment="Flagged",
            ai_confidence=1.0,
            policy_gate_status="HUMAN_REVIEW_REQUIRED",
            policy_gate_reason=f"Flagged - Spam Review: {spam_res['reason']}",
            sla_due_date=spam_due,
            original_sla_due_date=spam_due,
            sla_breach_risk=False,
            spam_flagged=True,
            spam_reason=spam_res["reason"],
            spam_rules=json.dumps(spam_res["rules_fired"]),
            abusive_language_flag=bool(spam_res["abusive_flag"]),
        )
        for _ins_attempt in range(3):
            try:
                spam_ticket.grievance_id = new_id
                db.add(spam_ticket)
                db.commit()
                db.refresh(spam_ticket)
                new_id = spam_ticket.grievance_id
                break
            except IntegrityError:
                db.rollback()
                new_id = allocate_next_grievance_id()
        else:
            raise HTTPException(status_code=503, detail="Database busy allocating grievance ID. Please retry.")

        AuditLogger.log(
            db=db,
            actor="AI_SYSTEM",
            grievance_id=new_id,
            tool_action="SPAM_DETECTION_FLAG",
            policy_rule=",".join(spam_res["rules_fired"]),
            reasoning=f"Ticket created as 'Flagged - Spam Review' (never deleted). Rules: {spam_res['rules_fired']}. Reason: {spam_res['reason']}",
            confidence=1.0,
            model="spam-guard-v1",
        )
        try:
            db.add(ComplaintStatusHistory(
                grievance_id=new_id,
                previous_status=None,
                new_status="Flagged - Spam Review",
                stage_name="Spam & Quality Review",
                description=f"Submission flagged for review: {spam_res['reason']}",
                remarks="Citizen may edit and resubmit; officer may release to active queue.",
                updated_by="Spam Guard",
                updated_by_role="AI_SYSTEM",
                department_id=spam_dept_id,
                timestamp=now_str,
                is_public=True,
            ))
            db.commit()
        except Exception:
            db.rollback()

        out_obj = _serialize_grievance_out(db, spam_ticket)
        out_obj["message"] = f"Your submission was flagged for spam review: {spam_res['reason']} You can edit and resubmit it."
        return out_obj

    tracer = get_tracer()
    trace_stack = ExitStack()
    try:
        pipeline_trace = trace_stack.enter_context(
            tracer.pipeline(
                name="grievance_pipeline",
                inputs={
                    "grievance_id": new_id,
                    "category_hint": payload.category_id,
                    "district": payload.district,
                    "broad_location_taluka": payload.broad_location_taluka,
                },
                metadata={
                    "model": get_gemini_model(),
                },
                name_hint=eff_citizen_name,
                locality_hint=payload.broad_location_locality,
                sensitive=bool(payload.sensitive or payload.identity_hiding),
            )
        )

        # Step 1: Intake Agent Analysis
        intake_data = intake_agent.process_intake(
            text=complaint_raw,
            audio_base64=payload.audio_base64,
            language_hint=detected_lang_override,
            db=db
        )
        detected_lang = (detected_lang_override or intake_data.get("detected_language") or "en").strip().lower()
        original_raw = (original_text_override or intake_data.get("original_text") or complaint_raw).strip()
        if english_description_override and english_description_override.strip():
            english_text = english_description_override.strip()
        elif detected_lang != "en":
            eng_candidate = (intake_data.get("description") or "").strip()
            if not eng_candidate or eng_candidate == complaint_raw:
                eng_candidate = extract_structured_incident(complaint_raw).normalized_text or complaint_raw
            english_text = eng_candidate
        else:
            english_text = complaint_raw
        confidence = intake_data.get("ai_confidence", 0.90)
        suggested_cat_id = (intake_data.get("category_id_suggestion") or "").strip() or None
        user_cat_id = (payload.category_id or "").strip() or None
        category_id = user_cat_id or suggested_cat_id or "C001"
        dept_autocorrect_note = None
        if user_cat_id and suggested_cat_id and suggested_cat_id != user_cat_id and suggested_cat_id != "C029" and confidence >= 0.70:
            user_cat_obj = db.query(Category).filter(Category.category_id == user_cat_id).first()
            sugg_cat_obj = db.query(Category).filter(Category.category_id == suggested_cat_id).first()
            if (
                sugg_cat_obj
                and sugg_cat_obj.responsible_department_id
                and sugg_cat_obj.responsible_department_id != "D020"
                and (not user_cat_obj or sugg_cat_obj.responsible_department_id != user_cat_obj.responsible_department_id)
            ):
                category_id = suggested_cat_id
                dept_autocorrect_note = (
                    f"Complaint text matched {sugg_cat_obj.responsible_department_id} ({sugg_cat_obj.category}, conf={confidence:.2f}) "
                    f"instead of selected {user_cat_obj.responsible_department_id if user_cat_obj else user_cat_id}; routed to matching department."
                )
        pipeline_trace.add_metadata({"model": get_gemini_model(), "confidence": confidence})

        district = (payload.district or intake_data.get("district_suggestion") or "Nanded").strip()
        raw_taluka = (payload.broad_location_taluka or intake_data.get("broad_location_taluka") or "").strip()
        taluka_missing = raw_taluka.lower() in ("", "unknown", "none", "null", "n/a", "not specified", "unspecified")
        taluka = "Unspecified" if taluka_missing else raw_taluka
        locality = (payload.broad_location_locality or intake_data.get("broad_location_locality") or "District Area").strip()

        # Child Step: Category lookup (enforce bribery/corruption mapping to sensitive master category, never D020)
        with tracer.step("category_lookup", run_type="tool", inputs={"category_id": category_id}) as cat_span:
            cat_obj = db.query(Category).filter(Category.category_id == category_id).first()
            if has_bribery_signal(f"{complaint_raw} {original_raw} {english_text}") and (
                not cat_obj or not bool(cat_obj.sensitive) or cat_obj.responsible_department_id == "D020"
            ):
                all_cats = [
                    {
                        "category_id": c.category_id,
                        "category": c.category,
                        "subcategory": c.subcategory,
                        "responsible_department_id": c.responsible_department_id,
                        "responsible_department": c.responsible_department,
                        "sensitive": c.sensitive,
                        "identity_hiding": c.identity_hiding,
                    }
                    for c in db.query(Category).all()
                ]
                corr_cat = resolve_corruption_category(all_cats)
                if corr_cat:
                    category_id = corr_cat["category_id"]
                    cat_obj = db.query(Category).filter(Category.category_id == category_id).first()

            category_name = cat_obj.category if cat_obj else "General"
            subcategory_name = cat_obj.subcategory if cat_obj else "General Grievance"
            default_dept_id = cat_obj.responsible_department_id if cat_obj else "D001"
            is_sensitive_cat = bool(cat_obj.sensitive) if cat_obj else False
            is_identity_hiding_cat = bool(cat_obj.identity_hiding) if cat_obj else False
            pre_sensitive = is_sensitive_cat or bool(payload.sensitive)
            pre_identity_hiding = is_identity_hiding_cat or bool(payload.identity_hiding)
            if pre_sensitive or pre_identity_hiding:
                pipeline_trace.mark_sensitive()
            cat_span.set_outputs({
                "category_id": category_id,
                "sensitive": pre_sensitive,
                "identity_hiding": pre_identity_hiding,
                "department_id": default_dept_id,
            })

        # Step 2: RAG Retrieval (stay in English) & Evidence Score
        _rag_t0 = time.perf_counter()
        similar_cases = rag_agent.retrieve_similar_cases(english_text, n_results=3, db=db)
        retrieved_case_ids = [c["grievance_id"] for c in similar_cases]
        with tracer.step("evidence_score", run_type="chain", inputs={"category_id": category_id, "num_cases": len(similar_cases)}) as ev_span:
            evidence_data = rag_agent.compute_evidence(similar_cases, category_id)
            ev_span.set_outputs({"verdict": evidence_data.get("verdict"), "score": evidence_data.get("score")})
        _stage_timings["rag_cluster_ms"] = round((time.perf_counter() - _rag_t0) * 1000.0, 2)

        # Sensitivity Safety Net (before priority & incident matching; only ADDS caution)
        _pol_t0 = time.perf_counter()
        with tracer.step("sensitivity_guard", run_type="chain", inputs={"category_id": category_id, "category_sensitive": is_sensitive_cat}) as guard_span:
            guard_res = assess_sensitivity(
                text=complaint_raw,
                category_sensitive=is_sensitive_cat,
                intake_sensitive=bool(intake_data.get("sensitive_flag") or payload.sensitive),
                intake_identity_hiding=bool(intake_data.get("identity_hiding_flag") or payload.identity_hiding),
                similar_cases=similar_cases
            )
            if guard_res.get("triggered"):
                pre_sensitive = True
                pre_identity_hiding = True
                pipeline_trace.mark_sensitive()
            guard_span.set_outputs({
                "category_id": category_id,
                "triggered": guard_res.get("triggered"),
                "signals": guard_res.get("signals"),
            })
        _stage_timings["policy_pii_ms"] = round((time.perf_counter() - _pol_t0) * 1000.0, 2)

        # Priority Scoring: explainable multi-factor priority (rule-based urgency for vague/nonsense text)
        cat_default_priority = cat_obj.default_priority if cat_obj else "MEDIUM"
        if evidence_data.get("verdict") in ("WEAK", "NO_PRECEDENT"):
            start_severity = "MEDIUM"
        else:
            start_severity = cat_default_priority or "MEDIUM"

        is_vague_text = is_vague_or_nonsense_text(complaint_raw, category_id=category_id, sensitive=pre_sensitive)
        effective_urgency = resolve_rule_based_urgency(
            complaint_text=complaint_raw,
            model_urgency=intake_data.get("urgency", "MEDIUM"),
            category_id=category_id,
            sensitive=pre_sensitive,
        )

        priority_res = priority_scorer.score(
            category_default_priority="MEDIUM" if is_vague_text else start_severity,
            urgency=effective_urgency,
            sensitive=pre_sensitive,
            complaint_text=complaint_raw if is_vague_text else english_text,
            duplicate_count=0
        )

        # Step 3: Incident Matching & Duplicate Clustering (stays in English; skipped if sensitive or taluka unspecified)
        auto_group_id = None
        suggested_group_id = None
        if pre_sensitive or pre_identity_hiding:
            match_res = {
                "decision": "NEW",
                "decision_type": "NEW_INCIDENT",
                "incident_group_id": None,
                "suggested_incident_id": None,
                "confidence": 0.0,
                "reason": "sensitive: never clustered"
            }
        elif taluka_missing:
            match_res = {
                "decision": "NEW",
                "decision_type": "NEW_INCIDENT",
                "incident_group_id": None,
                "suggested_incident_id": None,
                "confidence": 0.0,
                "reason": "taluka_missing: skipped clustering until taluka is specified"
            }
        else:
            match_res = rag_agent.match_grievance(
                new_complaint=english_text,
                taluka=taluka,
                db=db,
                category_id=category_id,
                normalized_text=intake_data.get("description")
            )
        if match_res.get("decision") == "MATCH":
            auto_group_id = match_res.get("incident_group_id") or incident_group_override
            suggested_group_id = None
        elif match_res.get("decision") == "REVIEW":
            auto_group_id = match_res.get("suggested_incident_id") or incident_group_override
            suggested_group_id = None
        elif incident_group_override:
            auto_group_id = incident_group_override
            suggested_group_id = None

        # Task 1: Repeat-complaint detection (Same citizen account/contact hash + duplicate match + original unresolved)
        # Sensitive tickets stay ungrouped, but the same citizen may still remind on their own ticket.
        repeat_orig = None
        matched_gid = match_res.get("matched_grievance_id") if match_res.get("decision") in ("MATCH", "REVIEW") else None
        if matched_gid and not (pre_sensitive or pre_identity_hiding):
            cand = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == matched_gid).first()
            if cand:
                if owner_user_id and cand.citizen_user_id:
                    same_owner = (cand.citizen_user_id == owner_user_id)
                else:
                    same_owner = bool(
                        (owner_user_id and cand.citizen_user_id == owner_user_id)
                        or (contact_hash and cand.citizen_contact_hash == contact_hash)
                    )
            else:
                same_owner = False
            if same_owner and cand.status not in ("Resolved", "Closed"):
                if (
                    category_id in ("C028", "C029")
                    or cand.category_id in ("C028", "C029")
                    or is_vague_or_nonsense_text(complaint_raw, category_id=category_id, sensitive=pre_sensitive)
                ):
                    raw_sim = rag_agent.pipeline.embedder.compute_similarity(
                        complaint_raw,
                        cand.original_complaint_text or cand.complaint_text or "",
                    )
                    if raw_sim >= 0.55:
                        repeat_orig = cand
                else:
                    repeat_orig = cand

        if not repeat_orig and (owner_user_id or contact_hash):
            if owner_user_id:
                own_query = db.query(LiveGrievance).filter(
                    LiveGrievance.citizen_user_id == owner_user_id,
                    LiveGrievance.status.notin_(["Resolved", "Closed"]),
                )
            else:
                own_query = db.query(LiveGrievance).filter(
                    LiveGrievance.citizen_contact_hash == contact_hash,
                    LiveGrievance.status.notin_(["Resolved", "Closed"]),
                )
            own_open = own_query.order_by(desc(LiveGrievance.submission_date)).all()
            if own_open:
                new_inc = rag_agent.pipeline.extract_incident(
                    text=english_text,
                    normalized_hint=intake_data.get("description"),
                    category_hint=category_id,
                )
                for cand in own_open:
                    if bool(cand.sensitive) != bool(pre_sensitive or pre_identity_hiding):
                        continue
                    cand_text = cand.original_complaint_text or cand.complaint_text or ""
                    cand_inc = rag_agent.pipeline.extract_incident(
                        text=cand_text,
                        normalized_hint=None,
                        category_hint=cand.category_id,
                    )
                    cat_ok, _prob_ok, _cscore = rag_agent.pipeline.validate_category_and_problem(new_inc, cand_inc)
                    if not cat_ok and cand.category_id != category_id:
                        continue
                    _lscore, _lm, loc_conflict, _lexp = rag_agent.pipeline.validate_location(new_inc, cand_inc)
                    if loc_conflict:
                        continue
                    if cand.sensitive or cand.identity_hiding or pre_sensitive or pre_identity_hiding:
                        # For sensitive tickets, only treat as a repeat if the actual complaint texts match closely,
                        # never via generic category boilerplate templates.
                        sim = rag_agent.pipeline.embedder.compute_similarity(
                            complaint_raw,
                            cand_text,
                        )
                        if sim >= 0.75:
                            repeat_orig = cand
                            break
                        continue
                    is_generic_bucket = (
                        category_id in ("C028", "C029")
                        or cand.category_id in ("C028", "C029")
                        or new_inc.problem_type == "General Civic Issue"
                        or cand_inc.problem_type == "General Civic Issue"
                        or is_vague_or_nonsense_text(complaint_raw, category_id=category_id, sensitive=pre_sensitive)
                    )
                    if is_generic_bucket:
                        sim = rag_agent.pipeline.embedder.compute_similarity(complaint_raw, cand_text)
                    else:
                        sim = rag_agent.pipeline.embedder.compute_similarity(
                            new_inc.normalized_text or english_text,
                            cand_inc.normalized_text or cand_text,
                        )
                    if sim >= 0.55 or (cand.incident_group_id and cand.incident_group_id == auto_group_id):
                        repeat_orig = cand
                        break

        if repeat_orig and bool(getattr(payload, "different_spot", False)):
            repeat_orig = None

        if repeat_orig:
            dmap = _load_department_name_map(db)
            if not _is_sla_passed(repeat_orig.sla_due_date):
                out_data = _serialize_grievance_out(db, repeat_orig, dept_name_map=dmap)
                out_data.update({
                    "repeat_detected": True,
                    "new_ticket_created": False,
                    "reminder_added": False,
                    "message": f"Already registered as {repeat_orig.grievance_id}, expected by {repeat_orig.sla_due_date}",
                })
                return JSONResponse(status_code=200, content=out_data)

            # SLA deadline HAS passed: max 1 reminder per 24h
            last_rem_dt = _parse_dt(repeat_orig.last_reminder_at)
            if last_rem_dt and (datetime.now() - last_rem_dt).total_seconds() < 24 * 3600:
                out_data = _serialize_grievance_out(db, repeat_orig, dept_name_map=dmap)
                out_data.update({
                    "repeat_detected": True,
                    "new_ticket_created": False,
                    "reminder_added": False,
                    "message": f"Already registered as {repeat_orig.grievance_id}; reminder cooldown active (max 1 reminder per 24h). Current stars: {repeat_orig.stars}/5",
                })
                return JSONResponse(status_code=200, content=out_data)

            repeat_orig.repeat_count = (repeat_orig.repeat_count or 0) + 1
            repeat_orig.stars = min(5, 1 + repeat_orig.repeat_count)
            repeat_orig.last_reminder_at = now_str

            safe_rem_text = (
                policy_agent.mask_pii(complaint_raw, citizen_name=eff_citizen_name, citizen_contact=eff_citizen_contact, locality=locality)["masked_text"]
                if (repeat_orig.sensitive or repeat_orig.identity_hiding)
                else complaint_raw
            )
            rem_row = Reminder(
                grievance_id=repeat_orig.grievance_id,
                citizen_contact_hash=contact_hash,
                complaint_text=safe_rem_text,
                detected_language=detected_lang,
                stars_after=repeat_orig.stars,
                created_at=now_str,
            )
            db.add(rem_row)

            escalation_notes = []
            if repeat_orig.stars == 3:
                old_p = repeat_orig.priority
                repeat_orig.priority = _bump_priority_one_level(old_p)
                escalation_notes.append(f"priority raised {old_p} -> {repeat_orig.priority}")
            if repeat_orig.stars >= 5:
                repeat_orig.sla_breach_risk = True
                escalation_notes.append("SLA breach flagged and supervisor notified")

            db.commit()
            db.refresh(repeat_orig)

            AuditLogger.log(
                db=db,
                actor="CITIZEN",
                grievance_id=repeat_orig.grievance_id,
                tool_action="REPEAT_REMINDER",
                policy_rule="SLA_REPEAT_STAR_ESCALATION",
                reasoning=(
                    f"Citizen sent repeat reminder after SLA ({repeat_orig.sla_due_date}). "
                    f"repeat_count={repeat_orig.repeat_count}, stars={repeat_orig.stars}/5. "
                    + ("; ".join(escalation_notes) if escalation_notes else "Standard reminder logged.")
                ),
                confidence=None,
            )

            if repeat_orig.stars >= 5:
                _notify_supervisor_five_stars(db, repeat_orig)

            out_data = _serialize_grievance_out(db, repeat_orig, dept_name_map=dmap)
            out_data.update({
                "repeat_detected": True,
                "new_ticket_created": False,
                "reminder_added": True,
                "message": f"Reminder logged on {repeat_orig.grievance_id} (Stars: {repeat_orig.stars}/5)",
            })
            return JSONResponse(status_code=200, content=out_data)

        # Step 4: Policy Gate Enforcement (cross-script name aliases from both original & English translation)
        cross_script_name_aliases = extract_self_intro_names(original_raw, complaint_raw, english_text)
        if isinstance(current_user, AuthPrincipal) and current_user.name:
            cross_script_name_aliases.append(current_user.name)

        policy_res = policy_agent.evaluate(
            category_id=category_id,
            ai_confidence=confidence,
            complaint_text=english_text,
            citizen_name=eff_citizen_name,
            citizen_contact=eff_citizen_contact,
            db=db,
            evidence=evidence_data,
            guard_triggered=guard_res.get("triggered"),
            guard_signals=guard_res.get("signals"),
            force_identity_hiding=pre_identity_hiding,
            locality=locality,
            extra_names=cross_script_name_aliases,
        )

        policy_status = policy_res["policy_gate_status"]
        policy_reason = policy_res["policy_gate_reason"]

        # E1 Active Policy / Local Rule / Fields Evaluation
        active_snapshot = build_snapshot_from_db(db)
        raw_answers_in = getattr(payload, "answers_json", None)
        ev_policy = evaluate_case_under_policy(
            active_snapshot,
            category_id=category_id,
            taluka=taluka,
            submission_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            answers_json=raw_answers_in,
            extra_sensitive=bool(policy_res["sensitive"] or pre_sensitive),
            extra_identity_hiding=bool(policy_res["identity_hiding"] or pre_identity_hiding),
            ai_confidence=confidence,
            guard_triggered=bool(guard_res.get("triggered")),
            guard_signals=guard_res.get("signals"),
            evidence_verdict=evidence_data.get("verdict"),
        )
        if ev_policy.get("local_rule_applied"):
            dept_id = ev_policy["effective_department_id"]
            sla_days = ev_policy["sla_days"]
            if ev_policy["human_review_required"] and policy_status != "HUMAN_REVIEW_REQUIRED":
                policy_status = "HUMAN_REVIEW_REQUIRED"
                policy_reason = ev_policy["policy_gate_reason"]
        else:
            dept_id = policy_res["department_id"] or default_dept_id
            sla_days = policy_res["sla_days"]

        if taluka_missing:
            policy_status = "HUMAN_REVIEW_REQUIRED"
            taluka_prompt = "Taluka was not specified; please ask the citizen which taluka this complaint belongs to instead of defaulting to Nanded."
            policy_reason = f"{policy_reason} | {taluka_prompt}" if policy_reason else taluka_prompt
        sensitive = policy_res["sensitive"] or pre_sensitive or ev_policy["sensitive"]
        identity_hiding = policy_res["identity_hiding"] or pre_identity_hiding or ev_policy["identity_hiding"]
        if sensitive or identity_hiding:
            pipeline_trace.mark_sensitive()
        pipeline_trace.add_metadata({
            "policy_rule": policy_status,
            "confidence": confidence,
        })

        # Mask original_text identically to English text when sensitive/identity_hiding
        if sensitive or identity_hiding:
            orig_pii = policy_agent.mask_pii(
                original_raw,
                citizen_name=eff_citizen_name,
                citizen_contact=eff_citizen_contact,
                locality=locality,
                extra_names=cross_script_name_aliases,
            )
            masked_original_text = orig_pii["masked_text"]
        else:
            masked_original_text = original_raw

        # If policy evaluation confirmed sensitive/identity_hiding, ensure cluster links are cleared
        if sensitive or identity_hiding:
            auto_group_id = None
            suggested_group_id = None
            if not pre_sensitive:
                effective_urgency_sens = resolve_rule_based_urgency(
                    complaint_text=complaint_raw,
                    model_urgency=intake_data.get("urgency", "MEDIUM"),
                    category_id=category_id,
                    sensitive=True,
                )
                priority_res = priority_scorer.score(
                    category_default_priority=start_severity,
                    urgency=effective_urgency_sens,
                    sensitive=True,
                    complaint_text=english_text,
                    duplicate_count=0
                )

        # Step 5: SLA Prediction with empirical fallback + STRONG-evidence early alarm
        _sla_t0 = time.perf_counter()
        with tracer.step("sla_prediction", run_type="chain", inputs={"category_id": category_id, "sla_days": sla_days}) as sla_span:
            delay_pred = sla_predictor.predict_delay(category_id, sla_days, db, taluka=taluka, department_id=dept_id)
            eff_pred_risk = delay_pred.get("risk") if evidence_data.get("verdict") == "STRONG" else None
            is_protected_ticket = bool(sensitive or identity_hiding)
            sla_calc = sla_predictor.calculate_sla(
                submission_date_str=now_str,
                sla_days=sla_days,
                category_id=category_id,
                taluka=taluka,
                department_id=dept_id,
                sensitive=is_protected_ticket,
                predicted_risk=eff_pred_risk
            )
            sla_span.set_outputs({"sla_alert_tier": sla_calc.get("alert_tier"), "sla_days": sla_days})
        _stage_timings["sla_premortem_ms"] = round((time.perf_counter() - _sla_t0) * 1000.0, 2)

        # Phase 4: Pre-Mortem Explanation Engine for Orange/Red/Overdue at ticket creation
        pm_explanation = None
        pm_actor = None
        pm_risk = None
        pm_sample_size = None
        pm_breach_count = None
        pm_days_elapsed = None

        if sla_calc["alert_tier"] in ("ORANGE", "RED", "OVERDUE"):
            pm_res = sla_predictor.generate_premortem_explanation(
                risk=sla_calc["risk"],
                sample_size=sla_calc["sample_size"],
                breach_count=sla_calc["breach_count"],
                fallback_level=sla_calc["fallback_level_used"],
                days_elapsed=sla_calc.get("days_elapsed", 0.0),
                sla_days=sla_days,
                tier=sla_calc["alert_tier"],
                category=None if is_protected_ticket else category_name,
                category_id=None if is_protected_ticket else category_id,
                taluka=None if is_protected_ticket else taluka,
                department_id=dept_id,
                grievance_id=new_id,
                db=db,
                sensitive=is_protected_ticket,
                allow_llm=False,
            )
            pm_explanation = pm_res.get("premortem_explanation")
            pm_actor = pm_res.get("premortem_actor")
            pm_risk = round(sla_calc["risk"], 4)
            pm_sample_size = sla_calc["sample_size"]
            pm_breach_count = sla_calc["breach_count"]
            pm_days_elapsed = round(sla_calc.get("days_elapsed", 0.0), 2)

        # Step 6: Initial Status determination (Auto-Resolved + Confirmation Loop)
        initial_status = "In Progress"
        resolution_text = None
        ai_auto_closed = False
        resolution_actor = "NOT_RESOLVED"
        awaiting_conf_since = None

        is_guard_or_sensitive = bool(sensitive or identity_hiding or guard_res.get("triggered"))
        is_d020_fallback = (dept_id == "D020") or (category_id in ("C028", "C029"))
        is_weak_evidence = evidence_data.get("verdict") != "STRONG"
        allow_auto_res = (
            (bool(cat_obj.auto_resolution_allowed) if cat_obj else False)
            and not is_d020_fallback
            and category_id not in ("C001", "C002", "C003", "C004", "C005")
        )

        if (
            not is_guard_or_sensitive
            and not is_d020_fallback
            and not is_weak_evidence
            and allow_auto_res
            and policy_status == "AUTO_ROUTED"
            and evidence_data.get("verdict") == "STRONG"
            and confidence >= 0.85
        ):
            # Real-world rule: AI never marks a new physical complaint as resolved.
            # Route to the assigned department officer who updates status after actual work.
            initial_status = "In Progress"
            ai_auto_closed = False
            resolution_actor = "HUMAN_OFFICER_QUEUED"
        elif policy_status == "AUTO_RESOLVED" and not is_d020_fallback and not is_weak_evidence and not is_guard_or_sensitive:
            initial_status = "In Progress"
            ai_auto_closed = False
            resolution_actor = "HUMAN_OFFICER_QUEUED"
        elif policy_status == "AUTO_ROUTED":
            initial_status = "In Progress"
            resolution_actor = "AI_SYSTEM"
        else:
            initial_status = "Pending Review"
            resolution_actor = "HUMAN_OFFICER_QUEUED"

        # Privacy enforcement: if sensitive or identity_hiding, drop GPS coordinates and strip EXIF from uploaded evidence
        from storage import store_photo_url
        is_protected_case = bool(sensitive or identity_hiding)
        final_photo_url = store_photo_url(
            payload.photo_url,
            grievance_id=new_id,
            sensitive=is_protected_case,
            strip_exif=is_protected_case,
            scope="citizen",
        )
        if is_protected_case:
            final_gps_lat = None
            final_gps_lon = None
            final_gps_addr = None
        else:
            final_gps_lat = payload.gps_latitude
            final_gps_lon = payload.gps_longitude
            final_gps_addr = payload.gps_address

        # Save to LiveGrievance
        live_ticket = LiveGrievance(
            grievance_id=new_id,
            complaint_text=policy_res["masked_text"],
            category_id=category_id,
            category=category_name,
            subcategory=subcategory_name,
            department_id=dept_id,
            district=district,
            broad_location_taluka=taluka,
            broad_location_locality=locality,
            photo_url=final_photo_url,
            gps_latitude=final_gps_lat,
            gps_longitude=final_gps_lon,
            gps_address=final_gps_addr,
            vote_count=0,
            submission_date=now_str,
            resolution_date=now_str if initial_status == "Resolved" else None,
            status=initial_status,
            resolution_text=resolution_text,
            citizen_feedback="Not yet provided",
            priority=priority_res["label"],
            sla_days=sla_days,
            sensitive=sensitive,
            identity_hiding=identity_hiding,
            resolution_actor=resolution_actor,
            ai_auto_closed=ai_auto_closed,
            data_origin=data_origin,
            citizen_name=policy_res["masked_name"],
            citizen_contact=policy_res["masked_contact"],
            citizen_user_id=owner_user_id,
            citizen_contact_hash=contact_hash,
            repeat_count=0,
            stars=1,
            last_reminder_at=None,
            original_language=detected_lang,
            original_complaint_text=masked_original_text,
            original_text=masked_original_text,
            detected_language=detected_lang,
            awaiting_confirmation_since=awaiting_conf_since,
            ai_summary=(
                f"Confidential {category_name} ({subcategory_name}) grievance held for mandatory human review."
                if (sensitive or identity_hiding)
                else (english_description_override or intake_data.get("description") or english_text)[:250]
            ),
            sentiment="Neutral" if not sensitive else "High Concern",
            ai_confidence=confidence,
            policy_gate_status=policy_status,
            policy_gate_reason=policy_reason,
            retrieved_case_ids=json.dumps(retrieved_case_ids),
            incident_group_id=auto_group_id,
            suggested_incident_id=suggested_group_id,
            sla_due_date=sla_calc["sla_due_date"],
            original_sla_due_date=sla_calc["sla_due_date"],
            sla_breach_risk=sla_calc["sla_breach_risk"],
            sla_risk_score=sla_calc["risk"],
            sla_alert_tier=sla_calc["alert_tier"],
            sla_last_alerted_tier=None,
            sla_fallback_level=sla_calc["fallback_level_used"],
            sla_sample_size=sla_calc["sample_size"],
            sla_breach_count=sla_calc["breach_count"],
            elapsed_ratio=sla_calc["elapsed_ratio"],
            is_overdue=sla_calc["is_already_breached"],
            sla_premortem_explanation=pm_explanation,
            sla_premortem_actor=pm_actor,
            sla_premortem_risk=pm_risk,
            sla_premortem_sample_size=pm_sample_size,
            sla_premortem_breach_count=pm_breach_count,
            sla_premortem_days_elapsed=pm_days_elapsed,
            dispute_count=0,
            dispute_reason=None,
            spam_flagged=False,
            spam_reason=None,
            spam_rules=json.dumps(spam_res["rules_fired"]) if spam_res.get("rules_fired") else None,
            abusive_language_flag=bool(spam_res.get("abusive_flag")),
            sms_whatsapp_opt_in=bool(getattr(payload, "sms_whatsapp_opt_in", True)),
            policy_version=ev_policy["policy_version"],
            required_fields=ev_policy["required_fields_spec"] or None,
            answers_json=(
                raw_answers_in
                if isinstance(raw_answers_in, str)
                else (json.dumps(raw_answers_in, ensure_ascii=False) if isinstance(raw_answers_in, dict) else None)
            ),
            missing_invalid_fields=json.dumps(ev_policy["missing_or_invalid"], ensure_ascii=False),
            evidence_mode=ev_policy["evidence_mode"],
            escalation_hours=ev_policy["escalation_hours"],
            local_rule_applied=bool(ev_policy["local_rule_applied"]),
        )

        routed_officer, routing_rule, routing_reason = (None, "AUTO_CLOSED", "")
        if not ai_auto_closed:
            routed_officer, routing_rule, routing_reason = select_officer_for_ticket(
                db, dept_id, incident_group_id=auto_group_id
            )
            if routed_officer:
                live_ticket.assigned_officer_id = routed_officer.user_id
                live_ticket.assigned_officer_name = routed_officer.name

        for _ins_attempt in range(3):
            try:
                live_ticket.grievance_id = new_id
                db.add(live_ticket)
                db.commit()
                db.refresh(live_ticket)
                new_id = live_ticket.grievance_id
                break
            except IntegrityError:
                db.rollback()
                new_id = allocate_next_grievance_id()
        else:
            raise HTTPException(status_code=503, detail="Database busy allocating grievance ID. Please retry.")

        if routed_officer:
            AuditLogger.log(
                db=db,
                actor="AI_SYSTEM",
                grievance_id=new_id,
                tool_action="AUTO_ROUTE_OFFICER",
                policy_rule=routing_rule,
                reasoning=routing_reason,
                confidence=1.0,
            )

        # Step 7: Audit Logs (Every agent step logged honestly: rule-based steps get engine tags; LLM only when Gemini succeeded)
        from llm_gateway import FALLBACK_MODEL_TAG
        intake_model = intake_data.get("_model_used") or FALLBACK_MODEL_TAG
        if intake_data.get("_fallback_reason"):
            get_llm_gateway().record_fallback_audit(
                db=db,
                grievance_id=new_id,
                tool_action="INTAKE_LLM_FALLBACK",
                reason=str(intake_data["_fallback_reason"]),
            )
        AuditLogger.log(
            db=db,
            actor="AI_SYSTEM",
            grievance_id=new_id,
            tool_action="INTAKE_CLASSIFICATION",
            policy_rule="DYNAMIC_CATEGORY_MAPPING",
            reasoning=f"Classified into category {category_id} ({category_name}). Confidence: {confidence}.",
            confidence=round(float(confidence), 4) if confidence is not None else None,
            risk_score=round(float(confidence), 4) if confidence is not None else None,
            model=intake_model,
        )

        if spam_res.get("abusive_flag"):
            AuditLogger.log(
                db=db,
                actor="AI_SYSTEM",
                grievance_id=new_id,
                tool_action="ABUSE_LANGUAGE_FLAG",
                policy_rule="SPAM_RULE_6_OFFICER_ABUSE_FLAG_ONLY",
                reasoning=f"Abusive language aimed at officers detected ({spam_res.get('abusive_terms')}); flagged without blocking complaint.",
                confidence=None,
                model="spam-guard-v1",
            )

        AuditLogger.log(
            db=db,
            actor="AI_SYSTEM",
            grievance_id=new_id,
            tool_action="RAG_EVIDENCE_RETRIEVAL",
            policy_rule="RETRIEVE_TOP_3_SIMILAR_CASES",
            reasoning=(
                f"Retrieved {len(retrieved_case_ids)} historical cases: {retrieved_case_ids}. "
                f"Evidence: {evidence_data['verdict']} (score: {evidence_data['score']}, "
                f"agree: {evidence_data['agree_count']}/{len(similar_cases)}, failed: {evidence_data['failed_count']}, "
                f"median_days: {evidence_data['median_days']}). Reasons: {'; '.join(evidence_data['reasons'])}"
            ),
            confidence=round(float(evidence_data["score"]), 4),
            risk_score=round(float(evidence_data["score"]), 4),
            sample_size=len(retrieved_case_ids),
            model="evidence-scorer-v1",
        )

        AuditLogger.log(
            db=db,
            actor="AI_SYSTEM",
            grievance_id=new_id,
            tool_action="POLICY_GATE_CHECK",
            policy_rule="SENSITIVE_IDENTITY_SAFETY_GATE",
            reasoning=f"Policy decision: {policy_status}. Reason: {policy_reason}. Sensitive: {sensitive}, Identity Hiding: {identity_hiding}.",
            confidence=round(float(confidence), 4) if confidence is not None else None,
            model="policy-gate-v1",
        )

        if guard_res.get("by_precedent") or guard_res.get("by_keywords") or guard_res.get("triggered"):
            AuditLogger.log(
                db=db,
                actor="AI_SYSTEM",
                grievance_id=new_id,
                tool_action="SENSITIVITY_GUARD",
                policy_rule="SENSITIVITY_SAFETY_NET",
                reasoning=f"Sensitivity safety net triggered. Signals: {guard_res.get('signals', [])}. Matched terms: {guard_res.get('matched_terms', [])}.",
                confidence=None,
                risk_score=1.0 if guard_res.get("triggered") else 0.0,
                model="sensitivity-guard-v1",
            )

        AuditLogger.log(
            db=db,
            actor="AI_SYSTEM",
            grievance_id=new_id,
            tool_action="SLA_PREDICTION",
            policy_rule="HISTORICAL_SLA_BREACH_PREDICTION",
            reasoning=f"SLA Due: {sla_calc['sla_due_date']} ({sla_days} days). Breach Risk: {sla_calc['sla_breach_risk']}. {delay_pred['reason']}",
            confidence=None,
            risk_score=round(float(sla_calc["risk"]), 4),
            sample_size=sla_calc.get("sample_size"),
            model="sla-empirical-v1",
        )

        AuditLogger.log(
            db=db,
            actor="AI_SYSTEM",
            grievance_id=new_id,
            tool_action="PRIORITY_SCORE",
            policy_rule="EXPLAINABLE_MULTI_FACTOR_PRIORITY",
            reasoning=f"Priority {priority_res['label']} (score: {priority_res['score']}). Parts: {priority_res['parts']}. Reasons: {'; '.join(priority_res['reasons'])}",
            confidence=round(float(priority_res["score"]), 4),
            risk_score=round(float(priority_res["score"]), 4),
            model="priority-scorer-v1",
        )

        if not (sensitive or identity_hiding) and match_res.get("decision") in ("MATCH", "REVIEW"):
            target_group = auto_group_id or suggested_group_id
            m_conf = round(float(match_res["confidence"]), 4)
            AuditLogger.log(
                db=db,
                actor="AI_SYSTEM",
                grievance_id=new_id,
                tool_action="INCIDENT_CLUSTER_EVALUATION",
                policy_rule="MULTILINGUAL_MULTI_STAGE_INCIDENT_MATCH",
                reasoning=f"Incident decision: {match_res['decision_type']} for group {target_group} (confidence: {match_res['confidence']}). {match_res.get('reason', '')}",
                confidence=m_conf,
                risk_score=m_conf,
                model="incident-matcher-v1",
            )

        # Step 8: Enqueue background Pre-Mortem enrichment + Autonomous Action Execution
        if sla_calc["alert_tier"] in ("ORANGE", "RED", "OVERDUE"):
            try:
                from notifications import enqueue_background_job
                enqueue_background_job(db, job_type="PREMORTEM", grievance_id=new_id)
            except Exception as _pm_q_err:
                print(f"[PreMortemQueue] Note for {new_id}: {_pm_q_err}")

        _wh_t0 = time.perf_counter()
        try:
            from agents.action_agent import ActionAgent
            action_agent = ActionAgent()
            if live_ticket.resolution_text and detected_lang in ("mr", "hi"):
                live_ticket.resolution_text = action_agent.localize_message(
                    live_ticket.resolution_text, detected_lang, allow_llm=False
                )
                db.commit()
            action_agent.execute_for_grievance(
                db=db,
                grievance_id=new_id,
                language=detected_lang,
                allow_llm=False,
            )
            try:
                dept_obj_no_off = db.query(Department).filter(Department.department_id == live_ticket.department_id).first()
                action_agent.handle_no_active_officer_on_creation(
                    db=db,
                    ticket=live_ticket,
                    dept_obj=dept_obj_no_off,
                    language=detected_lang,
                )
            except Exception as no_off_err:
                try:
                    db.rollback()
                except Exception:
                    pass
                print(f"[ActionAgent] No-officer check non-fatal note for {new_id}: {no_off_err}")
        except Exception as e:
            print(f"[ActionAgent] Execution note for {new_id}: {e}")
        _stage_timings["webhook_alerts_ms"] = round((time.perf_counter() - _wh_t0) * 1000.0, 2)

        # Initial Complaint Lifecycle History (refresh status/dept after ActionAgent executes)
        db.refresh(live_ticket)
        if live_ticket.status in ("Resolved", "Closed", "AUTO_RESOLVED"):
            rag_agent.index_resolved_ticket(live_ticket, db=db)
        try:
            is_protected = bool(sensitive or identity_hiding)
            t1 = ComplaintStatusHistory(
                grievance_id=new_id,
                previous_status=None,
                new_status="Submitted",
                stage_name="Complaint Registered",
                description=(
                    f"Confidential {category_name} grievance registered."
                    if is_protected
                    else f"Grievance lodged for {category_name} in {taluka}."
                ),
                remarks=f"Priority: {live_ticket.priority}.",
                updated_by="[ANONYMOUS_CITIZEN]" if is_protected else (live_ticket.citizen_name or "Citizen"),
                updated_by_role="CITIZEN",
                department_id=live_ticket.department_id,
                timestamp=now_str,
                is_public=True
            )
            db.add(t1)

            t2 = ComplaintStatusHistory(
                grievance_id=new_id,
                previous_status="Submitted",
                new_status=live_ticket.status,
                stage_name=(
                    "Auto-Resolution Proposed"
                    if live_ticket.status == "Resolved - awaiting citizen confirmation"
                    else "Department Triage & Allocation"
                    if live_ticket.status == "Assigned"
                    else "Triage & Review"
                ),
                description=(
                    f"Confidential case queued in Department {live_ticket.department_id} for human officer review."
                    if is_protected
                    else f"Assigned to Department {live_ticket.department_id} for field redressal."
                ),
                remarks=f"Policy gate decision: {policy_status}. Target SLA: {sla_calc['sla_due_date']}.",
                updated_by="AI Governance Engine",
                updated_by_role="AI_SYSTEM",
                department_id=live_ticket.department_id,
                timestamp=now_str,
                is_public=True
            )
            db.add(t2)
            db.commit()
        except Exception as e:
            print(f"[Main] Lifecycle history creation notice: {e}")

        try:
            from agents.action_agent import ActionAgent as _InfoActionAgent
            _create_auto_info_requests(
                db=db,
                ticket=live_ticket,
                intake_data=intake_data,
                action_agent=_InfoActionAgent(),
            )
            sync_case_field_answers_and_followups(
                db,
                live_ticket,
                eval_res=ev_policy,
                updated_by="CITIZEN",
                now_str=now_str,
                emit_info_requests=True,
            )
            db.commit()
            db.refresh(live_ticket)
        except Exception as info_err:
            print(f"[InfoRequest] Auto-request note for {new_id}: {info_err}")

        _attach_open_info_request_counts(db, [live_ticket])
        _attach_other_reporters_counts(db, [live_ticket], current_user)
        _attach_department_names(db, [live_ticket])

        pipeline_trace.set_outputs(
            {
                "grievance_id": new_id,
                "category_id": category_id,
                "sensitive": sensitive,
                "identity_hiding": identity_hiding,
                "ai_confidence": confidence,
                "policy_gate_status": policy_status,
                "decision": policy_status,
                "status": live_ticket.status,
            },
            metadata={
                "model": get_gemini_model(),
                "confidence": confidence,
                "policy_rule": policy_status,
            },
        )
        # E3: Auto-create linked tasks inside shared pipeline (covers Form, Chatbot, and Offline SMS)
        try:
            from linked_tasks import auto_create_linked_tasks
            auto_create_linked_tasks(
                db,
                new_id,
                f"{complaint_raw or ''} {english_text or ''} {original_text_override or ''}",
                primary_dept=live_ticket.department_id or "D002",
            )
        except Exception as _e3_err:
            print(f"[E3] auto_create_linked_tasks error for {new_id}: {_e3_err}")
        _stage_timings["total_ms"] = round((time.perf_counter() - _pipeline_t0) * 1000.0, 2)
        live_ticket.pipeline_timings = _stage_timings
        return live_ticket
    finally:
        trace_stack.close()

@app.patch("/api/grievances/{grievance_id}/assign", response_model=GrievanceOut)
def assign_grievance(
    grievance_id: str,
    payload: AssignRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin", "supervisor"))
):
    """Officer/Admin/Supervisor reassigns a grievance to a new department/assignee."""
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Live grievance not found")
    if isinstance(current_user, AuthPrincipal) and current_user.role == "officer":
        if not current_user.department_id or ticket.department_id != current_user.department_id:
            raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another department.")

    old_dept = ticket.department_id
    old_officer_id = getattr(ticket, "assigned_officer_id", None)
    old_officer_name = getattr(ticket, "assigned_officer_name", None)
    prev_st = ticket.status
    if payload.department_id:
        ticket.department_id = payload.department_id
    ticket.status = "Assigned"
    ticket.reassignment_count = int(getattr(ticket, "reassignment_count", 0) or 0) + 1

    routing_rule = "MANUAL_ASSIGNEE"
    routing_reason = ""
    if payload.assignee and payload.assignee.strip():
        ticket.resolution_actor = f"OFFICER_ASSIGNED:{payload.assignee.strip()}"
        ticket.assigned_officer_name = payload.assignee.strip()
        if ticket.department_id != old_dept:
            ticket.assigned_officer_id = None
        routing_reason = f"Explicit assignee set to {payload.assignee.strip()}."
        if ticket.status_note and "No officer is currently assigned" in ticket.status_note:
            ticket.status_note = None
    else:
        exclude_uid = (
            current_user.user_id
            if current_user.role == "officer" and ticket.department_id == old_dept
            else None
        )
        routed_off, routing_rule, routing_reason = select_officer_for_ticket(
            db,
            ticket.department_id,
            incident_group_id=ticket.incident_group_id,
            exclude_officer_id=exclude_uid,
        )
        if routed_off:
            ticket.assigned_officer_id = routed_off.user_id
            ticket.assigned_officer_name = routed_off.name
            if ticket.status_note and "No officer is currently assigned" in ticket.status_note:
                ticket.status_note = None
        else:
            ticket.assigned_officer_id = None
            ticket.assigned_officer_name = None

    # Fix 3: Recalculate SLA risk under the newly assigned department
    is_sensitive = bool(ticket.sensitive or ticket.identity_hiding)
    sla_calc = sla_predictor.calculate_sla(
        submission_date_str=ticket.submission_date,
        sla_days=ticket.sla_days,
        category_id=ticket.category_id,
        taluka=ticket.broad_location_taluka,
        department_id=ticket.department_id,
        sensitive=is_sensitive
    )
    new_tier = "OVERDUE" if sla_calc["is_already_breached"] else sla_calc["alert_tier"]
    new_sev = sla_predictor.TIER_SEVERITY.get(new_tier, 0)
    last_alerted = ticket.sla_last_alerted_tier or "GREEN"
    last_sev = sla_predictor.TIER_SEVERITY.get(last_alerted, 0)

    # If tier dropped upon reassignment, reset sla_last_alerted_tier so future worsening alerts again
    if new_sev < last_sev:
        ticket.sla_last_alerted_tier = new_tier

    ticket.sla_risk_score = sla_calc["risk"]
    ticket.sla_alert_tier = sla_calc["alert_tier"]
    ticket.sla_breach_risk = sla_calc["sla_breach_risk"]
    ticket.sla_fallback_level = sla_calc["fallback_level_used"]
    ticket.sla_sample_size = sla_calc["sample_size"]
    ticket.sla_breach_count = sla_calc["breach_count"]
    ticket.elapsed_ratio = sla_calc["elapsed_ratio"]
    ticket.is_overdue = sla_calc["is_already_breached"]

    if new_tier in ("GREEN", "YELLOW") and not sla_calc["is_already_breached"]:
        ticket.sla_premortem_explanation = None
        ticket.sla_premortem_actor = None
        ticket.sla_premortem_risk = None
        ticket.sla_premortem_sample_size = None
        ticket.sla_premortem_breach_count = None
        ticket.sla_premortem_days_elapsed = None

    db.commit()
    db.refresh(ticket)

    # Record in Timeline Lifecycle History
    try:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ev = ComplaintStatusHistory(
            grievance_id=grievance_id,
            previous_status=prev_st,
            new_status="Assigned",
            stage_name="Department Reassigned" if old_dept != ticket.department_id else "Officer Reassigned",
            description=(
                f"Reassigned from {old_dept} ({old_officer_name or 'Unassigned'}) "
                f"to {ticket.department_id} ({ticket.assigned_officer_name or 'Department Queue'}) "
                f"[Transfer #{ticket.reassignment_count}]."
            ),
            remarks=payload.officer_notes or "Reassigned by duty officer during administrative review.",
            updated_by=current_user.name,
            updated_by_role=current_user.role.upper(),
            department_id=ticket.department_id,
            timestamp=now_str,
            is_public=True
        )
        db.add(ev)
        db.commit()
    except Exception as e:
        print(f"[Main] Reassign timeline notice: {e}")

    is_officer_transfer = current_user.role == "officer"
    AuditLogger.log(
        db=db,
        actor="HUMAN_OFFICER" if is_officer_transfer else current_user.role.upper(),
        grievance_id=grievance_id,
        tool_action="OFFICER_REASSIGNED_CASE" if is_officer_transfer else "REASSIGN_DEPARTMENT",
        policy_rule="OFFICER_WORKLOAD_TRANSFER_AUDIT" if is_officer_transfer else routing_rule,
        reasoning=(
            f"{current_user.role.title()} {current_user.name} ({current_user.username}) reassigned case "
            f"(transfer #{ticket.reassignment_count}) from {old_dept}/{old_officer_name or 'Unassigned'} "
            f"to {ticket.department_id}/{ticket.assigned_officer_name or 'Unassigned'}. "
            f"Routing: {routing_rule} ({routing_reason}). SLA Tier: {ticket.sla_alert_tier}. "
            f"Note: {payload.officer_notes or 'None'}."
        ),
        confidence=1.0
    )

    try:
        from agents.action_agent import ActionAgent
        act_agent = ActionAgent()
        act_agent.ensure_tables()
        dept_obj = db.query(Department).filter(Department.department_id == ticket.department_id).first()
        cat_obj = db.query(Category).filter(Category.category_id == ticket.category_id).first()
        assignee_name = (
            (cat_obj.default_assignee if cat_obj and cat_obj.default_assignee else None)
            or (f"{dept_obj.department_name} - Duty Officer" if dept_obj else "Department Duty Officer")
        )
        eff_lang = (getattr(ticket, "detected_language", None) or getattr(ticket, "original_language", None) or "en").strip().lower()
        act_agent.send_status_notifications(
            db=db,
            ticket=ticket,
            dept_obj=dept_obj,
            assignee=assignee_name,
            event_type="DEPARTMENT_REASSIGNED",
            language=eff_lang,
            allow_llm=False,
        )
    except Exception as notif_err:
        print(f"[Main] Reassignment notification note: {notif_err}")

    return _serialize_grievance_out(db, ticket)

@app.patch("/api/grievances/{grievance_id}/status", response_model=GrievanceOut)
def update_status(
    grievance_id: str,
    payload: StatusUpdateRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "field_worker", "admin", "supervisor", "senior"))
):
    """
    Updates status with strict role and ownership enforcement.
    """
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Live grievance not found")

    if current_user.role == "citizen":
        ch = hash_contact(current_user.phone)
        owns = (ticket.citizen_user_id == current_user.user_id) or (ch and ticket.citizen_contact_hash == ch)
        if not owns:
            raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another citizen.")
        allowed_citizen_statuses = {"resolved", "confirmed", "confirm", "closed", "reopened", "disputed", "not fixed", "not_fixed"}
        if payload.status.lower() not in allowed_citizen_statuses and not payload.dispute_reason:
            raise HTTPException(status_code=403, detail="Citizens may only confirm resolution or mark a ticket Not fixed / Disputed.")
        actor = "CITIZEN"
    else:
        if isinstance(current_user, AuthPrincipal):
            ensure_ticket_access(current_user, ticket, write=True)
        actor = "HUMAN_OFFICER"

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    prev_st = ticket.status

    # E3: Inter-department auto-handoff + linked-task close gate
    if (payload.status or "").strip().lower() in {"resolved", "closed", "fixed", "confirmed", "confirm", "proposed resolved", "resolved - awaiting citizen confirmation"}:
        from linked_tasks import (
            can_close_grievance,
            complete_stage_and_handoff,
            get_chain_of_custody,
        )
        chain = get_chain_of_custody(db, grievance_id)
        if actor == "HUMAN_OFFICER" and chain.get("is_inter_dept") and chain.get("current_active_stage"):
            active_st = chain["current_active_stage"]
            actor_dept = getattr(current_user, "department_id", None) if isinstance(current_user, AuthPrincipal) else ticket.department_id
            if (
                actor_dept == active_st["owner_dept"]
                or (isinstance(current_user, AuthPrincipal) and current_user.role in ("admin", "supervisor") and (not actor_dept or actor_dept == "ALL"))
            ):
                handoff_res = complete_stage_and_handoff(
                    db,
                    task_id=active_st["id"],
                    actor_user_id=getattr(current_user, "user_id", None) if isinstance(current_user, AuthPrincipal) else None,
                    actor_name=(getattr(current_user, "name", None) or getattr(current_user, "username", None) or "Duty Officer") if isinstance(current_user, AuthPrincipal) else "Duty Officer",
                    actor_dept=actor_dept,
                    note=(getattr(payload, "resolution_text", None) or "").strip(),
                    photo_url=getattr(payload, "after_fix_photo_url", None) or getattr(payload, "supporting_photo_url", None),
                )
                db.refresh(ticket)
                _attach_open_info_request_counts(db, [ticket])
                _attach_department_names(db, [ticket])
                return ticket
        ok_close, blocking_ids = can_close_grievance(db, grievance_id)
        if not ok_close:
            ticket.status = "In Progress"
            ticket.resolution_text = payload.resolution_text or f"Department {getattr(current_user, 'department_id', '')} completed its part. Waiting on remaining task(s) {blocking_ids}."
            db.commit()
            db.refresh(ticket)
            return ticket

    # E4: Verify any uploaded after-fix photo; enforce mandatory upload when policy sets evidence_mode='before_after'
    is_resolving = (payload.status or "").strip().lower() in {"resolved", "closed", "fixed", "confirmed", "confirm", "proposed resolved", "resolved - awaiting citizen confirmation"}
    if actor == "HUMAN_OFFICER" and is_resolving:
        from photo_evidence import requires_photo_proof, verify_and_record_photo
        is_before_after_policy = (str(getattr(ticket, "evidence_mode", "") or "").strip().lower() == "before_after")
        needs_photo = is_before_after_policy and requires_photo_proof(ticket)
        photo_data = getattr(payload, "after_fix_photo_url", None) or getattr(payload, "supporting_photo_url", None)
        if needs_photo and not photo_data:
            raise HTTPException(
                status_code=400,
                detail="After-fix photo proof (before_after) is required before marking this complaint as resolved.",
            )
        if photo_data:
            pe_res = verify_and_record_photo(
                db,
                grievance_id=grievance_id,
                image_b64=photo_data,
                role="after",
                expected_lat=getattr(ticket, "gps_latitude", None),
                expected_lon=getattr(ticket, "gps_longitude", None),
                submitted_at=getattr(ticket, "submission_date", None),
            )
            if pe_res.get("verdict") == "SUSPICIOUS":
                from photo_evidence import record_officer_photo_warning
                w = record_officer_photo_warning(db, getattr(current_user, "user_id", "unknown"), grievance_id, "SUSPICIOUS", pe_res.get("reasons", []))
                ticket.policy_gate_status = "HUMAN_REVIEW_REQUIRED"
                db.commit()
                raise HTTPException(
                    status_code=400,
                    detail=f"Photo proof rejected (SUSPICIOUS): {'; '.join(pe_res.get('reasons', []))}. {w['warning_message']}",
                )
            if needs_photo and pe_res.get("verdict") == "UNCERTAIN":
                from photo_evidence import record_officer_photo_warning
                w = record_officer_photo_warning(db, getattr(current_user, "user_id", "unknown"), grievance_id, "UNCERTAIN", pe_res.get("reasons", []))
                ticket.policy_gate_status = "HUMAN_REVIEW_REQUIRED"
                db.commit()
                raise HTTPException(
                    status_code=409,
                    detail=f"Photo metadata missing (UNCERTAIN). Held for human review. {w['warning_message']}",
                )
            if not bool(getattr(ticket, "sensitive", False)) and not bool(getattr(ticket, "identity_hiding", False)):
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
                        VALUES (:g, :p, 'OFFICER_UPLOADED', :vb, '', :u)
                        ON CONFLICT(grievance_id) DO UPDATE SET
                            photo_b64 = excluded.photo_b64,
                            source = excluded.source,
                            verified_by = excluded.verified_by,
                            updated_at = excluded.updated_at
                        """
                    ),
                    {"g": grievance_id, "p": photo_data, "vb": getattr(current_user, "name", "Officer"), "u": now_str},
                )

    if payload.status.lower() in ["reopened", "disputed", "not fixed", "not_fixed"] or payload.dispute_reason:
        # Reopen & escalate on citizen dispute / Not fixed (+1 star, escalated priority, new SLA)
        ticket.status = "Reopened - Dispute Under Review"
        ticket.dispute_count += 1
        ticket.dispute_reason = payload.dispute_reason or "Citizen reported issue not fixed."
        if (ticket.priority or "").upper() in ("LOW", "MEDIUM", ""):
            ticket.priority = "HIGH"
        elif (ticket.priority or "").upper() == "HIGH":
            ticket.priority = "CRITICAL"
        ticket.policy_gate_status = "HUMAN_REVIEW_REQUIRED"
        ticket.policy_gate_reason = (
            f"Ticket reopened & escalated due to citizen dispute (Dispute #{ticket.dispute_count}): "
            f"'{ticket.dispute_reason}'. Requires mandatory human officer re-evaluation."
        )
        ticket.resolution_date = None
        ticket.awaiting_confirmation_since = None

        ticket.repeat_count = (ticket.repeat_count or 0) + 1
        ticket.stars = min(5, (ticket.stars or 1) + 1)
        # Preserve original submission_date and sla_due_date; start a new level timer via Escalation Ladder
        ticket.sla_breach_risk = False

        if ticket.stars == 3:
            ticket.priority = _bump_priority_one_level(ticket.priority)
        if ticket.stars >= 5:
            ticket.sla_breach_risk = True

        advance_escalation_level(
            db,
            ticket,
            trigger_type="DISPUTE",
            trigger_key=f"DISPUTE_{ticket.dispute_count}",
            reason=f"Citizen dispute #{ticket.dispute_count}: {ticket.dispute_reason}",
        )

        db.commit()
        db.refresh(ticket)

        try:
            ev = ComplaintStatusHistory(
                grievance_id=grievance_id,
                previous_status=prev_st,
                new_status="Reopened - Dispute Under Review",
                stage_name="Dispute Raised / Case Reopened",
                description="Citizen disputed resolution quality and requested supervisory review.",
                remarks=f"Citizen dispute: {ticket.dispute_reason}",
                updated_by=ticket.citizen_name or "Citizen",
                updated_by_role="CITIZEN",
                department_id=ticket.department_id,
                timestamp=now_str,
                is_public=True
            )
            db.add(ev)
            db.commit()
        except Exception as e:
            print(f"[Main] Dispute timeline notice: {e}")

        AuditLogger.log(
            db=db,
            actor="CITIZEN" if "CITIZEN" in actor else "HUMAN_OFFICER",
            grievance_id=grievance_id,
            tool_action="CITIZEN_DISPUTE_REOPEN",
            policy_rule="CITIZEN_RIGHT_TO_DISPUTE",
            reasoning=(
                f"Ticket reopened by citizen ('Not fixed'). Dispute count: {ticket.dispute_count}. "
                f"Stars: {ticket.stars}/5. New SLA: {ticket.sla_due_date}. Reason: {ticket.dispute_reason}"
            ),
            confidence=1.0
        )
        if ticket.stars >= 5:
            _notify_supervisor_five_stars(db, ticket)
        return _serialize_grievance_out(db, ticket)

    # Citizen confirmation closes awaiting-confirmation / Proposed Resolved ticket
    if "CITIZEN" in actor and payload.status.lower() in ["resolved", "confirmed", "confirm", "closed"]:
        ticket.status = "Resolved"
        ticket.resolution_date = now_str
        ticket.awaiting_confirmation_since = None
        ticket.citizen_feedback = payload.citizen_feedback or "Confirmed fixed by citizen"

        db.commit()
        db.refresh(ticket)

        AuditLogger.log(
            db=db,
            actor="CITIZEN",
            grievance_id=grievance_id,
            tool_action="CITIZEN_CONFIRM_RESOLUTION",
            policy_rule="CITIZEN_CONFIRMATION_CLOSED",
            reasoning=f"Citizen confirmed resolution and closed grievance. Feedback: {ticket.citizen_feedback}.",
            confidence=1.0
        )
        rag_agent.index_resolved_ticket(ticket, db=db)
        return _serialize_grievance_out(db, ticket)

    # Officer direct resolution ("Resolved") vs explicit "Proposed Resolved"
    eff_lang = (getattr(ticket, "detected_language", None) or getattr(ticket, "original_language", None) or "en").strip().lower()
    if payload.status.lower() == "resolved":
        try:
            stored_after_photo = validate_resolution_evidence(
                db,
                ticket,
                resolution_text=payload.resolution_text,
                supporting_photo_url=getattr(payload, "supporting_photo_url", None),
            )
        except ValueError as ev_err:
            raise HTTPException(status_code=400, detail=str(ev_err))
        status_changed = (prev_st or "").strip().lower() != "resolved"
        from agents.action_agent import ActionAgent
        action_agent = ActionAgent()
        raw_res_text = payload.resolution_text or "Resolved by department duty officer."
        localized_res_text = action_agent.localize_message(raw_res_text, eff_lang)
        ticket.status = "Resolved"
        ticket.resolution_date = now_str
        ticket.awaiting_confirmation_since = None
        ticket.resolution_text = localized_res_text
        ticket.resolution_actor = actor
        if payload.citizen_feedback:
            ticket.citizen_feedback = payload.citizen_feedback

        open_reqs = (
            db.query(InfoRequest)
            .filter(InfoRequest.grievance_id == grievance_id, InfoRequest.status == "OPEN")
            .all()
        )
        for req in open_reqs:
            req.status = "RESOLVED"
            req.answered_at = now_str

        db.commit()
        db.refresh(ticket)

        if status_changed:
            try:
                action_agent.ensure_tables()
                dept_obj = db.query(Department).filter(Department.department_id == ticket.department_id).first()
                action_agent.send_status_notifications(
                    db=db,
                    ticket=ticket,
                    dept_obj=dept_obj,
                    assignee=current_user.name,
                    event_type="RESOLVED",
                    language=eff_lang,
                )
            except Exception as notif_err:
                print(f"[Main] Resolution notification note: {notif_err}")

            try:
                desc_text = action_agent.localize_message(
                    "Officer marked grievance as Resolved.",
                    eff_lang,
                )
                ev = ComplaintStatusHistory(
                    grievance_id=grievance_id,
                    previous_status=prev_st,
                    new_status="Resolved",
                    stage_name="Resolved by Department",
                    description=desc_text,
                    remarks=ticket.resolution_text,
                    updated_by=current_user.name,
                    updated_by_role="OFFICER",
                    department_id=ticket.department_id,
                    timestamp=now_str,
                    is_public=True,
                    supporting_photo_url=stored_after_photo,
                )
                db.add(ev)
                db.commit()
            except Exception as e:
                print(f"[Main] Resolution timeline notice: {e}")

            AuditLogger.log(
                db=db,
                actor=actor,
                grievance_id=grievance_id,
                tool_action="OFFICER_RESOLVED",
                policy_rule="OFFICER_DIRECT_RESOLUTION",
                reasoning=f"Officer marked as Resolved. Resolution: {ticket.resolution_text}.",
                confidence=1.0
            )
        rag_agent.index_resolved_ticket(ticket, db=db)
        return _serialize_grievance_out(db, ticket)

    if payload.status.lower() == "proposed resolved":
        try:
            stored_after_photo = validate_resolution_evidence(
                db,
                ticket,
                resolution_text=payload.resolution_text,
                supporting_photo_url=getattr(payload, "supporting_photo_url", None),
            )
        except ValueError as ev_err:
            raise HTTPException(status_code=400, detail=str(ev_err))
        status_changed = (prev_st or "").strip().lower() != "proposed resolved"
        from agents.action_agent import ActionAgent
        action_agent = ActionAgent()
        raw_res_text = payload.resolution_text or "Proposed resolved by department duty officer."
        localized_res_text = action_agent.localize_message(raw_res_text, eff_lang)
        ticket.status = "Proposed Resolved"
        ticket.resolution_date = None
        ticket.awaiting_confirmation_since = now_str
        ticket.resolution_text = localized_res_text
        ticket.resolution_actor = actor
        if payload.citizen_feedback:
            ticket.citizen_feedback = payload.citizen_feedback

        # Close any open InfoRequests so a Proposed Resolved ticket never has dangling requests
        open_reqs = (
            db.query(InfoRequest)
            .filter(InfoRequest.grievance_id == grievance_id, InfoRequest.status == "OPEN")
            .all()
        )
        for req in open_reqs:
            req.status = "RESOLVED"
            req.answered_at = now_str

        db.commit()
        db.refresh(ticket)

        if status_changed:
            try:
                action_agent.ensure_tables()
                dept_obj = db.query(Department).filter(Department.department_id == ticket.department_id).first()
                action_agent.send_status_notifications(
                    db=db,
                    ticket=ticket,
                    dept_obj=dept_obj,
                    assignee=current_user.name,
                    event_type="PROPOSED_RESOLVED",
                    language=eff_lang,
                )
            except Exception as notif_err:
                print(f"[Main] Resolution notification note: {notif_err}")

            try:
                desc_text = action_agent.localize_message(
                    "Officer marked grievance as Proposed Resolved awaiting citizen confirmation (72h auto-close).",
                    eff_lang,
                )
                ev = ComplaintStatusHistory(
                    grievance_id=grievance_id,
                    previous_status=prev_st,
                    new_status="Proposed Resolved",
                    stage_name="Proposed Resolution Submitted",
                    description=desc_text,
                    remarks=ticket.resolution_text,
                    updated_by=current_user.name,
                    updated_by_role="OFFICER",
                    department_id=ticket.department_id,
                    timestamp=now_str,
                    is_public=True,
                    supporting_photo_url=stored_after_photo,
                )
                db.add(ev)
                db.commit()
            except Exception as e:
                print(f"[Main] Proposed resolution timeline notice: {e}")

            AuditLogger.log(
                db=db,
                actor=actor,
                grievance_id=grievance_id,
                tool_action="OFFICER_PROPOSED_RESOLUTION",
                policy_rule="OFFICER_CLOSE_AWAITING_CITIZEN_CONFIRM",
                reasoning=f"Officer marked as Proposed Resolved (awaiting citizen confirmation / 72h auto-close). Resolution: {ticket.resolution_text}.",
                confidence=1.0
            )
        return _serialize_grievance_out(db, ticket)

    # Other status update
    status_changed = (prev_st or "").strip().lower() != (payload.status or "").strip().lower()
    from agents.action_agent import ActionAgent
    action_agent = ActionAgent()
    ticket.status = payload.status
    if payload.resolution_text:
        ticket.resolution_text = action_agent.localize_message(payload.resolution_text, eff_lang)
    if payload.citizen_feedback:
        ticket.citizen_feedback = payload.citizen_feedback

    db.commit()
    db.refresh(ticket)

    if status_changed:
        try:
            action_agent.ensure_tables()
            dept_obj = db.query(Department).filter(Department.department_id == ticket.department_id).first()
            action_agent.send_status_notifications(
                db=db,
                ticket=ticket,
                dept_obj=dept_obj,
                assignee=current_user.name,
                event_type="STATUS_UPDATE",
                language=eff_lang,
            )
        except Exception as notif_err:
            print(f"[Main] Status notification note: {notif_err}")

        try:
            stage = "Case Resolved" if payload.status.lower() == "resolved" else "Investigation & Status Progress"
            status_desc = action_agent.localize_message(
                f"Status transitioned from {prev_st} to {payload.status}.",
                eff_lang,
            )
            ev = ComplaintStatusHistory(
                grievance_id=grievance_id,
                previous_status=prev_st,
                new_status=payload.status,
                stage_name=stage,
                description=status_desc,
                remarks=ticket.resolution_text or payload.citizen_feedback or action_agent.localize_message("Official departmental progress updated.", eff_lang),
                updated_by=current_user.name,
                updated_by_role=actor,
                department_id=ticket.department_id,
                timestamp=now_str,
                is_public=True
            )
            db.add(ev)
            db.commit()
        except Exception as e:
            print(f"[Main] Status timeline notice: {e}")

        AuditLogger.log(
            db=db,
            actor=actor,
            grievance_id=grievance_id,
            tool_action="STATUS_UPDATE",
            policy_rule="OFFICER_STATUS_WORKFLOW",
            reasoning=f"Status set to {payload.status}. Resolution: {ticket.resolution_text or 'In progress'}.",
            confidence=1.0
        )
    if ticket.status in ("Resolved", "Closed", "AUTO_RESOLVED"):
        rag_agent.index_resolved_ticket(ticket, db=db)

    return _serialize_grievance_out(db, ticket)


def _reprocess_released_ticket(db: Session, ticket: LiveGrievance) -> LiveGrievance:
    """Re-run intake/category/policy/SLA/action pipeline in-place when a spam-flagged ticket is cleared."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    raw_txt = (ticket.original_text or ticket.complaint_text or "").strip()
    intake_data = intake_agent.process_intake(text=raw_txt, language_hint=ticket.detected_language, db=db)
    detected_lang = (intake_data.get("detected_language") or ticket.detected_language or "en").strip().lower()
    english_text = raw_txt if detected_lang == "en" else (intake_data.get("description") or raw_txt)
    cat_id = ticket.category_id if ticket.category_id not in (None, "", "C029") else (intake_data.get("category_id_suggestion") or "C029")
    cat_obj = db.query(Category).filter(Category.category_id == cat_id).first()
    if has_bribery_signal(raw_txt):
        all_cats = [
            {"category_id": c.category_id, "category": c.category, "subcategory": c.subcategory,
             "responsible_department_id": c.responsible_department_id, "responsible_department": c.responsible_department,
             "sensitive": c.sensitive, "identity_hiding": c.identity_hiding}
            for c in db.query(Category).all()
        ]
        corr = resolve_corruption_category(all_cats)
        if corr:
            cat_id = corr["category_id"]
            cat_obj = db.query(Category).filter(Category.category_id == cat_id).first()

    similar_cases = rag_agent.retrieve_similar_cases(english_text, n_results=3, db=db)
    evidence_data = rag_agent.compute_evidence(similar_cases, cat_id)
    guard_res = assess_sensitivity(
        text=raw_txt,
        category_sensitive=bool(cat_obj and cat_obj.sensitive),
        intake_sensitive=bool(intake_data.get("sensitive_flag")),
        intake_identity_hiding=bool(intake_data.get("identity_hiding_flag")),
        similar_cases=similar_cases,
    )
    confidence = float(intake_data.get("ai_confidence") or 0.90)
    taluka = (ticket.broad_location_taluka if ticket.broad_location_taluka not in (None, "", "Unspecified") else None) or intake_data.get("broad_location_taluka") or "Nanded"
    locality = (ticket.broad_location_locality if ticket.broad_location_locality not in (None, "", "Unspecified") else None) or intake_data.get("broad_location_locality") or "District Area"
    owner_name_row = (
        db.query(User.name).filter(User.user_id == ticket.citizen_user_id).first()
        if ticket.citizen_user_id else None
    )
    resubmit_extra_names = (
        extract_self_intro_names(raw_txt, english_text)
        + ([owner_name_row[0]] if owner_name_row and owner_name_row[0] else [])
    )
    policy_res = policy_agent.evaluate(
        category_id=cat_id,
        ai_confidence=confidence,
        complaint_text=english_text,
        citizen_name=ticket.citizen_name,
        citizen_contact=ticket.citizen_contact,
        db=db,
        evidence=evidence_data,
        guard_triggered=guard_res.get("triggered"),
        guard_signals=guard_res.get("signals"),
        force_identity_hiding=bool(guard_res.get("triggered")),
        locality=locality,
        extra_names=resubmit_extra_names,
    )
    is_vague = is_vague_or_nonsense_text(raw_txt, category_id=cat_id, sensitive=policy_res["sensitive"])
    eff_urgency = resolve_rule_based_urgency(raw_txt, model_urgency=intake_data.get("urgency"), category_id=cat_id, sensitive=policy_res["sensitive"])
    prio_res = priority_scorer.score(
        category_default_priority="MEDIUM" if is_vague else (cat_obj.default_priority if cat_obj else "MEDIUM"),
        urgency=eff_urgency,
        sensitive=policy_res["sensitive"],
        complaint_text=raw_txt if is_vague else english_text,
    )
    sla_calc = sla_predictor.calculate_sla(
        submission_date_str=ticket.submission_date or now_str,
        sla_days=policy_res["sla_days"],
        category_id=cat_id,
        taluka=taluka,
        department_id=policy_res["department_id"],
        sensitive=bool(policy_res["sensitive"] or policy_res["identity_hiding"]),
    )

    ticket.complaint_text = policy_res["masked_text"]
    ticket.original_text = policy_agent.mask_pii(
        raw_txt,
        citizen_name=ticket.citizen_name,
        citizen_contact=ticket.citizen_contact,
        locality=locality,
        extra_names=resubmit_extra_names,
    )["masked_text"] if policy_res["identity_hiding"] else raw_txt
    ticket.original_complaint_text = ticket.original_text
    ticket.detected_language = detected_lang
    ticket.original_language = detected_lang
    ticket.category_id = cat_id
    ticket.category = cat_obj.category if cat_obj else "District Coordination"
    ticket.subcategory = cat_obj.subcategory if cat_obj else "General Civic Issue"
    ticket.department_id = policy_res["department_id"]
    ticket.broad_location_taluka = taluka
    ticket.broad_location_locality = locality
    ticket.sensitive = bool(policy_res["sensitive"])
    ticket.identity_hiding = bool(policy_res["identity_hiding"])
    ticket.citizen_name = policy_res["masked_name"]
    ticket.citizen_contact = policy_res["masked_contact"]
    ticket.priority = prio_res["label"]
    ticket.sla_days = policy_res["sla_days"]
    ticket.sla_due_date = sla_calc["sla_due_date"]
    if not getattr(ticket, "original_sla_due_date", None):
        ticket.original_sla_due_date = sla_calc["sla_due_date"]
    ticket.sla_breach_risk = sla_calc["sla_breach_risk"]
    ticket.sla_risk_score = sla_calc["risk"]
    ticket.sla_alert_tier = sla_calc["alert_tier"]
    ticket.ai_confidence = confidence
    ticket.policy_gate_status = policy_res["policy_gate_status"]
    ticket.policy_gate_reason = policy_res["policy_gate_reason"]
    ticket.ai_summary = (
        f"Confidential {ticket.category} grievance held for mandatory human review."
        if (ticket.sensitive or ticket.identity_hiding)
        else english_text[:250]
    )
    ticket.status = "In Progress" if policy_res["policy_gate_status"] == "AUTO_ROUTED" else "Pending Review"
    ticket.spam_flagged = False
    ticket.spam_reason = None
    db.commit()
    db.refresh(ticket)

    try:
        from agents.action_agent import ActionAgent
        ActionAgent().execute_for_grievance(db=db, grievance_id=ticket.grievance_id, language=detected_lang, allow_llm=False)
        db.refresh(ticket)
    except Exception:
        pass
    return ticket


@app.patch("/api/grievances/{grievance_id}/resubmit", response_model=GrievanceOut)
def resubmit_flagged_grievance(
    grievance_id: str,
    payload: SpamResubmitRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen")),
):
    """Citizen edits and resubmits a 'Flagged - Spam Review' ticket using the same grievance_id."""
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Live grievance not found")
    ch = hash_contact(current_user.phone)
    owns = (ticket.citizen_user_id == current_user.user_id) or (ch and ticket.citizen_contact_hash == ch)
    if not owns:
        raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another citizen.")
    if ticket.status != "Flagged - Spam Review" and not ticket.spam_flagged:
        raise HTTPException(status_code=400, detail="Only tickets flagged for spam review can be resubmitted.")

    new_text = (payload.complaint_text or "").strip()
    if payload.broad_location_taluka:
        ticket.broad_location_taluka = payload.broad_location_taluka.strip()
    if payload.broad_location_locality:
        ticket.broad_location_locality = payload.broad_location_locality.strip()
    if payload.category_id:
        ticket.category_id = payload.category_id.strip()

    spam_res = evaluate_spam_and_abuse(
        new_text,
        db=db,
        citizen_user_id=current_user.user_id,
        citizen_contact_hash=ch,
        check_flood=False,  # Editing an existing ticket does not consume flood budget
    )
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if spam_res["is_spam"]:
        ticket.complaint_text = new_text or "[EMPTY_SUBMISSION]"
        ticket.original_text = ticket.complaint_text
        ticket.original_complaint_text = ticket.complaint_text
        ticket.spam_flagged = True
        ticket.spam_reason = spam_res["reason"]
        ticket.spam_rules = json.dumps(spam_res["rules_fired"])
        ticket.abusive_language_flag = bool(spam_res["abusive_flag"])
        ticket.policy_gate_reason = f"Flagged - Spam Review: {spam_res['reason']}"
        db.commit()
        db.refresh(ticket)
        AuditLogger.log(
            db=db,
            actor="CITIZEN",
            grievance_id=grievance_id,
            tool_action="CITIZEN_SPAM_RESUBMIT_FLAGGED",
            policy_rule=",".join(spam_res["rules_fired"]),
            reasoning=f"Citizen edited and resubmitted, still flagged: {spam_res['reason']}",
            confidence=1.0,
            model=None,
        )
        out_obj = _serialize_grievance_out(db, ticket)
        out_obj["message"] = f"Edited submission is still flagged: {spam_res['reason']}"
        return out_obj

    ticket.complaint_text = new_text
    ticket.original_text = new_text
    ticket.original_complaint_text = new_text
    ticket.abusive_language_flag = bool(spam_res["abusive_flag"])
    db.commit()
    ticket = _reprocess_released_ticket(db, ticket)

    AuditLogger.log(
        db=db,
        actor="CITIZEN",
        grievance_id=grievance_id,
        tool_action="CITIZEN_SPAM_RESUBMIT_CLEARED",
        policy_rule="SPAM_EDIT_RESUBMIT_PASSED",
        reasoning=f"Citizen edited and resubmitted flagged ticket; cleared spam review into status '{ticket.status}'.",
        confidence=None,
        model=None,
    )
    try:
        db.add(ComplaintStatusHistory(
            grievance_id=grievance_id,
            previous_status="Flagged - Spam Review",
            new_status=ticket.status,
            stage_name="Citizen Edited & Resubmitted",
            description="Citizen updated grievance details and cleared spam review.",
            updated_by=current_user.name or "Citizen",
            updated_by_role="CITIZEN",
            department_id=ticket.department_id,
            timestamp=now_str,
            is_public=True,
        ))
        db.commit()
    except Exception:
        db.rollback()
    _attach_open_info_request_counts(db, [ticket])
    _attach_other_reporters_counts(db, [ticket], current_user)
    _attach_citizen_update_hints(db, [ticket])
    return _serialize_grievance_out(db, ticket)


@app.patch("/api/grievances/{grievance_id}/edit", response_model=GrievanceOut)
def citizen_edit_grievance(
    grievance_id: str,
    payload: CitizenEditReportRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen")),
):
    """Allows the owning citizen to update report details, location, photo, or GPS on an open ticket and notifies the department officer."""
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Live grievance not found")

    ch = hash_contact(current_user.phone)
    owns = (ticket.citizen_user_id == current_user.user_id) or (ch and ticket.citizen_contact_hash == ch)
    if not owns:
        raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another citizen.")

    if ticket.status in ("Resolved", "Closed"):
        raise HTTPException(status_code=400, detail="Resolved or closed tickets cannot be edited directly.")
    if ticket.status == "Flagged - Spam Review" or ticket.spam_flagged:
        raise HTTPException(status_code=400, detail="Flagged spam tickets must be submitted through spam review resubmit.")

    is_protected = bool(ticket.sensitive or ticket.identity_hiding)
    if is_protected and (
        payload.photo_url is not None
        or payload.gps_latitude is not None
        or payload.gps_longitude is not None
        or payload.gps_address is not None
    ):
        raise HTTPException(
            status_code=403,
            detail="Photo and GPS edits are blocked on protected/sensitive tickets for privacy.",
        )

    changes: List[str] = []
    if payload.complaint_text is not None:
        raw_txt = payload.complaint_text.strip()
        if not raw_txt:
            raise HTTPException(status_code=400, detail="Complaint text cannot be empty.")
        spam_res = evaluate_spam_and_abuse(
            raw_txt,
            db=db,
            citizen_user_id=current_user.user_id,
            citizen_contact_hash=ch,
            check_flood=False,
        )
        if spam_res.get("is_spam"):
            raise HTTPException(status_code=400, detail=f"Edit rejected: {spam_res.get('reason', 'invalid complaint text')}")

        if not is_protected:
            guard_check = assess_sensitivity(
                text=raw_txt,
                category_sensitive=False,
                intake_sensitive=False,
                intake_identity_hiding=bool(ticket.identity_hiding),
                similar_cases=[],
            )
            if guard_check.get("triggered"):
                ticket.sensitive = True
                ticket.identity_hiding = True
                ticket.policy_gate_status = "HUMAN_REVIEW_REQUIRED"
                ticket.status = "Pending Review"
                ticket.photo_url = None
                ticket.gps_latitude = None
                ticket.gps_longitude = None
                ticket.gps_address = None
                is_protected = True

        safe_original = (
            policy_agent.mask_pii(
                raw_txt,
                citizen_name=ticket.citizen_name,
                citizen_contact=ticket.citizen_contact,
                locality=ticket.broad_location_locality,
            )["masked_text"]
            if is_protected
            else raw_txt
        )
        intake_data = intake_agent.process_intake(text=safe_original, db=db)
        eff_lang = (intake_data.get("detected_language") or ticket.detected_language or "en").strip().lower()
        ticket.detected_language = eff_lang
        ticket.original_language = eff_lang
        ticket.original_text = safe_original
        ticket.original_complaint_text = safe_original
        if eff_lang != "en":
            eng_candidate = (intake_data.get("description") or "").strip()
            if not eng_candidate or eng_candidate == safe_original:
                eng_candidate = extract_structured_incident(safe_original).normalized_text or safe_original
            ticket.complaint_text = eng_candidate
        else:
            ticket.complaint_text = safe_original
        changes.append("updated complaint description")

    if payload.broad_location_taluka is not None and payload.broad_location_taluka.strip():
        ticket.broad_location_taluka = payload.broad_location_taluka.strip()[:120]
        changes.append(f"taluka={ticket.broad_location_taluka}")

    if payload.broad_location_locality is not None and payload.broad_location_locality.strip():
        raw_loc = payload.broad_location_locality.strip()
        safe_loc = (
            policy_agent.mask_pii(
                raw_loc,
                citizen_name=ticket.citizen_name,
                citizen_contact=ticket.citizen_contact,
            )["masked_text"]
            if is_protected
            else raw_loc
        )
        ticket.broad_location_locality = safe_loc[:120]
        changes.append(f"locality={ticket.broad_location_locality}")

    if payload.photo_url is not None and payload.photo_url.strip():
        _validate_photo_size_or_400(payload.photo_url)
        from storage import store_media_url
        ticket.photo_url = store_media_url(
            payload.photo_url,
            grievance_id=grievance_id,
            sensitive=False,
            strip_exif=False,
            scope="citizen_edit",
        )
        changes.append("attached/updated media evidence")

    if payload.gps_latitude is not None and payload.gps_longitude is not None:
        ticket.gps_latitude = float(payload.gps_latitude)
        ticket.gps_longitude = float(payload.gps_longitude)
        if payload.gps_address is not None and payload.gps_address.strip():
            ticket.gps_address = payload.gps_address.strip()[:240]
        changes.append(f"GPS ({ticket.gps_latitude:.4f}, {ticket.gps_longitude:.4f})")

    if not changes:
        raise HTTPException(status_code=400, detail="No changes provided to update.")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    summary_text = f"Citizen edited report: {', '.join(changes)}."
    db.commit()
    db.refresh(ticket)

    AuditLogger.log(
        db=db,
        actor="CITIZEN",
        grievance_id=grievance_id,
        tool_action="CITIZEN_REPORT_EDITED",
        policy_rule="CITIZEN_DIRECT_EDIT",
        reasoning=summary_text,
        confidence=None,
    )
    try:
        db.add(ComplaintStatusHistory(
            grievance_id=grievance_id,
            previous_status=ticket.status,
            new_status=ticket.status,
            stage_name="Citizen Modified Report",
            description=summary_text,
            updated_by=current_user.name or "Citizen",
            updated_by_role="CITIZEN",
            department_id=ticket.department_id,
            timestamp=now_str,
            is_public=True,
        ))
        db.commit()
    except Exception:
        db.rollback()

    _notify_department_officer(
        db,
        ticket,
        subject=f"Citizen Modified Ticket {grievance_id}",
        body=summary_text,
    )

    _attach_open_info_request_counts(db, [ticket])
    _attach_other_reporters_counts(db, [ticket], current_user)
    _attach_citizen_update_hints(db, [ticket])
    return _serialize_grievance_out(db, ticket)


@app.get("/api/notifications")
def get_role_notifications(
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "admin", "supervisor", "senior")),
):
    """Returns role-scoped in-app notifications: officer info requests/updates for citizens, citizen updates/edits for officers."""
    if current_user.role == "citizen":
        ch_candidates = [hash_contact(c) for c in contact_lookup_candidates(current_user.phone)]
        ch_candidates = [c for c in ch_candidates if c]
        own_filters = []
        if current_user.user_id:
            own_filters.append(LiveGrievance.citizen_user_id == current_user.user_id)
        if ch_candidates:
            own_filters.append(LiveGrievance.citizen_contact_hash.in_(ch_candidates))
        if not own_filters:
            return {"unread_count": 0, "notifications": []}

        own_tickets = db.query(LiveGrievance).filter(or_(*own_filters)).all()
        by_gid = {t.grievance_id: t for t in own_tickets}
        gids = list(by_gid.keys())
        if not gids:
            return {"unread_count": 0, "notifications": []}

        notifications: List[dict] = []
        info_reqs = (
            db.query(InfoRequest)
            .filter(InfoRequest.grievance_id.in_(gids))
            .order_by(InfoRequest.id.desc())
            .limit(30)
            .all()
        )
        for req in info_reqs:
            t = by_gid.get(req.grievance_id)
            notifications.append({
                "id": f"inforeq-{req.id}",
                "kind": "INFO_REQUEST",
                "grievance_id": req.grievance_id,
                "category": t.category if t else None,
                "status": req.status,
                "request_type": req.type,
                "title": f"Officer requested {req.type}",
                "message": req.note,
                "timestamp": req.created_at,
                "is_unread": req.status == "OPEN",
            })

        hist_rows = (
            db.query(ComplaintStatusHistory)
            .filter(
                ComplaintStatusHistory.grievance_id.in_(gids),
                ComplaintStatusHistory.is_public.is_(True),
                ComplaintStatusHistory.updated_by_role != "CITIZEN",
            )
            .order_by(ComplaintStatusHistory.id.desc())
            .limit(20)
            .all()
        )
        seen_cit_status = set()
        for h in hist_rows:
            t = by_gid.get(h.grievance_id)
            if (h.previous_status or "").strip().lower() == (h.new_status or "").strip().lower():
                continue
            dedup_key = (h.grievance_id, (h.new_status or "").strip().lower(), (h.description or "").strip())
            if dedup_key in seen_cit_status:
                continue
            seen_cit_status.add(dedup_key)
            notifications.append({
                "id": f"hist-{h.id}",
                "kind": "STATUS_UPDATE",
                "grievance_id": h.grievance_id,
                "category": t.category if t else None,
                "status": h.new_status,
                "request_type": None,
                "title": h.stage_name or f"Status: {h.new_status}",
                "message": h.description,
                "timestamp": h.timestamp,
                "is_unread": False,
            })

        cit_notifs = (
            db.query(ActionNotificationLog)
            .filter(
                ActionNotificationLog.grievance_id.in_(gids),
                ActionNotificationLog.recipient_role == "CITIZEN",
                ActionNotificationLog.channel == "IN_APP",
            )
            .order_by(ActionNotificationLog.notification_id.desc())
            .limit(20)
            .all()
        )
        seen_inapp = set()
        for n in cit_notifs:
            t = by_gid.get(n.grievance_id)
            inapp_key = (n.grievance_id, (n.subject or "").strip(), (n.message_body or "").strip())
            if inapp_key in seen_inapp:
                continue
            seen_inapp.add(inapp_key)
            notifications.append({
                "id": f"notif-{n.notification_id}",
                "kind": "CITIZEN_NOTICE",
                "grievance_id": n.grievance_id,
                "category": t.category if t else None,
                "status": t.status if t else None,
                "request_type": None,
                "title": n.subject or "Grievance Update",
                "message": n.message_body,
                "timestamp": n.created_at,
                "is_unread": True,
            })

        notifications.sort(key=lambda item: str(item.get("timestamp") or ""), reverse=True)
        unread_count = sum(1 for item in notifications if item.get("is_unread"))
        return {"unread_count": unread_count, "notifications": notifications[:40]}

    # Officer / Supervisor / Senior / Admin notifications: recent citizen updates and escalation alerts
    dept_tickets = filter_tickets_for_user(db.query(LiveGrievance), current_user).all()
    by_gid = {t.grievance_id: t for t in dept_tickets}
    gids = list(by_gid.keys())
    if current_user.role == "officer" and not gids:
        return {"unread_count": 0, "notifications": []}

    items = []
    if gids:
        logs = (
            db.query(AuditLog)
            .filter(
                AuditLog.grievance_id.in_(gids),
                AuditLog.tool_action.in_(_CITIZEN_UPDATE_ACTIONS),
            )
            .order_by(AuditLog.log_id.desc())
            .limit(40)
            .all()
        )
        for log in logs:
            t = by_gid.get(log.grievance_id)
            items.append({
                "id": f"audit-{log.log_id}",
                "kind": "CITIZEN_UPDATE",
                "action": log.tool_action,
                "grievance_id": log.grievance_id,
                "category": t.category if t else None,
                "status": t.status if t else None,
                "department_id": t.department_id if t else None,
                "title": (
                    "Citizen edited complaint report"
                    if log.tool_action == "CITIZEN_REPORT_EDITED"
                    else "Citizen responded to information request"
                    if log.tool_action in ("INFO_REQUEST_ANSWERED", "INFO_REQUEST_DECLINED")
                    else "Citizen updated grievance"
                ),
                "message": log.reasoning,
                "timestamp": log.timestamp,
                "is_unread": True,
            })
    escalated_alert_gids = set()
    if current_user.role in ("admin", "supervisor", "senior"):
        role_targets = (
            ["SUPERVISOR"] if current_user.role == "supervisor"
            else ["SENIOR"] if current_user.role == "senior"
            else ["SUPERVISOR", "SENIOR", "ADMIN"]
        )
        sup_q = db.query(ActionNotificationLog).filter(
            ActionNotificationLog.recipient_role.in_(role_targets),
            ActionNotificationLog.channel == "IN_APP",
        )
        if current_user.role != "admin" and current_user.username:
            sup_q = sup_q.filter(
                (ActionNotificationLog.recipient_address == current_user.username)
                | (ActionNotificationLog.recipient_address == current_user.user_id)
            )
        elif current_user.username:
            sup_q = sup_q.filter(
                (ActionNotificationLog.recipient_address == current_user.username)
                | (ActionNotificationLog.recipient_address == current_user.user_id)
                | (ActionNotificationLog.recipient_address == "admin")
            )
        for sn in sup_q.order_by(ActionNotificationLog.notification_id.desc()).limit(40).all():
            t = by_gid.get(sn.grievance_id)
            if not t:
                t = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == sn.grievance_id).first()
            subj = sn.subject or "Supervisor Escalation Alert"
            is_ladder = "ESCALATION]" in subj
            if is_ladder and sn.grievance_id:
                escalated_alert_gids.add(sn.grievance_id)
            items.append({
                "id": f"sup-notif-{sn.notification_id}",
                "kind": "ESCALATION_ALERT" if is_ladder else "SUPERVISOR_ALERT",
                "action": "ESCALATION_LEVEL_ADVANCED" if is_ladder else "NO_OFFICER_SUPERVISOR_ALERT",
                "grievance_id": sn.grievance_id,
                "category": t.category if t else None,
                "status": t.status if t else None,
                "department_id": t.department_id if t else None,
                "title": subj,
                "message": sn.message_body,
                "timestamp": sn.created_at,
                "is_unread": True,
            })

    # Also surface recent field-worker updates (photos / site notes) to the connected officer
    if gids:
        fw_events = (
            db.query(ComplaintStatusHistory)
            .filter(
                ComplaintStatusHistory.grievance_id.in_(gids),
                ComplaintStatusHistory.updated_by_role == "FIELD_WORKER",
            )
            .order_by(ComplaintStatusHistory.id.desc())
            .limit(30)
            .all()
        )
        for fe in fw_events:
            t = by_gid.get(fe.grievance_id)
            has_img = bool(getattr(fe, "supporting_photo_url", None))
            items.append({
                "id": f"fw-{fe.id}",
                "kind": "FIELD_WORKER_UPDATE",
                "action": "FIELD_WORKER_PHOTO_UPDATE" if has_img else "FIELD_WORKER_NOTE",
                "grievance_id": fe.grievance_id,
                "category": t.category if t else None,
                "status": t.status if t else None,
                "department_id": t.department_id if t else None,
                "title": (
                    f"Field worker {fe.updated_by} uploaded site photo"
                    if has_img
                    else f"Field worker {fe.updated_by} posted update: {fe.stage_name}"
                ),
                "message": fe.description or fe.remarks or "",
                "timestamp": fe.timestamp,
                "is_unread": True,
            })

    # Also surface recent owned complaints in queue
    recent_tickets = sorted(
        dept_tickets,
        key=lambda t: str(t.submission_date or ""),
        reverse=True,
    )[:15]
    for rt in recent_tickets:
        if rt.status in ("Resolved", "Closed", "AUTO_RESOLVED"):
            continue
        if rt.grievance_id in escalated_alert_gids:
            continue
        is_prot = bool(rt.sensitive or rt.identity_hiding)
        is_elevated = current_user.role in ("supervisor", "senior")
        items.append({
            "id": f"new-{rt.grievance_id}",
            "kind": "ESCALATION_ALERT" if is_elevated else "NEW_COMPLAINT",
            "action": "ESCALATION_LEVEL_ADVANCED" if is_elevated else "GRIEVANCE_CREATED",
            "grievance_id": rt.grievance_id,
            "category": rt.category,
            "status": rt.status,
            "department_id": rt.department_id,
            "title": (
                f"Escalated case ({rt.escalation_level or current_user.role.upper()}): {rt.category or rt.grievance_id}"
                if is_elevated
                else (
                    f"New {rt.priority or 'MEDIUM'} complaint [Cluster {rt.incident_group_id}]: {rt.category or rt.grievance_id}"
                    if rt.incident_group_id
                    else f"New {rt.priority or 'MEDIUM'} complaint: {rt.category or rt.grievance_id}"
                )
            ),
            "message": (
                f"Confidential grievance queued in {rt.department_id} ({rt.broad_location_taluka or 'Nanded'})."
                if is_prot
                else (rt.ai_summary or rt.complaint_text or "")[:140]
            ),
            "timestamp": rt.submission_date,
            "is_unread": rt.status in ("Pending Review", "In Progress", "Assigned"),
        })

    items.sort(key=lambda item: str(item.get("timestamp") or ""), reverse=True)
    return {"unread_count": len(items), "notifications": items[:40]}


@app.post("/api/grievances/{grievance_id}/release-spam", response_model=GrievanceOut)
def release_flagged_spam(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin")),
):
    """Officer or Admin releases a 'Flagged - Spam Review' ticket into the active processing queue."""
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Live grievance not found")
    if isinstance(current_user, AuthPrincipal) and current_user.role == "officer":
        if not current_user.department_id or ticket.department_id != current_user.department_id:
            raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another department.")
    if ticket.status != "Flagged - Spam Review" and not ticket.spam_flagged:
        raise HTTPException(status_code=400, detail="Ticket is not flagged for spam review.")

    prev_reason = ticket.spam_reason or "Flagged - Spam Review"
    ticket = _reprocess_released_ticket(db, ticket)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    AuditLogger.log(
        db=db,
        actor="HUMAN_OFFICER",
        grievance_id=grievance_id,
        tool_action="OFFICER_RELEASE_SPAM",
        policy_rule="HUMAN_SPAM_RELEASE_OVERRIDE",
        reasoning=f"Officer {current_user.name} released ticket from spam review (prior reason: {prev_reason}) -> status '{ticket.status}'.",
        confidence=None,
        model=None,
    )
    try:
        db.add(ComplaintStatusHistory(
            grievance_id=grievance_id,
            previous_status="Flagged - Spam Review",
            new_status=ticket.status,
            stage_name="Released from Spam Review",
            description=f"Released by {current_user.name} for departmental processing.",
            updated_by=current_user.name,
            updated_by_role="OFFICER",
            department_id=ticket.department_id,
            timestamp=now_str,
            is_public=True,
        ))
        db.commit()
    except Exception:
        db.rollback()
    _attach_open_info_request_counts(db, [ticket])
    _attach_other_reporters_counts(db, [ticket], current_user)
    return _serialize_grievance_out(db, ticket)


@app.post("/api/grievances/{grievance_id}/expire-sla", response_model=GrievanceOut)
def expire_sla_for_demo(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("developer", "admin"))
):
    """Developer/Admin demo endpoint: moves a ticket's SLA deadline into the past for repeat-reminder demos."""
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Live grievance not found")

    past_due = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
    ticket.sla_due_date = past_due
    db.commit()
    db.refresh(ticket)

    AuditLogger.log(
        db=db,
        actor=current_user.role.upper(),
        grievance_id=grievance_id,
        tool_action="DEMO_EXPIRE_SLA",
        policy_rule="ADMIN_DEMO_SLA_OVERRIDE",
        reasoning=f"Moved SLA deadline to the past ({past_due}) by {current_user.role}.",
        confidence=1.0
    )
    if current_user.role == "developer":
        return _serialize_grievance_out(db, ticket, apply_developer_mask=True)
    return _serialize_grievance_out(db, ticket)

@app.post("/api/grievances/{grievance_id}/confirm-group", response_model=GrievanceOut)
def confirm_incident_group(
    grievance_id: str,
    payload: ConfirmGroupRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin"))
):
    """
    Officer confirms duplicate incident group.
    Hard safety rule: Does NOT delete or merge records! Links them under incident_group_id.
    """
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Live grievance not found")
    if isinstance(current_user, AuthPrincipal) and current_user.role == "officer":
        if not current_user.department_id or ticket.department_id != current_user.department_id:
            raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another department.")

    target_group = payload.incident_group_id or ticket.suggested_incident_id or f"INC-{ticket.grievance_id}"
    ticket.incident_group_id = target_group
    ticket.suggested_incident_id = None

    db.commit()
    db.refresh(ticket)

    try:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ev = ComplaintStatusHistory(
            grievance_id=grievance_id,
            previous_status=ticket.status,
            new_status=ticket.status,
            stage_name="Incident Cluster Linked",
            description=f"Complaint linked with Incident Group {target_group} without merging or removing citizen record.",
            remarks="Clustered under multilingual duplicate detection monitoring.",
            updated_by="Duty Officer",
            updated_by_role="OFFICER",
            department_id=ticket.department_id,
            timestamp=now_str,
            is_public=True
        )
        db.add(ev)
        db.commit()
    except Exception as e:
        print(f"[Main] Cluster timeline notice: {e}")

    AuditLogger.log(
        db=db,
        actor="HUMAN_OFFICER",
        grievance_id=grievance_id,
        tool_action="CONFIRM_INCIDENT_GROUP",
        policy_rule="HUMAN_CONFIRMATION_DUPLICATE_GROUP",
        reasoning=f"Officer confirmed incident cluster group {target_group} without merging or deleting ticket.",
        confidence=1.0
    )

    return _serialize_grievance_out(db, ticket)


@app.post("/api/clusters/{incident_group_id}/bulk-update")
def bulk_update_cluster(
    incident_group_id: str,
    payload: ClusterBulkUpdateRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "supervisor", "admin")),
):
    """
    Officer/Supervisor/Admin updates all open non-sensitive tickets in an incident cluster at once,
    while preserving every individual ticket ID and sending each citizen an individual localized update.
    """
    q = db.query(LiveGrievance).filter(
        LiveGrievance.incident_group_id == incident_group_id,
        LiveGrievance.sensitive.isnot(True),
        LiveGrievance.identity_hiding.isnot(True),
        LiveGrievance.status.notin_(["Resolved", "Closed"]),
    )
    if current_user.role == "officer":
        if not current_user.department_id:
            raise HTTPException(status_code=403, detail="Officer has no assigned department.")
        q = q.filter(LiveGrievance.department_id == current_user.department_id)

    tickets = q.all()
    if not tickets:
        raise HTTPException(status_code=404, detail="No open non-sensitive tickets found in this cluster for your scope.")

    target_status = (payload.status or "In Progress").strip()
    is_resolving = target_status.lower() in ("resolved", "closed", "fixed")
    if is_resolving:
        target_status = "Resolved"

    if is_resolving:
        from photo_evidence import requires_photo_proof, verify_and_record_photo, record_officer_photo_warning
        needs_photo = any(
            str(getattr(t, "evidence_mode", "") or "").strip().lower() == "before_after" and requires_photo_proof(t)
            for t in tickets
        )
        if needs_photo and not payload.after_fix_photo_url:
            raise HTTPException(
                status_code=400,
                detail="After-fix photo proof is required to resolve tickets in this cluster.",
            )
        if payload.after_fix_photo_url:
            rep = tickets[0]
            pe_res = verify_and_record_photo(
                db,
                grievance_id=rep.grievance_id,
                image_b64=payload.after_fix_photo_url,
                role="after",
                expected_lat=getattr(rep, "gps_latitude", None),
                expected_lon=getattr(rep, "gps_longitude", None),
                complaint_created_at=getattr(rep, "submission_date", None),
            )
            if pe_res.get("verdict") == "SUSPICIOUS":
                w = record_officer_photo_warning(db, getattr(current_user, "user_id", "unknown"), rep.grievance_id, "SUSPICIOUS", pe_res.get("reasons", []))
                raise HTTPException(status_code=400, detail=f"Photo proof rejected (SUSPICIOUS): {'; '.join(pe_res.get('reasons', []))}. {w['warning_message']}")
            if needs_photo and pe_res.get("verdict") == "UNCERTAIN":
                w = record_officer_photo_warning(db, getattr(current_user, "user_id", "unknown"), rep.grievance_id, "UNCERTAIN", pe_res.get("reasons", []))
                raise HTTPException(status_code=409, detail=f"Photo metadata missing (UNCERTAIN). Held for human review. {w['warning_message']}")

    from agents.action_agent import ActionAgent
    from linked_tasks import can_close_grievance
    action_agent = ActionAgent()
    action_agent.ensure_tables()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    updated_ids: List[str] = []
    skipped: List[Dict[str, Any]] = []

    for tk in tickets:
        if is_resolving:
            ok_close, blocking = can_close_grievance(db, tk.grievance_id)
            if not ok_close:
                skipped.append({"grievance_id": tk.grievance_id, "reason": f"Blocked by linked tasks {blocking}"})
                continue

        prev_st = tk.status
        eff_lang = (getattr(tk, "detected_language", None) or getattr(tk, "original_language", None) or "en").strip().lower()
        raw_msg = (payload.resolution_text or "").strip() or (
            "Resolved via cluster-wide action by duty officer." if is_resolving else "Cluster inspection & work in progress."
        )
        loc_msg = action_agent.localize_message(raw_msg, eff_lang)

        tk.status = target_status
        tk.resolution_text = loc_msg
        if is_resolving:
            tk.resolution_date = now_str
            tk.awaiting_confirmation_since = None
            tk.resolution_actor = current_user.role.upper()
            open_reqs = db.query(InfoRequest).filter(InfoRequest.grievance_id == tk.grievance_id, InfoRequest.status == "OPEN").all()
            for req in open_reqs:
                req.status = "RESOLVED"
                req.answered_at = now_str

        db.add(ComplaintStatusHistory(
            grievance_id=tk.grievance_id,
            previous_status=prev_st,
            new_status=target_status,
            stage_name="Cluster Resolved by Department" if is_resolving else "Cluster Progress Update",
            description=action_agent.localize_message(
                f"Updated as part of cluster {incident_group_id}: {raw_msg}",
                eff_lang,
            ),
            remarks=loc_msg,
            updated_by=current_user.name,
            updated_by_role=current_user.role.upper(),
            department_id=tk.department_id,
            timestamp=now_str,
            is_public=True,
            supporting_photo_url=payload.after_fix_photo_url if payload.after_fix_photo_url else None,
        ))
        db.commit()
        db.refresh(tk)

        try:
            dept_obj = db.query(Department).filter(Department.department_id == tk.department_id).first()
            action_agent.send_status_notifications(
                db=db,
                ticket=tk,
                dept_obj=dept_obj,
                assignee=current_user.name,
                event_type="RESOLVED" if is_resolving else "STATUS_UPDATE",
                language=eff_lang,
            )
        except Exception as notif_err:
            print(f"[ClusterBulkUpdate] Notification note for {tk.grievance_id}: {notif_err}")

        AuditLogger.log(
            db=db,
            actor=current_user.role.upper(),
            grievance_id=tk.grievance_id,
            tool_action="BULK_CLUSTER_UPDATE",
            policy_rule="NO_SILENT_DROPS_INDIVIDUAL_NOTIFY",
            reasoning=f"Updated {tk.grievance_id} to '{target_status}' via cluster {incident_group_id} by {current_user.name}. Individual citizen notified in '{eff_lang}'.",
            confidence=1.0,
        )
        if is_resolving:
            rag_agent.index_resolved_ticket(tk, db=db)

        updated_ids.append(tk.grievance_id)

    return {
        "incident_group_id": incident_group_id,
        "status": target_status,
        "updated_count": len(updated_ids),
        "updated_ids": updated_ids,
        "skipped": skipped,
    }


@app.get("/api/grievances/{grievance_id}/info-requests", response_model=List[InfoRequestOut])
def list_info_requests(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "field_worker", "admin", "supervisor", "senior")),
):
    """Lists information requests for a grievance (scoped strictly to ticket owner, assigned dept officer, or admin)."""
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Live grievance not found")
    if current_user.role == "citizen":
        ch = hash_contact(current_user.phone)
        owns = (ticket.citizen_user_id == current_user.user_id) or (ch and ticket.citizen_contact_hash == ch)
        if not owns:
            raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another citizen.")
    elif current_user.role == "officer":
        if not current_user.department_id or ticket.department_id != current_user.department_id:
            raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another department.")
    return (
        db.query(InfoRequest)
        .filter(InfoRequest.grievance_id == grievance_id)
        .order_by(InfoRequest.id.asc())
        .all()
    )


@app.post("/api/grievances/{grievance_id}/info-requests", response_model=InfoRequestOut, status_code=status.HTTP_201_CREATED)
def create_officer_info_request(
    grievance_id: str,
    payload: InfoRequestCreate,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "supervisor", "senior", "admin")),
):
    """Officer (own department) or Admin requests more information from the citizen on the same ticket."""
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Live grievance not found")
    if isinstance(current_user, AuthPrincipal) and current_user.role == "officer":
        if not current_user.department_id or ticket.department_id != current_user.department_id:
            raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another department.")

    req_type = (payload.type or "").strip().upper()
    if req_type not in _VALID_INFO_REQUEST_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid request type '{payload.type}'. Allowed: {', '.join(sorted(_VALID_INFO_REQUEST_TYPES))}",
        )

    is_protected = bool(ticket.sensitive or ticket.identity_hiding)
    if is_protected and req_type in ("GPS", "PHOTO"):
        raise HTTPException(
            status_code=403,
            detail="GPS and photo requests are blocked on protected/sensitive tickets.",
        )

    already_open = (
        db.query(InfoRequest)
        .filter(
            InfoRequest.grievance_id == grievance_id,
            InfoRequest.type == req_type,
            InfoRequest.status == "OPEN",
        )
        .first()
    )
    if already_open:
        raise HTTPException(status_code=400, detail=f"An OPEN {req_type} information request already exists on this ticket.")

    default_notes = {
        "LOCATION_TEXT": (
            "Please clarify only the general taluka or broad area (no exact home address needed)."
            if is_protected
            else "Please specify the exact street, landmark, or area for this complaint."
        ),
        "GPS": "Please tag the GPS location of the issue site if possible.",
        "PHOTO": "Please attach a photo of the physical issue (max 6 MB) to help field inspection.",
        "DETAILS": "Please share a brief additional description to help the department act.",
    }
    note_text = (payload.note or "").strip() or default_notes[req_type]

    return _create_info_request_with_notify(
        db=db,
        ticket=ticket,
        requested_by=current_user.user_id,
        req_type=req_type,
        note=note_text,
        actor="HUMAN_OFFICER",
        policy_rule="OFFICER_INFO_REQUEST",
    )


@app.post("/api/grievances/{grievance_id}/info-requests/{request_id}/respond")
def respond_to_info_request(
    grievance_id: str,
    request_id: int,
    payload: InfoRequestRespond,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen")),
):
    """Citizen answers or declines an OPEN information request on their own ticket (SLA clock unchanged)."""
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Live grievance not found")

    ch = hash_contact(current_user.phone)
    owns = (ticket.citizen_user_id == current_user.user_id) or (ch and ticket.citizen_contact_hash == ch)
    if not owns:
        raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another citizen.")

    info_req = (
        db.query(InfoRequest)
        .filter(InfoRequest.id == request_id, InfoRequest.grievance_id == grievance_id)
        .first()
    )
    if not info_req:
        raise HTTPException(status_code=404, detail="Information request not found")
    if info_req.status != "OPEN":
        raise HTTPException(status_code=400, detail=f"Information request is already {info_req.status}")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    action = (payload.action or "ANSWER").strip().upper()
    is_protected = bool(ticket.sensitive or ticket.identity_hiding)

    if action == "DECLINE":
        info_req.status = "DECLINED"
        info_req.answered_at = now_str
        db.commit()
        db.refresh(info_req)
        AuditLogger.log(
            db=db,
            actor="CITIZEN",
            grievance_id=grievance_id,
            tool_action="INFO_REQUEST_DECLINED",
            policy_rule="CITIZEN_INFO_DECLINED",
            reasoning=f"Citizen declined {info_req.type} request (#{info_req.id}); ticket remains open with unchanged priority/SLA.",
            confidence=None,
        )
        try:
            db.add(ComplaintStatusHistory(
                grievance_id=grievance_id,
                previous_status=ticket.status,
                new_status=ticket.status,
                stage_name="Citizen Declined Information Request",
                description=f"Citizen declined {info_req.type} request (#{info_req.id}).",
                updated_by=current_user.name or "Citizen",
                updated_by_role="CITIZEN",
                department_id=ticket.department_id,
                timestamp=now_str,
                is_public=True,
            ))
            db.commit()
        except Exception:
            db.rollback()
        _notify_department_officer(
            db,
            ticket,
            subject=f"Citizen Declined Info Request on {grievance_id}",
            body=f"Citizen declined {info_req.type} request (#{info_req.id}).",
        )
        _attach_open_info_request_counts(db, [ticket])
        _attach_other_reporters_counts(db, [ticket], current_user)
        _attach_citizen_update_hints(db, [ticket])
        return {
            "info_request": InfoRequestOut.model_validate(info_req).model_dump(),
            "ticket": _serialize_grievance_out(db, ticket),
        }

    if action != "ANSWER":
        raise HTTPException(status_code=400, detail="Invalid action. Use 'ANSWER' or 'DECLINE'.")

    if is_protected and info_req.type in ("GPS", "PHOTO"):
        raise HTTPException(status_code=403, detail="GPS and photo responses are blocked on protected/sensitive tickets.")

    answer_summary = ""
    raw_text_answer = None
    if info_req.type == "PHOTO":
        if not payload.photo_url:
            raise HTTPException(status_code=400, detail="Photo upload is required for PHOTO information request.")
        _validate_photo_size_or_400(payload.photo_url)
        from storage import store_photo_url
        ticket.photo_url = store_photo_url(
            payload.photo_url,
            grievance_id=grievance_id,
            sensitive=is_protected,
            strip_exif=is_protected,
            scope="info_request",
        )
        answer_summary = "Attached photo evidence"
    elif info_req.type == "GPS":
        if payload.gps_latitude is None or payload.gps_longitude is None:
            raise HTTPException(status_code=400, detail="GPS latitude and longitude are required.")
        ticket.gps_latitude = float(payload.gps_latitude)
        ticket.gps_longitude = float(payload.gps_longitude)
        if payload.gps_address:
            ticket.gps_address = payload.gps_address.strip()
        answer_summary = f"Tagged GPS ({ticket.gps_latitude:.4f}, {ticket.gps_longitude:.4f})"
    elif info_req.type == "LOCATION_TEXT":
        raw_loc = (payload.location_text or payload.details_text or "").strip()
        if not raw_loc:
            raise HTTPException(status_code=400, detail="Location text is required.")
        raw_text_answer = raw_loc
        info_extra_names = (
            extract_self_intro_names(ticket.original_text, ticket.complaint_text, raw_loc)
            + ([current_user.name] if isinstance(current_user, AuthPrincipal) and current_user.name else [])
        )
        safe_loc = (
            policy_agent.mask_pii(
                raw_loc,
                citizen_name=ticket.citizen_name,
                citizen_contact=ticket.citizen_contact,
                extra_names=info_extra_names,
            )["masked_text"]
            if is_protected
            else raw_loc
        )
        if not is_protected and _is_generic_locality(ticket.broad_location_locality):
            ticket.broad_location_locality = safe_loc[:120]
        ticket.original_text = f"{ticket.original_text or ticket.complaint_text}\n[Location Update]: {safe_loc}"
        ticket.original_complaint_text = ticket.original_text
        ticket.complaint_text = f"{ticket.complaint_text}\n[Location Update]: {safe_loc}"
        answer_summary = f"Location update: {safe_loc}"
    elif info_req.type == "DETAILS":
        raw_det = (payload.details_text or payload.location_text or "").strip()
        if not raw_det:
            raise HTTPException(status_code=400, detail="Details text is required.")
        raw_text_answer = raw_det
        info_extra_names = (
            extract_self_intro_names(ticket.original_text, ticket.complaint_text, raw_det)
            + ([current_user.name] if isinstance(current_user, AuthPrincipal) and current_user.name else [])
        )
        safe_det = (
            policy_agent.mask_pii(
                raw_det,
                citizen_name=ticket.citizen_name,
                citizen_contact=ticket.citizen_contact,
                locality=ticket.broad_location_locality,
                extra_names=info_extra_names,
            )["masked_text"]
            if is_protected
            else raw_det
        )
        ticket.original_text = f"{ticket.original_text or ticket.complaint_text}\n[Citizen Update]: {safe_det}"
        ticket.original_complaint_text = ticket.original_text
        ticket.complaint_text = f"{ticket.complaint_text}\n[Citizen Update]: {safe_det}"
        answer_summary = f"Additional details: {safe_det}"

    info_req.status = "ANSWERED"
    info_req.answered_at = now_str

    # Re-run credibility / evidence & sensitivity safety check after citizen answer (SLA clock untouched)
    similar_cases = rag_agent.retrieve_similar_cases(ticket.complaint_text or "", n_results=3, db=db)
    ticket.retrieved_case_ids = json.dumps([c["grievance_id"] for c in similar_cases])
    evidence_data = rag_agent.compute_evidence(similar_cases, ticket.category_id or "C001")

    if raw_text_answer and not is_protected:
        guard_check = assess_sensitivity(
            text=raw_text_answer,
            category_sensitive=bool(ticket.sensitive),
            intake_sensitive=False,
            intake_identity_hiding=bool(ticket.identity_hiding),
            similar_cases=similar_cases,
        )
        if guard_check.get("triggered"):
            ticket.sensitive = True
            ticket.identity_hiding = True
            ticket.policy_gate_status = "HUMAN_REVIEW_REQUIRED"
            ticket.status = "Pending Review"
            ticket.photo_url = None
            ticket.gps_latitude = None
            ticket.gps_longitude = None
            ticket.gps_address = None
            late_extra_names = (
                extract_self_intro_names(ticket.original_text, ticket.complaint_text, raw_text_answer)
                + ([current_user.name] if isinstance(current_user, AuthPrincipal) and current_user.name else [])
            )
            pii_m = policy_agent.mask_pii(
                ticket.complaint_text or "",
                citizen_name=ticket.citizen_name,
                citizen_contact=ticket.citizen_contact,
                locality=ticket.broad_location_locality,
                extra_names=late_extra_names,
            )
            ticket.complaint_text = pii_m["masked_text"]
            orig_m = policy_agent.mask_pii(
                ticket.original_text or ticket.complaint_text or "",
                citizen_name=ticket.citizen_name,
                citizen_contact=ticket.citizen_contact,
                locality=ticket.broad_location_locality,
                extra_names=late_extra_names,
            )
            ticket.original_text = orig_m["masked_text"]
            ticket.original_complaint_text = orig_m["masked_text"]
            ticket.ai_summary = f"Confidential {ticket.category} grievance held for mandatory human review."
            ticket.citizen_name = pii_m["masked_name"] or "[ANONYMOUS_CITIZEN]"
            ticket.citizen_contact = pii_m["masked_contact"] or "[CONFIDENTIAL_PROTECTED]"

    db.commit()
    db.refresh(info_req)
    db.refresh(ticket)

    AuditLogger.log(
        db=db,
        actor="CITIZEN",
        grievance_id=grievance_id,
        tool_action="INFO_REQUEST_ANSWERED",
        policy_rule="CITIZEN_INFO_RESPONSE",
        reasoning=f"Citizen answered {info_req.type} request (#{info_req.id}): {answer_summary}",
        confidence=None,
    )
    AuditLogger.log(
        db=db,
        actor="AI_SYSTEM",
        grievance_id=grievance_id,
        tool_action="CREDIBILITY_RECHECK",
        policy_rule="INFO_ANSWER_RECHECK",
        reasoning=f"Re-ran credibility/evidence check after {info_req.type} answer: verdict={evidence_data.get('verdict')}, score={evidence_data.get('score')}.",
        confidence=ticket.ai_confidence,
    )
    try:
        db.add(ComplaintStatusHistory(
            grievance_id=grievance_id,
            previous_status=ticket.status,
            new_status=ticket.status,
            stage_name="Citizen Provided Requested Information",
            description=f"Citizen responded to {info_req.type} request: {answer_summary}",
            updated_by=current_user.name or "Citizen",
            updated_by_role="CITIZEN",
            department_id=ticket.department_id,
            timestamp=now_str,
            is_public=True,
        ))
        db.commit()
    except Exception:
        db.rollback()
    _notify_department_officer(
        db,
        ticket,
        subject=f"Citizen Answered Info Request on {grievance_id}",
        body=f"Citizen answered {info_req.type} request: {answer_summary}",
    )

    _attach_open_info_request_counts(db, [ticket])
    _attach_other_reporters_counts(db, [ticket], current_user)
    _attach_citizen_update_hints(db, [ticket])
    return {
        "info_request": InfoRequestOut.model_validate(info_req).model_dump(),
        "ticket": _serialize_grievance_out(db, ticket),
    }

@app.post("/api/work-orders")
def dispatch_work_order(
    request: WorkOrderRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin", "supervisor"))
):
    """
    Mock Webhook Dispatcher:
    Simulates sending work-order payload to department field teams and logs AI_SYSTEM audit entry.
    Ensures model honesty: logs 'sla-empirical-baseline-v1' and empirical risk confidence for SLA alerts.
    """
    if isinstance(current_user, AuthPrincipal) and current_user.role == "officer":
        if request.grievance_id:
            ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == request.grievance_id).first()
            if ticket:
                ensure_ticket_access(current_user, ticket, write=True)
            else:
                ensure_department_access(current_user, request.department_id, write=True)
        else:
            ensure_department_access(current_user, request.department_id, write=True)
    work_order_id = f"WO-{uuid.uuid4().hex[:8].upper()}"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    model_name = "action-webhook-v1"
    conf = None
    sla_risk = None
    sla_sample = None
    if request.payload and isinstance(request.payload, dict):
        if "model" in request.payload:
            model_name = request.payload["model"]
        elif request.payload.get("event") in ("SLA_BREACH_RISK_ALERT", "SLA_OVERDUE_ESCALATION"):
            model_name = "sla-empirical-baseline-v1"
            conf = None # Statistical delay risk is not AI model confidence
        if "risk" in request.payload:
            try:
                sla_risk = float(request.payload["risk"])
            except (ValueError, TypeError):
                pass
        if "based_on_cases" in request.payload:
            try:
                sla_sample = int(request.payload["based_on_cases"])
            except (ValueError, TypeError):
                pass

    AuditLogger.log(
        db=db,
        actor="AI_SYSTEM",
        grievance_id=request.grievance_id,
        tool_action="DISPATCH_MOCK_WEBHOOK",
        policy_rule="AUTOMATED_ACTION_TOOL",
        reasoning=f"Dispatched {request.action_type} for Department {request.department_id} in {request.taluka} ({request.locality}). Order ID: {work_order_id}.",
        confidence=conf,
        risk_score=sla_risk,
        sample_size=sla_sample,
        model=model_name
    )

    return {
        "status": "DISPATCHED",
        "work_order_id": work_order_id,
        "grievance_id": request.grievance_id,
        "department_id": request.department_id,
        "timestamp": now_str,
        "message": f"Field inspection order successfully dispatched via department webhook mock."
    }

# -------------------------------------------------------------
# Phase 2: Predictive SLA Risk & Scheduler Endpoints
# -------------------------------------------------------------

@app.get("/api/sla/risk/{grievance_id}", response_model=SLARiskOut)
def get_sla_risk_by_id(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "admin", "supervisor", "senior", "developer"))
):
    """
    Returns real-time predictive SLA delay risk, dynamic alert tier (Green/Yellow/Orange/Red),
    sample size, fallback hierarchy level used, similar case IDs, and overdue status.
    Never auto-closes or alters grievance status.
    """
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        if current_user.role == "citizen":
            raise HTTPException(status_code=403, detail="Access denied")
        ticket = db.query(GrievanceHistory).filter(GrievanceHistory.grievance_id == grievance_id).first()
        if not ticket:
            raise HTTPException(status_code=404, detail="Grievance not found")
        ensure_department_access(current_user, ticket.department_id, write=False)
    else:
        ensure_ticket_access(current_user, ticket, write=False)

    is_sensitive = bool(getattr(ticket, "sensitive", False) or getattr(ticket, "identity_hiding", False))

    sla_calc = sla_predictor.calculate_sla(
        submission_date_str=ticket.submission_date,
        sla_days=ticket.sla_days,
        category_id=ticket.category_id,
        taluka=ticket.broad_location_taluka,
        department_id=ticket.department_id,
        sensitive=is_sensitive
    )

    if is_sensitive:
        suggested_action = "CONFIDENTIAL_INTERNAL_FLAG: Private supervisory SLA review required."
    else:
        suggested_action = sla_predictor.get_suggested_action(
            tier=sla_calc["alert_tier"],
            is_overdue=sla_calc["is_already_breached"],
            days_overdue=sla_calc["days_overdue"],
            category=ticket.category or "Civic Service",
            dept_id=ticket.department_id or "D001"
        )

    target_tier = "OVERDUE" if sla_calc["is_already_breached"] else sla_calc["alert_tier"]

    # Verify if stored pre-mortem matches current computed facts, or regenerate if stale
    # Read-only developer role: never generate, clear, or commit anything.
    if isinstance(ticket, LiveGrievance) and current_user.role != "developer":
        if target_tier in ("ORANGE", "RED", "OVERDUE"):
            facts_match = sla_predictor.premortem_matches_facts(
                stored_tier=getattr(ticket, "sla_alert_tier", None),
                stored_risk=getattr(ticket, "sla_premortem_risk", None),
                stored_sample_size=getattr(ticket, "sla_premortem_sample_size", None),
                stored_breach_count=getattr(ticket, "sla_premortem_breach_count", None),
                stored_days_elapsed=getattr(ticket, "sla_premortem_days_elapsed", None),
                current_tier=target_tier,
                current_risk=sla_calc["risk"],
                current_sample_size=sla_calc["sample_size"],
                current_breach_count=sla_calc["breach_count"],
                current_days_elapsed=sla_calc.get("days_elapsed", 0.0)
            )
            if not ticket.sla_premortem_explanation or not facts_match:
                pm_res = sla_predictor.generate_premortem_explanation(
                    risk=sla_calc["risk"],
                    sample_size=sla_calc["sample_size"],
                    breach_count=sla_calc["breach_count"],
                    fallback_level=sla_calc["fallback_level_used"],
                    days_elapsed=sla_calc.get("days_elapsed", 0.0),
                    sla_days=sla_calc["sla_days"],
                    tier=target_tier,
                    category=None if is_sensitive else getattr(ticket, "category", None),
                    category_id=None if is_sensitive else getattr(ticket, "category_id", None),
                    taluka=None if is_sensitive else getattr(ticket, "broad_location_taluka", None),
                    department_id=getattr(ticket, "department_id", None),
                    grievance_id=ticket.grievance_id,
                    db=db,
                    sensitive=is_sensitive
                )
                ticket.sla_premortem_explanation = pm_res.get("premortem_explanation")
                ticket.sla_premortem_actor = pm_res.get("premortem_actor")
                ticket.sla_premortem_risk = round(sla_calc["risk"], 4)
                ticket.sla_premortem_sample_size = sla_calc["sample_size"]
                ticket.sla_premortem_breach_count = sla_calc["breach_count"]
                ticket.sla_premortem_days_elapsed = round(sla_calc.get("days_elapsed", 0.0), 2)
                ticket.sla_risk_score = sla_calc["risk"]
                ticket.sla_alert_tier = sla_calc["alert_tier"]
                if sla_calc["sla_breach_risk"]:
                    ticket.sla_breach_risk = True
                ticket.elapsed_ratio = sla_calc["elapsed_ratio"]
                db.commit()
        elif target_tier in ("GREEN", "YELLOW") and not sla_calc["is_already_breached"]:
            if ticket.sla_premortem_explanation:
                ticket.sla_premortem_explanation = None
                ticket.sla_premortem_actor = None
                ticket.sla_premortem_risk = None
                ticket.sla_premortem_sample_size = None
                ticket.sla_premortem_breach_count = None
                ticket.sla_premortem_days_elapsed = None
                db.commit()

    mask_dev = (current_user.role == "developer" and is_sensitive)
    return {
        "grievance_id": ticket.grievance_id,
        "category_id": "[PROTECTED]" if mask_dev else ticket.category_id,
        "taluka": "[PROTECTED_LOCATION]" if mask_dev else ticket.broad_location_taluka,
        "department_id": ticket.department_id,
        "sla_days": sla_calc["sla_days"],
        "sla_due_date": sla_calc["sla_due_date"],
        "elapsed_ratio": sla_calc["elapsed_ratio"],
        "hours_remaining": sla_calc["hours_remaining"],
        "base_risk": sla_calc["base_risk"],
        "raw_risk": sla_calc.get("raw_risk", sla_calc["base_risk"]),
        "risk": sla_calc["risk"],
        "alert_tier": sla_calc["alert_tier"],
        "status_label": sla_calc["status_label"],
        "is_already_breached": sla_calc["is_already_breached"],
        "days_overdue": sla_calc["days_overdue"],
        "sample_size": sla_calc["sample_size"],
        "breach_count": sla_calc["breach_count"],
        "fallback_level_used": sla_calc["fallback_level_used"],
        "neutral_prior": sla_calc["neutral_prior"],
        "suggested_action": suggested_action,
        "similar_case_ids": [] if mask_dev else sla_calc.get("case_ids", [])[:5],
        "premortem_explanation": getattr(ticket, "sla_premortem_explanation", None),
        "premortem_actor": getattr(ticket, "sla_premortem_actor", None),
        "label": "ESTIMATE" if not sla_calc["is_already_breached"] else "OVERDUE"
    }

@app.post("/api/sla/premortem/{grievance_id}", response_model=PreMortemResponse)
def get_or_generate_premortem(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin", "supervisor", "senior", "developer"))
):
    """
    Phase 4: Pre-Mortem Explanation Generation Endpoint
    ---------------------------------------------------
    - For Orange, Red, or Overdue grievances, generates (or retrieves cached) 2-sentence explanation.
    - Strictly obeys 2 sentences: (1) why delayed based on empirical facts, (2) 1 recommended action.
    - LLM never calculates risk; always labeled ESTIMATE.
    - Green/Yellow returns premortem_generated=False.
    """
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        ticket = db.query(GrievanceHistory).filter(GrievanceHistory.grievance_id == grievance_id).first()
        if not ticket:
            raise HTTPException(status_code=404, detail="Grievance not found")
        ensure_department_access(current_user, ticket.department_id, write=True)
    else:
        ensure_ticket_access(current_user, ticket, write=True)

    is_sensitive = bool(getattr(ticket, "sensitive", False) or getattr(ticket, "identity_hiding", False))

    sla_calc = sla_predictor.calculate_sla(
        submission_date_str=ticket.submission_date,
        sla_days=ticket.sla_days,
        category_id=ticket.category_id,
        taluka=ticket.broad_location_taluka,
        department_id=ticket.department_id,
        sensitive=is_sensitive
    )

    tier = "OVERDUE" if sla_calc["is_already_breached"] else sla_calc["alert_tier"]

    # Cache check - return persisted pre-mortem if already generated and facts match
    if (
        isinstance(ticket, LiveGrievance)
        and ticket.sla_premortem_explanation
        and sla_predictor.premortem_matches_facts(
            stored_tier=getattr(ticket, "sla_alert_tier", None),
            stored_risk=getattr(ticket, "sla_premortem_risk", None),
            stored_sample_size=getattr(ticket, "sla_premortem_sample_size", None),
            stored_breach_count=getattr(ticket, "sla_premortem_breach_count", None),
            stored_days_elapsed=getattr(ticket, "sla_premortem_days_elapsed", None),
            current_tier=tier,
            current_risk=sla_calc["risk"],
            current_sample_size=sla_calc["sample_size"],
            current_breach_count=sla_calc["breach_count"],
            current_days_elapsed=sla_calc.get("days_elapsed", 0.0)
        )
    ):
        return {
            "grievance_id": ticket.grievance_id,
            "tier": tier,
            "premortem_explanation": ticket.sla_premortem_explanation,
            "premortem_actor": ticket.sla_premortem_actor,
            "premortem_generated": True,
            "label": "ESTIMATE",
            "computed_facts": {
                "tier": tier,
                "risk": round(sla_calc["risk"], 4),
                "sample_size": sla_calc["sample_size"],
                "breach_count": sla_calc["breach_count"],
                "fallback_level": sla_calc["fallback_level_used"],
                "days_elapsed": round(sla_calc.get("days_elapsed", 0.0), 2),
                "sla_days": sla_calc["sla_days"],
                "category": "Confidential" if is_sensitive else (getattr(ticket, "category", None) or "Civic Service"),
                "taluka": None if is_sensitive else getattr(ticket, "broad_location_taluka", None),
                "department_id": getattr(ticket, "department_id", None)
            }
        }

    # Generate pre-mortem explanation (only when not cached or when facts / tier worsened)
    res = sla_predictor.generate_premortem_explanation(
        risk=sla_calc["risk"],
        sample_size=sla_calc["sample_size"],
        breach_count=sla_calc["breach_count"],
        fallback_level=sla_calc["fallback_level_used"],
        days_elapsed=sla_calc.get("days_elapsed", 0.0),
        sla_days=sla_calc["sla_days"],
        tier=tier,
        category=None if is_sensitive else getattr(ticket, "category", None),
        category_id=None if is_sensitive else getattr(ticket, "category_id", None),
        taluka=None if is_sensitive else getattr(ticket, "broad_location_taluka", None),
        department_id=getattr(ticket, "department_id", None),
        grievance_id=ticket.grievance_id,
        db=db,
        sensitive=is_sensitive
    )

    # If it is a live ticket and pre-mortem was generated, persist to database with generation facts
    if isinstance(ticket, LiveGrievance) and res.get("premortem_generated"):
        ticket.sla_premortem_explanation = res.get("premortem_explanation")
        ticket.sla_premortem_actor = res.get("premortem_actor")
        ticket.sla_premortem_risk = round(sla_calc["risk"], 4)
        ticket.sla_premortem_sample_size = sla_calc["sample_size"]
        ticket.sla_premortem_breach_count = sla_calc["breach_count"]
        ticket.sla_premortem_days_elapsed = round(sla_calc.get("days_elapsed", 0.0), 2)
        ticket.sla_risk_score = sla_calc["risk"]
        ticket.sla_alert_tier = sla_calc["alert_tier"]
        if sla_calc["sla_breach_risk"]:
            ticket.sla_breach_risk = True
        ticket.elapsed_ratio = sla_calc["elapsed_ratio"]
        db.commit()

    return {
        "grievance_id": ticket.grievance_id,
        "tier": tier,
        "premortem_explanation": res.get("premortem_explanation"),
        "premortem_actor": res.get("premortem_actor"),
        "premortem_generated": res.get("premortem_generated", False),
        "label": "ESTIMATE",
        "computed_facts": res.get("computed_facts")
    }

@app.post("/api/sla/run-scheduler")
def run_sla_scheduler(
    payload: Optional[SchedulerRunRequest] = Body(default=None),
    as_of: Optional[str] = Query(default=None),
    current_user: AuthPrincipal = Depends(require_roles(*SUPERVISOR_ROLES))
):
    """
    Manual SLA & Escalation Ladder sweep trigger sharing the database lease lock with backend/sla_worker.py.
    Supports admin-only simulated clock (`as_of`) for deterministic E7 testing and demos.
    """
    raw_as_of = (payload.as_of if payload else None) or as_of
    as_of_dt: Optional[datetime] = None
    if raw_as_of and str(raw_as_of).strip():
        if current_user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Simulated clock (as_of) is restricted to admin users.",
            )
        try:
            as_of_dt = parse_as_of_datetime(raw_as_of)
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err))

    from sla_worker import run_sla_sweep_with_lock
    return run_sla_sweep_with_lock(
        session_factory=SessionLocal,
        predictor=sla_predictor,
        webhook_dispatcher=dispatch_sla_escalation_via_action_agent,
        auto_close_fn=_auto_close_expired_confirmations,
        as_of=as_of_dt,
    )

@app.get("/api/sla/backtest")
def get_sla_backtest(
    train_ratio: float = Query(0.75, ge=0.5, le=0.9),
    enable_smoothing: bool = Query(False),
    force_recompute: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("developer"))
):
    """
    Phase 3 Proof Page Endpoint:
    Returns the time-split backtest validation results across historical + newly resolved live cases.
    """
    resolved_rows = (
        db.query(LiveGrievance)
        .filter(LiveGrievance.status.in_(["Resolved", "Closed", "AUTO_RESOLVED", "Auto-Closed"]))
        .all()
    )
    cat_sla_map = {c.category_id: int(c.sla_days or 7) for c in db.query(Category).all()}
    live_resolved_records = []
    for t in resolved_rows:
        sub_dt = sla_predictor._parse_date(t.submission_date)
        res_dt = sla_predictor._parse_date(t.resolution_date) or datetime.now()
        if not sub_dt:
            continue
        days_taken = max(0, (res_dt - sub_dt).days)
        cat_sla = cat_sla_map.get(t.category_id or "", 7)
        due_dt = sla_predictor._parse_date(t.sla_due_date)
        is_breached = bool(res_dt > due_dt) if due_dt else bool(days_taken > cat_sla)
        live_resolved_records.append({
            "grievance_id": t.grievance_id,
            "category_id": t.category_id or "UNKNOWN",
            "taluka": t.broad_location_taluka or "Unknown",
            "department_id": t.department_id or "UNKNOWN",
            "submission_date": t.submission_date,
            "resolution_date": t.resolution_date or res_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "days_taken": days_taken,
            "sla_days": cat_sla,
            "breached": is_breached,
        })
    return sla_predictor.run_backtest(
        train_ratio=train_ratio,
        enable_smoothing=enable_smoothing,
        save_results=True,
        force_recompute=force_recompute,
        live_resolved_records=live_resolved_records,
    )

@app.get("/api/audit-logs", response_model=List[AuditLogOut])
def get_audit_logs(
    grievance_id: Optional[str] = None,
    actor: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin", "supervisor", "senior", "developer"))
):
    """Returns chronological audit trail (dept-scoped for officers; protected references redacted for developer)."""
    query = db.query(AuditLog)
    if isinstance(current_user, AuthPrincipal) and (
        current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id)
    ):
        if not current_user.department_id:
            return []
        ticket_q = db.query(LiveGrievance.grievance_id).filter(
            LiveGrievance.department_id == current_user.department_id
        )
        if current_user.role == "officer":
            ticket_q = ticket_q.filter(
                LiveGrievance.assigned_officer_id == current_user.user_id,
                (LiveGrievance.escalation_level.is_(None))
                | (LiveGrievance.escalation_level == "")
                | (LiveGrievance.escalation_level == "OFFICER"),
            )
        dept_ids = {t.grievance_id for t in ticket_q.all()}
        query = query.filter(AuditLog.grievance_id.in_(dept_ids))
    if grievance_id:
        query = query.filter(AuditLog.grievance_id == grievance_id)
    if actor:
        query = query.filter(AuditLog.actor == actor)
    rows = query.order_by(desc(AuditLog.log_id)).offset(offset).limit(limit).all()
    if current_user.role == "developer":
        protected_ids = {
            t.grievance_id
            for t in db.query(LiveGrievance).filter(
                (LiveGrievance.sensitive == True) | (LiveGrievance.identity_hiding == True)
            ).all()
        }
        masked_rows = []
        for r in rows:
            d = AuditLogOut.model_validate(r).model_dump()
            if r.grievance_id in protected_ids and d.get("reasoning"):
                d["reasoning"] = policy_agent.mask_pii(d["reasoning"])["masked_text"]
            masked_rows.append(d)
        return masked_rows
    return rows


@app.get("/api/audit-logs/export")
def export_audit_logs(
    format: str = Query("csv", description="Export format: csv or pdf"),
    grievance_id: Optional[str] = None,
    actor: Optional[str] = None,
    limit: int = Query(500, ge=1, le=2000),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin", "supervisor")),
):
    """Exports audit logs in CSV or PDF with the exact same role/department scoping as /api/reports/weekly."""
    from report_generator import generate_audit_log_csv, generate_audit_log_pdf

    fmt = (format or "csv").strip().lower()
    if fmt not in ("csv", "pdf"):
        raise HTTPException(status_code=400, detail="Unsupported export format. Use 'csv' or 'pdf'.")

    query = db.query(AuditLog)
    scope_label = "All Departments"
    if isinstance(current_user, AuthPrincipal) and (
        current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id)
    ):
        if not current_user.department_id:
            raise HTTPException(status_code=403, detail="Account has no assigned department.")
        scope_label = f"Department {current_user.department_id}"
        ticket_q = db.query(LiveGrievance.grievance_id).filter(
            LiveGrievance.department_id == current_user.department_id
        )
        if current_user.role == "officer":
            ticket_q = ticket_q.filter(
                LiveGrievance.assigned_officer_id == current_user.user_id,
                (LiveGrievance.escalation_level.is_(None))
                | (LiveGrievance.escalation_level == "")
                | (LiveGrievance.escalation_level == "OFFICER"),
            )
        dept_ids = {t.grievance_id for t in ticket_q.all()}
        query = query.filter(AuditLog.grievance_id.in_(dept_ids))

    if grievance_id:
        query = query.filter(AuditLog.grievance_id == grievance_id)
    if actor:
        query = query.filter(AuditLog.actor == actor)

    rows = query.order_by(desc(AuditLog.log_id)).limit(limit).all()
    protected_ids = {
        t.grievance_id
        for t in db.query(LiveGrievance.grievance_id).filter(
            (LiveGrievance.sensitive == True) | (LiveGrievance.identity_hiding == True)
        ).all()
    }
    serialized: List[Dict[str, Any]] = []
    for r in rows:
        item = AuditLogOut.model_validate(r).model_dump()
        if r.grievance_id in protected_ids and item.get("reasoning"):
            item["reasoning"] = policy_agent.mask_pii(item["reasoning"])["masked_text"]
        serialized.append(item)

    stamp = datetime.now().strftime("%Y%m%d")
    if fmt == "pdf":
        pdf_bytes = generate_audit_log_pdf(serialized, scope_label=scope_label)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename=audit_log_export_{stamp}.pdf",
                "Access-Control-Expose-Headers": "Content-Disposition",
            },
        )

    csv_bytes = generate_audit_log_csv(serialized)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=audit_log_export_{stamp}.csv",
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


# -------------------------------------------------------------
# Role-Based Auth, Admin & Developer Endpoints
# -------------------------------------------------------------

@app.post("/api/auth/signup", response_model=AuthSessionOut, status_code=status.HTTP_201_CREATED)
def citizen_signup(payload: CitizenSignupRequest, db: Session = Depends(get_db)):
    """Public sign-up creates citizen accounts ONLY. Officers can only be created by Admin."""
    name = (payload.name or "").strip()
    phone_norm = normalize_contact(payload.phone)
    password = payload.password or ""
    clean_email = (getattr(payload, "email", None) or "").strip().lower() or None

    if len(name) < 2:
        raise HTTPException(status_code=400, detail="Full name is required.")
    if len(re.sub(r"\D", "", payload.phone or "")) < 8:
        raise HTTPException(status_code=400, detail="Valid phone number (at least 8 digits) is required.")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
    if clean_email and ("@" not in clean_email or "." not in clean_email.split("@")[-1]):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    candidates = contact_lookup_candidates(payload.phone)
    existing = db.query(User).filter(
        (User.phone.in_(candidates)) | (User.username.in_(candidates))
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this phone number already exists.")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    uid = f"USR-CIT-{uuid.uuid4().hex[:8].upper()}"
    user_row = User(
        user_id=uid,
        role="citizen",
        name=name,
        phone=phone_norm,
        email=clean_email,
        username=phone_norm,
        department_id=None,
        password_hash=hash_password(password),
        is_active=True,
        created_by="SELF_SIGNUP",
        created_at=now_str,
    )
    db.add(user_row)
    db.commit()

    principal = AuthPrincipal(
        user_id=uid,
        role="citizen",
        name=name,
        username=phone_norm,
        phone=phone_norm,
        email=clean_email,
    )
    token = create_auth_session(db, principal)

    AuditLogger.log(
        db=db,
        actor="CITIZEN",
        grievance_id=None,
        tool_action="AUTH_CITIZEN_SIGNUP",
        policy_rule="SELF_SERVICE_CITIZEN_REGISTRATION",
        reasoning=f"Citizen account created: {uid}.",
        confidence=None,
    )
    return AuthSessionOut(token=token, user=AuthUserOut(**principal.model_dump()))


@app.post("/api/auth/login", response_model=AuthSessionOut)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    _rl: None = Depends(rate_limit_ip("auth_login", per_ip=120)),
):
    """
    Unified role-routed login endpoint with 5-attempt lockout protection.
    Admin & Developer credentials are validated exclusively from .env hashes.
    """
    identifier = (payload.identifier or "").strip()
    password = payload.password or ""
    if not identifier or not password:
        raise HTTPException(status_code=400, detail="Identifier and password are required.")

    check_login_lockout(db, identifier, request)

    # 1. Check .env Admin / Developer hashes first (routed cleanly regardless of UI toggle)
    env_principal = authenticate_env_role(identifier, password)
    if env_principal:
        clear_login_failures(db, identifier, request)
        token = create_auth_session(db, env_principal)
        AuditLogger.log(
            db=db,
            actor=env_principal.role.upper(),
            grievance_id=None,
            tool_action="AUTH_LOGIN_SUCCESS",
            policy_rule="ENV_HASH_ROLE_AUTH",
            reasoning=f"{env_principal.role} signed in.",
            confidence=None,
        )
        return AuthSessionOut(token=token, user=AuthUserOut(**env_principal.model_dump()))

    # 2. Check database users (citizen / officer) by phone or username
    candidates = contact_lookup_candidates(identifier)
    user_row = db.query(User).filter(
        (User.username.in_(candidates)) | (User.phone.in_(candidates))
    ).first()

    if not user_row or not verify_password(password, user_row.password_hash):
        record_login_failure(db, identifier, request)
        raise HTTPException(status_code=401, detail="Invalid credentials.")

    if not user_row.is_active:
        raise HTTPException(status_code=403, detail="Account has been disabled by administrator.")

    clear_login_failures(db, identifier, request)
    dept_name = None
    if user_row.department_id:
        dept_row = db.query(Department).filter(Department.department_id == user_row.department_id).first()
        dept_name = dept_row.department_name if dept_row else None
    principal = AuthPrincipal(
        user_id=user_row.user_id,
        role=user_row.role,
        name=user_row.name,
        username=user_row.username,
        phone=user_row.phone,
        email=getattr(user_row, "email", None),
        department_id=user_row.department_id,
        department_name=dept_name,
        must_change_password=bool(getattr(user_row, "must_change_password", False)),
    )
    token = create_auth_session(db, principal)
    AuditLogger.log(
        db=db,
        actor=user_row.role.upper(),
        grievance_id=None,
        tool_action="AUTH_LOGIN_SUCCESS",
        policy_rule="DB_USER_TOKEN_AUTH",
        reasoning=f"{user_row.role} {user_row.user_id} signed in.",
        confidence=None,
    )
    return AuthSessionOut(token=token, user=AuthUserOut(**principal.model_dump()))


def _hash_otp_code(phone_norm: str, otp: str) -> str:
    return hashlib.sha256(f"{phone_norm}:{otp.strip()}".encode("utf-8")).hexdigest()


@app.post("/api/auth/citizen/otp/request")
def request_citizen_otp(payload: CitizenOTPRequest, db: Session = Depends(get_db)):
    """Generates a 6-digit single-use OTP challenge for citizen phone sign-in (5-minute TTL)."""
    digits = re.sub(r"\D", "", str(payload.phone or ""))
    if len(digits) < 8:
        raise HTTPException(status_code=400, detail="Valid phone number (at least 8 digits) is required.")
    phone_norm = normalize_contact(payload.phone)

    existing_non_cit = db.query(User).filter(
        (User.phone == phone_norm) | (User.username == phone_norm),
        User.role != "citizen",
    ).first()
    if existing_non_cit:
        raise HTTPException(status_code=403, detail="OTP login is available exclusively for citizen accounts.")

    db.query(CitizenOTP).filter(
        CitizenOTP.phone == phone_norm,
        CitizenOTP.consumed.is_(False),
    ).update({"consumed": True}, synchronize_session=False)

    otp_code = f"{secrets.randbelow(900000) + 100000}"
    now_dt = datetime.now()
    expires_dt = now_dt + timedelta(minutes=5)
    challenge = CitizenOTP(
        phone=phone_norm,
        otp_hash=_hash_otp_code(phone_norm, otp_code),
        attempts=0,
        expires_at=expires_dt.strftime("%Y-%m-%d %H:%M:%S"),
        consumed=False,
        created_at=now_dt.strftime("%Y-%m-%d %H:%M:%S"),
    )
    db.add(challenge)
    db.commit()

    print(f"[CitizenOTP] Demo verification code generated for phone ending ****{phone_norm[-4:]}")
    AuditLogger.log(
        db=db,
        actor="CITIZEN",
        grievance_id=None,
        tool_action="AUTH_OTP_REQUESTED",
        policy_rule="CITIZEN_PHONE_OTP_CHALLENGE",
        reasoning=f"Generated 5-minute OTP challenge for citizen phone ****{phone_norm[-4:]}.",
        confidence=None,
    )

    existing_citizen = (
        db.query(User)
        .filter(User.role == "citizen", User.phone.in_(contact_lookup_candidates(phone_norm)))
        .first()
    )
    is_demo_account = (
        existing_citizen is None
        or (existing_citizen.created_by or "") in ("SEED_DEMO", "DEMO_SEED", "PYTEST", "OTP_DEMO")
    )
    allow_demo_otp = (
        os.getenv("EXPOSE_DEMO_OTP", "true").strip().lower() != "false"
        and is_demo_account
    )

    resp: Dict[str, Any] = {
        "status": "otp_sent",
        "phone": phone_norm,
        "expires_in_seconds": 300,
        "is_demo_otp": allow_demo_otp,
        "message": (
            "6-digit demo verification OTP generated (demo mode)."
            if allow_demo_otp
            else "6-digit verification OTP sent to your mobile number."
        ),
    }
    if allow_demo_otp:
        resp["demo_otp"] = otp_code
    return resp


@app.post("/api/auth/citizen/otp/verify", response_model=AuthSessionOut)
def verify_citizen_otp(
    payload: CitizenOTPVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Verifies a citizen phone OTP challenge and issues a citizen session token."""
    digits = re.sub(r"\D", "", str(payload.phone or ""))
    if len(digits) < 8:
        raise HTTPException(status_code=400, detail="Valid phone number (at least 8 digits) is required.")
    phone_norm = normalize_contact(payload.phone)
    otp_input = re.sub(r"\D", "", str(payload.otp or ""))
    if len(otp_input) != 6:
        raise HTTPException(status_code=400, detail="Please enter the 6-digit OTP code.")

    challenge = (
        db.query(CitizenOTP)
        .filter(CitizenOTP.phone == phone_norm, CitizenOTP.consumed.is_(False))
        .order_by(CitizenOTP.id.desc())
        .first()
    )
    if not challenge:
        raise HTTPException(status_code=401, detail="No active OTP challenge found. Request a new code.")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if challenge.expires_at < now_str:
        challenge.consumed = True
        db.commit()
        raise HTTPException(status_code=401, detail="OTP has expired. Please request a new code.")

    if (challenge.attempts or 0) >= 5:
        challenge.consumed = True
        db.commit()
        raise HTTPException(status_code=429, detail="Too many incorrect OTP attempts. Request a new code.")

    expected_hash = _hash_otp_code(phone_norm, otp_input)
    if not hmac.compare_digest(challenge.otp_hash, expected_hash):
        challenge.attempts = (challenge.attempts or 0) + 1
        if challenge.attempts >= 5:
            challenge.consumed = True
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid OTP code.")

    challenge.consumed = True
    db.commit()

    candidates = contact_lookup_candidates(phone_norm)
    user_row = db.query(User).filter(
        (User.phone.in_(candidates)) | (User.username.in_(candidates))
    ).first()
    if user_row:
        if user_row.role != "citizen":
            raise HTTPException(status_code=403, detail="OTP login is restricted to citizen accounts.")
        if not user_row.is_active:
            raise HTTPException(status_code=403, detail="Account has been disabled by administrator.")
    else:
        display_name = (payload.name or "").strip()
        if len(display_name) < 2:
            display_name = f"Citizen ({phone_norm[-4:]})"
        uid = f"USR-CIT-{uuid.uuid4().hex[:8].upper()}"
        user_row = User(
            user_id=uid,
            role="citizen",
            name=display_name,
            phone=phone_norm,
            username=phone_norm,
            department_id=None,
            password_hash=hash_password(secrets.token_urlsafe(16)),
            is_active=True,
            created_by="OTP_SELF_SIGNUP",
            created_at=now_str,
        )
        db.add(user_row)
        db.commit()
        db.refresh(user_row)

    clear_login_failures(db, phone_norm, request)
    principal = AuthPrincipal(
        user_id=user_row.user_id,
        role="citizen",
        name=user_row.name,
        username=user_row.username,
        phone=user_row.phone,
        department_id=None,
    )
    token = create_auth_session(db, principal)
    AuditLogger.log(
        db=db,
        actor="CITIZEN",
        grievance_id=None,
        tool_action="AUTH_OTP_LOGIN_SUCCESS",
        policy_rule="CITIZEN_PHONE_OTP_VERIFIED",
        reasoning=f"Citizen {user_row.user_id} signed in via phone OTP.",
        confidence=None,
    )
    return AuthSessionOut(token=token, user=AuthUserOut(**principal.model_dump()))


@app.post("/api/auth/guest", response_model=AuthSessionOut)
def guest_login(
    db: Session = Depends(get_db),
    _rl: None = Depends(rate_limit_ip("auth_guest", per_ip=120)),
):
    """Issues a read-only guest session token for public feed, FAQ, and ticket tracking."""
    token, principal = create_guest_session(db)
    return AuthSessionOut(token=token, user=AuthUserOut(**principal.model_dump()))


@app.post("/api/auth/logout")
def logout(authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    revoked = revoke_token(db, authorization)
    return {"status": "logged_out", "revoked": revoked}


@app.get("/api/auth/me", response_model=AuthUserOut)
def get_me(current_user: AuthPrincipal = Depends(get_current_user)):
    return AuthUserOut(**current_user.model_dump())


@app.post("/api/auth/change-password", response_model=AuthUserOut)
def change_own_password(
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(get_current_user),
):
    """Allows signed-in database users to change their password and clear must_change_password."""
    if current_user.user_id in ("ENV-ADMIN", "ENV-DEV", "MCP-SERVICE") or current_user.role == "guest":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Password changes are only supported for database-managed user accounts.",
        )

    user_row = db.query(User).filter(User.user_id == current_user.user_id).first()
    if not user_row or not user_row.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled or unavailable.")

    cur_pw = payload.current_password or ""
    new_pw = payload.new_password or ""
    if not verify_password(cur_pw, user_row.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect.")
    if len(new_pw) < 6:
        raise HTTPException(status_code=400, detail="New password must be at least 6 characters.")
    if new_pw == cur_pw:
        raise HTTPException(status_code=400, detail="New password must be different from your temporary password.")

    user_row.password_hash = hash_password(new_pw)
    user_row.must_change_password = False
    db.commit()
    db.refresh(user_row)

    AuditLogger.log(
        db=db,
        actor=user_row.role.upper(),
        grievance_id=None,
        tool_action="AUTH_PASSWORD_CHANGED",
        policy_rule="USER_SELF_SERVICE_PASSWORD_UPDATE",
        reasoning=f"User {user_row.user_id} ({user_row.username}) changed password.",
        confidence=None,
    )
    dept_name = None
    if user_row.department_id:
        dept_row = db.query(Department).filter(Department.department_id == user_row.department_id).first()
        dept_name = dept_row.department_name if dept_row else None
    return AuthUserOut(
        user_id=user_row.user_id,
        role=user_row.role,
        name=user_row.name,
        username=user_row.username,
        phone=user_row.phone,
        email=getattr(user_row, "email", None),
        department_id=user_row.department_id,
        department_name=dept_name,
        must_change_password=False,
    )


@app.patch("/api/auth/profile", response_model=AuthUserOut)
def update_own_profile(
    payload: UpdateProfileRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(get_current_user),
):
    """Allows signed-in database users (including citizens) to update their name and phone."""
    if current_user.user_id in ("ENV-ADMIN", "ENV-DEV", "MCP-SERVICE") or current_user.role == "guest":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Profile changes are only supported for registered accounts.",
        )

    user_row = db.query(User).filter(User.user_id == current_user.user_id).first()
    if not user_row or not user_row.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled or unavailable.")

    if payload.name is not None:
        clean_name = payload.name.strip()
        if len(clean_name) < 2:
            raise HTTPException(status_code=400, detail="Full name must be at least 2 characters.")
        user_row.name = clean_name

    if payload.phone is not None:
        raw_phone = payload.phone.strip()
        if len(re.sub(r"\D", "", raw_phone)) < 8:
            raise HTTPException(status_code=400, detail="Valid phone number (at least 8 digits) is required.")
        phone_norm = normalize_contact(raw_phone)
        candidates = contact_lookup_candidates(raw_phone)
        conflict = db.query(User).filter(
            User.user_id != user_row.user_id,
            (User.phone.in_(candidates)) | (User.username.in_(candidates))
        ).first()
        if conflict:
            raise HTTPException(status_code=409, detail="Another account is already using this phone number.")
        if user_row.role == "citizen" and (user_row.username == user_row.phone or not user_row.username):
            user_row.username = phone_norm
        user_row.phone = phone_norm

    if getattr(payload, "email", None) is not None:
        raw_email = payload.email.strip().lower()
        if raw_email:
            if "@" not in raw_email or "." not in raw_email.split("@")[-1]:
                raise HTTPException(status_code=400, detail="Please enter a valid email address.")
            user_row.email = raw_email
        else:
            user_row.email = None

    db.query(AuthSession).filter(
        AuthSession.user_id == user_row.user_id,
        AuthSession.revoked == False,
    ).update({
        AuthSession.display_name: user_row.name,
        AuthSession.username: user_row.username,
    })

    db.commit()
    db.refresh(user_row)

    AuditLogger.log(
        db=db,
        actor=user_row.role.upper(),
        grievance_id=None,
        tool_action="AUTH_PROFILE_UPDATED",
        policy_rule="USER_SELF_SERVICE_PROFILE_UPDATE",
        reasoning=f"User {user_row.user_id} updated profile details.",
        confidence=None,
    )
    dept_name = None
    if user_row.department_id:
        d_obj = db.query(Department).filter(Department.department_id == user_row.department_id).first()
        if d_obj:
            dept_name = d_obj.department_name

    return AuthUserOut(
        user_id=user_row.user_id,
        role=user_row.role,
        name=user_row.name,
        username=user_row.username,
        phone=user_row.phone,
        email=getattr(user_row, "email", None),
        department_id=user_row.department_id,
        department_name=dept_name,
        must_change_password=bool(user_row.must_change_password),
    )


@app.post("/api/auth/push-token")
def register_push_token(
    payload: PushTokenRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(get_current_user),
):
    """Stores a Firebase Cloud Messaging (FCM) device token for the signed-in user."""
    tok = (payload.fcm_token or "").strip()
    if len(tok) < 8:
        raise HTTPException(status_code=400, detail="Valid fcm_token is required.")
    user_row = db.query(User).filter(User.user_id == current_user.user_id).first()
    if not user_row:
        raise HTTPException(status_code=403, detail="Push tokens are supported for registered accounts.")
    user_row.fcm_token = tok
    db.commit()
    return {"status": "registered", "user_id": current_user.user_id}


from pydantic import BaseModel as _PydanticBaseModel


class UnmaskVoteRequest(_PydanticBaseModel):
    vote: str  # APPROVE | REJECT
    legal_basis: str
    case_reference: str
    justification: str


@app.get("/api/grievances/{grievance_id}/unmask-quorum")
def get_unmask_quorum(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("supervisor", "senior", "admin")),
):
    from unmask_quorum import ALLOWED_LEGAL_BASES, get_quorum_status, is_quorum_voter
    if not is_quorum_voter(current_user.role, current_user.department_id):
        raise HTTPException(
            status_code=403,
            detail="Only All-Department Supervisors, Senior Officers, and Admin can access whistleblower identity quorum.",
        )
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Grievance not found")
    status_data = get_quorum_status(db, grievance_id)
    status_data["allowed_legal_bases"] = ALLOWED_LEGAL_BASES
    status_data["has_voted"] = any(v["voter_id"] == current_user.user_id for v in status_data["votes"])
    if status_data["unmasked"]:
        u_row = db.query(User).filter(User.user_id == ticket.citizen_user_id).first() if ticket.citizen_user_id else None
        status_data["revealed_citizen_name"] = (u_row.name if u_row and u_row.name else None) or ticket.citizen_name
        status_data["revealed_citizen_contact"] = (u_row.phone if u_row and u_row.phone else None) or ticket.citizen_contact
        status_data["revealed_citizen_email"] = u_row.email if u_row else None
    return status_data


@app.post("/api/grievances/{grievance_id}/unmask-vote")
def submit_unmask_vote(
    grievance_id: str,
    payload: UnmaskVoteRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("supervisor", "senior", "admin")),
):
    from unmask_quorum import ALLOWED_LEGAL_BASES, IdentityUnmaskVote, get_quorum_status, is_quorum_voter
    if not is_quorum_voter(current_user.role, current_user.department_id):
        raise HTTPException(
            status_code=403,
            detail="Only All-Department Supervisors, Senior Officers, and Admin can vote to reveal whistleblower identity.",
        )
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Grievance not found")
    if not (ticket.sensitive or ticket.identity_hiding):
        raise HTTPException(status_code=400, detail="This complaint is not identity-protected.")

    vote_val = (payload.vote or "").strip().upper()
    if vote_val not in ("APPROVE", "REJECT"):
        raise HTTPException(status_code=400, detail="Vote must be 'APPROVE' or 'REJECT'.")

    basis = (payload.legal_basis or "").strip().upper()
    if basis not in ALLOWED_LEGAL_BASES:
        raise HTTPException(
            status_code=400,
            detail=f"Mandatory legal_basis must be one of: {', '.join(ALLOWED_LEGAL_BASES.keys())}",
        )
    ref = (payload.case_reference or "").strip()
    if len(ref) < 4:
        raise HTTPException(status_code=400, detail="Mandatory case_reference (min 4 chars, e.g. FIR/Order/Vigilance ID) is required.")
    just = (payload.justification or "").strip()
    if len(just) < 15:
        raise HTTPException(status_code=400, detail="Mandatory legal justification (min 15 chars) is required.")

    # Conflict-of-interest guard: accused person cannot vote on their own complaint
    text_blob = " ".join(filter(None, [ticket.original_text, ticket.complaint_text, ticket.ai_summary])).lower()
    voter_name_tok = (current_user.name or "").strip().lower()
    if voter_name_tok and len(voter_name_tok) >= 4 and voter_name_tok in text_blob:
        raise HTTPException(status_code=403, detail="Conflict of interest: named official cannot vote on this unmasking request.")

    existing = (
        db.query(IdentityUnmaskVote)
        .filter(IdentityUnmaskVote.grievance_id == grievance_id, IdentityUnmaskVote.voter_id == current_user.user_id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="You have already recorded your vote for this grievance.")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    row = IdentityUnmaskVote(
        grievance_id=grievance_id,
        voter_id=current_user.user_id,
        voter_name=current_user.name,
        voter_role=current_user.role,
        vote=vote_val,
        legal_basis=basis,
        case_reference=ref,
        justification=just,
        created_at=now_str,
    )
    db.add(row)
    db.commit()

    status_data = get_quorum_status(db, grievance_id)
    AuditLogger.log(
        db=db,
        actor=current_user.role.upper(),
        grievance_id=grievance_id,
        tool_action="IDENTITY_UNMASK_VOTE",
        policy_rule=basis,
        reasoning=f"{current_user.name} ({current_user.role}) voted {vote_val} under {basis} (Ref: {ref}): {just}",
        confidence=None,
    )
    if status_data["unmasked"]:
        AuditLogger.log(
            db=db,
            actor="QUORUM_SYSTEM",
            grievance_id=grievance_id,
            tool_action="IDENTITY_UNMASK_APPROVED",
            policy_rule="MAJORITY_LEGAL_QUORUM",
            reasoning=f"Majority quorum reached ({status_data['approve_count']}/{status_data['eligible_voters']}); whistleblower identity unmasked for senior/admin inquiry.",
            confidence=1.0,
        )
        u_row = db.query(User).filter(User.user_id == ticket.citizen_user_id).first() if ticket.citizen_user_id else None
        status_data["revealed_citizen_name"] = (u_row.name if u_row and u_row.name else None) or ticket.citizen_name
        status_data["revealed_citizen_contact"] = (u_row.phone if u_row and u_row.phone else None) or ticket.citizen_contact
        status_data["revealed_citizen_email"] = u_row.email if u_row else None
    status_data["allowed_legal_bases"] = ALLOWED_LEGAL_BASES
    status_data["has_voted"] = True
    return status_data


@app.post("/api/grievances/{grievance_id}/sla-extension")
def request_sla_extension(
    grievance_id: str,
    payload: SlaExtensionCreateRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "supervisor", "admin")),
):
    """Officer requests an SLA deadline extension (e.g. material/steel unavailability) for Admin approval."""
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Grievance not found")
    ensure_ticket_access(current_user, ticket, write=True)

    if ticket.status in ("Resolved", "Closed"):
        raise HTTPException(status_code=400, detail="Cannot extend SLA on an already resolved/closed ticket.")

    reason = (payload.reason or "").strip()
    if len(reason) < 5:
        raise HTTPException(status_code=400, detail="Please provide a clear reason (at least 5 characters).")

    prop_dt = parse_due_date_input(payload.proposed_due_date)
    if not prop_dt:
        raise HTTPException(status_code=400, detail="Invalid proposed_due_date. Use YYYY-MM-DD.")

    cur_dt = parse_due_date_input(ticket.sla_due_date)
    if cur_dt and prop_dt <= cur_dt:
        raise HTTPException(status_code=400, detail="Proposed due date must be later than the current SLA deadline.")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    req_row = SlaExtensionRequest(
        grievance_id=grievance_id,
        department_id=ticket.department_id,
        requested_by_id=current_user.user_id,
        requested_by_name=current_user.name,
        current_due_date=ticket.sla_due_date,
        proposed_due_date=prop_dt.strftime("%Y-%m-%d %H:%M:%S"),
        reason=reason,
        status="PENDING",
        created_at=now_str,
    )
    db.add(req_row)
    db.commit()
    db.refresh(req_row)

    AuditLogger.log(
        db=db,
        actor=current_user.role.upper(),
        grievance_id=grievance_id,
        tool_action="SLA_EXTENSION_REQUESTED",
        policy_rule="OFFICER_SLA_EXTENSION_PENDING_ADMIN",
        reasoning=f"{current_user.name} requested SLA extension to {req_row.proposed_due_date}. Reason: {reason}",
        confidence=None,
    )
    dmap = _load_department_name_map(db)
    return serialize_extension_row(req_row, dmap)


@app.get("/api/sla-extensions")
def list_sla_extensions(
    grievance_id: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "supervisor", "admin")),
):
    q = db.query(SlaExtensionRequest)
    if current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id):
        if not current_user.department_id:
            return []
        q = q.filter(SlaExtensionRequest.department_id == current_user.department_id)
    if grievance_id:
        q = q.filter(SlaExtensionRequest.grievance_id == grievance_id)
    if status_filter:
        q = q.filter(SlaExtensionRequest.status == status_filter.strip().upper())
    rows = q.order_by(desc(SlaExtensionRequest.id)).limit(100).all()
    dmap = _load_department_name_map(db)
    return [serialize_extension_row(r, dmap) for r in rows]


@app.post("/api/sla-extensions/{request_id}/decision")
def decide_sla_extension(
    request_id: int,
    payload: SlaExtensionDecisionRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("admin", "supervisor")),
):
    """Admin/Supervisor approves or rejects an officer's SLA extension request; notifies ONLY the concerned citizen on approval."""
    ext = db.query(SlaExtensionRequest).filter(SlaExtensionRequest.id == request_id).first()
    if not ext:
        raise HTTPException(status_code=404, detail="SLA extension request not found.")
    if ext.status != "PENDING":
        raise HTTPException(status_code=400, detail=f"Request is already {ext.status}.")

    decision = (payload.decision or "").strip().upper()
    if decision not in ("APPROVED", "REJECTED"):
        raise HTTPException(status_code=400, detail="Decision must be 'APPROVED' or 'REJECTED'.")

    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == ext.grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Associated grievance not found.")
    ensure_ticket_access(current_user, ticket, write=True)
    if ext.requested_by_id == current_user.user_id and current_user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="You cannot approve your own SLA extension request; it must be approved by Admin or a higher supervisor.",
        )

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ext.status = decision
    ext.reviewed_by = current_user.name
    ext.review_note = (payload.note or "").strip() or None
    ext.reviewed_at = now_str

    if decision == "APPROVED":
        if not getattr(ticket, "original_sla_due_date", None):
            ticket.original_sla_due_date = ticket.sla_due_date
        ticket.sla_due_date = ext.proposed_due_date
        new_dt = parse_due_date_input(ext.proposed_due_date)
        if new_dt and new_dt > datetime.now():
            ticket.is_overdue = False
            ticket.sla_breach_risk = False

        db.add(ComplaintStatusHistory(
            grievance_id=ticket.grievance_id,
            previous_status=ticket.status,
            new_status=ticket.status,
            stage_name="SLA Deadline Extended (Admin Approved)",
            description=f"Deadline extended to {ext.proposed_due_date[:10]} (approved by {current_user.name}). Reason: {ext.reason}",
            remarks=ext.review_note,
            updated_by=current_user.name,
            updated_by_role=current_user.role.upper(),
            department_id=ticket.department_id,
            timestamp=now_str,
            is_public=True,
        ))

        # Notify ONLY the concerned citizen (IN_APP + optional EMAIL + FCM PUSH)
        from action_models import ActionNotificationLog
        from agents.action_agent import ActionAgent
        action_agent = ActionAgent()
        action_agent.ensure_tables()
        eff_lang = (getattr(ticket, "detected_language", None) or getattr(ticket, "original_language", None) or "en").strip().lower()
        new_date_short = ext.proposed_due_date[:10]
        if eff_lang == "mr":
            subj = f"तक्रार {ticket.grievance_id}: अपेक्षित निवारण तारीख वाढवली ({new_date_short})"
            msg_body = f"तुमच्या तक्रारीची ({ticket.grievance_id}) नवीन अपेक्षित निवारण तारीख {new_date_short} आहे. कारण: {ext.reason}"
        elif eff_lang == "hi":
            subj = f"शिकायत {ticket.grievance_id}: अपेक्षित समाधान तिथि बढ़ाई गई ({new_date_short})"
            msg_body = f"आपकी शिकायत ({ticket.grievance_id}) की नई अपेक्षित समाधान तिथि {new_date_short} है। कारण: {ext.reason}"
        else:
            subj = f"Complaint {ticket.grievance_id}: Expected Deadline Updated ({new_date_short})"
            msg_body = f"Your complaint ({ticket.grievance_id}) has an approved revised deadline of {new_date_short}. Reason: {ext.reason}"

        db.add(ActionNotificationLog(
            grievance_id=ticket.grievance_id,
            channel="IN_APP",
            recipient_role="CITIZEN",
            recipient_address=ticket.citizen_user_id or "[CONCERNED_CITIZEN]",
            language=eff_lang,
            subject=subj,
            message_body=msg_body,
            delivery_status="SENT",
            created_at=now_str,
        ))

        cit_user = db.query(User).filter(User.user_id == ticket.citizen_user_id).first() if ticket.citizen_user_id else None
        if cit_user and getattr(cit_user, "email", None):
            db.add(ActionNotificationLog(
                grievance_id=ticket.grievance_id,
                channel="EMAIL",
                recipient_role="CITIZEN",
                recipient_address="[CONFIDENTIAL_PROTECTED]" if (ticket.sensitive or ticket.identity_hiding) else cit_user.email,
                language=eff_lang,
                subject=subj,
                message_body=msg_body,
                delivery_status="SIMULATED",
                created_at=now_str,
            ))
        try:
            send_fcm_push(
                db,
                grievance_id=ticket.grievance_id,
                fcm_token=getattr(cit_user, "fcm_token", None) if cit_user else None,
                title=subj,
                body=msg_body,
                language=eff_lang,
                data={"type": "SLA_EXTENSION_APPROVED", "new_due_date": new_date_short},
            )
        except Exception as _lt_err:
            print(f"[E3] list_tasks_for_department error: {_lt_err}")

    db.commit()
    db.refresh(ext)
    AuditLogger.log(
        db=db,
        actor=current_user.role.upper(),
        grievance_id=ticket.grievance_id,
        tool_action=f"SLA_EXTENSION_{decision}",
        policy_rule="ADMIN_SLA_EXTENSION_GOVERNANCE",
        reasoning=f"{current_user.name} {decision} SLA extension #{ext.id} to {ext.proposed_due_date}. Note: {ext.review_note or 'None'}",
        confidence=None,
    )
    dmap = _load_department_name_map(db)
    return serialize_extension_row(ext, dmap)


@app.get("/api/admin/officers", response_model=List[OfficerAccountOut])
def list_officers(
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles(*SUPERVISOR_ROLES))
):
    q = db.query(User)
    if current_user.role == "admin":
        q = q.filter(User.role.in_(["officer", "field_worker", "supervisor"]))
    elif current_user.role == "supervisor" and current_user.department_id:
        q = q.filter(
            User.role.in_(["officer", "field_worker"]),
            User.department_id == current_user.department_id,
        )
    else:
        q = q.filter(User.role.in_(["officer", "field_worker"]))
    rows = q.order_by(desc(User.created_at)).all()
    dmap = _load_department_name_map(db)
    return [_serialize_officer_out(db, u, dept_name_map=dmap) for u in rows]


@app.get("/api/officer/field-workers", response_model=List[OfficerAccountOut])
def list_department_field_workers(
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "supervisor", "admin"))
):
    q = db.query(User).filter(User.role == "field_worker")
    if current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id):
        if not current_user.department_id:
            return []
        q = q.filter(User.department_id == current_user.department_id)
    rows = q.order_by(desc(User.created_at)).all()
    dmap = _load_department_name_map(db)
    return [_serialize_officer_out(db, u, dept_name_map=dmap) for u in rows]


@app.post("/api/officer/field-workers", response_model=OfficerAccountOut, status_code=status.HTTP_201_CREATED)
def officer_create_field_worker(
    payload: OfficerCreateRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "supervisor", "admin"))
):
    """Allows a Department Officer (or Admin/Supervisor) to create a field_worker in their own department."""
    if current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id):
        if not current_user.department_id:
            raise HTTPException(status_code=403, detail="No assigned department.")
        dept_id = current_user.department_id
    else:
        dept_id = (payload.department_id or "").strip()
        if not dept_id:
            raise HTTPException(status_code=400, detail="Department is required.")

    name = (payload.name or "").strip()
    temp_pw = payload.temporary_password or ""
    if len(name) < 2:
        raise HTTPException(status_code=400, detail="Field worker name is required.")
    if len(temp_pw) < 6:
        raise HTTPException(status_code=400, detail="Temporary password must be at least 6 characters.")

    raw_uname = (payload.username or "").strip().lower()
    if not raw_uname:
        base_slug = re.sub(r"[^a-z0-9]+", ".", name.lower()).strip(".") or "worker"
        raw_uname = f"{base_slug}.{uuid.uuid4().hex[:4]}"
    if db.query(User).filter(User.username == raw_uname).first():
        raise HTTPException(status_code=409, detail=f"Username '{raw_uname}' already exists.")

    phone_norm = None
    if payload.phone and str(payload.phone).strip():
        digits = re.sub(r"\D", "", str(payload.phone))
        if len(digits) < 8:
            raise HTTPException(status_code=400, detail="Valid phone number (at least 8 digits) is required.")
        phone_norm = normalize_contact(payload.phone)
        if db.query(User).filter((User.phone == phone_norm) | (User.username == phone_norm)).first():
            raise HTTPException(status_code=409, detail="An account with this phone number already exists.")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    uid = f"USR-FW-{uuid.uuid4().hex[:8].upper()}"
    fw_row = User(
        user_id=uid,
        role="field_worker",
        name=name,
        phone=phone_norm,
        username=raw_uname,
        department_id=dept_id,
        password_hash=hash_password(temp_pw),
        is_active=True,
        must_change_password=bool(getattr(payload, "force_password_change", False)),
        created_by=current_user.username,
        created_at=now_str,
    )
    db.add(fw_row)
    db.commit()
    db.refresh(fw_row)

    AuditLogger.log(
        db=db,
        actor=current_user.role.upper(),
        grievance_id=None,
        tool_action="OFFICER_CREATED_FIELD_WORKER",
        policy_rule="DEPARTMENT_STAFF_PROVISIONING",
        reasoning=f"{current_user.name} created field_worker {raw_uname} in department {dept_id}.",
        confidence=None,
    )
    return _serialize_officer_out(db, fw_row)


@app.post("/api/grievances/{grievance_id}/dispatch-worker", response_model=GrievanceOut)
def dispatch_ticket_to_field_worker(
    grievance_id: str,
    payload: DispatchWorkerRequest = DispatchWorkerRequest(),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "supervisor", "admin"))
):
    """Officer/Supervisor/Admin dispatches a grievance to a department field worker for on-site verification/repair."""
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Live grievance not found")
    ensure_ticket_access(current_user, ticket, write=True)

    worker_q = db.query(User).filter(
        User.role == "field_worker",
        User.department_id == ticket.department_id,
        User.is_active == True,  # noqa: E712
    )
    if payload.field_worker_id:
        worker = worker_q.filter(User.user_id == payload.field_worker_id).first()
        if not worker:
            raise HTTPException(status_code=404, detail="Active field worker not found in this department.")
    else:
        workers = worker_q.all()
        if not workers:
            raise HTTPException(status_code=404, detail="No active field workers in this department. Create one first.")
        from sqlalchemy import func as sa_func
        loads = dict(
            db.query(LiveGrievance.assigned_field_worker_id, sa_func.count(LiveGrievance.grievance_id))
            .filter(
                LiveGrievance.department_id == ticket.department_id,
                LiveGrievance.assigned_field_worker_id.in_([w.user_id for w in workers]),
                LiveGrievance.status.notin_(["Resolved", "Closed"]),
            )
            .group_by(LiveGrievance.assigned_field_worker_id)
            .all()
        )
        worker = min(workers, key=lambda w: (loads.get(w.user_id, 0), w.created_at or "", w.user_id))

    prev_st = ticket.status
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ticket.assigned_field_worker_id = worker.user_id
    ticket.assigned_field_worker_name = worker.name
    if ticket.status not in ("Resolved", "Closed"):
        ticket.status = "In Progress"
    if current_user.role == "officer" and not ticket.assigned_officer_id:
        ticket.assigned_officer_id = current_user.user_id
        ticket.assigned_officer_name = current_user.name

    db.add(ComplaintStatusHistory(
        grievance_id=grievance_id,
        previous_status=prev_st,
        new_status=ticket.status,
        stage_name="Dispatched to Field Worker",
        description=f"Dispatched by {current_user.name} to field worker {worker.name} ({worker.username}).",
        remarks=(payload.note or "").strip() or "Please inspect on site and upload verification photo.",
        updated_by=current_user.name,
        updated_by_role=current_user.role.upper(),
        department_id=ticket.department_id,
        timestamp=now_str,
        is_public=True,
    ))
    db.commit()
    db.refresh(ticket)

    AuditLogger.log(
        db=db,
        actor=current_user.role.upper(),
        grievance_id=grievance_id,
        tool_action="DISPATCH_FIELD_WORKER",
        policy_rule="OFFICER_TO_FIELD_WORKER_HANDOFF",
        reasoning=f"{current_user.name} dispatched {grievance_id} to field worker {worker.name} ({worker.username}). Note: {payload.note or 'None'}",
        confidence=1.0,
    )
    return _serialize_grievance_out(db, ticket)


@app.post("/api/admin/officers", response_model=OfficerAccountOut, status_code=status.HTTP_201_CREATED)
def create_officer(
    payload: OfficerCreateRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles(*SUPERVISOR_ROLES))
):
    """Admin/Supervisor creation of Officer accounts."""
    name = (payload.name or "").strip()
    dept_id = (payload.department_id or "").strip()
    custom_dept_name = (payload.department_name or "").strip()
    temp_pw = payload.temporary_password or ""

    if len(name) < 2:
        raise HTTPException(status_code=400, detail="Officer name is required.")
    if len(temp_pw) < 6:
        raise HTTPException(status_code=400, detail="Temporary password must be at least 6 characters.")

    raw_role = (getattr(payload, "role", None) or "officer").strip().lower()
    if raw_role not in ("officer", "field_worker", "supervisor"):
        raise HTTPException(status_code=400, detail="Role must be 'officer', 'field_worker', or 'supervisor'.")

    if raw_role == "supervisor" and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only Admin can create supervisor accounts.")

    if current_user.role == "supervisor" and current_user.department_id:
        # Departmental supervisor: strictly locked to their own department
        if dept_id == "__CUSTOM__":
            raise HTTPException(status_code=403, detail="Departmental supervisors cannot create new departments.")
        if dept_id and dept_id != current_user.department_id:
            raise HTTPException(
                status_code=403,
                detail="Departmental supervisors can only create officers and field workers in their own department.",
            )
        dept_id = current_user.department_id

    if raw_role == "supervisor" and (not dept_id or dept_id == "__ALL__"):
        dept_id = None
    elif (not dept_id or dept_id == "__CUSTOM__") and custom_dept_name:
        existing_dept = (
            db.query(Department)
            .filter(Department.department_name.ilike(custom_dept_name))
            .first()
        )
        if existing_dept:
            dept = existing_dept
            dept_id = existing_dept.department_id
        else:
            existing_ids = [
                int(m.group(1))
                for d in db.query(Department.department_id).all()
                for m in [re.match(r"^D(\d+)$", d[0] or "")]
                if m
            ]
            next_num = max(existing_ids, default=20) + 1
            dept_id = f"D{next_num:03d}"
            dept = Department(
                department_id=dept_id,
                department_name=custom_dept_name,
                service_scope=f"Custom department created by admin: {custom_dept_name}",
                jurisdiction_type="District",
                is_real_contact=False,
            )
            db.add(dept)
            db.flush()
    else:
        if not dept_id or dept_id == "__CUSTOM__":
            raise HTTPException(status_code=400, detail="Department is required for officer and field worker accounts.")
        dept = db.query(Department).filter(Department.department_id == dept_id).first()
        if not dept:
            raise HTTPException(status_code=404, detail=f"Department {dept_id} not found.")

    raw_uname = (payload.username or "").strip().lower()
    if not raw_uname:
        base_slug = re.sub(r"[^a-z0-9]+", ".", name.lower()).strip(".") or "officer"
        raw_uname = f"{base_slug}.{uuid.uuid4().hex[:4]}"

    if db.query(User).filter(User.username == raw_uname).first():
        raise HTTPException(status_code=409, detail=f"Officer username '{raw_uname}' already exists.")

    phone_norm = None
    if payload.phone and str(payload.phone).strip():
        digits = re.sub(r"\D", "", str(payload.phone))
        if len(digits) < 8:
            raise HTTPException(status_code=400, detail="Valid phone number (at least 8 digits) is required.")
        phone_norm = normalize_contact(payload.phone)
        if db.query(User).filter((User.phone == phone_norm) | (User.username == phone_norm)).first():
            raise HTTPException(status_code=409, detail="An account with this phone number already exists.")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    prefix = "FW" if raw_role == "field_worker" else ("SUP" if raw_role == "supervisor" else "OFF")
    uid = f"USR-{prefix}-{uuid.uuid4().hex[:8].upper()}"
    officer_row = User(
        user_id=uid,
        role=raw_role,
        name=name,
        phone=phone_norm,
        username=raw_uname,
        department_id=dept_id,
        password_hash=hash_password(temp_pw),
        is_active=True,
        must_change_password=bool(getattr(payload, "force_password_change", False)),
        created_by=current_user.username,
        created_at=now_str,
    )
    db.add(officer_row)
    db.commit()
    db.refresh(officer_row)

    AuditLogger.log(
        db=db,
        actor=current_user.role.upper(),
        grievance_id=None,
        tool_action="ADMIN_CREATE_OFFICER",
        policy_rule="SUPERVISOR_ROLE_OFFICER_PROVISIONING",
        reasoning=f"Created officer account {uid} ({raw_uname}) for department {dept_id}.",
        confidence=None,
    )
    return _serialize_officer_out(db, officer_row)


def _get_manageable_officer(db: Session, current_user: AuthPrincipal, user_id: str) -> User:
    if user_id in ("ENV-ADMIN", "ENV-DEV", "MCP-SERVICE"):
        raise HTTPException(
            status_code=403,
            detail="Supervisors cannot manage or reset privileged accounts."
            if current_user.role == "supervisor"
            else "Built-in privileged accounts cannot be modified here.",
        )
    target = db.query(User).filter(User.user_id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Staff account not found.")
    allowed_targets = ("officer", "field_worker", "supervisor") if current_user.role == "admin" else ("officer", "field_worker")
    if target.role not in allowed_targets:
        raise HTTPException(
            status_code=403,
            detail="Supervisors cannot manage or reset admin or supervisor accounts."
            if current_user.role == "supervisor"
            else "Only officer, field worker, or supervisor accounts can be managed via this endpoint.",
        )
    if current_user.role == "supervisor" and current_user.department_id:
        if target.department_id != current_user.department_id:
            raise HTTPException(
                status_code=403,
                detail="Departmental supervisors can only manage officers and field workers in their own department.",
            )
    return target


@app.patch("/api/admin/officers/{user_id}", response_model=OfficerAccountOut)
def update_officer(
    user_id: str,
    payload: OfficerUpdateRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles(*SUPERVISOR_ROLES))
):
    """Admin/Supervisor edit of officer name, department, phone, and username."""
    officer = _get_manageable_officer(db, current_user, user_id)

    changed_fields = []
    if payload.name is not None:
        new_name = payload.name.strip()
        if len(new_name) < 2:
            raise HTTPException(status_code=400, detail="Officer name must be at least 2 characters.")
        if new_name != officer.name:
            officer.name = new_name
            changed_fields.append("name")

    if payload.department_id is not None:
        new_dept = payload.department_id.strip()
        if current_user.role == "supervisor" and current_user.department_id and new_dept != current_user.department_id:
            raise HTTPException(status_code=403, detail="Departmental supervisors cannot move staff to another department.")
        if officer.role == "supervisor" and (not new_dept or new_dept == "__ALL__"):
            if officer.department_id is not None:
                officer.department_id = None
                changed_fields.append("department_id=ALL")
        else:
            if not new_dept:
                raise HTTPException(status_code=400, detail="Department cannot be empty.")
            dept = db.query(Department).filter(Department.department_id == new_dept).first()
            if not dept:
                raise HTTPException(status_code=404, detail=f"Department {new_dept} not found.")
            if new_dept != officer.department_id:
                officer.department_id = new_dept
                changed_fields.append(f"department_id={new_dept}")

    if payload.username is not None:
        new_uname = payload.username.strip().lower()
        if len(new_uname) < 3:
            raise HTTPException(status_code=400, detail="Username must be at least 3 characters.")
        if new_uname != officer.username:
            dup = db.query(User).filter(User.username == new_uname, User.user_id != user_id).first()
            if dup:
                raise HTTPException(status_code=409, detail=f"Username '{new_uname}' is already in use.")
            officer.username = new_uname
            changed_fields.append(f"username={new_uname}")

    if payload.phone is not None:
        raw_phone = payload.phone.strip()
        if not raw_phone:
            if officer.phone is not None:
                officer.phone = None
                changed_fields.append("phone=cleared")
        else:
            digits = re.sub(r"\D", "", raw_phone)
            if len(digits) < 8:
                raise HTTPException(status_code=400, detail="Valid phone number (at least 8 digits) is required.")
            phone_norm = normalize_contact(raw_phone)
            if phone_norm != officer.phone:
                dup = db.query(User).filter(User.phone == phone_norm, User.user_id != user_id).first()
                if dup:
                    raise HTTPException(status_code=409, detail="An account with this phone number already exists.")
                officer.phone = phone_norm
                changed_fields.append("phone=updated")

    db.query(AuthSession).filter(AuthSession.user_id == officer.user_id, AuthSession.revoked == False).update({
        "display_name": officer.name,
        "username": officer.username,
        "department_id": officer.department_id,
    })

    db.commit()
    db.refresh(officer)

    AuditLogger.log(
        db=db,
        actor=current_user.role.upper(),
        grievance_id=None,
        tool_action="ADMIN_UPDATE_OFFICER",
        policy_rule="SUPERVISOR_ROLE_ACCOUNT_GOVERNANCE",
        reasoning=f"Updated officer {officer.user_id} ({officer.username}): {', '.join(changed_fields) if changed_fields else 'no field changes'}.",
        confidence=None,
    )
    return _serialize_officer_out(db, officer)


@app.post("/api/admin/officers/{user_id}/reset-password")
def reset_officer_password(
    user_id: str,
    payload: OfficerResetPasswordRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles(*SUPERVISOR_ROLES))
):
    """Admin/Supervisor password reset for an officer account with forced change on next login. Never logs or returns the password."""
    officer = _get_manageable_officer(db, current_user, user_id)

    new_pw = payload.new_password or ""
    if len(new_pw) < 6:
        raise HTTPException(status_code=400, detail="New password must be at least 6 characters.")

    officer.password_hash = hash_password(new_pw)
    officer.must_change_password = bool(payload.force_change)
    db.commit()
    revoke_user_sessions(db, officer.user_id)

    AuditLogger.log(
        db=db,
        actor=current_user.role.upper(),
        grievance_id=None,
        tool_action="ADMIN_RESET_OFFICER_PASSWORD",
        policy_rule="SUPERVISOR_ROLE_ACCOUNT_GOVERNANCE",
        reasoning=f"Temporary password reset for officer {officer.user_id} ({officer.username}) by {current_user.username}. Forced change={officer.must_change_password}.",
        confidence=None,
    )
    return {
        "status": "password_reset",
        "user_id": officer.user_id,
        "username": officer.username,
        "must_change_password": officer.must_change_password,
        "message": "Temporary password set. Officer must change password on next login.",
    }


@app.patch("/api/admin/officers/{user_id}/status", response_model=OfficerAccountOut)
def toggle_officer_status(
    user_id: str,
    payload: OfficerStatusToggleRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles(*SUPERVISOR_ROLES))
):
    officer = _get_manageable_officer(db, current_user, user_id)

    officer.is_active = bool(payload.is_active)
    db.commit()
    db.refresh(officer)

    if not officer.is_active:
        revoke_user_sessions(db, officer.user_id)

    AuditLogger.log(
        db=db,
        actor=current_user.role.upper(),
        grievance_id=None,
        tool_action="ADMIN_TOGGLE_OFFICER",
        policy_rule="SUPERVISOR_ROLE_ACCOUNT_GOVERNANCE",
        reasoning=f"Officer {officer.user_id} ({officer.username}) is_active set to {officer.is_active}.",
        confidence=None,
    )
    return _serialize_officer_out(db, officer)


@app.get("/api/dev/system")
def developer_system_health(
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("developer"))
):
    """Developer system health & runtime telemetry (never exposes API keys or secrets)."""
    gemini_configured = bool(os.getenv("GEMINI_API_KEY", "").strip() and not os.getenv("GEMINI_API_KEY", "").strip().startswith("your_"))
    chroma_count = 0
    try:
        if rag_agent.collection:
            chroma_count = rag_agent.collection.count()
    except Exception:
        chroma_count = 0

    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "counts": {
            "categories": db.query(Category).count(),
            "departments": db.query(Department).count(),
            "grievance_history": db.query(GrievanceHistory).count(),
            "live_grievances": db.query(LiveGrievance).count(),
            "reminders": db.query(Reminder).count(),
            "audit_logs": db.query(AuditLog).count(),
            "users": db.query(User).count(),
            "active_sessions": db.query(AuthSession).filter(AuthSession.revoked == False).count(),
        },
        "rag": {
            "embedder_mode": getattr(rag_agent, "embedder_mode", "UNKNOWN"),
            "collection_name": getattr(rag_agent, "collection_name", ""),
            "indexed_vectors": chroma_count,
        },
        "flags": {
            "gemini_api_configured": gemini_configured,
            "demo_allow_past_sla": os.getenv("DEMO_ALLOW_PAST_SLA", "false").strip().lower() in ("1", "true", "yes", "on"),
            "incident_embedder": os.getenv("INCIDENT_EMBEDDER", "hybrid"),
        },
    }


@app.post("/api/dev/reset-db")
def developer_reset_database(
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("developer"))
):
    """Developer demo tool: resets live tables only when ALLOW_DEV_RESET=true."""
    if os.getenv("ALLOW_DEV_RESET", "").strip().lower() != "true":
        raise HTTPException(
            status_code=403,
            detail="Database reset is disabled. Set ALLOW_DEV_RESET=true to enable.",
        )
    deleted_live = db.query(LiveGrievance).delete()
    deleted_rem = db.query(Reminder).delete()
    deleted_wh = db.query(ActionWebhookLog).delete()
    deleted_notif = db.query(ActionNotificationLog).delete()
    deleted_audit = db.query(AuditLog).delete()
    db.commit()

    ingest_csv_data(db, force_reload=False)
    AuditLogger.log(
        db=db,
        actor="DEVELOPER",
        grievance_id=None,
        tool_action="DEV_RESET_DB",
        policy_rule="DEVELOPER_DEMO_RESET",
        reasoning=(
            f"Reset live tables (live={deleted_live}, reminders={deleted_rem}, "
            f"webhooks={deleted_wh}, notifs={deleted_notif}, audits={deleted_audit})."
        ),
        confidence=None,
    )
    return {
        "status": "reset_complete",
        "deleted": {
            "live_grievances": deleted_live,
            "reminders": deleted_rem,
            "webhooks": deleted_wh,
            "notifications": deleted_notif,
            "audit_logs": deleted_audit,
        },
    }

@app.get("/api/health")
def health_check():
    llm_health = get_llm_gateway().get_health_status()
    return {
        "status": "healthy",
        "service": "District Grievance AI",
        "llm_state": llm_health["state"],
        "llm_details": llm_health,
        "timestamp": datetime.now().isoformat()
    }

@app.get("/api/reports/weekly")
def download_weekly_pdf_report(
    district: str = "Nanded District",
    period: str = Query("weekly"),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin", "supervisor", "senior"))
):
    """Feature E: Generates weekly/monthly/yearly AI PDF report (dept-scoped for officers & departmental supervisors)."""
    from report_generator import generate_weekly_pdf_report
    norm_period = (period or "weekly").strip().lower()
    if norm_period not in ("weekly", "monthly", "yearly"):
        norm_period = "weekly"
    dept_scope = None
    if isinstance(current_user, AuthPrincipal) and (
        current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id)
    ):
        if not current_user.department_id:
            raise HTTPException(status_code=403, detail="Account has no assigned department.")
        dept_scope = current_user.department_id
    pdf_bytes = generate_weekly_pdf_report(db, district_name=district, department_id=dept_scope, period=norm_period)
    suffix = f"_{dept_scope}" if dept_scope else ""
    filename = f"{norm_period}_grievance_report{suffix}_{datetime.now().strftime('%Y%m%d')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Access-Control-Expose-Headers": "Content-Disposition"
        }
    )


@app.get("/api/reports/weekly/all")
def download_weekly_all_departments_pdf_report(
    district: str = "Nanded District",
    period: str = Query("weekly"),
    department_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles(*SUPERVISOR_ROLES))
):
    """All-Dept Supervisor & Admin-only AI PDF report (all departments or a selected department)."""
    if current_user.role == "supervisor" and current_user.department_id:
        raise HTTPException(
            status_code=403,
            detail="Departmental supervisors can only download their own department report via /api/reports/weekly.",
        )
    from report_generator import generate_weekly_pdf_report
    norm_period = (period or "weekly").strip().lower()
    if norm_period not in ("weekly", "monthly", "yearly"):
        norm_period = "weekly"
    dept_scope = (department_id or "").strip() or None
    pdf_bytes = generate_weekly_pdf_report(db, district_name=district, department_id=dept_scope, period=norm_period)
    suffix = dept_scope if dept_scope else "all"
    filename = f"{norm_period}_grievance_report_{suffix}_{datetime.now().strftime('%Y%m%d')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Access-Control-Expose-Headers": "Content-Disposition"
        }
    )

# MCP Routes (called by TypeScript MCP server)
from mcp_routes import router as mcp_router
app.include_router(mcp_router)

# Feature 06: Autonomous Action Agent Router
from actions_router import router as actions_router
app.include_router(actions_router)
print("[Startup] Actions router registered.")

# Feature B: Officer Performance Tracker Router
from performance_router import router as performance_router
app.include_router(performance_router)
print("[Startup] Performance router registered.")

# Multilingual AI Citizen Chatbot Router
from chatbot_routes import router as chatbot_router
app.include_router(chatbot_router)
print("[Startup] AI Citizen Chatbot router registered.")

# Complaint Lifecycle Timeline & Receipt Router
from timeline_routes import router as timeline_router
app.include_router(timeline_router)

try:
    from linked_tasks_router import router as linked_tasks_router
    app.include_router(linked_tasks_router)
    print("[Startup] Linked Tasks (E3) router registered.")
except Exception as _lt_err:
    print(f"[Startup] Linked Tasks router skipped: {_lt_err}")

try:
    from photo_evidence_router import router as photo_evidence_router
    app.include_router(photo_evidence_router)
    print("[Startup] Photo Evidence (E4) router registered.")
except Exception as _pe_err:
    print(f"[Startup] Photo Evidence router skipped: {_pe_err}")

try:
    from hotspots_router import router as hotspots_router
    app.include_router(hotspots_router)
    print("[Startup] Recurring Hotspots (E6) router registered.")
except Exception as _hs_err:
    print(f"[Startup] Recurring Hotspots router skipped: {_hs_err}")
print("[Startup] Complaint Timeline & Receipt router registered.")

# E1: Live Policy Versioning Router
from policy_router import router as policy_router
app.include_router(policy_router)
print("[Startup] Live Policy Versioning router registered.")

# E7: Escalation Ladder Router
from escalation_router import router as escalation_router
app.include_router(escalation_router)
print("[Startup] Escalation Ladder router registered.")

# Live AI Camera & Video Hazard Detection Router
from vision_routes import router as vision_router
app.include_router(vision_router)
print("[Startup] AI Vision Hazard Scanner router registered.")

# Offline SMS Inbound Webhook Router
from sms_webhook_routes import router as sms_webhook_router
app.include_router(sms_webhook_router)
print("[Startup] Offline SMS Webhook router registered.")

# WhatsApp Cloud API Webhook Router (disabled unless WHATSAPP_* env vars are set)
try:
    from whatsapp_router import router as whatsapp_router
    app.include_router(whatsapp_router)
    print("[Startup] WhatsApp Webhook router registered.")
except Exception as wa_err:
    print(f"[Startup] WhatsApp Webhook router skipped: {wa_err}")

# Mount static frontend build if present
from pathlib import Path
from fastapi.staticfiles import StaticFiles
frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)