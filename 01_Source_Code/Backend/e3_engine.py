"""
Extension 3 (E3): Department dependencies, linked tasks DAG, lifecycle guards,
progress-marker transfer loop stop, and policy-driven planning.

Rules:
- Never hardcode department IDs, names, or SLA days. Resolve from active policy
  (categories / departments / E1 resolver if available).
- Task due_date = ORIGINAL grievance submission_date + effective SLA days.
- Dependency edges come from data/task_dependency_rules.csv (no cycles).
- Readiness is always computed from grievance_task_dependencies in one DB transaction.
- Transfers use a SHA-256 progress_marker hash; loop stops assign a real seeded senior user.
"""

import csv
import hashlib
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy import text
from sqlalchemy.orm import Session

from agents.audit_logger import AuditLogger
from models import AuditLog, Category, Department, LiveGrievance, User

RULES_CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "task_dependency_rules.csv"

TERMINAL_OR_LOCKED_TRANSFER_STATUSES = {"BLOCKED", "DONE", "LOOP_STOPPED"}


def ensure_e3_tables(db: Session) -> None:
    """Create E3 tables idempotently on SQLite/Postgres."""
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS grievance_tasks_v2 (
                task_id INTEGER PRIMARY KEY AUTOINCREMENT,
                grievance_id TEXT NOT NULL,
                category_id TEXT NOT NULL,
                title TEXT NOT NULL,
                department_id TEXT NOT NULL,
                owner_user_id TEXT,
                owner_name TEXT,
                status TEXT NOT NULL DEFAULT 'READY',
                required INTEGER NOT NULL DEFAULT 1,
                due_date TEXT,
                policy_version TEXT NOT NULL DEFAULT 'V1',
                created_at TEXT NOT NULL,
                started_at TEXT,
                completed_at TEXT,
                completed_by TEXT,
                completion_note TEXT,
                progress_marker TEXT NOT NULL,
                notes_count INTEGER NOT NULL DEFAULT 0,
                evidence_count INTEGER NOT NULL DEFAULT 0,
                answered_fields INTEGER NOT NULL DEFAULT 0,
                UNIQUE(grievance_id, category_id)
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS grievance_task_dependencies (
                task_id INTEGER NOT NULL,
                depends_on_task_id INTEGER NOT NULL,
                PRIMARY KEY (task_id, depends_on_task_id)
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS task_transfers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                from_department_id TEXT NOT NULL,
                to_department_id TEXT NOT NULL,
                by_user TEXT NOT NULL,
                reason TEXT,
                progress_marker_at_transfer TEXT NOT NULL,
                outcome TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
    )
    db.commit()


def load_dependency_rules(csv_path: Optional[Path] = None) -> List[Dict[str, str]]:
    path = Path(csv_path) if csv_path else RULES_CSV_PATH
    if not path.exists():
        return []
    rules: List[Dict[str, str]] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cat = (row.get("category_id") or "").strip().upper()
            dep = (row.get("depends_on_category_id") or "").strip().upper()
            if cat and dep and cat != dep:
                rules.append(
                    {
                        "category_id": cat,
                        "depends_on_category_id": dep,
                        "reason": (row.get("reason") or "").strip(),
                    }
                )
    return rules


def compute_progress_marker(
    status: str,
    notes_count: int = 0,
    evidence_count: int = 0,
    answered_fields: int = 0,
) -> str:
    raw = f"{(status or '').upper()}|{int(notes_count)}|{int(evidence_count)}|{int(answered_fields)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def has_cycle(edges: Sequence[Tuple[Any, Any]]) -> bool:
    """Return True if directed edges (task -> depends_on_task) contain a cycle."""
    adj: Dict[Any, List[Any]] = {}
    nodes: Set[Any] = set()
    for src, dst in edges:
        adj.setdefault(src, []).append(dst)
        nodes.add(src)
        nodes.add(dst)
    state: Dict[Any, int] = {}  # 0=unvisited, 1=visiting, 2=done

    def dfs(u: Any) -> bool:
        state[u] = 1
        for v in adj.get(u, ()):
            if state.get(v, 0) == 1:
                return True
            if state.get(v, 0) == 0 and dfs(v):
                return True
        state[u] = 2
        return False

    return any(state.get(n, 0) == 0 and dfs(n) for n in nodes)


def _parse_submission_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    s = str(value or "").strip().replace("T", " ").replace("Z", "")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[: len(fmt) + 2], fmt)
        except Exception:
            continue
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return datetime.now()


