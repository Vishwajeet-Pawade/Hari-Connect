"""
E3: Inter-Department Sequential Chain-of-Custody & Linked Tasks.

Features:
- Real government physical-safety dependency ordering (Safety/Power -> Water/Drain -> Debris/Health -> Roads/Lights)
- Same grievance_id flows sequentially across multiple departments with full custody trail
- Additive columns on `grievance_tasks` (100% backward-compatible with existing tests & data)
- Fair per-stage SLA clock (starts when custody transfers to a department)
- Read-only visibility for UPCOMING / COMPLETED involved departments; write locked to ACTIVE custodian
- Automatic handoff notifications to next dept head, remaining dept heads, and Citizen
- All-completed transition to existing 'Resolved - awaiting citizen confirmation' flow
- Reuses existing A -> B -> A transfer loop guard (`ESCALATED_SENIOR`)
"""

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import text
from sqlalchemy.orm import Session

from agents.audit_logger import AuditLogger

# Lower execution_order MUST run first for physical safety & engineering dependencies.
DEPT_DEPENDENCY_SPECS: List[Tuple[str, int, Tuple[str, ...], str, int]] = [
    # (department_id, execution_order, keywords, default_task_title, stage_sla_days)
    ("D003", 10, ("electric pole", "power line", "live wire", "transformer", "electricity", "sparking", "cable", "wire fallen"), "Isolate power & secure electrical hazard", 1),
    ("D016", 15, ("police", "safety", "harassment", "bribe", "corruption", "threat"), "Safety cordon / investigation clearance", 2),
    ("D002", 20, ("water pipe", "pipeline", "water leak", "leaking water", "pipe burst", "water main", "water supply"), "Repair water pipeline & stop leakage", 3),
    ("D004", 25, ("drain", "sewer", "gutter", "sewage", "waterlogging", "manhole"), "Clear / repair drainage or sewer line", 2),
    ("D005", 30, ("garbage", "waste", "trash", "dumping", "sanitation", "debris", "fallen tree"), "Clear garbage / debris from site", 1),
    ("D006", 35, ("hospital", "clinic", "health", "medical", "mosquito", "rabies", "contamination"), "Inspect & mitigate public health hazard", 2),
    ("D001", 40, ("road", "pothole", "resurface", "asphalt", "street surface", "footpath", "damaged road"), "Repair & resurface damaged road", 2),
    ("D007", 45, ("streetlight", "street light", "lamp post", "dark street"), "Restore streetlight & illumination", 1),
]

_EXTRA_COLUMNS: List[Tuple[str, str]] = [
    ("stage_order", "INTEGER NOT NULL DEFAULT 1"),
    ("custody_state", "TEXT NOT NULL DEFAULT 'UPCOMING'"),
    ("sla_days", "INTEGER NOT NULL DEFAULT 2"),
    ("assigned_officer_id", "TEXT"),
    ("assigned_officer_name", "TEXT"),
    ("completed_by_id", "TEXT"),
    ("completed_by_name", "TEXT"),
    ("completion_note", "TEXT"),
    ("evidence_photo_url", "TEXT"),
    ("started_at", "TEXT"),
    ("completed_at", "TEXT"),
]

_TASK_SELECT_COLS = (
    "id, grievance_id, title, owner_dept, deadline, status, depends_on_id, required, created_at, "
    "stage_order, custody_state, sla_days, assigned_officer_id, assigned_officer_name, "
    "completed_by_id, completed_by_name, completion_note, evidence_photo_url, started_at, completed_at"
)


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def ensure_task_tables(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS grievance_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                grievance_id TEXT NOT NULL,
                title TEXT NOT NULL,
                owner_dept TEXT NOT NULL,
                deadline TEXT,
                status TEXT NOT NULL DEFAULT 'OPEN',
                depends_on_id INTEGER,
                required INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS grievance_task_transfers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                from_dept TEXT NOT NULL,
                to_dept TEXT NOT NULL,
                reason TEXT,
                changed INTEGER NOT NULL DEFAULT 0,
                loop_stopped INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
    )
    # Additive migrations for existing DBs
    try:
        cols_rows = db.execute(text("PRAGMA table_info(grievance_tasks)")).fetchall()
        existing_cols = {str(r[1]).lower() for r in cols_rows}
        for col_name, col_def in _EXTRA_COLUMNS:
            if col_name.lower() not in existing_cols:
                db.execute(text(f"ALTER TABLE grievance_tasks ADD COLUMN {col_name} {col_def}"))
    except Exception:
        # PostgreSQL fallback (ADD COLUMN IF NOT EXISTS)
        for col_name, col_def in _EXTRA_COLUMNS:
            try:
                db.execute(text(f"ALTER TABLE grievance_tasks ADD COLUMN IF NOT EXISTS {col_name} {col_def}"))
            except Exception:
                pass
    db.commit()


