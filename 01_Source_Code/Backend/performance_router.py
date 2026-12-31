from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import DateTime, case, cast, func, literal
from sqlalchemy.orm import Session

from auth import AuthPrincipal, require_roles
from database import get_db
from models import Department, LiveGrievance, User

router = APIRouter(prefix="/api/performance", tags=["Feature B - Officer Performance Tracker"])

_RESOLVED_STATUSES = ("Resolved", "Closed", "AUTO_RESOLVED")


def sql_days_diff(db: Session, start_col, end_col):
    """Dialect-safe SQL expression returning floating-point days between two date strings."""
    dialect = db.bind.dialect.name if db.bind is not None else "sqlite"
    start_valid = start_col.isnot(None) & start_col.like("____-__-__%")
    if isinstance(end_col, str):
        end_expr = literal(end_col[:19])
        end_valid = literal(True)
    else:
        end_expr = func.substr(end_col, 1, 19)
        end_valid = end_col.isnot(None) & end_col.like("____-__-__%")

    if dialect == "postgresql":
        diff = (
            func.extract(
                "epoch",
                cast(end_expr, DateTime) - cast(func.substr(start_col, 1, 19), DateTime),
            )
            / 86400.0
        )
    else:
        diff = func.julianday(end_expr) - func.julianday(func.substr(start_col, 1, 19))

    return case((start_valid & end_valid, diff), else_=None)


def sql_days_diff_clamped(db: Session, start_col, end_col):
    diff = sql_days_diff(db, start_col, end_col)
    return case(
        (diff.isnot(None) & (diff >= 0), case((diff < 0.1, 0.1), else_=diff)),
        else_=None,
    )


def _aggregate_department_table(db: Session, model, now_str: str):
    is_resolved = model.status.in_(_RESOLVED_STATUSES)
    res_days = sql_days_diff_clamped(db, model.submission_date, model.resolution_date)
    elapsed_days = sql_days_diff(db, model.submission_date, now_str)
    sla_limit = func.coalesce(model.sla_days, 7)

    breach_cond = ~is_resolved & elapsed_days.isnot(None) & (elapsed_days > sla_limit)
    if hasattr(model, "sla_breach_risk"):
        breach_cond = (model.sla_breach_risk == True) | breach_cond  # noqa: E712

    return (
        db.query(
            model.department_id.label("department_id"),
            func.count().label("total_assigned"),
            func.sum(case((is_resolved, 1), else_=0)).label("resolved"),
            func.sum(case((~is_resolved, 1), else_=0)).label("pending"),
            func.coalesce(
                func.sum(case((is_resolved & res_days.isnot(None), res_days), else_=0.0)),
                0.0,
            ).label("total_resolution_days"),
            func.sum(case((is_resolved & res_days.isnot(None), 1), else_=0)).label("resolved_count_for_avg"),
            func.sum(case((breach_cond, 1), else_=0)).label("sla_breached"),
        )
        .filter(model.department_id.isnot(None))
        .group_by(model.department_id)
        .all()
    )


def compute_department_metrics(db: Session) -> List[Dict[str, Any]]:
    departments = db.query(Department).all()
    stats: Dict[str, Dict[str, Any]] = {
        d.department_id: {
            "department_id": d.department_id,
            "department_name": d.department_name,
            "total_assigned": 0,
            "resolved": 0,
            "pending": 0,
            "total_resolution_days": 0.0,
            "resolved_count_for_avg": 0,
            "sla_breached": 0,
        }
        for d in departments
    }

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for model in (LiveGrievance,):
        for row in _aggregate_department_table(db, model, now_str):
            d_id = row.department_id
            if not d_id:
                continue
            if d_id not in stats:
                stats[d_id] = {
                    "department_id": d_id,
                    "department_name": f"Department {d_id}",
                    "total_assigned": 0,
                    "resolved": 0,
                    "pending": 0,
                    "total_resolution_days": 0.0,
                    "resolved_count_for_avg": 0,
                    "sla_breached": 0,
                }
            st = stats[d_id]
            st["total_assigned"] += int(row.total_assigned or 0)
            st["resolved"] += int(row.resolved or 0)
            st["pending"] += int(row.pending or 0)
            st["total_resolution_days"] += float(row.total_resolution_days or 0.0)
            st["resolved_count_for_avg"] += int(row.resolved_count_for_avg or 0)
            st["sla_breached"] += int(row.sla_breached or 0)

    results = []
    for st in stats.values():
        total = st["total_assigned"]
        resolved = st["resolved"]
        rate = round((resolved / total * 100), 1) if total > 0 else 0.0
        avg_days = (
            round(st["total_resolution_days"] / st["resolved_count_for_avg"], 1)
            if st["resolved_count_for_avg"] > 0
            else 0.0
        )
        results.append({
            "department_id": st["department_id"],
            "department_name": st["department_name"],
            "total_assigned": total,
            "resolved": resolved,
            "pending": st["pending"],
            "avg_days": avg_days,
            "sla_breached": st["sla_breached"],
            "resolution_rate": rate,
        })

    return results


