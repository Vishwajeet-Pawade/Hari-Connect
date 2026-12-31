"""
E1 Live Policy Versioning API Router:
- Admin-only policy snapshot activation (folder preset OR uploaded/inline 4 CSVs)
- Version history log, active policy metadata, dynamic case field answers, and work orders
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import desc
from sqlalchemy.orm import Session

from access import ensure_ticket_access
from auth import AuthPrincipal, hash_contact, require_roles
from database import get_db
from ingestion import get_data_dir
from models import AuditLog, Category, Department, LiveGrievance
from policy_engine import (
    POLICY_REQUIRED_FILES,
    PolicyValidationError,
    activate_policy_version,
    build_snapshot_from_db,
    get_active_version_name,
    get_policy_root_dir,
    parse_escalation_hours,
    parse_required_fields,
    preview_policy_impact,
    sync_case_field_answers_and_followups,
    validate_field_answers,
)
from policy_models import PolicyFieldDefinition, PolicyLocalRule, PolicyVersion, PolicyWorkOrder

router = APIRouter(prefix="/api", tags=["E1 - Live Policy Versioning"])


class PolicyActivateRequest(BaseModel):
    version: Optional[str] = None
    version_name: Optional[str] = None
    csv_contents: Optional[Dict[str, str]] = None
    department_id: Optional[str] = None


class CaseAnswersRequest(BaseModel):
    answers_json: Any


def _resolve_policy_source_from_request(payload: PolicyActivateRequest) -> Dict[str, Any]:
    target_ver = (payload.version_name or payload.version or "").strip()
    if not target_ver:
        raise HTTPException(status_code=400, detail="version or version_name is required")
    if payload.csv_contents is not None:
        return {"version_name": target_ver, "csv_contents": payload.csv_contents, "source_path": "inline_upload"}
    if target_ver.upper() == "V1":
        return {"version_name": "V1", "csv_contents": _load_v1_csv_contents(), "source_path": "data/"}
    root = get_policy_root_dir()
    candidate = (root / target_ver).resolve()
    try:
        in_root = candidate.is_relative_to(root)
    except AttributeError:
        in_root = str(candidate).startswith(str(root))
    if not in_root or not candidate.exists() or not candidate.is_dir():
        raise HTTPException(status_code=400, detail=f"Unknown or invalid policy version folder '{target_ver}'")
    return {"version_name": candidate.name, "policy_dir": candidate, "source_path": str(candidate)}


async def _read_uploaded_policy_csvs(
    department_directory: UploadFile,
    grievance_category_master: UploadFile,
    local_rules: UploadFile,
    fields: UploadFile,
) -> Dict[str, str]:
    return {
        "department_directory.csv": (await department_directory.read()).decode("utf-8-sig"),
        "grievance_category_master.csv": (await grievance_category_master.read()).decode("utf-8-sig"),
        "local_rules.csv": (await local_rules.read()).decode("utf-8-sig"),
        "fields.csv": (await fields.read()).decode("utf-8-sig"),
    }


def _refresh_runtime_sla_predictor() -> None:
    try:
        import main
        if getattr(main, "sla_predictor", None) is not None:
            main.sla_predictor.load_and_precompute()
    except Exception as exc:
        print(f"[PolicyRouter] SLA cache reload note: {exc}")


def _load_v1_csv_contents() -> Dict[str, str]:
    data_dir = get_data_dir()
    cat_path = data_dir / "grievance_category_master.csv"
    dept_path = data_dir / "department_directory.csv"
    if not cat_path.exists() or not dept_path.exists():
        raise PolicyValidationError("policy_directory", 1, "V1 baseline CSV files missing in data/")
    return {
        "department_directory.csv": dept_path.read_text(encoding="utf-8-sig"),
        "grievance_category_master.csv": cat_path.read_text(encoding="utf-8-sig"),
        "local_rules.csv": "category_id,taluka,department_id,sla_days,require_review\n",
        "fields.csv": "field_id,prompt,type,constraint\n",
    }


@router.get("/policy/active")
def get_active_policy(db: Session = Depends(get_db)):
    """Returns active policy version metadata, field definitions, and category policy attributes."""
    active_ver = get_active_version_name(db)
    ver_row = (
        db.query(PolicyVersion)
        .filter(PolicyVersion.is_active == True)  # noqa: E712
        .order_by(PolicyVersion.id.desc())
        .first()
    )
    fields_rows = db.query(PolicyFieldDefinition).order_by(PolicyFieldDefinition.id.asc()).all()
    cats_rows = db.query(Category).order_by(Category.category_id.asc()).all()
    dept_count = db.query(Department).count()
    lr_count = db.query(PolicyLocalRule).count()

    return {
        "version_name": active_ver,
        "activated_at": ver_row.activated_at if ver_row else None,
        "activated_by": ver_row.activated_by if ver_row else None,
        "departments_count": dept_count,
        "categories_count": len(cats_rows),
        "local_rules_count": lr_count,
        "fields_count": len(fields_rows),
        "fields": [
            {
                "field_id": f.field_id,
                "prompt": f.prompt,
                "type": f.field_type,
                "constraint": f.constraint or "",
                "choices": [c.strip() for c in (f.constraint or "").split("|") if c.strip()]
                if f.field_type == "enum"
                else [],
            }
            for f in fields_rows
        ],
        "categories": [
            {
                "category_id": c.category_id,
                "category": c.category,
                "subcategory": c.subcategory,
                "responsible_department_id": c.responsible_department_id,
                "sla_days": c.sla_days,
                "sensitive": bool(c.sensitive),
                "identity_hiding": bool(c.identity_hiding),
                "auto_resolution_allowed": bool(c.auto_resolution_allowed),
                "required_fields": parse_required_fields(getattr(c, "required_fields", None)),
                "evidence_mode": getattr(c, "evidence_mode", None),
                "escalation_hours": getattr(c, "escalation_hours", None) or "24|12",
            }
            for c in cats_rows
        ],
    }


@router.get("/policy/versions")
def list_policy_versions(
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("admin", "supervisor", "officer", "developer")),
):
    """Returns policy activation history log and available snapshot presets."""
    logs = db.query(PolicyVersion).order_by(desc(PolicyVersion.id)).limit(50).all()
    root = get_policy_root_dir()
    available = ["V1"]
    if root.exists() and root.is_dir():
        for p in sorted(root.iterdir()):
            if p.is_dir() and not p.name.lower().startswith("invalid"):
                if all((p / f).exists() for f in POLICY_REQUIRED_FILES):
                    available.append(p.name)

    return {
        "active_version": get_active_version_name(db),
        "available_presets": available,
        "versions": [
            {
                "id": v.id,
                "version_name": v.version_name,
                "status": v.status,
                "is_active": bool(v.is_active),
                "activated_at": v.activated_at,
                "activated_by": v.activated_by,
                "departments_count": v.departments_count,
                "categories_count": v.categories_count,
                "local_rules_count": v.local_rules_count,
                "fields_count": v.fields_count,
                "reevaluated_open_cases": v.reevaluated_open_cases,
                "summary": json.loads(v.summary_json) if v.summary_json else None,
                "error_detail": json.loads(v.error_detail) if v.error_detail else None,
            }
            for v in logs
        ],
    }


@router.post("/admin/policy/preview")
def preview_policy_preset_or_inline(
    payload: PolicyActivateRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("admin")),
):
    """
    Admin-only read-only impact preview for preset or inline 4 CSV rules.
    Validates rule files and reports which open cases would change without writing to DB.
    """
    try:
        src = _resolve_policy_source_from_request(payload)
        return preview_policy_impact(
            db,
            version_name=src["version_name"],
            policy_dir=src.get("policy_dir"),
            csv_contents=src.get("csv_contents"),
            filter_department_id=payload.department_id,
        )
    except PolicyValidationError as exc:
        return JSONResponse(status_code=400, content=exc.to_dict())


@router.post("/admin/policy/preview-files")
async def preview_policy_uploaded_files(
    version_name: str = Form(...),
    department_id: Optional[str] = Form(None),
    department_directory: UploadFile = File(...),
    grievance_category_master: UploadFile = File(...),
    local_rules: UploadFile = File(...),
    fields: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("admin")),
):
    """Admin-only read-only multipart validation & impact preview for uploaded 4 CSV files."""
    ver = (version_name or "").strip()
    if not ver:
        raise HTTPException(status_code=400, detail="version_name is required")
    try:
        csv_contents = await _read_uploaded_policy_csvs(
            department_directory, grievance_category_master, local_rules, fields
        )
    except UnicodeDecodeError as exc:
        return JSONResponse(
            status_code=400,
            content={"file": "csv_upload", "row": 1, "cause": f"Invalid UTF-8 CSV encoding: {exc}", "detail": f"Invalid UTF-8 encoding: {exc}"},
        )
    try:
        return preview_policy_impact(
            db,
            version_name=ver,
            csv_contents=csv_contents,
            filter_department_id=department_id,
        )
    except PolicyValidationError as exc:
        return JSONResponse(status_code=400, content=exc.to_dict())


@router.post("/admin/policy/activate")
def activate_policy_preset_or_inline(
    payload: PolicyActivateRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("admin")),
):
    """
    Admin-only runtime policy snapshot activation.
    Accepts either `version` preset name (V1/V2/V3/V4) OR inline 4 CSV contents.
    All-or-nothing validation; rejects invalid files cleanly without changing active state.
    """
    try:
        src = _resolve_policy_source_from_request(payload)
        res = activate_policy_version(
            db,
            version_name=src["version_name"],
            activated_by=current_user.username,
            policy_dir=src.get("policy_dir"),
            csv_contents=src.get("csv_contents"),
            source_path=src["source_path"],
        )
    except PolicyValidationError as exc:
        return JSONResponse(status_code=400, content=exc.to_dict())

    _refresh_runtime_sla_predictor()
    return res


@router.post("/admin/policy/activate-files")
async def activate_policy_uploaded_files(
    version_name: str = Form(...),
    department_directory: UploadFile = File(...),
    grievance_category_master: UploadFile = File(...),
    local_rules: UploadFile = File(...),
    fields: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("admin")),
):
    """Admin-only multipart activation uploading all 4 configuration CSV files together."""
    ver = (version_name or "").strip()
    if not ver:
        raise HTTPException(status_code=400, detail="version_name is required")

    try:
        csv_contents = await _read_uploaded_policy_csvs(
            department_directory, grievance_category_master, local_rules, fields
        )
    except UnicodeDecodeError as exc:
        return JSONResponse(
            status_code=400,
            content={"file": "csv_upload", "row": 1, "cause": f"Invalid UTF-8 CSV encoding: {exc}", "detail": f"Invalid UTF-8 encoding: {exc}"},
        )

    try:
        res = activate_policy_version(
            db,
            version_name=ver,
            activated_by=current_user.username,
            csv_contents=csv_contents,
            source_path="multipart_upload",
        )
    except PolicyValidationError as exc:
        return JSONResponse(status_code=400, content=exc.to_dict())

    _refresh_runtime_sla_predictor()
    return res


def _authorize_case_field_access(db: Session, grievance_id: str, current_user: AuthPrincipal, write: bool = False) -> LiveGrievance:
    ticket = db.query(LiveGrievance).filter(LiveGrievance.grievance_id == grievance_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Grievance not found")
    if current_user.role == "citizen":
        ch = hash_contact(current_user.phone)
        owns = (ticket.citizen_user_id == current_user.user_id) or (ch and ticket.citizen_contact_hash == ch)
        if not owns:
            raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another citizen.")
    else:
        ensure_ticket_access(current_user, ticket, write=write)
    return ticket


@router.get("/policy/grievances/{grievance_id}/fields")
def get_case_policy_fields(
    grievance_id: str,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "admin", "supervisor", "developer")),
):
    """Returns active required fields, definitions, current answers, and missing/invalid status for a ticket."""
    ticket = _authorize_case_field_access(db, grievance_id, current_user, write=False)
    snapshot = build_snapshot_from_db(db)
    cat = snapshot["categories"].get(ticket.category_id or "", {})
    req_spec = ticket.required_fields if ticket.required_fields is not None else cat.get("required_fields", "")
    ans_eval = validate_field_answers(req_spec, ticket.answers_json, snapshot["fields"])
    esc_str = getattr(ticket, "escalation_hours", None) or cat.get("escalation_hours") or "24|12"
    sup_h, sen_h = parse_escalation_hours(esc_str)

    return {
        "grievance_id": ticket.grievance_id,
        "policy_version": getattr(ticket, "policy_version", None) or snapshot["version_name"],
        "evidence_mode": getattr(ticket, "evidence_mode", None) or cat.get("evidence_mode"),
        "escalation_hours": esc_str,
        "supervisor_escalation_hours": sup_h,
        "senior_escalation_hours": sen_h,
        "required_fields": ans_eval["required_fields"],
        "field_definitions": [
            {
                "field_id": fid,
                "prompt": snapshot["fields"].get(fid, {}).get("prompt", fid),
                "type": snapshot["fields"].get(fid, {}).get("field_type", "text"),
                "constraint": snapshot["fields"].get(fid, {}).get("constraint", ""),
            }
            for fid in ans_eval["required_fields"]
        ],
        "answers": ans_eval["parsed_answers"],
        "missing_fields": ans_eval["missing_fields"],
        "invalid_fields": ans_eval["invalid_fields"],
        "field_errors": ans_eval["field_errors"],
        "missing_or_invalid": ans_eval["missing_or_invalid"],
    }


@router.post("/policy/grievances/{grievance_id}/answers")
def submit_case_policy_answers(
    grievance_id: str,
    payload: CaseAnswersRequest,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("citizen", "officer", "admin")),
):
    """Submits or updates structured policy field answers for an open ticket and re-validates them."""
    ticket = _authorize_case_field_access(db, grievance_id, current_user, write=True)
    snapshot = build_snapshot_from_db(db)
    cat = snapshot["categories"].get(ticket.category_id or "", {})
    req_spec = ticket.required_fields if ticket.required_fields is not None else cat.get("required_fields", "")

    # Merge incoming answers over any prior valid answers cleanly
    prior_eval = validate_field_answers(req_spec, ticket.answers_json, snapshot["fields"])
    merged: Dict[str, Any] = dict(prior_eval["parsed_answers"])
    incoming = payload.answers_json
    if isinstance(incoming, str):
        try:
            incoming = json.loads(incoming)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON in answers_json: {exc}")
    if not isinstance(incoming, dict):
        raise HTTPException(status_code=400, detail="answers_json must be a JSON object")
    merged.update(incoming)

    new_eval = validate_field_answers(req_spec, merged, snapshot["fields"])
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ticket.answers_json = json.dumps(merged, ensure_ascii=False)
    eval_stub = {
        "policy_version": getattr(ticket, "policy_version", None) or snapshot["version_name"],
        "required_fields": new_eval["required_fields"],
        "parsed_answers": new_eval["parsed_answers"],
        "field_errors": new_eval["field_errors"],
        "missing_or_invalid": new_eval["missing_or_invalid"],
    }
    sync_case_field_answers_and_followups(
        db,
        ticket,
        eval_res=eval_stub,
        updated_by=current_user.role.upper(),
        now_str=now_str,
        emit_info_requests=True,
    )
    db.add(
        AuditLog(
            actor=current_user.role.upper(),
            grievance_id=ticket.grievance_id,
            tool_action="POLICY_FIELD_ANSWERS_UPDATED",
            policy_rule=f"POLICY_{eval_stub['policy_version']}_FIELDS",
            reasoning=(
                f"Updated structured answers for {len(incoming)} field(s). "
                f"Remaining missing={new_eval['missing_fields']}, invalid={new_eval['invalid_fields']}."
            ),
            confidence=1.0,
            timestamp=now_str,
            model="policy-engine-v1",
        )
    )
    db.commit()
    db.refresh(ticket)

    return {
        "grievance_id": ticket.grievance_id,
        "policy_version": eval_stub["policy_version"],
        "answers": new_eval["parsed_answers"],
        "missing_fields": new_eval["missing_fields"],
        "invalid_fields": new_eval["invalid_fields"],
        "field_errors": new_eval["field_errors"],
        "missing_or_invalid": new_eval["missing_or_invalid"],
    }


@router.get("/policy/work-orders")
def list_policy_work_orders(
    grievance_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: AuthPrincipal = Depends(require_roles("officer", "admin", "supervisor", "developer")),
):
    """Lists deduplicated work orders (dept-scoped for officers)."""
    q = db.query(PolicyWorkOrder)
    if current_user.role == "officer":
        if not current_user.department_id:
            return []
        q = q.filter(PolicyWorkOrder.department_id == current_user.department_id)
    if grievance_id:
        q = q.filter(PolicyWorkOrder.grievance_id == grievance_id)
    rows = q.order_by(desc(PolicyWorkOrder.id)).limit(200).all()
    return [
        {
            "id": r.id,
            "work_order_id": r.work_order_id,
            "grievance_id": r.grievance_id,
            "department_id": r.department_id,
            "action_type": r.action_type,
            "policy_version": r.policy_version,
            "assignee": r.assignee,
            "webhook_log_id": r.webhook_log_id,
            "status": r.status,
            "created_at": r.created_at,
            "updated_at": r.updated_at,
        }
        for r in rows
    ]