def _row_to_task(r: Any) -> Dict[str, Any]:
    return {
        "id": r[0],
        "grievance_id": r[1],
        "title": r[2],
        "owner_dept": r[3],
        "deadline": r[4],
        "status": r[5],
        "depends_on_id": r[6],
        "required": bool(r[7]),
        "created_at": r[8],
        "stage_order": r[9] if r[9] is not None else 1,
        "custody_state": r[10] or ("COMPLETED" if r[5] == "DONE" else "UPCOMING"),
        "sla_days": r[11] if r[11] is not None else 2,
        "assigned_officer_id": r[12],
        "assigned_officer_name": r[13],
        "completed_by_id": r[14],
        "completed_by_name": r[15],
        "completion_note": r[16],
        "evidence_photo_url": r[17],
        "started_at": r[18],
        "completed_at": r[19],
    }


def _get_dept_name_map(db: Session) -> Dict[str, str]:
    try:
        from models import Department
        return {d.department_id: d.name for d in db.query(Department).all()}
    except Exception:
        return {}


def _emit_inter_dept_notification(
    db: Session,
    grievance_id: str,
    channel: str,
    recipient_role: str,
    recipient_target: str,
    subject: str,
    body: str,
    event_type: str,
) -> None:
    """Safely logs an in-app/outbox notification reusing ActionNotificationLog."""
    try:
        from action_models import ActionNotificationLog
        db.add(
            ActionNotificationLog(
                grievance_id=grievance_id,
                channel=channel,
                recipient_role=recipient_role,
                recipient_address=recipient_target,
                subject=subject[:180],
                message_body=f"[{event_type}] {body}"[:1200],
                language="en",
                delivery_status="DELIVERED",
                created_at=_now_str(),
            )
        )
        db.flush()
    except Exception as _notif_err:
        print(f"[InterDept] Notification insert skipped for {grievance_id}: {_notif_err}")


def create_task(
    db: Session,
    grievance_id: str,
    title: str,
    owner_dept: str,
    deadline: Optional[str] = None,
    depends_on_id: Optional[int] = None,
    required: bool = True,
    stage_order: int = 1,
    custody_state: Optional[str] = None,
    sla_days: int = 2,
    started_at: Optional[str] = None,
) -> Dict[str, Any]:
    ensure_task_tables(db)
    now_str = _now_str()
    eff_state = custody_state or ("ACTIVE" if depends_on_id is None else "UPCOMING")
    eff_started = started_at or (now_str if eff_state == "ACTIVE" else None)
    res = db.execute(
        text(
            """
            INSERT INTO grievance_tasks (
                grievance_id, title, owner_dept, deadline, status, depends_on_id, required, created_at,
                stage_order, custody_state, sla_days, started_at
            )
            VALUES (:g, :t, :o, :d, 'OPEN', :dep, :req, :c, :so, :cs, :sd, :sa)
            """
        ),
        {
            "g": grievance_id,
            "t": title.strip(),
            "o": owner_dept.strip(),
            "d": deadline,
            "dep": depends_on_id,
            "req": 1 if required else 0,
            "c": now_str,
            "so": stage_order,
            "cs": eff_state,
            "sd": sla_days,
            "sa": eff_started,
        },
    )
    db.commit()
    return get_task(db, res.lastrowid)


def get_task(db: Session, task_id: int) -> Optional[Dict[str, Any]]:
    ensure_task_tables(db)
    row = db.execute(
        text(f"SELECT {_TASK_SELECT_COLS} FROM grievance_tasks WHERE id = :id"),
        {"id": task_id},
    ).fetchone()
    return _row_to_task(row) if row else None


