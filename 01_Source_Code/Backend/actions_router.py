from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import desc

from database import get_db
from action_models import ActionWebhookLog, ActionNotificationLog
from models import LiveGrievance
from agents.action_agent import ActionAgent
from auth import AuthPrincipal, require_roles
from access import ensure_ticket_access, is_supervisor

router = APIRouter(prefix="/api/actions", tags=["Feature 06 - Agentic Actions"])
action_agent = ActionAgent()


class ExecuteActionRequest(BaseModel):
    language: str = "en"
    force_webhook: bool = False


class WebhookLogOut(BaseModel):
    webhook_log_id: int
    grievance_id: str
    department_id: Optional[str] = None
    mock_webhook_id: Optional[str] = None
    target_url: str
    action_type: str
    payload_json: str
    http_status: int
    response_body: Optional[str] = None
    execution_mode: str
    created_at: str

    class Config:
        from_attributes = True


class NotificationLogOut(BaseModel):
    notification_id: int
    grievance_id: str
    channel: str
    recipient_role: str
    recipient_address: Optional[str] = None
    language: str
    subject: Optional[str] = None
    message_body: str
    delivery_status: str
    created_at: str

    class Config:
        from_attributes = True


@router.post("/execute/{grievance_id}")
def execute_actions(
    grievance_id: str,
    body: ExecuteActionRequest = ExecuteActionRequest(),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin", "supervisor", "senior")),
):
    """Triggers autonomous assignment, webhook dispatch, and WhatsApp/Email alerts for a ticket."""
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Grievance not found")
    ensure_ticket_access(current_user, ticket, write=True)
    try:
        return action_agent.execute_for_grievance(
            db=db,
            grievance_id=grievance_id,
            language=body.language,
            force_webhook=body.force_webhook,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/escalate-sla")
def escalate_sla(
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin", "supervisor")),
):
    """Dispatches supervisor escalation webhooks and emails for SLA-at-risk open tickets (dept-scoped for officers)."""
    dept_scope = None
    if current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id):
        if not current_user.department_id:
            raise HTTPException(status_code=403, detail="Account has no assigned department.")
        dept_scope = current_user.department_id
    return action_agent.escalate_sla_breaches(db=db, department_id=dept_scope)


@router.get("/webhooks", response_model=List[WebhookLogOut])
def list_webhooks(
    grievance_id: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin", "supervisor", "developer")),
):
    action_agent.ensure_tables()
    q = db.query(ActionWebhookLog)
    if current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id):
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
        allowed_ids = {t.grievance_id for t in ticket_q.all()}
        if current_user.role == "officer":
            q = q.filter(ActionWebhookLog.grievance_id.in_(allowed_ids))
        else:
            q = q.filter(
                (ActionWebhookLog.department_id == current_user.department_id)
                | (ActionWebhookLog.grievance_id.in_(allowed_ids))
            )
    if grievance_id:
        q = q.filter(ActionWebhookLog.grievance_id == grievance_id)
    rows = q.order_by(desc(ActionWebhookLog.webhook_log_id)).offset(offset).limit(limit).all()
    if current_user.role == "developer":
        protected_ids = {
            t.grievance_id
            for t in db.query(LiveGrievance).filter(
                (LiveGrievance.sensitive == True) | (LiveGrievance.identity_hiding == True)
            ).all()
        }
        for r in rows:
            if r.grievance_id in protected_ids:
                r.payload_json = '{"masked_for_developer": true}'
    return rows


@router.get("/notifications", response_model=List[NotificationLogOut])
def list_notifications(
    grievance_id: Optional[str] = None,
    channel: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin", "supervisor", "developer")),
):
    action_agent.ensure_tables()
    q = db.query(ActionNotificationLog)
    if current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id):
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
        allowed_ids = {t.grievance_id for t in ticket_q.all()}
        q = q.filter(ActionNotificationLog.grievance_id.in_(allowed_ids))
    if grievance_id:
        q = q.filter(ActionNotificationLog.grievance_id == grievance_id)
    if channel:
        q = q.filter(ActionNotificationLog.channel == channel.upper())
    rows = q.order_by(desc(ActionNotificationLog.notification_id)).offset(offset).limit(limit).all()
    if current_user.role == "developer":
        protected_ids = {
            t.grievance_id
            for t in db.query(LiveGrievance).filter(
                (LiveGrievance.sensitive == True) | (LiveGrievance.identity_hiding == True)
            ).all()
        }
        for r in rows:
            if r.grievance_id in protected_ids:
                r.recipient_address = "[CONFIDENTIAL_MASKED]"
    return rows