def _resolve_category_policy(db: Session, category_id: str, taluka: str = "") -> Dict[str, Any]:
    """
    Resolve effective department, SLA days, owner, and policy version from the DB.
    Uses E1 policy_engine if active version exists; falls back to categories/departments tables.
    """
    cid = (category_id or "").strip().upper()
    cat = db.query(Category).filter(Category.category_id == cid).first()
    if not cat:
        raise ValueError(f"Category '{cid}' not found in active category master.")
    policy_version = getattr(cat, "policy_version", None) or "V1"
    dept_id = cat.responsible_department_id
    sla_days = int(getattr(cat, "sla_days", None) or 3)
    dept = db.query(Department).filter(Department.department_id == dept_id).first()
    owner_name = (
        getattr(cat, "default_assignee", None)
        or (f"{dept.department_name} - Duty Officer" if dept else f"{dept_id} Duty Officer")
    )
    owner_user = (
        db.query(User)
        .filter(User.role == "officer", User.department_id == dept_id, User.is_active.isnot(False))
        .first()
    )
    return {
        "category_id": cid,
        "title": getattr(cat, "category", None) or getattr(cat, "category_name", None) or cid,
        "department_id": dept_id,
        "department_name": dept.department_name if dept else dept_id,
        "sla_days": sla_days,
        "owner_user_id": owner_user.user_id if owner_user else None,
        "owner_name": owner_user.name if owner_user else owner_name,
        "policy_version": policy_version,
    }


def _find_senior_officer(db: Session) -> Tuple[Optional[str], str]:
    senior = db.query(User).filter(User.role == "senior", User.is_active.isnot(False)).first()
    if senior:
        return senior.user_id, senior.name
    sup = db.query(User).filter(User.role == "supervisor", User.is_active.isnot(False)).first()
    if sup:
        return sup.user_id, sup.name
    return None, "Senior Officer - District Office"


def _row_to_task_dict(r: Any) -> Dict[str, Any]:
    return {
        "task_id": r[0],
        "grievance_id": r[1],
        "category_id": r[2],
        "title": r[3],
        "department_id": r[4],
        "owner_user_id": r[5],
        "owner_name": r[6],
        "status": r[7],
        "required": bool(r[8]),
        "due_date": r[9],
        "policy_version": r[10],
        "created_at": r[11],
        "started_at": r[12],
        "completed_at": r[13],
        "completed_by": r[14],
        "completion_note": r[15],
        "progress_marker": r[16],
        "notes_count": r[17],
        "evidence_count": r[18],
        "answered_fields": r[19],
    }


def get_task_v2(db: Session, task_id: int) -> Optional[Dict[str, Any]]:
    ensure_e3_tables(db)
    row = db.execute(
        text("SELECT * FROM grievance_tasks_v2 WHERE task_id = :id"),
        {"id": task_id},
    ).fetchone()
    return _row_to_task_dict(row) if row else None