def list_tasks_for_grievance(db: Session, grievance_id: str) -> List[Dict[str, Any]]:
    ensure_task_tables(db)
    rows = db.execute(
        text(
            f"SELECT {_TASK_SELECT_COLS} FROM grievance_tasks "
            "WHERE grievance_id = :g ORDER BY stage_order ASC, id ASC"
        ),
        {"g": grievance_id},
    ).fetchall()
    by_id = {r[0]: r[5] for r in rows}
    dept_names = _get_dept_name_map(db)
    out: List[Dict[str, Any]] = []
    for r in rows:
        item = _row_to_task(r)
        dep_id = item["depends_on_id"]
        status = item["status"]
        if status == "DONE":
            readiness = "DONE"
            item["custody_state"] = "COMPLETED"
        elif dep_id is not None and by_id.get(dep_id) != "DONE":
            readiness = "BLOCKED"
            if item["custody_state"] != "RETURNED":
                item["custody_state"] = "UPCOMING"
        else:
            readiness = "READY"
            item["custody_state"] = "ACTIVE"
        item["readiness"] = readiness
        item["department_name"] = dept_names.get(item["owner_dept"], item["owner_dept"])
        out.append(item)
    return out


def list_tasks_for_department(db: Session, owner_dept: str) -> List[Dict[str, Any]]:
    """
    List all linked tasks owned by a department, enriched with live chain-of-custody info
    (who is currently working on the case, total stages, and whether it is ACTIVE/UPCOMING/COMPLETED).
    """
    ensure_task_tables(db)
    rows = db.execute(
        text(
            f"SELECT {_TASK_SELECT_COLS} FROM grievance_tasks "
            "WHERE owner_dept = :o ORDER BY id DESC"
        ),
        {"o": owner_dept.strip()},
    ).fetchall()
    dept_names = _get_dept_name_map(db)
    chain_cache: Dict[str, List[Dict[str, Any]]] = {}
    out: List[Dict[str, Any]] = []
    for r in rows:
        item = _row_to_task(r)
        gid = item["grievance_id"]
        if gid not in chain_cache:
            chain_cache[gid] = list_tasks_for_grievance(db, gid)
        chain = chain_cache[gid]
        match = next((t for t in chain if t["id"] == item["id"]), None)
        readiness = match["readiness"] if match else ("DONE" if item["status"] == "DONE" else "READY")
        active_stage = next((t for t in chain if t["readiness"] == "READY"), None)
        item["readiness"] = readiness
        item["custody_state"] = match["custody_state"] if match else item["custody_state"]
        item["department_name"] = dept_names.get(item["owner_dept"], item["owner_dept"])
        item["total_stages"] = len(chain)
        item["completed_stages"] = sum(1 for t in chain if t["status"] == "DONE")
        item["current_active_dept"] = active_stage["owner_dept"] if active_stage else None
        item["current_active_dept_name"] = (
            dept_names.get(active_stage["owner_dept"], active_stage["owner_dept"])
            if active_stage
            else None
        )
        item["current_active_officer"] = (
            active_stage.get("assigned_officer_name") if active_stage else None
        )
        out.append(item)
    return out


def is_department_involved_in_grievance(db: Session, grievance_id: str, department_id: Optional[str]) -> bool:
    """True if department_id owns ANY stage (ACTIVE, UPCOMING, or COMPLETED) for grievance_id."""
    if not department_id or not grievance_id:
        return False
    ensure_task_tables(db)
    row = db.execute(
        text("SELECT 1 FROM grievance_tasks WHERE grievance_id = :g AND owner_dept = :d LIMIT 1"),
        {"g": grievance_id, "d": department_id.strip()},
    ).fetchone()
    return row is not None


def is_department_active_custodian(db: Session, grievance_id: str, department_id: Optional[str]) -> bool:
    """True if department_id holds the currently READY/ACTIVE stage for grievance_id."""
    if not department_id or not grievance_id:
        return False
    tasks = list_tasks_for_grievance(db, grievance_id)
    return any(t["owner_dept"] == department_id.strip() and t["readiness"] == "READY" for t in tasks)


def get_involved_grievance_ids_for_department(db: Session, department_id: Optional[str]) -> List[str]:
    if not department_id:
        return []
    ensure_task_tables(db)
    rows = db.execute(
        text("SELECT DISTINCT grievance_id FROM grievance_tasks WHERE owner_dept = :d"),
        {"d": department_id.strip()},
    ).fetchall()
    return [str(r[0]) for r in rows]