@router.get("/officers")
def get_officer_performance(
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "admin", "supervisor", "senior", "developer")),
):
    """Returns department and officer resolution metrics and SLA breach statistics."""
    data = compute_department_metrics(db)
    if current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id):
        if not current_user.department_id:
            return []
        data = [d for d in data if d["department_id"] == current_user.department_id]
    # Default sort by total assigned desc
    return sorted(data, key=lambda x: x["total_assigned"], reverse=True)


@router.get("/leaderboard")
def get_performance_leaderboard(
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "admin", "supervisor", "senior", "developer")),
):
    """Returns performance leaderboard ranked by fastest average resolution days and resolution rate."""
    data = compute_department_metrics(db)
    if current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id):
        if not current_user.department_id:
            return []
        data = [d for d in data if d["department_id"] == current_user.department_id]
    # Filter departments that have at least 1 ticket assigned for meaningful ranking
    active_depts = [d for d in data if d["total_assigned"] > 0]
    inactive_depts = [d for d in data if d["total_assigned"] == 0]
    active_sorted = sorted(active_depts, key=lambda x: (-x["resolution_rate"], x["avg_days"]))

    leaderboard = []
    for rank, d in enumerate(active_sorted, 1):
        leaderboard.append({"rank": rank, **d})
    for rank, d in enumerate(inactive_depts, len(active_sorted) + 1):
        leaderboard.append({"rank": rank, **d})
    return leaderboard


def _aggregate_bottlenecks_table(db: Session, model, now_str: str, department_id: Optional[str] = None):
    taluka_col = func.coalesce(func.nullif(func.trim(model.broad_location_taluka), ""), "Unspecified")
    cat_id_col = func.coalesce(func.nullif(func.trim(model.category_id), ""), "UNKNOWN")
    cat_name_col = func.coalesce(model.category, model.category_id, "UNKNOWN")
    is_resolved = model.status.in_(_RESOLVED_STATUSES)
    res_days = sql_days_diff_clamped(db, model.submission_date, model.resolution_date)
    elapsed_days = sql_days_diff(db, model.submission_date, now_str)
    sla_limit = func.coalesce(model.sla_days, 7)

    open_breach = ~is_resolved & elapsed_days.isnot(None) & (elapsed_days > sla_limit)
    if hasattr(model, "sla_breach_risk"):
        open_breach = (model.sla_breach_risk == True) | (model.is_overdue == True) | open_breach  # noqa: E712

    resolved_breach = is_resolved & res_days.isnot(None) & (res_days > sla_limit)
    breach_cond = resolved_breach | open_breach

    q = db.query(
        taluka_col.label("taluka"),
        cat_id_col.label("category_id"),
        cat_name_col.label("category"),
        func.count().label("total"),
        func.sum(case((~is_resolved, 1), else_=0)).label("open_count"),
        func.sum(case((is_resolved, 1), else_=0)).label("resolved_count"),
        func.sum(case((breach_cond, 1), else_=0)).label("breach_count"),
        func.coalesce(
            func.sum(case((is_resolved & res_days.isnot(None), res_days), else_=0.0)),
            0.0,
        ).label("total_days"),
        func.sum(case((is_resolved & res_days.isnot(None), 1), else_=0)).label("resolved_days_n"),
    )
    if department_id:
        q = q.filter(model.department_id == department_id)
    return q.group_by(taluka_col, cat_id_col, cat_name_col).all()