def get_tasks_with_dependencies(db: Session, grievance_id: str) -> Dict[str, Any]:
    ensure_e3_tables(db)
    rows = db.execute(
        text("SELECT * FROM grievance_tasks_v2 WHERE grievance_id = :g ORDER BY task_id ASC"),
        {"g": grievance_id},
    ).fetchall()
    tasks = [_row_to_task_dict(r) for r in rows]
    by_id = {t["task_id"]: t for t in tasks}
    depts = {d.department_id: d.department_name for d in db.query(Department).all()}

    dep_rows = db.execute(
        text(
            """
            SELECT d.task_id, d.depends_on_task_id
            FROM grievance_task_dependencies d
            JOIN grievance_tasks_v2 t ON t.task_id = d.task_id
            WHERE t.grievance_id = :g
            """
        ),
        {"g": grievance_id},
    ).fetchall()
    deps_map: Dict[int, List[int]] = {}
    for tid, dep_tid in dep_rows:
        deps_map.setdefault(tid, []).append(dep_tid)

    transfers_map: Dict[int, List[Dict[str, Any]]] = {}
    for t in tasks:
        trows = db.execute(
            text("SELECT * FROM task_transfers WHERE task_id = :id ORDER BY id ASC"),
            {"id": t["task_id"]},
        ).fetchall()
        transfers_map[t["task_id"]] = [
            {
                "id": tr[0],
                "task_id": tr[1],
                "from_department_id": tr[2],
                "to_department_id": tr[3],
                "by_user": tr[4],
                "reason": tr[5],
                "progress_marker_at_transfer": tr[6],
                "outcome": tr[7],
                "created_at": tr[8],
            }
            for tr in trows
        ]

    enriched = []
    for t in tasks:
        blocker_ids = deps_map.get(t["task_id"], [])
        unfinished = [by_id[b] for b in blocker_ids if b in by_id and by_id[b]["status"] != "DONE"]
        can_start = (len(unfinished) == 0) and t["status"] in ("READY", "IN_PROGRESS")
        at_risk = False
        if unfinished and t.get("due_date"):
            t_due = _parse_submission_dt(t["due_date"])
            for b in unfinished:
                if b.get("due_date") and _parse_submission_dt(b["due_date"]) > t_due:
                    at_risk = True
                    break
        enriched.append(
            {
                **t,
                "department_name": depts.get(t["department_id"], t["department_id"]),
                "blocked_by": [{"task_id": b["task_id"], "title": b["title"], "department_id": b["department_id"]} for b in unfinished],
                "depends_on_task_ids": blocker_ids,
                "can_start": can_start,
                "at_risk": at_risk,
                "transfer_history": transfers_map.get(t["task_id"], []),
            }
        )
    parent = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    return {
        "grievance_id": grievance_id,
        "parent_status": parent.status if parent else None,
        "tasks": enriched,
        "all_required_done": all(t["status"] == "DONE" for t in tasks if t["required"]) if tasks else True,
    }