def get_chain_of_custody(db: Session, grievance_id: str) -> Dict[str, Any]:
    """Full sequential inter-department chain-of-custody breakdown for one grievance_id."""
    tasks = list_tasks_for_grievance(db, grievance_id)
    dept_names = _get_dept_name_map(db)
    active_stage = next((t for t in tasks if t["readiness"] == "READY"), None)
    completed_count = sum(1 for t in tasks if t["status"] == "DONE")
    total_stages = len(tasks)
    all_completed = total_stages > 0 and completed_count == total_stages

    # Enrich active stage officer from LiveGrievance if not stored directly on task
    try:
        from models import LiveGrievance
        ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
        if ticket and active_stage and not active_stage.get("assigned_officer_name"):
            if getattr(ticket, "assigned_officer_name", None) and ticket.department_id == active_stage["owner_dept"]:
                active_stage["assigned_officer_name"] = ticket.assigned_officer_name
                active_stage["assigned_officer_id"] = ticket.assigned_officer_id
    except Exception:
        pass

    return {
        "grievance_id": grievance_id,
        "is_inter_dept": total_stages >= 2,
        "total_stages": total_stages,
        "completed_stages": completed_count,
        "all_completed": all_completed,
        "current_active_stage": active_stage,
        "current_active_dept": active_stage["owner_dept"] if active_stage else None,
        "current_active_dept_name": (
            dept_names.get(active_stage["owner_dept"], active_stage["owner_dept"])
            if active_stage
            else None
        ),
        "stages": tasks,
    }


def update_task_status(db: Session, task_id: int, new_status: str) -> Dict[str, Any]:
    """Legacy simple status update (kept backward-compatible for existing tests)."""
    ensure_task_tables(db)
    task = get_task(db, task_id)
    if not task:
        raise ValueError(f"Task {task_id} not found.")
    norm = new_status.strip().upper()
    if norm == "DONE" and task["depends_on_id"] is not None:
        dep = get_task(db, task["depends_on_id"])
        if dep and dep["status"] != "DONE":
            raise ValueError(f"Task {task_id} is BLOCKED until task {dep['id']} ({dep['title']}) is DONE.")
    cs = "COMPLETED" if norm == "DONE" else task.get("custody_state", "ACTIVE")
    comp_at = _now_str() if norm == "DONE" else None
    db.execute(
        text("UPDATE grievance_tasks SET status = :s, custody_state = :cs, completed_at = COALESCE(:ca, completed_at) WHERE id = :id"),
        {"s": norm, "cs": cs, "ca": comp_at, "id": task_id},
    )
    db.commit()
    updated = get_task(db, task_id)
    if norm == "DONE":
        # Notify the next dependent department officer that their part is now READY
        next_rows = db.execute(
            text(
                """
                SELECT id, owner_dept, title, deadline
                FROM grievance_tasks
                WHERE depends_on_id = :dep AND status != 'DONE'
                """
            ),
            {"dep": task_id},
        ).fetchall()
        for nr in next_rows:
            next_id, next_dept, next_title, next_deadline = nr[0], nr[1], nr[2], nr[3]
            AuditLogger.log(
                db=db,
                actor="AI_SYSTEM",
                grievance_id=task["grievance_id"],
                tool_action="MIX_TASK_NEXT_OFFICER_READY",
                policy_rule="E3_SEQUENTIAL_HANDOFF_NOTIFICATION",
                reasoning=(
                    f"Task #{task_id} ({task['owner_dept']}) marked DONE. "
                    f"Next task #{next_id} for {next_dept} ('{next_title}') is now READY "
                    f"(due {next_deadline or 'TBD'}). Officer {next_dept} notified."
                ),
                confidence=None,
                model="linked-task-handoff-v1",
            )
            if updated is not None:
                updated["next_notified_dept"] = next_dept
    return updated


