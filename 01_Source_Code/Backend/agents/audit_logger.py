import os
from datetime import datetime
from typing import Optional
from sqlalchemy.orm import Session
from models import AuditLog

_HUMAN_OR_CITIZEN_ACTORS = {"CITIZEN", "HUMAN_OFFICER", "OFFICER", "ADMIN", "DEVELOPER"}


class AuditLogger:
    """
    Audit Logger:
    Every step writes an AI_SYSTEM, HUMAN_OFFICER, or CITIZEN entry into the audit_logs table.
    """

    @staticmethod
    def log(
        db: Session,
        actor: str,
        grievance_id: Optional[str],
        tool_action: str,
        policy_rule: str,
        reasoning: str,
        confidence: Optional[float] = None,
        risk_score: Optional[float] = None,
        sample_size: Optional[int] = None,
        model: Optional[str] = None
    ) -> AuditLog:
        actor_norm = str(actor or "").strip().upper()
        # Human and citizen actions never run an LLM model; record model=None honestly.
        resolved_model = None if actor_norm in _HUMAN_OR_CITIZEN_ACTORS else model
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry = AuditLog(
            grievance_id=grievance_id,
            actor=actor,
            model=resolved_model,
            confidence=confidence,
            risk_score=risk_score,
            sample_size=sample_size,
            tool_action=tool_action,
            policy_rule=policy_rule,
            reasoning=reasoning,
            timestamp=now_str
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return entry