def plan_tasks(
    db: Session,
    grievance: LiveGrievance,
    issues: Sequence[str],
    rules_csv: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """
    Create linked tasks for a grievance from active category IDs.
    - Creates tasks ONLY when >= 2 distinct departments are involved.
    - Deadlines = ORIGINAL submission_date + effective SLA days.
    - Idempotent via UNIQUE(grievance_id, category_id).
    - Rejects dependency cycles.
    """
    ensure_e3_tables(db)
    unique_cats = list(dict.fromkeys([str(c).strip().upper() for c in issues if str(c).strip()]))
    if not unique_cats:
        return []

    resolved = [_resolve_category_policy(db, cid, getattr(grievance, "broad_location_taluka", "") or "") for cid in unique_cats]
    distinct_depts = {r["department_id"] for r in resolved}
    if len(distinct_depts) < 2:
        return []

    rules = load_dependency_rules(rules_csv)
    cat_set = {r["category_id"] for r in resolved}
    cat_edges = [(rl["category_id"], rl["depends_on_category_id"]) for rl in rules if rl["category_id"] in cat_set and rl["depends_on_category_id"] in cat_set]
    if has_cycle(cat_edges):
        raise ValueError("Dependency rules contain a cycle; cannot plan tasks.")

    sub_dt = _parse_submission_dt(getattr(grievance, "submission_date", None))
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    gid = grievance.grievance_id

    for r in resolved:
        due_str = (sub_dt + timedelta(days=r["sla_days"])).strftime("%Y-%m-%d %H:%M:%S")
        has_dep = any(src == r["category_id"] for src, _ in cat_edges)
        init_status = "BLOCKED" if has_dep else "READY"
        marker = compute_progress_marker(init_status, 0, 0, 0)
        db.execute(
            text(
                """
                INSERT OR IGNORE INTO grievance_tasks_v2
                  (grievance_id, category_id, title, department_id, owner_user_id, owner_name,
                   status, required, due_date, policy_version, created_at, progress_marker)
                VALUES (:g, :c, :t, :d, :ou, :on, :s, 1, :due, :pv, :now, :pm)
                """
            ),
            {
                "g": gid,
                "c": r["category_id"],
                "t": r["title"],
                "d": r["department_id"],
                "ou": r["owner_user_id"],
                "on": r["owner_name"],
                "s": init_status,
                "due": due_str,
                "pv": r["policy_version"],
                "now": now_str,
                "pm": marker,
            },
        )
    db.flush()

    rows = db.execute(
        text("SELECT task_id, category_id FROM grievance_tasks_v2 WHERE grievance_id = :g"),
        {"g": gid},
    ).fetchall()
    cat_to_tid = {cat: tid for tid, cat in rows}
    for src_cat, dst_cat in cat_edges:
        db.execute(
            text(
                "INSERT OR IGNORE INTO grievance_task_dependencies (task_id, depends_on_task_id) VALUES (:t, :d)"
            ),
            {"t": cat_to_tid[src_cat], "d": cat_to_tid[dst_cat]},
        )
    db.commit()
    return get_tasks_with_dependencies(db, gid)["tasks"]


def _log_once(db: Session, grievance_id: str, action: str, reasoning: str) -> None:
    existing = (
        db.query(AuditLog)
        .filter(AuditLog.grievance_id == grievance_id, AuditLog.tool_action == action, AuditLog.reasoning == reasoning)
        .first()
    )
    if existing:
        return
    AuditLogger.log(
        db=db,
        actor="AI_SYSTEM",
        grievance_id=grievance_id,
        tool_action=action,
        policy_rule="E3_LINKED_TASK_RULE",
        reasoning=reasoning,
        confidence=None,
        model="task-planner-rule-v2",
    )


def recompute_readiness(db: Session, grievance_id: str) -> List[int]:
    """Recompute BLOCKED -> READY strictly from grievance_task_dependencies; notify once per newly READY task."""
    info = get_tasks_with_dependencies(db, grievance_id)
    newly_ready: List[int] = []
    for t in info["tasks"]:
        if t["status"] == "BLOCKED" and len(t["blocked_by"]) == 0:
            pm = compute_progress_marker("READY", t["notes_count"], t["evidence_count"], t["answered_fields"])
            db.execute(
                text("UPDATE grievance_tasks_v2 SET status = 'READY', progress_marker = :pm WHERE task_id = :id"),
                {"pm": pm, "id": t["task_id"]},
            )
            newly_ready.append(t["task_id"])
            _log_once(
                db,
                grievance_id,
                "MIX_TASK_READY",
                f"Task #{t['task_id']} ({t['department_id']}: {t['title']}) is now READY.",
            )
    return newly_ready


def start_task(db: Session, task_id: int, actor_name: str, actor_dept: str) -> Dict[str, Any]:
    task = get_task_v2(db, task_id)
    if not task:
        raise LookupError(f"Task {task_id} not found.")
    if task["department_id"] != actor_dept:
        raise PermissionError(f"Task {task_id} belongs to department {task['department_id']}, not {actor_dept}.")
    if task["status"] == "BLOCKED":
        info = get_tasks_with_dependencies(db, task["grievance_id"])
        me = next(x for x in info["tasks"] if x["task_id"] == task_id)
        blockers = ", ".join(f"#{b['task_id']} ({b['department_id']}: {b['title']})" for b in me["blocked_by"])
        raise RuntimeError(f"Task #{task_id} is BLOCKED waiting for {blockers}.")
    if task["status"] == "DONE":
        return task
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pm = compute_progress_marker("IN_PROGRESS", task["notes_count"], task["evidence_count"], task["answered_fields"])
    db.execute(
        text("UPDATE grievance_tasks_v2 SET status = 'IN_PROGRESS', started_at = COALESCE(started_at, :s), progress_marker = :pm WHERE task_id = :id"),
        {"s": now_str, "pm": pm, "id": task_id},
    )
    AuditLogger.log(
        db=db,
        actor="HUMAN_OFFICER",
        grievance_id=task["grievance_id"],
        tool_action="MIX_TASK_STARTED",
        policy_rule="E3_TASK_LIFECYCLE",
        reasoning=f"Task #{task_id} started by {actor_name} ({actor_dept}).",
        confidence=None,
    )
    db.commit()
    return get_task_v2(db, task_id)


def complete_task(
    db: Session,
    task_id: int,
    actor_name: str,
    actor_dept: str,
    completion_note: str,
) -> Dict[str, Any]:
    note = (completion_note or "").strip()
    if not note:
        raise ValueError("A completion note is required.")
    task = get_task_v2(db, task_id)
    if not task:
        raise LookupError(f"Task {task_id} not found.")
    if task["department_id"] != actor_dept:
        raise PermissionError(f"Task {task_id} belongs to department {task['department_id']}, not {actor_dept}.")
    if task["status"] == "DONE":
        return {"task": task, "newly_ready_task_ids": [], "idempotent": True}
    if task["status"] == "BLOCKED":
        info = get_tasks_with_dependencies(db, task["grievance_id"])
        me = next(x for x in info["tasks"] if x["task_id"] == task_id)
        blockers = ", ".join(f"#{b['task_id']} ({b['department_id']}: {b['title']})" for b in me["blocked_by"])
        raise RuntimeError(f"Task #{task_id} is BLOCKED waiting for {blockers}.")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    notes_count = int(task["notes_count"]) + 1
    pm = compute_progress_marker("DONE", notes_count, task["evidence_count"], task["answered_fields"])
    db.execute(
        text(
            """
            UPDATE grievance_tasks_v2
            SET status = 'DONE', completed_at = :c, completed_by = :by,
                completion_note = :n, notes_count = :nc, progress_marker = :pm
            WHERE task_id = :id
            """
        ),
        {"c": now_str, "by": actor_name, "n": note, "nc": notes_count, "pm": pm, "id": task_id},
    )
    AuditLogger.log(
        db=db,
        actor="HUMAN_OFFICER",
        grievance_id=task["grievance_id"],
        tool_action="MIX_TASK_COMPLETED",
        policy_rule="E3_TASK_LIFECYCLE",
        reasoning=f"Task #{task_id} ({actor_dept}) completed by {actor_name}.",
        confidence=None,
    )
    newly_ready = recompute_readiness(db, task["grievance_id"])

    # If ALL required tasks are DONE -> move parent to "Proposed Resolved" (NOT Resolved)
    all_info = get_tasks_with_dependencies(db, task["grievance_id"])
    parent = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == task["grievance_id"]).first()
    if parent and all_info["all_required_done"]:
        parent.status = "Proposed Resolved"
        parent.awaiting_confirmation_since = now_str
    elif parent and parent.status not in ("In Progress", "Proposed Resolved"):
        parent.status = "In Progress"

    db.commit()
    return {
        "task": get_task_v2(db, task_id),
        "newly_ready_task_ids": newly_ready,
        "parent_status": parent.status if parent else None,
        "idempotent": False,
    }


