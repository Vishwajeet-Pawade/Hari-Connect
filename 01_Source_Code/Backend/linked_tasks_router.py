"""FastAPI routes for E3 inter-department chain-of-custody, linked tasks, and A -> B -> A loop guard."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from access import ensure_ticket_access
from auth import AuthPrincipal, get_current_user
from database import get_db
from linked_tasks import (
    can_close_grievance,
    complete_stage_and_handoff,
    create_task,
    get_chain_of_custody,
    get_task,
    list_tasks_for_department,
    list_tasks_for_grievance,
    transfer_task,
    update_task_status,
)
from models import LiveGrievance

router = APIRouter(prefix="/api", tags=["Linked Tasks (E3)"])


class TaskCreateIn(BaseModel):
    title: str
    owner_dept: str
    deadline: Optional[str] = None
    depends_on_id: Optional[int] = None
    required: bool = True
    stage_order: int = 1
    sla_days: int = 2


class TaskStatusIn(BaseModel):
    status: str


class TaskHandoffIn(BaseModel):
    note: str = ""
    photo_url: Optional[str] = None


class TaskTransferIn(BaseModel):
    to_dept: str
    reason: str = ""
    changed: bool = False


@router.get("/tasks/department/{dept_id}")
def api_list_dept_tasks(dept_id: str, db: Session = Depends(get_db)):
    return {"department_id": dept_id, "tasks": list_tasks_for_department(db, dept_id)}


@router.get("/grievances/{grievance_id}/tasks")
def api_list_tasks(grievance_id: str, db: Session = Depends(get_db)):
    tasks = list_tasks_for_grievance(db, grievance_id)
    ok, blocking = can_close_grievance(db, grievance_id)
    return {"grievance_id": grievance_id, "tasks": tasks, "can_close": ok, "blocking_task_ids": blocking}


@router.get("/grievances/{grievance_id}/chain-of-custody")
def api_get_chain_of_custody(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(get_current_user),
):
    """Returns full sequential dept-by-dept custody breakdown (accessible to owner citizen & involved depts)."""
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if ticket:
        ensure_ticket_access(current_user, ticket, write=False)
    return get_chain_of_custody(db, grievance_id)


@router.post("/grievances/{grievance_id}/tasks")
def api_create_task(grievance_id: str, body: TaskCreateIn, db: Session = Depends(get_db)):
    return create_task(
        db,
        grievance_id=grievance_id,
        title=body.title,
        owner_dept=body.owner_dept,
        deadline=body.deadline,
        depends_on_id=body.depends_on_id,
        required=body.required,
        stage_order=body.stage_order,
        sla_days=body.sla_days,
    )


@router.patch("/tasks/{task_id}/status")
def api_update_task_status(task_id: int, body: TaskStatusIn, db: Session = Depends(get_db)):
    try:
        return update_task_status(db, task_id, body.status)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/{task_id}/complete-and-handoff")
def api_complete_stage_and_handoff(
    task_id: int,
    body: TaskHandoffIn,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(get_current_user),
):
    """
    Completes the current ACTIVE department stage with note/proof and automatically
    hands off custody (same grievance_id) to the next department in sequence — or
    moves the case to 'Resolved - awaiting citizen confirmation' when all depts finish.
    """
    task = get_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found.")

    if current_user.role in ("citizen", "guest", "developer"):
        raise HTTPException(status_code=403, detail="Only officers, supervisors, or admins can complete stages.")

    # Dept-scoped roles can only complete a stage owned by their own department
    if current_user.role in ("officer", "field_worker") or (
        current_user.role == "supervisor" and current_user.department_id
    ):
        if current_user.department_id != task["owner_dept"]:
            raise HTTPException(
                status_code=403,
                detail=f"Only department {task['owner_dept']} (or Admin / All-Dept Supervisor) can complete this stage.",
            )

    try:
        return complete_stage_and_handoff(
            db,
            task_id=task_id,
            actor_user_id=current_user.user_id,
            actor_name=current_user.name or current_user.username or "Duty Officer",
            actor_dept=current_user.department_id,
            note=body.note,
            photo_url=body.photo_url,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/{task_id}/transfer")
def api_transfer_task(task_id: int, body: TaskTransferIn, db: Session = Depends(get_db)):
    try:
        return transfer_task(db, task_id, to_dept=body.to_dept, reason=body.reason, changed=body.changed)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
