"""
E1 Live Policy Engine:
- Strict all-or-nothing CSV snapshot validation & loading (V1/V2/V3/V4/custom)
- Exact (category_id, taluka) local rule evaluation
- Strict JSON field answer validation (text, integer, boolean, enum)
- Open-case re-evaluation preserving ID, original submission_date, history, and earlier decisions
- Work-order deduplication via `work_orders`
- Identical policy evaluation functions shared by runtime API and scripts/check_policy.py
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from models import AuditLog, Category, ComplaintStatusHistory, Department, InfoRequest, LiveGrievance, User
from policy_models import (
    CaseFieldAnswer,
    PolicyFieldDefinition,
    PolicyLocalRule,
    PolicyVersion,
    PolicyWorkOrder,
)

POLICY_REQUIRED_FILES = (
    "department_directory.csv",
    "grievance_category_master.csv",
    "local_rules.csv",
    "fields.csv",
)

_ALLOWED_FIELD_TYPES = {"text", "integer", "boolean", "enum"}
_ALLOWED_EVIDENCE_MODES = {"before_after", "officer_note"}
_CLOSED_STATUSES = {"Resolved", "Closed", "AUTO_RESOLVED", "Rejected - Spam"}
_INT_RANGE_RE = re.compile(r"^\s*(-?\d+)\s*\.\.\s*(-?\d+)\s*$")


class PolicyValidationError(ValueError):
    """Raised on any policy validation failure before touching DB state."""

    def __init__(self, file: str, row: int, cause: str):
        self.file = file
        self.row = row
        self.cause = cause
        super().__init__(f"{file} (row {row}): {cause}")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file": self.file,
            "row": self.row,
            "cause": self.cause,
            "detail": str(self),
        }


def get_policy_root_dir() -> Path:
    env_dir = (os.getenv("POLICY_DATA_DIR") or "").strip()
    if env_dir:
        return Path(env_dir).resolve()
    return (Path(__file__).resolve().parent.parent / "data" / "policy").resolve()


def _parse_bool_strict(raw: Any, *, file: str, row: int, column: str, default: Optional[bool] = None) -> bool:
    txt = str(raw if raw is not None else "").strip()
    if not txt and default is not None:
        return default
    low = txt.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    raise PolicyValidationError(file, row, f"Invalid boolean for '{column}': '{txt}' (expected True/False)")


def _parse_pos_int_strict(raw: Any, *, file: str, row: int, column: str) -> int:
    txt = str(raw if raw is not None else "").strip()
    if not txt:
        raise PolicyValidationError(file, row, f"Missing integer for '{column}'")
    try:
        if "." in txt:
            raise ValueError("float not allowed")
        val = int(txt)
    except ValueError:
        raise PolicyValidationError(file, row, f"Invalid integer for '{column}': '{txt}'")
    if val <= 0:
        raise PolicyValidationError(file, row, f"Non-positive {column}={val}; must be > 0")
    return val


def parse_required_fields(spec: Optional[str]) -> List[str]:
    if not spec:
        return []
    out: List[str] = []
    seen = set()
    for part in str(spec).split("|"):
        fid = part.strip()
        if fid and fid not in seen:
            seen.add(fid)
            out.append(fid)
    return out


def parse_escalation_hours(raw: Optional[str]) -> Tuple[int, int]:
    """Parses `supervisor|senior` escalation hours (V4), defaulting to (24, 12)."""
    txt = str(raw or "").strip()
    if not txt:
        return (24, 12)
    parts = [p.strip() for p in txt.split("|")]
    if len(parts) != 2:
        return (24, 12)
    try:
        sup = int(parts[0])
        sen = int(parts[1])
        if sup > 0 and sen > 0:
            return (sup, sen)
    except ValueError:
        pass
    return (24, 12)


def _validate_escalation_hours(raw: Optional[str], *, file: str, row: int) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return "24|12"
    parts = [p.strip() for p in txt.split("|")]
    if len(parts) != 2:
        raise PolicyValidationError(file, row, f"Invalid escalation_hours '{txt}' (expected supervisor|senior)")
    for idx, label in ((0, "supervisor"), (1, "senior")):
        try:
            v = int(parts[idx])
        except ValueError:
            raise PolicyValidationError(file, row, f"Invalid integer in escalation_hours ({label}): '{parts[idx]}'")
        if v <= 0:
            raise PolicyValidationError(file, row, f"Non-positive escalation_hours ({label})={v}; must be > 0")
    return f"{int(parts[0])}|{int(parts[1])}"


def _parse_dt_any(raw: Any, fallback: Optional[datetime] = None) -> Tuple[datetime, bool]:
    """Returns (datetime_obj, date_only_flag)."""
    if isinstance(raw, datetime):
        return raw, False
    txt = str(raw or "").strip()
    if txt:
        cleaned = txt.split(".")[0].strip()
        for fmt, is_date_only in (
            ("%Y-%m-%d %H:%M:%S", False),
            ("%Y-%m-%dT%H:%M:%S", False),
            ("%Y-%m-%d", True),
        ):
            try:
                return datetime.strptime(cleaned, fmt), is_date_only
            except ValueError:
                pass
    dt = fallback or datetime.now()
    return dt, False


def format_due_date(submission_date: Any, sla_days: int) -> Tuple[str, datetime]:
    sub_dt, date_only = _parse_dt_any(submission_date)
    due_dt = sub_dt + timedelta(days=int(sla_days))
    if date_only:
        return due_dt.strftime("%Y-%m-%d"), due_dt
    return due_dt.strftime("%Y-%m-%d %H:%M:%S"), due_dt


def _parse_csv_text(
    file_name: str,
    raw_text: str,
    required_headers: Iterable[str],
    allow_empty: bool = False,
) -> List[Tuple[int, Dict[str, str]]]:
    if not raw_text or not raw_text.strip():
        raise PolicyValidationError(file_name, 1, f"{file_name} is empty")
    text = raw_text.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise PolicyValidationError(file_name, 1, f"{file_name} is missing a CSV header row")
    headers = {str(h).strip() for h in reader.fieldnames if h is not None}
    missing_cols = [col for col in required_headers if col not in headers]
    if missing_cols:
        raise PolicyValidationError(
            file_name,
            1,
            f"Missing required column(s): {', '.join(missing_cols)}",
        )
    rows: List[Tuple[int, Dict[str, str]]] = []
    for row_num, raw_row in enumerate(reader, start=2):
        # Normalize keys cleanly and skip completely blank trailing rows
        cleaned = {
            str(k).strip(): (str(v).strip() if v is not None else "")
            for k, v in raw_row.items()
            if k is not None
        }
        if not any(cleaned.values()):
            continue
        rows.append((row_num, cleaned))
    if not rows and not allow_empty:
        raise PolicyValidationError(file_name, 2, f"{file_name} has no data rows")
    return rows


def load_policy_csv_texts_from_dir(policy_dir: Path) -> Dict[str, str]:
    resolved = Path(policy_dir).resolve()
    if not resolved.exists() or not resolved.is_dir():
        raise PolicyValidationError("policy_directory", 1, f"Policy directory does not exist: {resolved}")
    out: Dict[str, str] = {}
    for fname in POLICY_REQUIRED_FILES:
        fpath = resolved / fname
        if not fpath.exists() or not fpath.is_file():
            raise PolicyValidationError(fname, 1, f"Missing required configuration file '{fname}'")
        out[fname] = fpath.read_text(encoding="utf-8-sig")
    return out


def parse_and_validate_snapshot(
    csv_contents: Dict[str, str],
    version_name: str,
) -> Dict[str, Any]:
    """
    Validates department_directory.csv, fields.csv, grievance_category_master.csv,
    and local_rules.csv strictly in one pass before any DB mutation.
    Raises PolicyValidationError(file, row, cause) on any violation.
    """
    ver = (version_name or "").strip()
    if not ver:
        raise PolicyValidationError("policy_version", 1, "version_name is required")
    if "policy_cases.csv" in csv_contents:
        raise PolicyValidationError("policy_cases.csv", 1, "policy_cases.csv must never be imported as policy or history")

    for fname in POLICY_REQUIRED_FILES:
        if fname not in csv_contents:
            raise PolicyValidationError(fname, 1, f"Missing required configuration file '{fname}'")

    # 1. department_directory.csv
    dept_rows = _parse_csv_text(
        "department_directory.csv",
        csv_contents["department_directory.csv"],
        ("department_id", "department_name"),
    )
    departments: Dict[str, Dict[str, Any]] = {}
    for row_num, r in dept_rows:
        did = r.get("department_id", "").strip()
        dname = r.get("department_name", "").strip()
        if not did:
            raise PolicyValidationError("department_directory.csv", row_num, "Empty department_id")
        if not dname:
            raise PolicyValidationError("department_directory.csv", row_num, f"Empty department_name for '{did}'")
        if did in departments:
            raise PolicyValidationError("department_directory.csv", row_num, f"Duplicate department_id '{did}'")
        is_real = _parse_bool_strict(
            r.get("is_real_contact", "False"),
            file="department_directory.csv",
            row=row_num,
            column="is_real_contact",
            default=False,
        )
        departments[did] = {
            "department_id": did,
            "department_name": dname,
            "service_scope": r.get("service_scope", ""),
            "jurisdiction_type": r.get("jurisdiction_type", ""),
            "jurisdiction_mapping": r.get("jurisdiction_mapping", ""),
            "contact_email_demo": r.get("contact_email_demo", ""),
            "contact_channel": r.get("contact_channel", ""),
            "mock_webhook_id": r.get("mock_webhook_id", ""),
            "is_real_contact": is_real,
            "notes": r.get("notes", ""),
        }

    # 2. fields.csv
    field_rows = _parse_csv_text(
        "fields.csv",
        csv_contents["fields.csv"],
        ("field_id", "prompt", "type", "constraint"),
        allow_empty=(ver == "V1"),
    )
    fields: Dict[str, Dict[str, Any]] = {}
    for row_num, r in field_rows:
        fid = r.get("field_id", "").strip()
        prompt = r.get("prompt", "").strip()
        ftype = r.get("type", "").strip().lower()
        constraint = r.get("constraint", "").strip()
        if not fid:
            raise PolicyValidationError("fields.csv", row_num, "Empty field_id")
        if fid in fields:
            raise PolicyValidationError("fields.csv", row_num, f"Duplicate field_id '{fid}'")
        if not prompt:
            raise PolicyValidationError("fields.csv", row_num, f"Empty prompt for field '{fid}'")
        if ftype not in _ALLOWED_FIELD_TYPES:
            raise PolicyValidationError(
                "fields.csv",
                row_num,
                f"Invalid field type '{ftype}' for '{fid}' (allowed: text|integer|boolean|enum)",
            )
        if ftype == "integer" and constraint:
            m = _INT_RANGE_RE.match(constraint)
            if not m:
                raise PolicyValidationError("fields.csv", row_num, f"Invalid integer range '{constraint}' for '{fid}'")
            low, high = int(m.group(1)), int(m.group(2))
            if low > high:
                raise PolicyValidationError("fields.csv", row_num, f"Invalid integer bounds {low}..{high} for '{fid}'")
        elif ftype == "enum":
            choices = [c.strip() for c in constraint.split("|") if c.strip()]
            if not choices:
                raise PolicyValidationError("fields.csv", row_num, f"Enum field '{fid}' must specify non-empty choices")
        fields[fid] = {
            "field_id": fid,
            "prompt": prompt,
            "field_type": ftype,
            "constraint": constraint,
        }

    # 3. grievance_category_master.csv
    cat_rows = _parse_csv_text(
        "grievance_category_master.csv",
        csv_contents["grievance_category_master.csv"],
        (
            "category_id",
            "category",
            "subcategory",
            "responsible_department_id",
            "sla_days",
            "sensitive",
            "identity_hiding",
            "auto_resolution_allowed",
        ),
    )
    categories: Dict[str, Dict[str, Any]] = {}
    for row_num, r in cat_rows:
        cid = r.get("category_id", "").strip()
        cat_name = r.get("category", "").strip()
        subcat = r.get("subcategory", "").strip()
        dept_id = r.get("responsible_department_id", "").strip()
        if not cid:
            raise PolicyValidationError("grievance_category_master.csv", row_num, "Empty category_id")
        if cid in categories:
            raise PolicyValidationError("grievance_category_master.csv", row_num, f"Duplicate category_id '{cid}'")
        if not cat_name or not subcat:
            raise PolicyValidationError("grievance_category_master.csv", row_num, f"Missing category/subcategory for '{cid}'")
        if dept_id not in departments:
            raise PolicyValidationError(
                "grievance_category_master.csv",
                row_num,
                f"Unknown responsible_department_id '{dept_id}' on category '{cid}'",
            )
        sla_days = _parse_pos_int_strict(
            r.get("sla_days"),
            file="grievance_category_master.csv",
            row=row_num,
            column="sla_days",
        )
        sensitive = _parse_bool_strict(
            r.get("sensitive"),
            file="grievance_category_master.csv",
            row=row_num,
            column="sensitive",
        )
        identity_hiding = _parse_bool_strict(
            r.get("identity_hiding"),
            file="grievance_category_master.csv",
            row=row_num,
            column="identity_hiding",
        )
        auto_res = _parse_bool_strict(
            r.get("auto_resolution_allowed"),
            file="grievance_category_master.csv",
            row=row_num,
            column="auto_resolution_allowed",
        )
        if (sensitive or identity_hiding) and auto_res:
            raise PolicyValidationError(
                "grievance_category_master.csv",
                row_num,
                f"Protected category '{cid}' (sensitive={sensitive}, identity_hiding={identity_hiding}) cannot allow auto_resolution_allowed=True",
            )

        req_spec = r.get("required_fields", "").strip()
        for fid in parse_required_fields(req_spec):
            if fid not in fields:
                raise PolicyValidationError(
                    "grievance_category_master.csv",
                    row_num,
                    f"Unknown required field '{fid}' referenced by category '{cid}'",
                )

        ev_mode = (r.get("evidence_mode") or "").strip().lower()
        if ev_mode and ev_mode not in _ALLOWED_EVIDENCE_MODES:
            raise PolicyValidationError(
                "grievance_category_master.csv",
                row_num,
                f"Invalid evidence_mode '{ev_mode}' on category '{cid}'",
            )

        esc_hours = _validate_escalation_hours(
            r.get("escalation_hours"),
            file="grievance_category_master.csv",
            row=row_num,
        )

        dept_info = departments[dept_id]
        categories[cid] = {
            "category_id": cid,
            "category": cat_name,
            "subcategory": subcat,
            "responsible_department_id": dept_id,
            "responsible_department": r.get("responsible_department") or dept_info["department_name"],
            "default_assignee": r.get("default_assignee") or f"{dept_info['department_name']} - Duty Officer (Demo)",
            "sla_days": sla_days,
            "sensitive": sensitive,
            "identity_hiding": identity_hiding,
            "default_priority": (r.get("default_priority") or "MEDIUM").strip().upper() or "MEDIUM",
            "auto_resolution_allowed": auto_res,
            "policy_note": r.get("policy_note", ""),
            "required_fields": "|".join(parse_required_fields(req_spec)) if req_spec else "",
            "evidence_mode": ev_mode or None,
            "escalation_hours": esc_hours,
        }

    # 4. local_rules.csv
    lr_rows = _parse_csv_text(
        "local_rules.csv",
        csv_contents["local_rules.csv"],
        ("category_id", "taluka", "department_id", "sla_days", "require_review"),
        allow_empty=(ver == "V1"),
    )
    local_rules: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for row_num, r in lr_rows:
        cid = r.get("category_id", "").strip()
        taluka = r.get("taluka", "").strip()
        dept_id = r.get("department_id", "").strip()
        if not cid or not taluka:
            raise PolicyValidationError("local_rules.csv", row_num, "local_rules requires non-empty category_id and taluka")
        if cid not in categories:
            raise PolicyValidationError("local_rules.csv", row_num, f"Unknown category_id '{cid}' in local_rules")
        if dept_id not in departments:
            raise PolicyValidationError("local_rules.csv", row_num, f"Unknown department_id '{dept_id}' in local_rules")
        sla_days = _parse_pos_int_strict(r.get("sla_days"), file="local_rules.csv", row=row_num, column="sla_days")
        req_review = _parse_bool_strict(
            r.get("require_review"),
            file="local_rules.csv",
            row=row_num,
            column="require_review",
        )
        key = (cid, taluka)
        if key in local_rules:
            raise PolicyValidationError("local_rules.csv", row_num, f"Duplicate local rule for ({cid}, {taluka})")
        local_rules[key] = {
            "category_id": cid,
            "taluka": taluka,
            "department_id": dept_id,
            "sla_days": sla_days,
            "require_review": req_review,
        }

    # Build fast lookup preserving case-insensitive exact trimmed taluka key
    local_rules_ci: Dict[Tuple[str, str], Dict[str, Any]] = {
        (cid, tal.strip().lower()): rule for (cid, tal), rule in local_rules.items()
    }

    return {
        "version_name": ver,
        "departments": departments,
        "categories": categories,
        "fields": fields,
        "local_rules": local_rules,
        "local_rules_ci": local_rules_ci,
    }


def validate_field_answers(
    required_fields_spec: Optional[str],
    answers_input: Any,
    field_defs: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Validates submitted answers JSON strictly against active field definitions.
    Rules:
    - text = non-empty string after trimming
    - integer = whole JSON number (NOT bool) in inclusive range a..b
    - boolean = JSON true or false
    - enum = exact choice from |-separated constraint
    """
    req_fields = parse_required_fields(required_fields_spec)
    parsed_answers: Dict[str, Any] = {}
    parse_error: Optional[str] = None

    if isinstance(answers_input, dict):
        parsed_answers = dict(answers_input)
    elif isinstance(answers_input, str):
        stripped = answers_input.strip()
        if stripped:
            try:
                loaded = json.loads(stripped)
                if isinstance(loaded, dict):
                    parsed_answers = loaded
                else:
                    parse_error = "answers_json must decode to a JSON object"
            except Exception as exc:
                parse_error = f"Invalid JSON in answers_json: {exc}"
    elif answers_input is not None:
        parse_error = "answers_json must be a JSON object or JSON string"

    missing_fields: List[str] = []
    invalid_fields: List[str] = []
    field_errors: Dict[str, str] = {}
    valid_answers: Dict[str, Any] = {}
    missing_or_invalid: List[Dict[str, Any]] = []

    for fid in req_fields:
        fdef = field_defs.get(fid)
        prompt = fdef.get("prompt", fid) if fdef else fid
        if parse_error:
            invalid_fields.append(fid)
            field_errors[fid] = parse_error
            missing_or_invalid.append({"field_id": fid, "status": "invalid", "prompt": prompt, "error": parse_error})
            continue
        if fid not in parsed_answers or parsed_answers[fid] is None:
            missing_fields.append(fid)
            field_errors[fid] = "Required field is missing"
            missing_or_invalid.append({"field_id": fid, "status": "missing", "prompt": prompt, "error": "Missing"})
            continue

        val = parsed_answers[fid]
        if not fdef:
            invalid_fields.append(fid)
            field_errors[fid] = f"Unknown field definition '{fid}'"
            missing_or_invalid.append({"field_id": fid, "status": "invalid", "prompt": prompt, "error": field_errors[fid]})
            continue

        ftype = (fdef.get("field_type") or "").lower()
        constraint = fdef.get("constraint") or ""
        err: Optional[str] = None

        if ftype == "text":
            if not isinstance(val, str) or not val.strip():
                err = "Expected non-empty trimmed text"
        elif ftype == "integer":
            if isinstance(val, bool) or not isinstance(val, int):
                err = "Expected whole integer"
            elif constraint:
                m = _INT_RANGE_RE.match(constraint)
                if m:
                    low, high = int(m.group(1)), int(m.group(2))
                    if val < low or val > high:
                        err = f"Integer {val} outside allowed range {low}..{high}"
        elif ftype == "boolean":
            if not isinstance(val, bool):
                err = "Expected JSON boolean true or false"
        elif ftype == "enum":
            choices = [c.strip() for c in str(constraint).split("|") if c.strip()]
            if not isinstance(val, str) or val not in choices:
                err = f"Value '{val}' not in allowed choices ({'|'.join(choices)})"
        else:
            err = f"Unsupported field type '{ftype}'"

        if err:
            invalid_fields.append(fid)
            field_errors[fid] = err
            missing_or_invalid.append({"field_id": fid, "status": "invalid", "prompt": prompt, "error": err})
        else:
            valid_answers[fid] = val

    return {
        "required_fields": req_fields,
        "parsed_answers": parsed_answers,
        "valid_answers": valid_answers,
        "missing_fields": missing_fields,
        "invalid_fields": invalid_fields,
        "field_errors": field_errors,
        "missing_or_invalid": missing_or_invalid,
        "parse_error": parse_error,
    }