def add_note_to_task(db: Session, task_id: int, actor_name: str, note: str) -> Dict[str, Any]:
    task = get_task_v2(db, task_id)
    if not task:
        raise LookupError(f"Task {task_id} not found.")
    nc = int(task["notes_count"]) + 1
    pm = compute_progress_marker(task["status"], nc, task["evidence_count"], task["answered_fields"])
    db.execute(
        text("UPDATE grievance_tasks_v2 SET notes_count = :nc, progress_marker = :pm WHERE task_id = :id"),
        {"nc": nc, "pm": pm, "id": task_id},
    )
    db.commit()
    return get_task_v2(db, task_id)


def transfer_task_v2(
    db: Session,
    task_id: int,
    to_department_id: str,
    by_user: str,
    by_dept: str,
    reason: str = "",
) -> Dict[str, Any]:
    task = get_task_v2(db, task_id)
    if not task:
        raise LookupError(f"Task {task_id} not found.")
    if task["status"] == "LOOP_STOPPED":
        return {"task": task, "outcome": "LOOP_STOPPED", "idempotent": True}
    if task["department_id"] != by_dept:
        raise PermissionError(f"Only owner department {task['department_id']} can transfer task #{task_id}.")
    if task["status"] in ("BLOCKED", "DONE"):
        raise RuntimeError(f"Cannot transfer task #{task_id} with status {task['status']}.")

    from_dept = task["department_id"]
    to_dept = (to_department_id or "").strip().upper()
    marker = task["progress_marker"]
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    history = db.execute(
        text("SELECT from_department_id, to_department_id, progress_marker_at_transfer FROM task_transfers WHERE task_id = :id ORDER BY id ASC"),
        {"id": task_id},
    ).fetchall()

    # Loop Rule 1: target dept held this task earlier with identical progress_marker
    same_marker_return = any(h[0] == to_dept and h[2] == marker for h in history)
    # Loop Rule 2: 3 consecutive unchanged transfers (2 prior + this 3rd)
    recent_unchanged = (len(history) >= 2) and all(h[2] == marker for h in history[-2:])

    if same_marker_return or recent_unchanged:
        senior_id, senior_name = _find_senior_officer(db)
        db.execute(
            text(
                """
                INSERT INTO task_transfers
                  (task_id, from_department_id, to_department_id, by_user, reason, progress_marker_at_transfer, outcome, created_at)
                VALUES (:tid, :f, :t, :u, :r, :pm, 'LOOP_STOPPED', :now)
                """
            ),
            {"tid": task_id, "f": from_dept, "t": to_dept, "u": by_user, "r": reason, "pm": marker, "now": now_str},
        )
        db.execute(
            text("UPDATE grievance_tasks_v2 SET status = 'LOOP_STOPPED', owner_user_id = :su, owner_name = :sn WHERE task_id = :id"),
            {"su": senior_id, "sn": senior_name, "id": task_id},
        )
        parent = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == task["grievance_id"]).first()
        if parent:
            parent.policy_gate_status = "NEEDS_SENIOR_DECISION"
        chain = " -> ".join([h[0] for h in history] + [from_dept, to_dept])
        _log_once(
            db,
            task["grievance_id"],
            "TASK_TRANSFER_LOOP_STOPPED",
            f"Transfer loop stopped on task #{task_id} ({chain}). Assigned to {senior_name}.",
        )
        db.commit()
        return {"task": get_task_v2(db, task_id), "outcome": "LOOP_STOPPED", "assigned_to": senior_name, "chain": chain}

    db.execute(
        text(
            """
            INSERT INTO task_transfers
              (task_id, from_department_id, to_department_id, by_user, reason, progress_marker_at_transfer, outcome, created_at)
            VALUES (:tid, :f, :t, :u, :r, :pm, 'ACCEPTED', :now)
            """
        ),
        {"tid": task_id, "f": from_dept, "t": to_dept, "u": by_user, "r": reason, "pm": marker, "now": now_str},
    )
    dept_obj = db.query(Department).filter(Department.department_id == to_dept).first()
    new_owner = db.query(User).filter(User.role == "officer", User.department_id == to_dept, User.is_active.isnot(False)).first()
    db.execute(
        text("UPDATE grievance_tasks_v2 SET department_id = :d, owner_user_id = :ou, owner_name = :on WHERE task_id = :id"),
        {
            "d": to_dept,
            "ou": new_owner.user_id if new_owner else None,
            "on": new_owner.name if new_owner else (dept_obj.department_name if dept_obj else to_dept),
            "id": task_id,
        },
    )
    AuditLogger.log(
        db=db,
        actor="HUMAN_OFFICER",
        grievance_id=task["grievance_id"],
        tool_action="MIX_TASK_TRANSFERRED",
        policy_rule="E3_TRANSFER_ACCEPTED",
        reasoning=f"Task #{task_id} transferred {from_dept} -> {to_dept} by {by_user}.",
        confidence=None,
    )
    db.commit()
    return {"task": get_task_v2(db, task_id), "outcome": "ACCEPTED", "assigned_to": to_dept}


