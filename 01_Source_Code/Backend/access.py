"""Centralized role-based access control and ticket/department scoping helpers."""

import re
from typing import Any, Dict, Iterable, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Query, Session

from auth import AuthPrincipal, hash_contact
from models import LiveGrievance, User

SUPERVISOR_ROLES = {"admin", "supervisor"}
DEPARTMENT_SCOPED_ROLES = {"officer", "field_worker"}
READ_ONLY_ROLES = {"guest", "developer"}


def is_supervisor(user: AuthPrincipal) -> bool:
    """Return True if the principal has supervisor/admin cross-department privileges."""
    return user.role in SUPERVISOR_ROLES


def is_ticket_owner(user: AuthPrincipal, ticket: LiveGrievance) -> bool:
    """Return True if the citizen principal owns the given LiveGrievance."""
    if ticket.citizen_user_id and ticket.citizen_user_id == user.user_id:
        return True
    for candidate in (user.phone, user.username):
        c_hash = hash_contact(candidate)
        if c_hash and ticket.citizen_contact_hash and c_hash == ticket.citizen_contact_hash:
            return True
    return False


def linked_grievance_ids_for_user(db: Optional[Session], user: AuthPrincipal) -> set:
    """Return grievance_ids where user's department or user_id owns or previously held a task."""
    if db is None:
        return set()
    dept = (getattr(user, "department_id", None) or "").strip()
    uid = (getattr(user, "user_id", None) or "").strip()
    gids = set()
    try:
        cols = {r[1] for r in db.execute(text("PRAGMA table_info(grievance_tasks)")).fetchall()}
    except Exception:
        cols = set()
    if not cols:
        return gids
    dept_col = "department_id" if "department_id" in cols else "owner_dept"
    try:
        if dept:
            for (g,) in db.execute(
                text(f"SELECT DISTINCT grievance_id FROM grievance_tasks WHERE {dept_col} = :d"),
                {"d": dept},
            ).fetchall():
                if g:
                    gids.add(g)
        if uid and "owner_user_id" in cols:
            for (g,) in db.execute(
                text("SELECT DISTINCT grievance_id FROM grievance_tasks WHERE owner_user_id = :u"),
                {"u": uid},
            ).fetchall():
                if g:
                    gids.add(g)
    except Exception:
        pass
    # Also include grievances where user's department previously held a transferred task
    try:
        tcols = {r[1] for r in db.execute(text("PRAGMA table_info(task_transfers)")).fetchall()}
        if dept and tcols:
            id_col = "task_id" if "task_id" in cols else "id"
            for (g,) in db.execute(
                text(
                    f"SELECT DISTINCT gt.grievance_id FROM task_transfers tt "
                    f"JOIN grievance_tasks gt ON gt.{id_col} = tt.task_id "
                    f"WHERE tt.from_department_id = :d OR tt.to_department_id = :d"
                ),
                {"d": dept},
            ).fetchall():
                if g:
                    gids.add(g)
    except Exception:
        pass
    return gids


def officer_can_see(ticket: LiveGrievance, user: AuthPrincipal, db: Optional[Session] = None) -> bool:
    """Centralized visibility helper: own department OR owns/held a task on the grievance."""
    if user.role in ("admin", "developer", "mcp_service", "senior"):
        return True
    if user.role == "supervisor":
        if not user.department_id:
            return True
        return ticket.department_id == user.department_id
    if user.role in DEPARTMENT_SCOPED_ROLES:
        if user.department_id and ticket.department_id == user.department_id:
            return True
        return ticket.grievance_id in linked_grievance_ids_for_user(db, user)
    if user.role == "citizen":
        return is_ticket_owner(user, ticket)
    return False


def ensure_ticket_access(
    user: AuthPrincipal,
    ticket: LiveGrievance,
    *,
    write: bool = False,
) -> None:
    """
    Enforce ticket-level RBAC:
    - admin / supervisor: all tickets (read & write)
    - officer / field_worker: same department_id only (else 403)
    - developer: read-only (403 on write; caller must mask protected fields)
    - citizen: owner only (else 403)
    - guest: read-only via dedicated ticket+last4 endpoint (403 here)
    - mcp_service: allowed
    """
    if user.role == "guest":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Guest access is read-only via ticket tracking.",
        )

    if write and user.role in READ_ONLY_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{user.role}' has read-only access.",
        )

    if user.role in ("senior", "mcp_service"):
        return

    if user.role == "admin":
        return

    if user.role == "supervisor":
        if user.department_id and ticket.department_id != user.department_id:
            from sqlalchemy.orm import object_session
            sess = object_session(ticket)
            if sess is not None:
                try:
                    from linked_tasks import is_department_involved_in_grievance, is_department_active_custodian
                    if is_department_involved_in_grievance(sess, ticket.grievance_id, user.department_id):
                        if not write or is_department_active_custodian(sess, ticket.grievance_id, user.department_id):
                            return
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Read-only: this inter-department case is currently in another department's custody.",
                        )
                except HTTPException:
                    raise
                except Exception:
                    pass
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: departmental supervisor can only access tickets in their department.",
            )
        return

    if user.role == "developer":
        return

    if user.role in DEPARTMENT_SCOPED_ROLES:
        if not user.department_id or ticket.department_id != user.department_id:
            if user.department_id:
                from sqlalchemy.orm import object_session
                sess = object_session(ticket)
                if sess is not None:
                    try:
                        from linked_tasks import is_department_involved_in_grievance, is_department_active_custodian
                        if is_department_involved_in_grievance(sess, ticket.grievance_id, user.department_id):
                            if not write or is_department_active_custodian(sess, ticket.grievance_id, user.department_id):
                                return
                            raise HTTPException(
                                status_code=status.HTTP_403_FORBIDDEN,
                                detail="Read-only: this inter-department case is currently in another department's custody.",
                            )
                    except HTTPException:
                        raise
                    except Exception:
                        pass
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: ticket belongs to another department.",
            )
        return

    if user.role == "citizen":
        if not is_ticket_owner(user, ticket):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: you can only access your own tickets.",
            )
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Role '{user.role}' is not authorized for this ticket.",
    )