def complete_stage_and_handoff(
    db: Session,
    task_id: int,
    actor_user_id: Optional[str] = None,
    actor_name: str = "Duty Officer",
    actor_dept: Optional[str] = None,
    note: str = "",
    photo_url: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Completes the currently ACTIVE inter-department stage and:
    - If a next stage exists: moves LiveGrievance.department_id -> next dept (same grievance_id),
      starts next dept's SLA clock, logs ComplaintStatusHistory + AuditLog, and notifies
      next dept head + remaining dept heads + citizen.
    - If final stage: moves ticket to 'Resolved - awaiting citizen confirmation' and notifies
      ALL involved departments + citizen.
    """
    from models import ComplaintStatusHistory, LiveGrievance

    ensure_task_tables(db)
    task = get_task(db, task_id)
    if not task:
        raise ValueError(f"Task {task_id} not found.")
    if task["status"] == "DONE":
        raise ValueError(f"Task {task_id} is already completed.")
    if task["depends_on_id"] is not None:
        dep = get_task(db, task["depends_on_id"])
        if dep and dep["status"] != "DONE":
            raise ValueError(
                f"Stage {task['stage_order']} ({task['owner_dept']}) is BLOCKED until "
                f"previous stage ({dep['owner_dept']}: {dep['title']}) is completed."
            )

    now_str = _now_str()
    clean_note = (note or "").strip() or f"Completed by {actor_name}."
    gid = task["grievance_id"]
    dept_names = _get_dept_name_map(db)
    done_dept_name = dept_names.get(task["owner_dept"], task["owner_dept"])

    # 1. Mark current stage DONE / COMPLETED
    db.execute(
        text(
            """
            UPDATE grievance_tasks
            SET status = 'DONE',
                custody_state = 'COMPLETED',
                completed_by_id = :uid,
                completed_by_name = :uname,
                completion_note = :note,
                evidence_photo_url = :photo,
                completed_at = :now
            WHERE id = :id
            """
        ),
        {
            "uid": actor_user_id,
            "uname": actor_name,
            "note": clean_note,
            "photo": photo_url,
            "now": now_str,
            "id": task_id,
        },
    )
    db.commit()

    chain = list_tasks_for_grievance(db, gid)
    total_stages = len(chain)
    next_stage = next((t for t in chain if t["status"] != "DONE" and t["readiness"] == "READY"), None)
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == gid).first()

    if next_stage:
        next_dept = next_stage["owner_dept"]
        next_dept_name = dept_names.get(next_dept, next_dept)
        stage_sla = int(next_stage.get("sla_days") or 2)
        next_deadline = (datetime.now() + timedelta(days=stage_sla)).strftime("%Y-%m-%d %H:%M:%S")

        # Activate next stage with a fresh SLA deadline starting NOW
        db.execute(
            text(
                """
                UPDATE grievance_tasks
                SET custody_state = 'ACTIVE',
                    started_at = :now,
                    deadline = :dl
                WHERE id = :id
                """
            ),
            {"now": now_str, "dl": next_deadline, "id": next_stage["id"]},
        )

        # Move LiveGrievance custody to next department while keeping SAME grievance_id
        if ticket:
            ticket.department_id = next_dept
            ticket.sla_due_date = next_deadline
            ticket.assigned_officer_id = None
            ticket.assigned_officer_name = None
            ticket.status = "In Progress"

        db.add(
            ComplaintStatusHistory(
                grievance_id=gid,
                previous_status="In Progress",
                new_status="In Progress",
                stage_name=f"Stage {task['stage_order']}/{total_stages} Done → Handed to {next_dept_name}",
                description=(
                    f"{done_dept_name} ({actor_name}) completed: {task['title']}. "
                    f"Case forwarded to {next_dept_name} for Stage {next_stage['stage_order']}/{total_stages}."
                ),
                remarks=clean_note,
                updated_by=actor_name,
                updated_by_role="OFFICER",
                department_id=next_dept,
                timestamp=now_str,
                is_public=True,
            )
        )

        AuditLogger.log(
            db=db,
            actor=actor_name,
            grievance_id=gid,
            tool_action="INTER_DEPT_HANDOFF",
            policy_rule="E3_CHAIN_OF_CUSTODY",
            reasoning=(
                f"Stage {task['stage_order']}/{total_stages} ({task['owner_dept']} - {done_dept_name}) "
                f"completed by {actor_name}. Custody transferred to {next_dept} ({next_dept_name}). "
                f"Fresh SLA deadline: {next_deadline}. Note: {clean_note}"
            ),
            confidence=None,
            model="inter-dept-chain-v1",
        )

        # Notify Next Dept Head (ACTIVE custody)
        _emit_inter_dept_notification(
            db,
            grievance_id=gid,
            channel="IN_APP",
            recipient_role=f"DEPT:{next_dept}",
            recipient_target=next_dept,
            subject=f"[ACTION REQUIRED] Inter-Dept Case {gid} Now in {next_dept_name} Custody",
            body=(
                f"Stage {task['stage_order']}/{total_stages} completed by {done_dept_name} ({actor_name}). "
                f"Your stage ({next_stage['stage_order']}/{total_stages}): {next_stage['title']}. "
                f"Target SLA: {next_deadline}."
            ),
            event_type="INTER_DEPT_CUSTODY_ACTIVE",
        )

        # Notify Remaining Upcoming Dept Heads
        for rem in chain:
            if rem["id"] not in (task_id, next_stage["id"]) and rem["status"] != "DONE":
                rdept = rem["owner_dept"]
                _emit_inter_dept_notification(
                    db,
                    grievance_id=gid,
                    channel="IN_APP",
                    recipient_role=f"DEPT:{rdept}",
                    recipient_target=rdept,
                    subject=f"[UPCOMING] Inter-Dept Case {gid} Moved to {next_dept_name}",
                    body=(
                        f"{done_dept_name} finished Stage {task['stage_order']}/{total_stages}. "
                        f"Case is now with {next_dept_name}. Your department ({dept_names.get(rdept, rdept)}) "
                        f"is Stage {rem['stage_order']}/{total_stages}."
                    ),
                    event_type="INTER_DEPT_UPCOMING_UPDATE",
                )

        # Notify Citizen of stage-by-stage progress
        citizen_target = (
            "[CONFIDENTIAL_MASKED]"
            if (ticket and (ticket.sensitive or ticket.identity_hiding))
            else (getattr(ticket, "citizen_contact", None) or "Citizen")
        )
        _emit_inter_dept_notification(
            db,
            grievance_id=gid,
            channel="WHATSAPP",
            recipient_role="CITIZEN",
            recipient_target=citizen_target,
            subject=f"Update on {gid}: Stage {task['stage_order']}/{total_stages} Completed",
            body=(
                f"Update for {gid}: {done_dept_name} has completed their work ({task['title']}). "
                f"Your complaint has now been forwarded to {next_dept_name} "
                f"(Stage {next_stage['stage_order']}/{total_stages})."
            ),
            event_type="INTER_DEPT_STAGE_UPDATE",
        )

        db.commit()
        return {
            "ok": True,
            "completed_all": False,
            "handoff_to_dept": next_dept,
            "handoff_to_dept_name": next_dept_name,
            "chain": get_chain_of_custody(db, gid),
        }

    # Final stage completed -> transition to existing Citizen Confirmation flow
    if ticket:
        ticket.status = "Resolved - awaiting citizen confirmation"
        ticket.resolution_text = (
            f"All {total_stages} involved departments completed their assigned work. "
            f"Final stage ({done_dept_name}) note: {clean_note}"
        )
        ticket.resolution_date = now_str

    db.add(
        ComplaintStatusHistory(
            grievance_id=gid,
            previous_status="In Progress",
            new_status="Resolved - awaiting citizen confirmation",
            stage_name="All Departments Completed — Awaiting Citizen Confirmation",
            description=(
                f"Final stage ({done_dept_name} - {actor_name}) completed. "
                f"All {total_stages} departments have finished work on {gid}."
            ),
            remarks=clean_note,
            updated_by=actor_name,
            updated_by_role="OFFICER",
            department_id=task["owner_dept"],
            timestamp=now_str,
            is_public=True,
        )
    )

    AuditLogger.log(
        db=db,
        actor=actor_name,
        grievance_id=gid,
        tool_action="INTER_DEPT_ALL_COMPLETED",
        policy_rule="E3_CHAIN_OF_CUSTODY",
        reasoning=(
            f"All {total_stages} inter-department stages completed for {gid}. "
            f"Final stage {done_dept_name} completed by {actor_name}. Sent for citizen confirmation."
        ),
        confidence=None,
        model="inter-dept-chain-v1",
    )

    # Notify ALL involved departments of completion
    involved_depts = {t["owner_dept"] for t in chain}
    for d_id in involved_depts:
        _emit_inter_dept_notification(
            db,
            grievance_id=gid,
            channel="IN_APP",
            recipient_role=f"DEPT:{d_id}",
            recipient_target=d_id,
            subject=f"[COMPLETED] Inter-Dept Case {gid} — All {total_stages} Departments Done",
            body=(
                f"All departments involved in {gid} have completed their tasks. "
                f"Case is now awaiting citizen confirmation."
            ),
            event_type="INTER_DEPT_ALL_COMPLETED",
        )

    # Notify Citizen to confirm completion
    citizen_target = (
        "[CONFIDENTIAL_MASKED]"
        if (ticket and (ticket.sensitive or ticket.identity_hiding))
        else (getattr(ticket, "citizen_contact", None) or "Citizen")
    )
    _emit_inter_dept_notification(
        db,
        grievance_id=gid,
        channel="WHATSAPP",
        recipient_role="CITIZEN",
        recipient_target=citizen_target,
        subject=f"All Work Completed on {gid} — Please Confirm",
        body=(
            f"All {total_stages} departments have completed work on your complaint {gid}. "
            f"Please open Track Complaint to confirm if the issue is fixed."
        ),
        event_type="INTER_DEPT_ALL_COMPLETED",
    )

    db.commit()
    return {
        "ok": True,
        "completed_all": True,
        "handoff_to_dept": None,
        "handoff_to_dept_name": None,
        "chain": get_chain_of_custody(db, gid),
    }


def can_close_grievance(db: Session, grievance_id: str) -> Tuple[bool, List[int]]:
    tasks = list_tasks_for_grievance(db, grievance_id)
    incomplete = [t["id"] for t in tasks if t["required"] and t["status"] != "DONE"]
    return (len(incomplete) == 0, incomplete)


def get_transfer_history(db: Session, task_id: int) -> List[Dict[str, Any]]:
    ensure_task_tables(db)
    rows = db.execute(
        text(
            """
            SELECT id, task_id, from_dept, to_dept, reason, changed, loop_stopped, created_at
            FROM grievance_task_transfers WHERE task_id = :t ORDER BY id ASC
            """
        ),
        {"t": task_id},
    ).fetchall()
    return [
        {
            "id": r[0],
            "task_id": r[1],
            "from_dept": r[2],
            "to_dept": r[3],
            "reason": r[4],
            "changed": bool(r[5]),
            "loop_stopped": bool(r[6]),
            "created_at": r[7],
        }
        for r in rows
    ]


def transfer_task(
    db: Session,
    task_id: int,
    to_dept: str,
    reason: str = "",
    changed: bool = False,
    senior_owner: str = "SENIOR_SUPERVISOR",
) -> Dict[str, Any]:
    ensure_task_tables(db)
    task = get_task(db, task_id)
    if not task:
        raise ValueError(f"Task {task_id} not found.")
    from_dept = task["owner_dept"]
    target = to_dept.strip()
    now_str = _now_str()

    # Check A -> B -> A loop when task is unchanged
    history = get_transfer_history(db, task_id)
    visited = {h["from_dept"] for h in history}
    loop_detected = (not changed) and (target in visited)

    if loop_detected:
        assigned = senior_owner
        new_status = "ESCALATED_SENIOR"
        db.execute(
            text("UPDATE grievance_tasks SET owner_dept = :o, status = :s WHERE id = :id"),
            {"o": assigned, "s": new_status, "id": task_id},
        )
        db.execute(
            text(
                """
                INSERT INTO grievance_task_transfers (task_id, from_dept, to_dept, reason, changed, loop_stopped, created_at)
                VALUES (:t, :f, :to, :r, 0, 1, :c)
                """
            ),
            {"t": task_id, "f": from_dept, "to": assigned, "r": reason or "A->B->A loop stopped", "c": now_str},
        )
        AuditLogger.log(
            db=db,
            actor="AI_SYSTEM",
            grievance_id=task["grievance_id"],
            tool_action="TASK_TRANSFER_LOOP_STOPPED",
            policy_rule="E3_NO_PING_PONG_TRANSFER",
            reasoning=(
                f"Unchanged task #{task_id} attempted return {from_dept} -> {target} (already visited). "
                f"Stopped transfer loop and assigned to {assigned}."
            ),
            confidence=None,
            model="task-loop-guard-v1",
        )
        db.commit()
        return {
            "task": get_task(db, task_id),
            "loop_stopped": True,
            "assigned_to": assigned,
            "history": get_transfer_history(db, task_id),
        }

    db.execute(
        text("UPDATE grievance_tasks SET owner_dept = :o WHERE id = :id"),
        {"o": target, "id": task_id},
    )
    db.execute(
        text(
            """
            INSERT INTO grievance_task_transfers (task_id, from_dept, to_dept, reason, changed, loop_stopped, created_at)
            VALUES (:t, :f, :to, :r, :ch, 0, :c)
            """
        ),
        {"t": task_id, "f": from_dept, "to": target, "r": reason, "ch": 1 if changed else 0, "c": now_str},
    )
    db.commit()
    return {
        "task": get_task(db, task_id),
        "loop_stopped": False,
        "assigned_to": target,
        "history": get_transfer_history(db, task_id),
    }


def auto_create_linked_tasks(
    db: Session,
    grievance_id: str,
    text_blob: str,
    primary_dept: str = "D002",
) -> List[Dict[str, Any]]:
    """
    Detects all departments involved in a complaint, orders them by REAL
    physical-safety & engineering dependency (Power/Safety -> Water/Drain -> Debris/Health -> Roads/Lights),
    activates Stage 1 with a live SLA deadline, queues remaining stages as UPCOMING
    (fair SLA starts on handoff), and notifies upcoming dept heads.
    """
    ensure_task_tables(db)
    existing = list_tasks_for_grievance(db, grievance_id)
    if existing:
        return existing
    low = (text_blob or "").lower()

    matched = [
        (dept_id, exec_order, title, sla_days)
        for dept_id, exec_order, kws, title, sla_days in DEPT_DEPENDENCY_SPECS
        if any(kw in low for kw in kws)
    ]
    if len(matched) < 2:
        return []

    # Sort by physical-safety / engineering execution order (lowest runs FIRST)
    matched.sort(key=lambda item: item[1])
    now = datetime.now()
    dept_names = _get_dept_name_map(db)
    created: List[Dict[str, Any]] = []
    prev_id: Optional[int] = None
    total = len(matched)

    for idx, (dept_id, _order, title, sla_days) in enumerate(matched, start=1):
        is_first = idx == 1
        deadline_str = (
            (now + timedelta(days=sla_days)).strftime("%Y-%m-%d %H:%M:%S")
            if is_first
            else None
        )
        t = create_task(
            db,
            grievance_id=grievance_id,
            title=title,
            owner_dept=dept_id,
            deadline=deadline_str,
            depends_on_id=prev_id,
            stage_order=idx,
            custody_state="ACTIVE" if is_first else "UPCOMING",
            sla_days=sla_days,
            started_at=now.strftime("%Y-%m-%d %H:%M:%S") if is_first else None,
        )
        created.append(t)
        prev_id = t["id"]

        if not is_first:
            first_dept_name = dept_names.get(matched[0][0], matched[0][0])
            _emit_inter_dept_notification(
                db,
                grievance_id=grievance_id,
                channel="IN_APP",
                recipient_role=f"DEPT:{dept_id}",
                recipient_target=dept_id,
                subject=f"[UPCOMING] Inter-Dept Case {grievance_id} — Stage {idx}/{total}",
                body=(
                    f"Heads-up: {grievance_id} involves {total} departments. "
                    f"Currently ACTIVE with {first_dept_name} (Stage 1/{total}). "
                    f"Your task ({title}) will activate automatically once prior stage completes."
                ),
                event_type="INTER_DEPT_UPCOMING_HEADSUP",
            )

    # Align parent ticket's active department to Stage 1 if ticket already exists
    try:
        from models import LiveGrievance
        ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
        if ticket and created:
            first = created[0]
            ticket.department_id = first["owner_dept"]
            if first["deadline"]:
                ticket.sla_due_date = first["deadline"]
            db.commit()
    except Exception:
        pass

    try:
        chain_str = " → ".join(
            f"{i+1}. {dept_names.get(c['owner_dept'], c['owner_dept'])} ({c['owner_dept']})"
            for i, c in enumerate(created)
        )
        AuditLogger.log(
            db=db,
            actor="AI_SYSTEM",
            grievance_id=grievance_id,
            tool_action="INTER_DEPT_CHAIN_CREATED",
            policy_rule="E3_CHAIN_OF_CUSTODY",
            reasoning=f"Auto-detected {total}-department chain of custody: {chain_str}",
            confidence=None,
            model="inter-dept-dependency-v1",
        )
        db.commit()
    except Exception:
        pass

    return list_tasks_for_grievance(db, grievance_id)