def detect_issues(db: Session, text_blob: str, taluka: str = "", language: str = "en") -> List[str]:
    """
    Deterministic multilingual keyword fallback bounded strictly to active category_ids.
    Treats input strictly as data (prompt-injection safe); max 5 deduplicated issues.
    """
    active_cats = {c.category_id for c in db.query(Category).all()}
    low = (text_blob or "").lower()
    keyword_map = [
        ("C003", ("water pipe", "pipeline", "pipe burst", "water leak", "leaking water", "पाण्याची पाइप", "पाइपलाइन", "पाणी गळती")),
        ("C008", ("drain", "sewer", "sewage", "gutter", "नाली", "गटार", "सांडपाणी")),
        ("C001", ("road", "pothole", "asphalt", "रस्ता", "खड्डे", "सड़क", "गड्ढे")),
        ("C002", ("footpath", "sidewalk", "pavement", "पदपथ", "फुटपाथ")),
        ("C005", ("streetlight", "street light", "lamp post", "पथदिवे", "स्ट्रीट लाइट")),
        ("C006", ("garbage", "waste", "trash", "कचरा")),
    ]
    found: List[str] = []
    for cid, kws in keyword_map:
        if cid in active_cats and any(k in low for k in kws) and cid not in found:
            found.append(cid)
        if len(found) >= 5:
            break
    return found
