"""
E7 Escalation Ladder Engine:
- Progression: OFFICER -> SUPERVISOR -> SENIOR -> HUMAN_INTERVENTION
- Uses E1's `escalation_hours` (`supervisor|senior`, default `24|12`)
- Starts a new timer at each level without resetting submission_date or erasing older deadlines
- Notifies the new owner (PII-masked on sensitive/identity-hiding cases)
- Processes each trigger once via EscalationHistory(grievance_id, trigger_key)
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from action_models import ActionNotificationLog
from escalation_models import EscalationHistory
from models import AuditLog, Category, ComplaintStatusHistory, Department, LiveGrievance, User
from notifications import enqueue_background_job
from policy_engine import parse_escalation_hours

ESCALATION_LEVELS = ("OFFICER", "SUPERVISOR", "SENIOR", "HUMAN_INTERVENTION")
NEXT_LEVEL_MAP = {
    "OFFICER": "SUPERVISOR",
    "SUPERVISOR": "SENIOR",
    "SENIOR": "HUMAN_INTERVENTION",
}
_CLOSED_STATUSES = {"Resolved", "Closed", "AUTO_RESOLVED", "Rejected - Spam"}


def _parse_dt(raw: Any) -> Optional[datetime]:
    if isinstance(raw, datetime):
        return raw
    txt = str(raw or "").strip()
    if not txt:
        return None
    cleaned = txt.split(".")[0].strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            pass
    return None


def parse_as_of_datetime(raw: Optional[str]) -> Optional[datetime]:
    if raw is None or not str(raw).strip():
        return None
    txt = str(raw).strip().rstrip("Z")
    cleaned = txt.split(".")[0].strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(cleaned, fmt)
            if fmt == "%Y-%m-%d":
                return dt.replace(hour=23, minute=59, second=59)
            return dt
        except ValueError:
            pass
    try:
        parsed = datetime.fromisoformat(txt)
        return parsed.replace(tzinfo=None)
    except Exception:
        raise ValueError(f"Invalid simulated clock format '{raw}'. Use ISO datetime like YYYY-MM-DDTHH:MM:SS.")


def get_ticket_escalation_windows(db: Session, ticket: LiveGrievance) -> Tuple[int, int]:
    raw = getattr(ticket, "escalation_hours", None)
    if not raw and ticket.category_id:
        cat = db.query(Category).filter(Category.category_id == ticket.category_id).first()
        if cat:
            raw = getattr(cat, "escalation_hours", None)
    return parse_escalation_hours(raw or "24|12")


def _resolve_target_owner(db: Session, target_level: str) -> Dict[str, str]:
    """Resolves the designated owner role, ID, name, and email/in-app targets for a level."""
    role_pref = {
        "SUPERVISOR": ("supervisor", "SUPERVISOR", "District Supervisor"),
        "SENIOR": ("senior", "SENIOR", "Senior District Officer"),
        "HUMAN_INTERVENTION": ("admin", "ADMIN", "Human Intervention Review Desk"),
    }
    user_role, out_role, default_name = role_pref.get(
        target_level, ("admin", "ADMIN", "Human Intervention Review Desk")
    )

    user_row = (
        db.query(User)
        .filter(User.role == user_role, User.is_active == True)  # noqa: E712
        .order_by(User.user_id.asc())
        .first()
    )
    if not user_row and target_level == "SENIOR":
        # Fallback to active supervisor or admin when no dedicated 'senior' account exists
        user_row = (
            db.query(User)
            .filter(User.role.in_(["admin", "supervisor"]), User.is_active == True)  # noqa: E712
            .order_by(User.user_id.asc())
            .first()
        )
    if user_row:
        inapp = (user_row.username or user_row.user_id or "").strip()
        email = user_row.username if "@" in (user_row.username or "") else f"{inapp}@escalation.local"
        return {
            "role": out_role,
            "user_id": user_row.user_id,
            "name": user_row.name or default_name,
            "inapp": inapp,
            "email": email,
        }

    admin_uname = (os.getenv("ADMIN_USERNAME") or "admin").strip() or "admin"
    env_email = (os.getenv("SENIOR_EMAIL") or os.getenv("SUPERVISOR_EMAIL") or f"{admin_uname}@escalation.local").strip()
    if env_email.startswith("your_"):
        env_email = f"{admin_uname}@escalation.local"
    return {
        "role": out_role,
        "user_id": f"ROLE-{out_role}",
        "name": default_name,
        "inapp": admin_uname,
        "email": env_email,
    }


def _dispatch_owner_notifications(
    db: Session,
    ticket: LiveGrievance,
    *,
    owner: Dict[str, str],
    from_level: str,
    to_level: str,
    trigger_type: str,
    new_deadline: Optional[str],
    now_str: str,
) -> None:
    is_protected = bool(ticket.sensitive or ticket.identity_hiding)
    taluka_disp = "[REDACTED_TALUKA]" if is_protected else (ticket.broad_location_taluka or "Unknown")
    due_disp = new_deadline or "Immediate Human Intervention"
    subject = f"[{to_level} ESCALATION] {ticket.grievance_id} ({from_level} -> {to_level})"
    body = (
        f"Case {ticket.grievance_id} escalated from {from_level} to {to_level} via {trigger_type}.\n"
        f"Priority: {ticket.priority} | Dept: {ticket.department_id} | Taluka: {taluka_disp}\n"
        f"Original Submitted: {ticket.submission_date} | Original SLA Due: {ticket.sla_due_date}\n"
        f"Active Level Deadline: {due_disp}"
    )

    for channel, addr in (("IN_APP", owner.get("inapp")), ("EMAIL", owner.get("email"))):
        if not addr:
            continue
        status_init = "DELIVERED" if channel == "IN_APP" else "PENDING"
        row = ActionNotificationLog(
            grievance_id=ticket.grievance_id,
            channel=channel,
            recipient_role=owner["role"],
            recipient_address=addr,
            language="en",
            subject=subject,
            message_body=body,
            delivery_status=status_init,
            created_at=now_str,
        )
        db.add(row)
        db.flush()
        if channel != "IN_APP":
            enqueue_background_job(
                db,
                job_type="NOTIFICATION",
                grievance_id=ticket.grievance_id,
                ref_id=row.notification_id,
                commit=False,
            )


def advance_escalation_level(
    db: Session,
    ticket: LiveGrievance,
    *,
    trigger_type: str,
    trigger_key: str,
    as_of: Optional[datetime] = None,
    reason: str = "",
) -> Optional[EscalationHistory]:
    """
    Advances `ticket` exactly ONE escalation level (`OFFICER -> SUPERVISOR -> SENIOR -> HUMAN_INTERVENTION`)
    for a given `trigger_key`, starting a fresh level timer (`level_due_at`), notifying the new owner,
    and recording history without resetting `submission_date` or erasing `sla_due_date`.
    Returns None if `trigger_key` was already processed or ticket is already at HUMAN_INTERVENTION.
    """
    curr_level = (getattr(ticket, "escalation_level", None) or "OFFICER").strip().upper()
    if curr_level == "HUMAN_INTERVENTION":
        ticket.human_intervention_flagged = True
        return None

    already = (
        db.query(EscalationHistory.id)
        .filter(
            EscalationHistory.grievance_id == ticket.grievance_id,
            EscalationHistory.trigger_key == trigger_key,
        )
        .first()
    )
    if already:
        return None

    next_level = NEXT_LEVEL_MAP.get(curr_level)
    if not next_level:
        return None

    now_dt = as_of or datetime.now()
    now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
    sup_h, sen_h = get_ticket_escalation_windows(db, ticket)

    if next_level == "SUPERVISOR":
        hours_used: Optional[int] = sup_h
        new_deadline = (now_dt + timedelta(hours=sup_h)).strftime("%Y-%m-%d %H:%M:%S")
    elif next_level == "SENIOR":
        hours_used = sen_h
        new_deadline = (now_dt + timedelta(hours=sen_h)).strftime("%Y-%m-%d %H:%M:%S")
    else:
        hours_used = None
        new_deadline = None

    previous_deadline = getattr(ticket, "level_due_at", None) or ticket.sla_due_date
    owner = _resolve_target_owner(db, next_level)
    is_protected = bool(ticket.sensitive or ticket.identity_hiding)
    safe_reason = (
        f"Confidential escalation ({trigger_type}: {curr_level}->{next_level})."
        if is_protected
        else (reason or f"{trigger_type} triggered progression {curr_level} -> {next_level}.")
    )

    # Update ticket state without touching submission_date or sla_due_date!
    ticket.escalation_level = next_level
    ticket.escalation_owner_role = owner["role"]
    ticket.escalation_owner_id = owner["user_id"]
    ticket.escalation_owner_name = owner["name"]
    ticket.level_due_at = new_deadline
    if next_level == "HUMAN_INTERVENTION":
        ticket.human_intervention_flagged = True
        ticket.policy_gate_status = "HUMAN_REVIEW_REQUIRED"
        note_tag = "Top-level escalation reached: flagged for mandatory human intervention."
        if ticket.policy_gate_reason:
            if note_tag not in ticket.policy_gate_reason:
                ticket.policy_gate_reason = f"{ticket.policy_gate_reason} | {note_tag}"
        else:
            ticket.policy_gate_reason = note_tag

    entry = EscalationHistory(
        grievance_id=ticket.grievance_id,
        trigger_type=trigger_type,
        trigger_key=trigger_key,
        from_level=curr_level,
        to_level=next_level,
        new_owner_role=owner["role"],
        new_owner_id=owner["user_id"],
        new_owner_name=owner["name"],
        previous_deadline=previous_deadline,
        new_deadline=new_deadline,
        escalation_hours_used=hours_used,
        reason=safe_reason,
        created_at=now_str,
    )
    db.add(entry)

    _dispatch_owner_notifications(
        db,
        ticket,
        owner=owner,
        from_level=curr_level,
        to_level=next_level,
        trigger_type=trigger_type,
        new_deadline=new_deadline,
        now_str=now_str,
    )

    stage_label = (
        "Flagged for Human Intervention"
        if next_level == "HUMAN_INTERVENTION"
        else f"Escalated to {next_level.title()} ({owner['name']})"
    )
    db.add(
        ComplaintStatusHistory(
            grievance_id=ticket.grievance_id,
            previous_status=ticket.status,
            new_status=ticket.status,
            stage_name=stage_label,
            description=(
                f"{curr_level} -> {next_level} ({trigger_type}). "
                f"Previous deadline kept: {previous_deadline or 'N/A'}. "
                f"New timer: {new_deadline or 'Human Intervention Queue'}."
            ),
            remarks=safe_reason,
            updated_by="Escalation Engine",
            updated_by_role="AI_SYSTEM",
            department_id=ticket.department_id,
            timestamp=now_str,
            is_public=True,
        )
    )
    db.add(
        AuditLog(
            actor="AI_SYSTEM",
            grievance_id=ticket.grievance_id,
            tool_action="HUMAN_INTERVENTION_FLAGGED" if next_level == "HUMAN_INTERVENTION" else "ESCALATION_LEVEL_ADVANCED",
            policy_rule=trigger_key,
            reasoning=(
                f"Escalated {curr_level}->{next_level} (owner={owner['role']}:{owner['name']}). "
                f"Preserved age={ticket.submission_date}, prev_deadline={previous_deadline}, "
                f"new_deadline={new_deadline}, windows={sup_h}|{sen_h}h."
            ),
            confidence=1.0,
            timestamp=now_str,
            model="escalation-ladder-v1",
        )
    )
    db.flush()
    return entry


def evaluate_escalation_ladder(db: Session, *, as_of: Optional[datetime] = None) -> Dict[str, Any]:
    """
    Checks all open tickets against their active escalation-level deadline at `as_of`
    and advances at most ONE level per missed-deadline trigger.
    """
    now_dt = as_of or datetime.now()
    open_tickets = (
        db.query(LiveGrievance)
        .filter(LiveGrievance.status.notin_(list(_CLOSED_STATUSES)))
        .all()
    )

    transitions: List[Dict[str, Any]] = []
    for ticket in open_tickets:
        curr_level = (getattr(ticket, "escalation_level", None) or "OFFICER").strip().upper()
        if curr_level == "HUMAN_INTERVENTION":
            continue

        active_deadline_str = (
            (getattr(ticket, "level_due_at", None) or ticket.sla_due_date)
            if curr_level == "OFFICER"
            else getattr(ticket, "level_due_at", None)
        )
        due_dt = _parse_dt(active_deadline_str)
        if not due_dt or now_dt <= due_dt:
            continue

        trigger_key = f"MISSED_DEADLINE_{curr_level}"
        entry = advance_escalation_level(
            db,
            ticket,
            trigger_type="MISSED_SLA",
            trigger_key=trigger_key,
            as_of=now_dt,
            reason=f"Missed {curr_level} deadline ({active_deadline_str}) as of {now_dt.strftime('%Y-%m-%d %H:%M:%S')}.",
        )
        if entry:
            transitions.append(
                {
                    "grievance_id": ticket.grievance_id,
                    "from_level": entry.from_level,
                    "to_level": entry.to_level,
                    "new_owner": entry.new_owner_name,
                    "new_owner_role": entry.new_owner_role,
                    "previous_deadline": entry.previous_deadline,
                    "new_deadline": entry.new_deadline,
                    "trigger_key": entry.trigger_key,
                }
            )

    if transitions:
        db.commit()

    return {
        "evaluated_count": len(open_tickets),
        "escalations_count": len(transitions),
        "transitions": transitions,
        "as_of": now_dt.strftime("%Y-%m-%d %H:%M:%S"),
    }


_REEVAL_DUE_RE = re.compile(r"\bdue\s+(.+?)\s*->")
_HISTORY_SLA_RE = re.compile(r"Target SLA:\s*([0-9]{4}-[0-9]{2}-[0-9]{2}(?:\s+[0-9]{2}:[0-9]{2}:[0-9]{2})?)")


def resolve_original_sla_due_date(db: Session, ticket: LiveGrievance) -> Optional[str]:
    """
    Returns the ticket's original SLA due date preserved across policy re-evaluations.
    Falls back (read-only) to earliest audit/history logs for legacy rows updated before column backfill.
    """
    explicit = getattr(ticket, "original_sla_due_date", None)
    if explicit:
        return explicit

    first_reeval = (
        db.query(AuditLog.reasoning)
        .filter(
            AuditLog.grievance_id == ticket.grievance_id,
            AuditLog.tool_action == "POLICY_VERSION_REEVALUATION",
        )
        .order_by(AuditLog.log_id.asc())
        .first()
    )
    if first_reeval and first_reeval[0]:
        m = _REEVAL_DUE_RE.search(first_reeval[0])
        if m and m.group(1).strip() and m.group(1).strip().lower() != "none":
            return m.group(1).strip()

    first_hist = (
        db.query(ComplaintStatusHistory.remarks)
        .filter(
            ComplaintStatusHistory.grievance_id == ticket.grievance_id,
            ComplaintStatusHistory.remarks.isnot(None),
        )
        .order_by(ComplaintStatusHistory.id.asc())
        .first()
    )
    if first_hist and first_hist[0]:
        m2 = _HISTORY_SLA_RE.search(first_hist[0])
        if m2 and m2.group(1).strip():
            return m2.group(1).strip()

    return ticket.sla_due_date


def get_escalation_timeline(db: Session, ticket: LiveGrievance, mask_sensitive: bool = False) -> Dict[str, Any]:
    sup_h, sen_h = get_ticket_escalation_windows(db, ticket)
    rows = (
        db.query(EscalationHistory)
        .filter(EscalationHistory.grievance_id == ticket.grievance_id)
        .order_by(EscalationHistory.id.asc())
        .all()
    )
    orig_sla_due = resolve_original_sla_due_date(db, ticket)
    current_sla_due = ticket.sla_due_date
    revised_sla_due = (
        current_sla_due
        if (current_sla_due and orig_sla_due and current_sla_due != orig_sla_due)
        else None
    )
    return {
        "grievance_id": ticket.grievance_id,
        "escalation_level": getattr(ticket, "escalation_level", None) or "OFFICER",
        "escalation_owner_role": getattr(ticket, "escalation_owner_role", None) or "OFFICER",
        "escalation_owner_id": None if mask_sensitive else getattr(ticket, "escalation_owner_id", None),
        "escalation_owner_name": getattr(ticket, "escalation_owner_name", None) or getattr(ticket, "assigned_officer_name", None) or "Department Duty Officer",
        "original_submission_date": ticket.submission_date,
        "original_sla_due_date": orig_sla_due,
        "revised_sla_due_date": revised_sla_due,
        "current_sla_due_date": current_sla_due,
        "policy_version": getattr(ticket, "policy_version", None) or "V1",
        "level_due_at": getattr(ticket, "level_due_at", None),
        "human_intervention_flagged": bool(getattr(ticket, "human_intervention_flagged", False)),
        "escalation_hours": getattr(ticket, "escalation_hours", None) or f"{sup_h}|{sen_h}",
        "supervisor_hours": sup_h,
        "senior_hours": sen_h,
        "history": [
            {
                "id": r.id,
                "trigger_type": r.trigger_type,
                "trigger_key": r.trigger_key,
                "from_level": r.from_level,
                "to_level": r.to_level,
                "new_owner_role": r.new_owner_role,
                "new_owner_name": r.new_owner_name,
                "previous_deadline": r.previous_deadline,
                "new_deadline": r.new_deadline,
                "escalation_hours_used": r.escalation_hours_used,
                "reason": (
                    f"{r.trigger_type}: {r.from_level} -> {r.to_level}"
                    if mask_sensitive
                    else r.reason
                ),
                "created_at": r.created_at,
            }
            for r in rows
        ],
    }