def evaluate_case_under_policy(
    snapshot: Dict[str, Any],
    *,
    category_id: str,
    taluka: Optional[str],
    submission_date: Any,
    answers_json: Any = None,
    extra_sensitive: bool = False,
    extra_identity_hiding: bool = False,
    ai_confidence: Optional[float] = None,
    guard_triggered: bool = False,
    guard_signals: Optional[List[str]] = None,
    evidence_verdict: Optional[str] = None,
    as_of: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Pure policy evaluation shared across runtime intake, re-evaluation, and scripts/check_policy.py.
    """
    ver = snapshot.get("version_name", "V1")
    cats = snapshot.get("categories", {})
    depts = snapshot.get("departments", {})
    fields = snapshot.get("fields", {})
    local_rules = snapshot.get("local_rules", {})
    local_rules_ci = snapshot.get("local_rules_ci", {})

    cat = cats.get(category_id)
    if not cat:
        eff_sens = bool(extra_sensitive or guard_triggered)
        eff_hide = bool(extra_identity_hiding or eff_sens)
        due_str, due_dt = format_due_date(submission_date, 7)
        now_dt = as_of or datetime.now()
        return {
            "policy_version": ver,
            "category_id": category_id,
            "category": "District Coordination",
            "subcategory": "Unrecognized Category",
            "effective_department_id": "D001",
            "effective_department_name": depts.get("D001", {}).get("department_name", "Public Works Department"),
            "duty_officer": "Public Works Department - Duty Officer (Demo)",
            "sla_days": 7,
            "submission_date_str": str(submission_date),
            "due_date_str": due_str,
            "due_date": due_dt,
            "local_rule_applied": False,
            "rule_require_review": False,
            "sensitive": eff_sens,
            "identity_hiding": eff_hide,
            "auto_resolution_allowed": False,
            "human_review_required": True,
            "policy_gate_status": "HUMAN_REVIEW_REQUIRED",
            "policy_gate_reason": "Category unrecognized in active policy; routed for manual review.",
            "default_priority": "MEDIUM",
            "required_fields": [],
            "required_fields_spec": "",
            "missing_fields": [],
            "invalid_fields": [],
            "missing_or_invalid": [],
            "field_errors": {},
            "parsed_answers": {},
            "valid_answers": {},
            "evidence_mode": None,
            "escalation_hours": "24|12",
            "supervisor_escalation_hours": 24,
            "senior_escalation_hours": 12,
            "is_overdue": bool(now_dt > due_dt),
        }

    tal_clean = (taluka or "").strip()
    matched_rule = local_rules.get((category_id, tal_clean))
    if not matched_rule and tal_clean:
        matched_rule = local_rules_ci.get((category_id, tal_clean.lower()))

    if matched_rule:
        eff_dept_id = matched_rule["department_id"]
        eff_sla_days = int(matched_rule["sla_days"])
        rule_review = bool(matched_rule["require_review"])
        local_applied = True
    else:
        eff_dept_id = cat["responsible_department_id"]
        eff_sla_days = int(cat["sla_days"])
        rule_review = False
        local_applied = False

    dept_info = depts.get(eff_dept_id, {})
    eff_dept_name = dept_info.get("department_name") or cat.get("responsible_department") or eff_dept_id
    if local_applied and eff_dept_id != cat["responsible_department_id"]:
        duty_officer = f"{eff_dept_name} - Duty Officer (Demo)"
    else:
        duty_officer = cat.get("default_assignee") or f"{eff_dept_name} - Duty Officer (Demo)"

    # Hard protection rules: local rule require_review=False NEVER removes master protections
    cat_sens = bool(cat.get("sensitive"))
    cat_hide = bool(cat.get("identity_hiding"))
    eff_sens = bool(cat_sens or extra_sensitive or guard_triggered)
    eff_hide = bool(cat_hide or eff_sens or extra_identity_hiding)
    master_auto_res = bool(cat.get("auto_resolution_allowed", True))
    fell_back_d020 = (eff_dept_id == "D020") or (category_id in ("C028", "C029"))
    if fell_back_d020 or eff_sens or eff_hide:
        master_auto_res = False

    review_reasons: List[str] = []
    if cat_sens:
        review_reasons.append("Master category marked sensitive")
    if cat_hide and not cat_sens:
        review_reasons.append("Master category requires identity protection")
    if guard_triggered:
        sigs = ", ".join(guard_signals) if guard_signals else "triggered"
        review_reasons.append(f"Sensitivity safety net: {sigs}")
    elif extra_sensitive or extra_identity_hiding:
        review_reasons.append("Protected identity/confidentiality flag active")
    if rule_review:
        review_reasons.append(f"Local rule ({category_id}, {tal_clean}) requires human review")
    if fell_back_d020:
        review_reasons.append("Routed to District Coordination (D020); manual review required")
    elif not master_auto_res and not (cat_sens or cat_hide):
        review_reasons.append("auto_resolution_allowed=False in active policy")
    if ai_confidence is not None and ai_confidence < 0.85:
        review_reasons.append(f"AI confidence ({round(ai_confidence, 2)}) below 0.85")
    if evidence_verdict == "NO_PRECEDENT":
        review_reasons.append("Insufficient historical evidence (NO_PRECEDENT)")
    elif evidence_verdict == "WEAK":
        review_reasons.append("Weak historical evidence (WEAK)")

    human_review = bool(review_reasons)
    gate_status = "HUMAN_REVIEW_REQUIRED" if human_review else "AUTO_ROUTED"
    if human_review:
        gate_reason = "Forced Human Review Required: " + "; ".join(review_reasons)
    else:
        gate_reason = f"Policy {ver} passed safeguards (non-sensitive, auto-routing permitted)."

    due_str, due_dt = format_due_date(submission_date, eff_sla_days)
    sub_dt, _ = _parse_dt_any(submission_date)
    now_dt = as_of or datetime.now()
    is_overdue = bool(now_dt > due_dt)

    req_spec = cat.get("required_fields") or ""
    ans_eval = validate_field_answers(req_spec, answers_json, fields)

    esc_hours_str = cat.get("escalation_hours") or "24|12"
    sup_h, sen_h = parse_escalation_hours(esc_hours_str)

    return {
        "policy_version": ver,
        "category_id": category_id,
        "category": cat["category"],
        "subcategory": cat["subcategory"],
        "effective_department_id": eff_dept_id,
        "effective_department_name": eff_dept_name,
        "duty_officer": duty_officer,
        "sla_days": eff_sla_days,
        "submission_date_str": sub_dt.strftime("%Y-%m-%d %H:%M:%S") if not isinstance(submission_date, str) else submission_date,
        "due_date_str": due_str,
        "due_date": due_dt,
        "local_rule_applied": local_applied,
        "rule_require_review": rule_review,
        "sensitive": eff_sens,
        "identity_hiding": eff_hide,
        "auto_resolution_allowed": master_auto_res,
        "human_review_required": human_review,
        "policy_gate_status": gate_status,
        "policy_gate_reason": gate_reason,
        "default_priority": cat.get("default_priority", "MEDIUM"),
        "required_fields": ans_eval["required_fields"],
        "required_fields_spec": "|".join(ans_eval["required_fields"]),
        "missing_fields": ans_eval["missing_fields"],
        "invalid_fields": ans_eval["invalid_fields"],
        "missing_or_invalid": ans_eval["missing_or_invalid"],
        "field_errors": ans_eval["field_errors"],
        "parsed_answers": ans_eval["parsed_answers"],
        "valid_answers": ans_eval["valid_answers"],
        "evidence_mode": cat.get("evidence_mode"),
        "escalation_hours": esc_hours_str,
        "supervisor_escalation_hours": sup_h,
        "senior_escalation_hours": sen_h,
        "is_overdue": is_overdue,
    }


def get_active_version_name(db: Session) -> str:
    row = (
        db.query(PolicyVersion)
        .filter(PolicyVersion.is_active == True)  # noqa: E712
        .order_by(PolicyVersion.id.desc())
        .first()
    )
    if row and row.version_name:
        return row.version_name
    cat = db.query(Category).first()
    if cat and getattr(cat, "policy_version", None):
        return cat.policy_version
    return "V1"


def build_snapshot_from_db(db: Session) -> Dict[str, Any]:
    ver = get_active_version_name(db)
    departments: Dict[str, Dict[str, Any]] = {}
    for d in db.query(Department).all():
        departments[d.department_id] = {
            "department_id": d.department_id,
            "department_name": d.department_name,
            "service_scope": d.service_scope or "",
            "jurisdiction_type": d.jurisdiction_type or "",
            "jurisdiction_mapping": d.jurisdiction_mapping or "",
            "contact_email_demo": d.contact_email_demo or "",
            "contact_channel": d.contact_channel or "",
            "mock_webhook_id": d.mock_webhook_id or "",
            "is_real_contact": bool(d.is_real_contact),
            "notes": d.notes or "",
        }

    categories: Dict[str, Dict[str, Any]] = {}
    for c in db.query(Category).all():
        categories[c.category_id] = {
            "category_id": c.category_id,
            "category": c.category,
            "subcategory": c.subcategory,
            "responsible_department_id": c.responsible_department_id,
            "responsible_department": c.responsible_department or "",
            "default_assignee": c.default_assignee or "",
            "sla_days": int(c.sla_days or 7),
            "sensitive": bool(c.sensitive),
            "identity_hiding": bool(c.identity_hiding),
            "default_priority": c.default_priority or "MEDIUM",
            "auto_resolution_allowed": bool(c.auto_resolution_allowed),
            "policy_note": c.policy_note or "",
            "required_fields": getattr(c, "required_fields", None) or "",
            "evidence_mode": getattr(c, "evidence_mode", None) or None,
            "escalation_hours": getattr(c, "escalation_hours", None) or "24|12",
        }

    fields: Dict[str, Dict[str, Any]] = {}
    for f in db.query(PolicyFieldDefinition).all():
        fields[f.field_id] = {
            "field_id": f.field_id,
            "prompt": f.prompt,
            "field_type": f.field_type,
            "constraint": f.constraint or "",
        }

    local_rules: Dict[Tuple[str, str], Dict[str, Any]] = {}
    local_rules_ci: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for lr in db.query(PolicyLocalRule).all():
        entry = {
            "category_id": lr.category_id,
            "taluka": lr.taluka,
            "department_id": lr.department_id,
            "sla_days": int(lr.sla_days),
            "require_review": bool(lr.require_review),
        }
        local_rules[(lr.category_id, lr.taluka)] = entry
        local_rules_ci[(lr.category_id, lr.taluka.strip().lower())] = entry

    return {
        "version_name": ver,
        "departments": departments,
        "categories": categories,
        "fields": fields,
        "local_rules": local_rules,
        "local_rules_ci": local_rules_ci,
    }


def ensure_work_order_recorded(
    db: Session,
    *,
    grievance_id: str,
    department_id: str,
    action_type: str = "WORK_ORDER_DISPATCH",
    policy_version: Optional[str] = None,
    assignee: Optional[str] = None,
    webhook_log_id: Optional[int] = None,
    status: str = "DISPATCHED",
    now_str: Optional[str] = None,
) -> Tuple[PolicyWorkOrder, bool]:
    """
    Guarantees at most one work_orders row per (grievance_id, department_id, action_type).
    Returns (row, created_flag).
    """
    existing = (
        db.query(PolicyWorkOrder)
        .filter(
            PolicyWorkOrder.grievance_id == grievance_id,
            PolicyWorkOrder.department_id == department_id,
            PolicyWorkOrder.action_type == action_type,
        )
        .first()
    )
    ts = now_str or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if existing:
        if assignee and not existing.assignee:
            existing.assignee = assignee
        if webhook_log_id and not existing.webhook_log_id:
            existing.webhook_log_id = webhook_log_id
        existing.updated_at = ts
        return existing, False

    row = PolicyWorkOrder(
        work_order_id=f"WO-{uuid.uuid4().hex[:8].upper()}",
        grievance_id=grievance_id,
        department_id=department_id,
        action_type=action_type,
        policy_version=policy_version or get_active_version_name(db),
        assignee=assignee,
        webhook_log_id=webhook_log_id,
        status=status,
        created_at=ts,
        updated_at=ts,
    )
    db.add(row)
    db.flush()
    return row, True


def sync_case_field_answers_and_followups(
    db: Session,
    ticket: LiveGrievance,
    *,
    eval_res: Dict[str, Any],
    updated_by: str = "SYSTEM",
    now_str: Optional[str] = None,
    emit_info_requests: bool = True,
) -> None:
    """
    Persists validated CaseFieldAnswer rows, updates ticket.missing_invalid_fields,
    and ensures InfoRequests ask ONLY for currently missing or invalid fields
    without removing prior open safety/urgency flags.
    """
    ts = now_str or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ver = eval_res["policy_version"]
    parsed = eval_res.get("parsed_answers") or {}
    field_errors = eval_res.get("field_errors") or {}
    req_fields = eval_res.get("required_fields") or []

    # Upsert answers supplied so far for active required fields
    existing_answers = {
        a.field_id: a
        for a in db.query(CaseFieldAnswer).filter(CaseFieldAnswer.grievance_id == ticket.grievance_id).all()
    }
    for fid in req_fields:
        if fid in parsed and parsed[fid] is not None:
            is_ok = fid not in field_errors
            err_msg = field_errors.get(fid)
            ans_str = json.dumps(parsed[fid], ensure_ascii=False)
            if fid in existing_answers:
                row = existing_answers[fid]
                row.answer_json = ans_str
                row.is_valid = is_ok
                row.validation_error = err_msg
                row.policy_version = ver
                row.updated_at = ts
                row.updated_by = updated_by
            else:
                db.add(
                    CaseFieldAnswer(
                        grievance_id=ticket.grievance_id,
                        field_id=fid,
                        answer_json=ans_str,
                        is_valid=is_ok,
                        validation_error=err_msg,
                        policy_version=ver,
                        updated_at=ts,
                        updated_by=updated_by,
                    )
                )

    ticket.missing_invalid_fields = json.dumps(eval_res.get("missing_or_invalid") or [], ensure_ascii=False)

    if not emit_info_requests:
        return

    needed_by_type: Dict[str, str] = {}
    for item in eval_res.get("missing_or_invalid") or []:
        fid = item["field_id"]
        req_type = f"FIELD:{fid}"
        if item["status"] == "invalid":
            needed_by_type[req_type] = f"Please update '{item['prompt']}' ({fid}): {item['error']}."
        else:
            needed_by_type[req_type] = f"Additional policy field required ({ver}): {item['prompt']} ({fid})."

    open_field_reqs = (
        db.query(InfoRequest)
        .filter(
            InfoRequest.grievance_id == ticket.grievance_id,
            InfoRequest.type.like("FIELD:%"),
            InfoRequest.status == "OPEN",
        )
        .all()
    )
    existing_open_types = set()
    for req in open_field_reqs:
        if req.type not in needed_by_type:
            req.status = "ANSWERED"
            req.answered_at = ts
        else:
            req.note = needed_by_type[req.type]
            existing_open_types.add(req.type)

    for req_type, note_text in needed_by_type.items():
        if req_type in existing_open_types:
            continue
        db.add(
            InfoRequest(
                grievance_id=ticket.grievance_id,
                requested_by="POLICY_ENGINE",
                type=req_type,
                note=note_text,
                status="OPEN",
                created_at=ts,
            )
        )


def _reevaluate_open_cases_in_tx(
    db: Session,
    snapshot: Dict[str, Any],
    *,
    activated_by: str,
    now_str: str,
) -> Dict[str, int]:
    from agents.policy_gate_agent import PolicyGateAgent
    from agents.sla_predictor import SLAPredictor
    from routing import select_officer_for_ticket

    ver = snapshot["version_name"]
    pg = PolicyGateAgent(db=db)
    sla_pred = SLAPredictor(db=db)

    open_tickets = (
        db.query(LiveGrievance)
        .filter(LiveGrievance.status.notin_(list(_CLOSED_STATUSES)))
        .all()
    )

    changed_count = 0
    work_orders_created = 0

    for t in open_tickets:
        old_dept = t.department_id
        old_due = t.sla_due_date
        if not getattr(t, "original_sla_due_date", None) and old_due:
            t.original_sla_due_date = old_due
        old_gate = t.policy_gate_status
        old_sla_days = t.sla_days
        old_missing = t.missing_invalid_fields
        old_assigned_id = t.assigned_officer_id

        was_protected = bool(t.sensitive or t.identity_hiding)
        ev_res = evaluate_case_under_policy(
            snapshot,
            category_id=t.category_id or "C029",
            taluka=t.broad_location_taluka,
            submission_date=t.submission_date or now_str,
            answers_json=t.answers_json,
            extra_sensitive=bool(t.sensitive),
            extra_identity_hiding=bool(t.identity_hiding),
            ai_confidence=t.ai_confidence,
        )

        t.category = ev_res["category"]
        t.subcategory = ev_res["subcategory"]
        t.department_id = ev_res["effective_department_id"]
        t.sla_days = ev_res["sla_days"]
        t.sla_due_date = ev_res["due_date_str"]
        t.policy_version = ver
        t.required_fields = ev_res["required_fields_spec"] or None
        t.evidence_mode = ev_res["evidence_mode"]
        t.escalation_hours = ev_res["escalation_hours"]
        t.local_rule_applied = bool(ev_res["local_rule_applied"])

        # Never remove protection; if policy newly marks case sensitive/identity_hiding, apply masking safely
        t.sensitive = bool(t.sensitive or ev_res["sensitive"])
        t.identity_hiding = bool(t.identity_hiding or ev_res["identity_hiding"] or t.sensitive)
        if not was_protected and (t.sensitive or t.identity_hiding):
            pii = pg.mask_pii(
                t.complaint_text or "",
                citizen_name=t.citizen_name,
                citizen_contact=t.citizen_contact,
                locality=t.broad_location_locality,
            )
            t.complaint_text = pii["masked_text"]
            t.citizen_name = pii["masked_name"]
            t.citizen_contact = pii["masked_contact"]
            if t.original_text:
                t.original_text = pg.mask_pii(
                    t.original_text,
                    citizen_name=None,
                    citizen_contact=t.citizen_contact,
                    locality=t.broad_location_locality,
                )["masked_text"]
            if t.original_complaint_text:
                t.original_complaint_text = t.original_text or t.original_complaint_text
            t.photo_url = None
            t.gps_latitude = None
            t.gps_longitude = None
            t.gps_address = None

        t.policy_gate_status = ev_res["policy_gate_status"]
        t.policy_gate_reason = ev_res["policy_gate_reason"]

        # Recompute owner if department changed or no active valid officer is assigned in target department
        dept_changed = old_dept != t.department_id
        curr_officer = (
            db.query(User)
            .filter(
                User.user_id == t.assigned_officer_id,
                User.role == "officer",
                User.is_active == True,  # noqa: E712
                User.department_id == t.department_id,
            )
            .first()
            if t.assigned_officer_id
            else None
        )
        if dept_changed or not curr_officer:
            routed_off, _rrule, _rreason = select_officer_for_ticket(
                db, t.department_id, incident_group_id=t.incident_group_id
            )
            if routed_off:
                t.assigned_officer_id = routed_off.user_id
                t.assigned_officer_name = routed_off.name
                if t.status_note and "No officer is currently assigned" in t.status_note:
                    t.status_note = None
            elif dept_changed:
                t.assigned_officer_id = None
                t.assigned_officer_name = None
        assigned_changed = t.assigned_officer_id != old_assigned_id

        if t.policy_gate_status == "HUMAN_REVIEW_REQUIRED" or t.sensitive:
            if t.status in ("In Progress", "Assigned"):
                t.status = "Pending Review"
            t.resolution_actor = f"HUMAN_REVIEW_QUEUE ({ev_res['duty_officer']})"
        else:
            if t.status == "Pending Review" and not t.spam_flagged:
                t.status = "In Progress"
            if not str(t.resolution_actor or "").startswith("OFFICER_ASSIGNED:"):
                t.resolution_actor = t.assigned_officer_name or ev_res["duty_officer"]

        # Recompute SLA risk & overdue status from ORIGINAL submission_date + new sla_days
        is_prot = bool(t.sensitive or t.identity_hiding)
        sla_calc = sla_pred.calculate_sla(
            submission_date_str=t.submission_date,
            sla_days=t.sla_days,
            category_id=t.category_id,
            taluka=t.broad_location_taluka,
            department_id=t.department_id,
            sensitive=is_prot,
        )
        t.sla_risk_score = sla_calc["risk"]
        t.sla_alert_tier = sla_calc["alert_tier"]
        t.sla_breach_risk = bool(t.sla_breach_risk or sla_calc["sla_breach_risk"])
        t.elapsed_ratio = sla_calc["elapsed_ratio"]
        t.is_overdue = bool(sla_calc["is_already_breached"])

        sync_case_field_answers_and_followups(
            db,
            t,
            eval_res=ev_res,
            updated_by=activated_by,
            now_str=now_str,
            emit_info_requests=True,
        )

        # Work order deduplication: at most one WORK_ORDER_DISPATCH per (grievance_id, department_id)
        if t.policy_gate_status == "AUTO_ROUTED" or t.sla_breach_risk:
            _, wo_created = ensure_work_order_recorded(
                db,
                grievance_id=t.grievance_id,
                department_id=t.department_id or "D001",
                action_type="WORK_ORDER_DISPATCH",
                policy_version=ver,
                assignee=t.assigned_officer_name or ev_res["duty_officer"],
                now_str=now_str,
            )
            if wo_created:
                work_orders_created += 1

        if (
            dept_changed
            or assigned_changed
            or old_due != t.sla_due_date
            or old_gate != t.policy_gate_status
            or old_sla_days != t.sla_days
            or old_missing != t.missing_invalid_fields
        ):
            changed_count += 1
            safe_taluka = "[REDACTED_TALUKA]" if is_prot else (t.broad_location_taluka or "Unknown")
            db.add(
                ComplaintStatusHistory(
                    grievance_id=t.grievance_id,
                    previous_status=t.status,
                    new_status=t.status,
                    stage_name=f"Policy Re-evaluated ({ver})",
                    description=(
                        f"Re-evaluated under policy {ver}: Department {t.department_id}, "
                        f"SLA {t.sla_days}d (Due: {t.sla_due_date}), Gate: {t.policy_gate_status}."
                    ),
                    remarks=f"Taluka: {safe_taluka}; Evidence: {t.evidence_mode or 'standard'}.",
                    updated_by=activated_by,
                    updated_by_role="ADMIN",
                    department_id=t.department_id,
                    timestamp=now_str,
                    is_public=True,
                )
            )
            db.add(
                AuditLog(
                    actor="ADMIN",
                    grievance_id=t.grievance_id,
                    tool_action="POLICY_VERSION_REEVALUATION",
                    policy_rule=f"POLICY_{ver}_ACTIVATION",
                    reasoning=(
                        f"Re-evaluated open case under {ver}: dept {old_dept}->{t.department_id}, "
                        f"sla_days {old_sla_days}->{t.sla_days}, due {old_due}->{t.sla_due_date}, "
                        f"gate={t.policy_gate_status}, protected={is_prot}."
                    ),
                    confidence=1.0,
                    timestamp=now_str,
                    model="policy-engine-v1",
                )
            )

    return {
        "open_cases_total": len(open_tickets),
        "open_cases_changed": changed_count,
        "work_orders_created": work_orders_created,
    }


def _ensure_department_duty_officers(
    db: Session,
    snapshot: Dict[str, Any],
    *,
    now_str: str,
) -> int:
    """
    Ensures every department in the active policy snapshot (including specialist cells D021..D028)
    has at least one active duty officer account in `users` so re-routed open cases always
    resolve an `assigned_officer_id`.
    """
    import secrets
    from auth import hash_password

    active_depts = {
        row[0]
        for row in db.query(User.department_id)
        .filter(User.role == "officer", User.is_active == True, User.department_id.isnot(None))  # noqa: E712
        .all()
    }
    raw_pw = (os.getenv("DEMO_OFFICER_PASSWORD") or "").strip() or secrets.token_urlsafe(16)
    pw_hash = hash_password(raw_pw)

    created_or_activated = 0
    for dept_id, dept_dict in snapshot["departments"].items():
        if dept_id in active_depts:
            continue
        dept_name = (dept_dict.get("department_name") or dept_id).strip()
        target_uid = f"USR-POLICY-OFF-{dept_id}"
        target_uname = f"officer_{dept_id.lower()}"

        existing_uid = db.query(User).filter(User.user_id == target_uid).first()
        if existing_uid:
            existing_uid.role = "officer"
            existing_uid.department_id = dept_id
            existing_uid.name = f"{dept_name} - Duty Officer"
            existing_uid.is_active = True
            created_or_activated += 1
            active_depts.add(dept_id)
            continue

        uname_taken = db.query(User).filter(User.username == target_uname).first()
        eff_uname = target_uname if not uname_taken else f"{target_uname}_{uuid.uuid4().hex[:4]}"

        db.add(
            User(
                user_id=target_uid,
                role="officer",
                name=f"{dept_name} - Duty Officer",
                username=eff_uname,
                department_id=dept_id,
                password_hash=pw_hash,
                is_active=True,
                must_change_password=False,
                created_by="POLICY_ENGINE",
                created_at=now_str,
            )
        )
        created_or_activated += 1
        active_depts.add(dept_id)

    if created_or_activated:
        db.flush()
    return created_or_activated


def activate_policy_version(
    db: Session,
    *,
    version_name: str,
    activated_by: str = "ADMIN",
    policy_dir: Optional[Path] = None,
    csv_contents: Optional[Dict[str, str]] = None,
    source_path: Optional[str] = None,
    reevaluate_open: bool = True,
    ensure_duty_officers: bool = True,
) -> Dict[str, Any]:
    """
    All-or-nothing policy snapshot validation & transactional DB activation.
    Never leaves partial updates on validation or DB error.
    """
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        raw_files = csv_contents if csv_contents is not None else load_policy_csv_texts_from_dir(policy_dir)
        snapshot = parse_and_validate_snapshot(raw_files, version_name=version_name)
    except PolicyValidationError as exc:
        # Rollback any pending read-state and record rejection safely without citizen PII
        try:
            db.rollback()
            db.add(
                PolicyVersion(
                    version_name=(version_name or "INVALID").strip() or "INVALID",
                    source_path=source_path or (str(policy_dir) if policy_dir else None),
                    status="REJECTED",
                    is_active=False,
                    activated_at=now_str,
                    activated_by=activated_by,
                    error_detail=json.dumps(exc.to_dict(), ensure_ascii=False),
                )
            )
            db.commit()
        except Exception:
            db.rollback()
        raise

    ver = snapshot["version_name"]
    try:
        # Atomic single-transaction swap of active policy tables + open-case re-evaluation
        db.query(PolicyVersion).filter(PolicyVersion.is_active == True).update(  # noqa: E712
            {"is_active": False, "status": "SUPERSEDED"},
            synchronize_session=False,
        )

        # Replace departments
        db.query(Department).delete(synchronize_session=False)
        for dept_dict in snapshot["departments"].values():
            db.add(Department(**dept_dict))

        # Replace categories
        db.query(Category).delete(synchronize_session=False)
        for cat_dict in snapshot["categories"].values():
            db.add(Category(policy_version=ver, **cat_dict))

        # Replace fields
        db.query(PolicyFieldDefinition).delete(synchronize_session=False)
        for fdict in snapshot["fields"].values():
            db.add(PolicyFieldDefinition(policy_version=ver, **fdict))

        # Replace local rules
        db.query(PolicyLocalRule).delete(synchronize_session=False)
        for lrdict in snapshot["local_rules"].values():
            db.add(PolicyLocalRule(policy_version=ver, **lrdict))

        db.flush()

        if ensure_duty_officers:
            _ensure_department_duty_officers(db, snapshot, now_str=now_str)

        reeval_stats = (
            _reevaluate_open_cases_in_tx(db, snapshot, activated_by=activated_by, now_str=now_str)
            if reevaluate_open
            else {"open_cases_total": 0, "open_cases_changed": 0, "work_orders_created": 0}
        )

        summary = {
            "version_name": ver,
            "departments": len(snapshot["departments"]),
            "categories": len(snapshot["categories"]),
            "local_rules": len(snapshot["local_rules"]),
            "fields": len(snapshot["fields"]),
            **reeval_stats,
        }
        ver_row = PolicyVersion(
            version_name=ver,
            source_path=source_path or (str(policy_dir) if policy_dir else None),
            status="ACTIVE",
            is_active=True,
            activated_at=now_str,
            activated_by=activated_by,
            departments_count=len(snapshot["departments"]),
            categories_count=len(snapshot["categories"]),
            local_rules_count=len(snapshot["local_rules"]),
            fields_count=len(snapshot["fields"]),
            reevaluated_open_cases=reeval_stats["open_cases_total"],
            summary_json=json.dumps(summary, ensure_ascii=False),
        )
        db.add(ver_row)
        db.add(
            AuditLog(
                actor="ADMIN",
                grievance_id="POLICY_SYSTEM",
                tool_action="ACTIVATE_POLICY_VERSION",
                policy_rule=f"POLICY_{ver}_ACTIVATED",
                reasoning=(
                    f"Activated policy version {ver} ({len(snapshot['categories'])} categories, "
                    f"{len(snapshot['departments'])} departments, {len(snapshot['local_rules'])} local rules, "
                    f"{len(snapshot['fields'])} fields). Re-evaluated {reeval_stats['open_cases_total']} open cases "
                    f"({reeval_stats['open_cases_changed']} updated, {reeval_stats['work_orders_created']} new work orders)."
                ),
                confidence=1.0,
                timestamp=now_str,
                model="policy-engine-v1",
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "status": "ACTIVATED",
        "version_name": ver,
        "activated_at": now_str,
        "activated_by": activated_by,
        "departments_count": len(snapshot["departments"]),
        "categories_count": len(snapshot["categories"]),
        "local_rules_count": len(snapshot["local_rules"]),
        "fields_count": len(snapshot["fields"]),
        "reevaluated_open_cases": reeval_stats["open_cases_total"],
        "open_cases_changed": reeval_stats["open_cases_changed"],
        "work_orders_created": reeval_stats["work_orders_created"],
    }


def preview_policy_impact(
    db: Session,
    *,
    version_name: str,
    policy_dir: Optional[Path] = None,
    csv_contents: Optional[Dict[str, str]] = None,
    filter_department_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Read-only dry-run validation & impact preview for a candidate policy snapshot.
    Validates rule files strictly and evaluates matching open cases with zero DB writes.
    """
    raw_files = csv_contents if csv_contents is not None else load_policy_csv_texts_from_dir(policy_dir)
    snapshot = parse_and_validate_snapshot(raw_files, version_name=version_name)

    ver = snapshot["version_name"]
    dept_filter = (filter_department_id or "").strip()
    if dept_filter.upper() == "ALL" or not dept_filter:
        dept_filter = None

    curr_dept_map = {
        d.department_id: d.department_name
        for d in db.query(Department.department_id, Department.department_name).all()
        if d.department_id
    }

    query = db.query(LiveGrievance).filter(LiveGrievance.status.notin_(list(_CLOSED_STATUSES)))
    if dept_filter:
        query = query.filter(LiveGrievance.department_id == dept_filter)
    open_tickets = query.order_by(LiveGrievance.grievance_id.asc()).all()

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    changed_cases: List[Dict[str, Any]] = []

    for t in open_tickets:
        ev_res = evaluate_case_under_policy(
            snapshot,
            category_id=t.category_id or "C029",
            taluka=t.broad_location_taluka,
            submission_date=t.submission_date or now_str,
            answers_json=t.answers_json,
            extra_sensitive=bool(t.sensitive),
            extra_identity_hiding=bool(t.identity_hiding),
            ai_confidence=t.ai_confidence,
        )

        old_dept = t.department_id
        old_dept_name = curr_dept_map.get(old_dept) or old_dept or "Unassigned"
        new_dept = ev_res["effective_department_id"]
        new_dept_name = ev_res["effective_department_name"] or new_dept
        old_due = t.sla_due_date
        new_due = ev_res["due_date_str"]
        old_sla_days = int(t.sla_days or 0)
        new_sla_days = int(ev_res["sla_days"] or 0)
        old_req_spec = t.required_fields or ""
        new_req_spec = ev_res["required_fields_spec"] or ""
        old_req_set = set(parse_required_fields(old_req_spec))

        try:
            old_missing_norm = json.loads(t.missing_invalid_fields) if t.missing_invalid_fields else []
        except Exception:
            old_missing_norm = []
        new_missing_list = ev_res["missing_or_invalid"] or []

        dept_changed = old_dept != new_dept
        due_changed = (old_due != new_due) or (old_sla_days != new_sla_days)
        gate_changed = (t.policy_gate_status or "") != (ev_res["policy_gate_status"] or "")
        fields_changed = (old_req_spec != new_req_spec) or (old_missing_norm != new_missing_list)

        new_questions = [
            {
                "field_id": item["field_id"],
                "prompt": item["prompt"],
                "status": item["status"],
                "is_new": item["field_id"] not in old_req_set,
            }
            for item in new_missing_list
            if (item["field_id"] not in old_req_set) or (item.get("status") == "invalid")
        ]

        if dept_changed or due_changed or gate_changed or fields_changed:
            changed_cases.append(
                {
                    "grievance_id": t.grievance_id,
                    "status": t.status,
                    "department_changed": dept_changed,
                    "old_department_id": old_dept,
                    "old_department_name": old_dept_name,
                    "new_department_id": new_dept,
                    "new_department_name": new_dept_name,
                    "due_date_changed": due_changed,
                    "old_sla_due_date": old_due,
                    "new_sla_due_date": new_due,
                    "old_sla_days": old_sla_days,
                    "new_sla_days": new_sla_days,
                    "old_policy_gate_status": t.policy_gate_status,
                    "new_policy_gate_status": ev_res["policy_gate_status"],
                    "new_questions": new_questions,
                    "all_pending_questions": [
                        {
                            "field_id": item["field_id"],
                            "prompt": item["prompt"],
                            "status": item["status"],
                            "is_new": item["field_id"] not in old_req_set,
                        }
                        for item in new_missing_list
                    ],
                }
            )

    return {
        "status": "PREVIEW",
        "read_only": True,
        "version_name": ver,
        "active_version": get_active_version_name(db),
        "filter_department_id": dept_filter,
        "counts": {
            "departments": len(snapshot["departments"]),
            "categories": len(snapshot["categories"]),
            "local_rules": len(snapshot["local_rules"]),
            "fields": len(snapshot["fields"]),
        },
        "open_cases_checked": len(open_tickets),
        "changed_cases_count": len(changed_cases),
        "unchanged_cases_count": len(open_tickets) - len(changed_cases),
        "changed_cases": changed_cases,
    }


def validate_resolution_evidence(
    db: Session,
    ticket: LiveGrievance,
    *,
    resolution_text: Optional[str],
    supporting_photo_url: Optional[str] = None,
) -> Optional[str]:
    """
    Enforces active policy evidence_mode ('before_after' or 'officer_note') on resolution.
    Returns stored supporting_photo_url (if any) or raises ValueError with a user-facing message.
    """
    ev_mode = (getattr(ticket, "evidence_mode", None) or "").strip().lower()
    is_protected = bool(ticket.sensitive or ticket.identity_hiding)

    stored_after: Optional[str] = None
    if supporting_photo_url and str(supporting_photo_url).strip() and not is_protected:
        from storage import store_photo_url
        stored_after = store_photo_url(
            supporting_photo_url,
            grievance_id=ticket.grievance_id,
            sensitive=False,
            strip_exif=False,
            scope="timeline",
        )

    if ev_mode == "officer_note":
        if not (resolution_text or "").strip():
            raise ValueError("Policy evidence_mode='officer_note' requires a non-empty resolution work note.")
    elif ev_mode == "before_after" and not is_protected:
        has_before = bool(ticket.photo_url and str(ticket.photo_url).strip())
        existing_after = (
            db.query(ComplaintStatusHistory.id)
            .filter(
                ComplaintStatusHistory.grievance_id == ticket.grievance_id,
                ComplaintStatusHistory.supporting_photo_url.isnot(None),
            )
            .first()
        )
        has_after = bool(stored_after or existing_after)
        if not has_before or not has_after:
            missing_parts = []
            if not has_before:
                missing_parts.append("intake before-photo")
            if not has_after:
                missing_parts.append("after-fix verification photo")
            raise ValueError(
                f"Policy evidence_mode='before_after' requires paired photos (missing: {', '.join(missing_parts)})."
            )

    return stored_after

