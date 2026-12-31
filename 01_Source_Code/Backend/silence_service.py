"""
E5: Citizen silence handling (reminders + urgent human flag, NO auto-close)
and idempotent offline submission support.
"""

from datetime import datetime
import json
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from models import AuditLog, ComplaintStatusHistory, LiveGrievance
from agents.audit_logger import AuditLogger

REMINDER_HOURS = 24
URGENT_FLAG_HOURS = 72
URGENT_PRIORITIES = {"CRITICAL", "HIGH"}


def _parse_dt_safe(value: Any) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    s = str(value).strip().replace("T", " ").replace("Z", "")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[: len(fmt) + 2], fmt)
        except Exception:
            continue
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None


def ensure_idempotency_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS submission_idempotency (
                idempotency_key TEXT PRIMARY KEY,
                user_id TEXT,
                grievance_id TEXT NOT NULL,
                response_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
    )
    db.commit()


def get_idempotent_submission(
    db: Session,
    idempotency_key: Optional[str],
    user_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    key = (idempotency_key or "").strip()
    if not key:
        return None
    ensure_idempotency_table(db)
    row = db.execute(
        text(
            """
            SELECT grievance_id, response_json
            FROM submission_idempotency
            WHERE idempotency_key = :k
            """
        ),
        {"k": key},
    ).fetchone()
    if not row:
        return None
    try:
        return json.loads(row[1])
    except Exception:
        return {"grievance_id": row[0], "idempotent_replay": True}


def save_idempotent_submission(
    db: Session,
    idempotency_key: Optional[str],
    user_id: Optional[str],
    grievance_id: str,
    response_payload: Dict[str, Any],
) -> None:
    key = (idempotency_key or "").strip()
    if not key:
        return
    ensure_idempotency_table(db)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    payload_str = json.dumps(response_payload, default=str)
    db.execute(
        text(
            """
            INSERT INTO submission_idempotency (idempotency_key, user_id, grievance_id, response_json, created_at)
            VALUES (:k, :u, :g, :r, :c)
            ON CONFLICT(idempotency_key) DO NOTHING
            """
        ),
        {"k": key, "u": user_id or "", "g": grievance_id, "r": payload_str, "c": now_str},
    )
    db.commit()


def _already_logged(db: Session, grievance_id: str, tool_action: str) -> bool:
    existing = (
        db.query(AuditLog)
        .filter(
            AuditLog.grievance_id == grievance_id,
            AuditLog.tool_action == tool_action,
        )
        .first()
    )
    return existing is not None


def process_silent_confirmations(
    db: Session,
    as_of: Optional[datetime] = None,
) -> Dict[str, int]:
    """
    Replaces the removed 72-hour auto-close rule.
    Silence is NEVER treated as confirmation or closure.
    - Silent >= 24h: sends/logs a reminder (once per ticket).
    - Urgent (HIGH/CRITICAL or sensitive/identity_hiding) and silent >= 72h:
      flags the ticket for human review (once per ticket).
    """
    now = as_of or datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    pending: List[LiveGrievance] = (
        db.query(LiveGrievance)
        .filter(
            LiveGrievance.status.in_(
                ["Resolved - awaiting citizen confirmation", "Proposed Resolved"]
            ),
            LiveGrievance.awaiting_confirmation_since.isnot(None),
        )
        .all()
    )

    reminded_count = 0
    flagged_urgent_count = 0
    changed = False

    for t in pending:
        awaiting_dt = _parse_dt_safe(t.awaiting_confirmation_since)
        if not awaiting_dt:
            continue
        elapsed_hours = (now - awaiting_dt).total_seconds() / 3600.0

        # 1. Reminder at >= 24h (deduplicated)
        if elapsed_hours >= REMINDER_HOURS and not _already_logged(
            db, t.grievance_id, "CITIZEN_SILENCE_REMINDER"
        ):
            reminded_count += 1
            changed = True
            db.add(
                ComplaintStatusHistory(
                    grievance_id=t.grievance_id,
                    previous_status=t.status,
                    new_status=t.status,
                    stage_name="Reminder Sent (No Auto-Close)",
                    description="Citizen reminded to confirm or reopen. Ticket remains open — silence is never confirmation.",
                    remarks="Automated silence reminder (24h window).",
                    updated_by="AI Governance Engine",
                    updated_by_role="AI_SYSTEM",
                    department_id=t.department_id,
                    timestamp=now_str,
                    is_public=True,
                )
            )
            AuditLogger.log(
                db=db,
                actor="AI_SYSTEM",
                grievance_id=t.grievance_id,
                tool_action="CITIZEN_SILENCE_REMINDER",
                policy_rule="E5_SILENCE_REMINDER_NO_AUTO_CLOSE",
                reasoning="Citizen has not responded after 24h; reminder logged. Case kept open (no auto-close).",
                confidence=None,
                model="silence-reminder-v1",
            )

        # 2. Urgent human flag at >= 72h (deduplicated) — STILL NO AUTO-CLOSE
        is_urgent = (
            str(t.priority or "").upper() in URGENT_PRIORITIES
            or bool(t.sensitive)
            or bool(t.identity_hiding)
        )
        if (
            is_urgent
            and elapsed_hours >= URGENT_FLAG_HOURS
            and not _already_logged(db, t.grievance_id, "SILENCE_URGENT_HUMAN_FLAG")
        ):
            t.policy_gate_status = "HUMAN_REVIEW_REQUIRED"
            flagged_urgent_count += 1
            changed = True
            db.add(
                ComplaintStatusHistory(
                    grievance_id=t.grievance_id,
                    previous_status=t.status,
                    new_status=t.status,
                    stage_name="Flagged for Human Review",
                    description="Urgent case has had no citizen response for 72h. Flagged for human follow-up; NOT auto-closed.",
                    remarks="Urgent silence escalation (72h window).",
                    updated_by="AI Governance Engine",
                    updated_by_role="AI_SYSTEM",
                    department_id=t.department_id,
                    timestamp=now_str,
                    is_public=False,
                )
            )
            AuditLogger.log(
                db=db,
                actor="AI_SYSTEM",
                grievance_id=t.grievance_id,
                tool_action="SILENCE_URGENT_HUMAN_FLAG",
                policy_rule="E5_URGENT_SILENCE_HUMAN_FLAG",
                reasoning="Urgent case silent for 72h; flagged for human review. Silence never closes a case.",
                confidence=None,
                model="silence-reminder-v1",
            )

    if changed:
        db.commit()

    return {
        "reminded_count": reminded_count,
        "flagged_urgent_count": flagged_urgent_count,
        "auto_closed_count": 0,
    }
