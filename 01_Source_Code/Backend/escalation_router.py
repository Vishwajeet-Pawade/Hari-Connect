"""
E7 Escalation Timeline Router:
- Returns ticket escalation state & full preserved history
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from access import ensure_ticket_access
from auth import AuthPrincipal, require_roles
from database import get_db
from escalation_engine import get_escalation_timeline
from models import LiveGrievance

router = APIRouter(prefix="/api", tags=["E7 - Escalation Ladder"])


@router.get("/grievances/{grievance_id}/escalation")
def read_grievance_escalation(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(
        require_roles("citizen", "officer", "supervisor", "senior", "admin", "developer")
    ),
):
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Grievance not found")
    ensure_ticket_access(current_user, ticket, write=False)
    is_protected = bool(ticket.sensitive or ticket.identity_hiding)
    mask_sens = is_protected and (current_user.role == "developer")
    return get_escalation_timeline(db, ticket, mask_sensitive=mask_sens)