def ensure_department_access(
    user: AuthPrincipal,
    department_id: Optional[str],
    *,
    write: bool = False,
) -> None:
    """Enforce department-level RBAC for department-scoped endpoints."""
    if write and user.role in READ_ONLY_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{user.role}' has read-only access.",
        )

    if user.role in ("senior", "mcp_service"):
        return

    if user.role == "admin":
        return

    if user.role == "supervisor":
        if user.department_id and (not department_id or department_id != user.department_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: departmental supervisor can only access their own department.",
            )
        return

    if user.role == "developer":
        return

    if user.role in DEPARTMENT_SCOPED_ROLES:
        if not user.department_id or not department_id or department_id != user.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: resource belongs to another department.",
            )
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Role '{user.role}' is not authorized for department resources.",
    )


def filter_tickets_for_user(query: Query, user: AuthPrincipal) -> Query:
    """Scope a LiveGrievance SQLAlchemy query to what the principal is allowed to see."""
    if user.role in ("admin", "developer", "mcp_service"):
        return query

    if user.role == "supervisor":
        if user.department_id:
            return query.filter(LiveGrievance.department_id == user.department_id)
        return query.filter(
            or_(
                LiveGrievance.escalation_level == "SUPERVISOR",
                LiveGrievance.escalation_owner_role == "SUPERVISOR",
                LiveGrievance.escalation_owner_id == user.user_id,
            )
        )

    if user.role == "senior":
        return query.filter(
            or_(
                LiveGrievance.escalation_level == "SENIOR",
                LiveGrievance.escalation_owner_role == "SENIOR",
                LiveGrievance.escalation_owner_id == user.user_id,
            )
        )

    if user.role in DEPARTMENT_SCOPED_ROLES:
        if not user.department_id:
            return query.filter(False)
        linked_gids = linked_grievance_ids_for_user(getattr(query, "session", None), user)
        clauses = [
            LiveGrievance.department_id == user.department_id,
            LiveGrievance.assigned_officer_id == user.user_id,
        ]
        if linked_gids:
            clauses.append(LiveGrievance.grievance_id.in_(linked_gids))
        base = or_(*clauses)
        if user.role == "officer":
            return query.filter(
                base,
                or_(
                    LiveGrievance.escalation_level.is_(None),
                    LiveGrievance.escalation_level == "",
                    func.upper(LiveGrievance.escalation_level) == "OFFICER",
                ),
            )
        return query.filter(base)

    if user.role == "citizen":
        conditions = [LiveGrievance.citizen_user_id == user.user_id]
        for candidate in (user.phone, user.username):
            c_hash = hash_contact(candidate)
            if c_hash:
                conditions.append(LiveGrievance.citizen_contact_hash == c_hash)
        return query.filter(or_(*conditions))

    return query.filter(False)


def verify_guest_ticket_access(
    ticket: LiveGrievance,
    phone_last4: str,
    db: Optional[Session] = None,
) -> bool:
    """
    Verify guest tracking using exact 4-digit phone suffix.
    Checks ticket.citizen_contact first, then linked User.phone if ticket contact was masked.
    """
    cleaned = re.sub(r"\D", "", (phone_last4 or "").strip())
    if len(cleaned) != 4:
        return False

    raw_digits = re.sub(r"\D", "", ticket.citizen_contact or "")
    if len(raw_digits) >= 4 and raw_digits[-4:] == cleaned:
        return True

    if db is not None and ticket.citizen_user_id:
        user_row = db.query(User).filter(User.user_id == ticket.citizen_user_id).first()
        if user_row and user_row.phone:
            u_digits = re.sub(r"\D", "", user_row.phone)
            if len(u_digits) >= 4 and u_digits[-4:] == cleaned:
                return True

    return False


def format_guest_tracking_view(
    ticket: LiveGrievance,
    timeline_events: Iterable[Any] = (),
    department_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Return strictly public status & timeline metadata for guest tracking.
    Never exposes citizen_name, citizen_contact, complaint_text, original_text, photo_url, or GPS.
    """
    safe_timeline: List[Dict[str, Any]] = []
    for ev in timeline_events:
        safe_timeline.append(
            {
                "stage_name": getattr(ev, "stage_name", None),
                "new_status": getattr(ev, "new_status", None),
                "timestamp": getattr(ev, "timestamp", None),
                "updated_by_role": getattr(ev, "updated_by_role", None),
                "department_id": getattr(ev, "department_id", None),
            }
        )

    due_val = getattr(ticket, "sla_deadline", None) or getattr(ticket, "sla_due_date", None)
    return {
        "grievance_id": ticket.grievance_id,
        "status": ticket.status,
        "category_id": ticket.category_id,
        "department_id": ticket.department_id,
        "department_name": department_name or getattr(ticket, "department_name", None),
        "priority": ticket.priority,
        "broad_location_taluka": ticket.broad_location_taluka,
        "submission_date": getattr(ticket, "submission_date", None),
        "sla_deadline": due_val,
        "sla_due_date": getattr(ticket, "sla_due_date", None) or due_val,
        "sla_days": getattr(ticket, "sla_days", None),
        "incident_group_id": ticket.incident_group_id,
        "timeline": safe_timeline,
    }