def compute_taluka_category_bottlenecks(
    db: Session,
    limit: int = 40,
    department_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Aggregates grievances by (taluka, category) using SQL GROUP BY to surface supervisory bottlenecks."""
    cells: Dict[tuple, Dict[str, Any]] = {}
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for model in (LiveGrievance,):
        for row in _aggregate_bottlenecks_table(db, model, now_str, department_id=department_id):
            taluka = (row.taluka or "Unspecified").strip() or "Unspecified"
            cat_id = (row.category_id or "UNKNOWN").strip()
            cat_name = (row.category or cat_id).strip()
            key = (taluka, cat_id, cat_name)
            if key not in cells:
                cells[key] = {
                    "taluka": taluka,
                    "category_id": cat_id,
                    "category": cat_name,
                    "total": 0,
                    "open_count": 0,
                    "resolved_count": 0,
                    "breach_count": 0,
                    "total_days": 0.0,
                    "resolved_days_n": 0,
                }
            cell = cells[key]
            cell["total"] += int(row.total or 0)
            cell["open_count"] += int(row.open_count or 0)
            cell["resolved_count"] += int(row.resolved_count or 0)
            cell["breach_count"] += int(row.breach_count or 0)
            cell["total_days"] += float(row.total_days or 0.0)
            cell["resolved_days_n"] += int(row.resolved_days_n or 0)

    rows = []
    for cell in cells.values():
        avg_days = round(cell["total_days"] / cell["resolved_days_n"], 1) if cell["resolved_days_n"] > 0 else 0.0
        breach_rate = round((cell["breach_count"] / cell["total"]) * 100.0, 1) if cell["total"] > 0 else 0.0
        rows.append({
            "taluka": cell["taluka"],
            "category_id": cell["category_id"],
            "category": cell["category"],
            "total": cell["total"],
            "open_count": cell["open_count"],
            "resolved_count": cell["resolved_count"],
            "breach_count": cell["breach_count"],
            "breach_rate": breach_rate,
            "avg_resolution_days": avg_days,
        })

    rows.sort(key=lambda r: (r["breach_count"], r["open_count"], r["breach_rate"], r["total"]), reverse=True)
    return {"rows": rows[:limit], "total_cells": len(rows)}


@router.get("/bottlenecks")
def get_taluka_category_bottlenecks(
    limit: int = 40,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "supervisor", "senior", "admin", "developer")),
):
    """Bottleneck table: grievances aggregated by taluka x category (dept-scoped for officers & departmental supervisors)."""
    dept_scope = None
    if current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id):
        if not current_user.department_id:
            return {"rows": [], "total_cells": 0}
        dept_scope = current_user.department_id
    return compute_taluka_category_bottlenecks(
        db,
        limit=max(1, min(limit, 100)),
        department_id=dept_scope,
    )


@router.get("/department/{department_id}/officers")
def get_department_officers_performance(
    department_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "supervisor", "senior", "admin", "developer")),
):
    """Returns per-officer resolution metrics inside a specific department."""
    if current_user.role == "officer" or (current_user.role == "supervisor" and current_user.department_id):
        if not current_user.department_id or department_id != current_user.department_id:
            raise HTTPException(
                status_code=403,
                detail="Access denied: you can only view officer performance for your own department.",
            )

    dept = db.query(Department).filter(Department.department_id == department_id).first()
    dept_name = dept.department_name if dept else department_id

    officers = (
        db.query(User)
        .filter(User.role == "officer", User.department_id == department_id)
        .order_by(User.name)
        .all()
    )
    tickets = db.query(LiveGrievance).filter(LiveGrievance.department_id == department_id).all()
    now_dt = datetime.now()

    def _compute_stats(subset):
        total = len(subset)
        resolved = 0
        breached = 0
        res_days_sum = 0.0
        res_days_cnt = 0
        for t in subset:
            is_res = t.status in _RESOLVED_STATUSES
            if is_res:
                resolved += 1
                try:
                    sub_dt = datetime.strptime(str(t.submission_date)[:19], "%Y-%m-%d %H:%M:%S")
                    res_dt = datetime.strptime(str(t.resolution_date)[:19], "%Y-%m-%d %H:%M:%S") if t.resolution_date else now_dt
                    d = max(0.1, (res_dt - sub_dt).total_seconds() / 86400.0)
                    res_days_sum += d
                    res_days_cnt += 1
                except Exception:
                    pass
                if t.sla_due_date and t.resolution_date and str(t.resolution_date) > str(t.sla_due_date):
                    breached += 1
            else:
                if bool(getattr(t, "sla_breach_risk", False)) or bool(getattr(t, "is_overdue", False)):
                    breached += 1
                elif t.sla_due_date and now_dt.strftime("%Y-%m-%d %H:%M:%S") > str(t.sla_due_date):
                    breached += 1
        avg_days = round(res_days_sum / res_days_cnt, 1) if res_days_cnt > 0 else 0.0
        res_rate = round((resolved / total) * 100.0, 1) if total > 0 else 0.0
        return {
            "total_assigned": total,
            "resolved": resolved,
            "open_cases": total - resolved,
            "avg_days": avg_days,
            "sla_breached": breached,
            "resolution_rate": res_rate,
        }

    officer_rows = []
    matched_ticket_ids = set()
    for u in officers:
        sub = [
            t for t in tickets
            if t.assigned_officer_id == u.user_id or (t.assigned_officer_name and t.assigned_officer_name == u.name)
        ]
        for t in sub:
            matched_ticket_ids.add(t.grievance_id)
        stats = _compute_stats(sub)
        officer_rows.append({
            "user_id": u.user_id,
            "name": u.name,
            "username": u.username,
            "is_active": bool(u.is_active),
            **stats,
        })

    unassigned = [t for t in tickets if t.grievance_id not in matched_ticket_ids]
    if unassigned:
        officer_rows.append({
            "user_id": "__UNASSIGNED__",
            "name": "Department Pool (Unassigned to Specific Officer)",
            "username": "dept-pool",
            "is_active": True,
            ** _compute_stats(unassigned),
        })

    officer_rows.sort(key=lambda x: (-x["resolution_rate"], -x["total_assigned"], x["avg_days"]))
    return {
        "department_id": department_id,
        "department_name": dept_name,
        "officers": officer_rows,
    }
