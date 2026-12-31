from datetime import datetime
from typing import Optional, Tuple
from sqlalchemy import func
from sqlalchemy.orm import Session

from models import LiveGrievance, User


def select_officer_for_ticket(
    db: Session,
    department_id: Optional[str],
    *,
    incident_group_id: Optional[str] = None,
    exclude_officer_id: Optional[str] = None,
) -> Tuple[Optional[User], str, str]:
    """
    Automatically select an active officer within `department_id`:
    1. Cluster-sticky: if `incident_group_id` already has an open ticket assigned
       to an active officer in this department (and not excluded), reuse that officer.
    2. Least-loaded + round-robin: count open tickets per active officer in the
       department and pick the one with fewest open tickets, breaking ties by
       oldest `last_assigned_at`.
    Returns `(officer_or_none, rule_name, human_reason)`.
    """
    if not department_id:
        return None, "NO_DEPARTMENT", "No department assigned; skipped officer routing."

    officers = (
        db.query(User)
        .filter(
            User.role == "officer",
            User.department_id == department_id,
            User.is_active == True,  # noqa: E712
        )
        .all()
    )
    if not officers:
        return None, "NO_ACTIVE_OFFICER", f"No active officers in department {department_id}."

    eligible = [o for o in officers if o.user_id != exclude_officer_id]
    if not eligible:
        # Only one officer in department and they are the excluded one
        return (
            None,
            "NO_ALTERNATE_OFFICER",
            f"No other active officer available in department {department_id} besides {exclude_officer_id}.",
        )

    eligible_by_id = {o.user_id: o for o in eligible}
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 1. Cluster-sticky routing
    if incident_group_id:
        cluster_row = (
            db.query(LiveGrievance.assigned_officer_id)
            .filter(
                LiveGrievance.incident_group_id == incident_group_id,
                LiveGrievance.department_id == department_id,
                LiveGrievance.assigned_officer_id.isnot(None),
                LiveGrievance.status.notin_(["Resolved", "Closed"]),
            )
            .first()
        )
        if cluster_row and cluster_row[0] in eligible_by_id:
            chosen = eligible_by_id[cluster_row[0]]
            chosen.last_assigned_at = now_str
            return (
                chosen,
                "CLUSTER_STICKY_ROUTING",
                f"Auto-routed to {chosen.name} ({chosen.username}) to match existing cluster {incident_group_id}.",
            )

    # 2. Least-loaded + round-robin tie-break
    load_rows = (
        db.query(LiveGrievance.assigned_officer_id, func.count(LiveGrievance.grievance_id))
        .filter(
            LiveGrievance.department_id == department_id,
            LiveGrievance.assigned_officer_id.in_(list(eligible_by_id.keys())),
            LiveGrievance.status.notin_(["Resolved", "Closed"]),
        )
        .group_by(LiveGrievance.assigned_officer_id)
        .all()
    )
    open_loads = {uid: int(cnt) for uid, cnt in load_rows}

    chosen = min(
        eligible,
        key=lambda o: (
            open_loads.get(o.user_id, 0),
            o.last_assigned_at or "",
            o.created_at or "",
            o.user_id,
        ),
    )
    chosen.last_assigned_at = now_str
    chosen_load = open_loads.get(chosen.user_id, 0)
    return (
        chosen,
        "LEAST_LOADED_ROUND_ROBIN",
        f"Auto-routed to {chosen.name} ({chosen.username}) — lowest open workload in {department_id} ({chosen_load} open).",
    )
