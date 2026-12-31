"""
E1 Policy Snapshot Batch Checker (scripts/check_policy.py)
----------------------------------------------------------
Evaluates every row (8,000 per version) in data/policy/{V2,V3,V4}/policy_cases.csv
using the exact runtime policy_engine functions:
- Zero LLM calls
- Zero database writes
- Fixed demo evaluation date: 2026-12-29
Reports per version:
- effective department, due date, human review requirement, identity protection/masking,
  missing/invalid fields, evidence mode, and escalation windows.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from policy_engine import (  # noqa: E402
    evaluate_case_under_policy,
    load_policy_csv_texts_from_dir,
    parse_and_validate_snapshot,
)

DEMO_DATE = datetime(2026, 12, 29, 23, 59, 59)


def evaluate_policy_version_cases(
    version: str,
    *,
    policy_root: Optional[Path] = None,
    demo_date: datetime = DEMO_DATE,
    limit: Optional[int] = None,
    sample_count: int = 3,
) -> Dict[str, Any]:
    root = policy_root or (REPO_ROOT / "data" / "policy")
    ver_dir = root / version
    csv_texts = load_policy_csv_texts_from_dir(ver_dir)
    snapshot = parse_and_validate_snapshot(csv_texts, version_name=version)

    cases_path = ver_dir / "policy_cases.csv"
    if not cases_path.exists():
        raise FileNotFoundError(f"Missing policy_cases.csv in {ver_dir}")

    total_rows = 0
    state_counts: Counter = Counter()
    dept_counts: Counter = Counter()
    evidence_counts: Counter = Counter()
    escalation_counts: Counter = Counter()
    review_required_count = 0
    protected_masked_count = 0
    overdue_count = 0
    missing_fields_cases = 0
    invalid_fields_cases = 0
    samples: List[Dict[str, Any]] = []

    with open(cases_path, mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader):
            if limit is not None and idx >= limit:
                break
            total_rows += 1
            state = (row.get("state") or "").strip().upper() or "NEW"
            cat_id = (row.get("category_id") or "").strip()
            taluka = (row.get("taluka") or "").strip()
            submitted_on = (row.get("submitted_on") or demo_date.strftime("%Y-%m-%d")).strip()
            answers_raw = row.get("answers_json") or "{}"

            ev = evaluate_case_under_policy(
                snapshot,
                category_id=cat_id,
                taluka=taluka,
                submission_date=submitted_on,
                answers_json=answers_raw,
                as_of=demo_date,
            )

            state_counts[state] += 1
            dept_counts[ev["effective_department_id"]] += 1
            evidence_counts[ev["evidence_mode"] or "standard"] += 1
            escalation_counts[ev["escalation_hours"]] += 1
            if ev["human_review_required"]:
                review_required_count += 1
            if ev["identity_hiding"] or ev["sensitive"]:
                protected_masked_count += 1
            if ev["is_overdue"]:
                overdue_count += 1
            if ev["missing_fields"]:
                missing_fields_cases += 1
            if ev["invalid_fields"]:
                invalid_fields_cases += 1

            if len(samples) < sample_count:
                samples.append({
                    "test_id": (row.get("test_id") or "").strip(),
                    "state": state,
                    "submitted_on": submitted_on,
                    "category_id": cat_id,
                    "taluka": "[REDACTED]" if (ev["identity_hiding"] or ev["sensitive"]) else taluka,
                    "effective_department_id": ev["effective_department_id"],
                    "sla_days": ev["sla_days"],
                    "due_date": ev["due_date_str"],
                    "human_review_required": ev["human_review_required"],
                    "identity_protected": bool(ev["identity_hiding"] or ev["sensitive"]),
                    "missing_fields": ev["missing_fields"],
                    "invalid_fields": ev["invalid_fields"],
                    "evidence_mode": ev["evidence_mode"] or "standard",
                    "escalation_hours": ev["escalation_hours"],
                    "is_overdue": ev["is_overdue"],
                })

    return {
        "version": version,
        "demo_date": demo_date.strftime("%Y-%m-%d"),
        "total_cases": total_rows,
        "states": dict(state_counts),
        "departments_used": len(dept_counts),
        "top_departments": dept_counts.most_common(5),
        "human_review_required": review_required_count,
        "identity_protected_masked": protected_masked_count,
        "overdue_as_of_demo_date": overdue_count,
        "cases_with_missing_fields": missing_fields_cases,
        "cases_with_invalid_fields": invalid_fields_cases,
        "evidence_modes": dict(evidence_counts),
        "escalation_windows": dict(escalation_counts),
        "samples": samples,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Validate and evaluate V2/V3/V4 policy_cases.csv via runtime policy logic.")
    parser.add_argument("--version", default="ALL", help="V2, V3, V4, or ALL (default: ALL)")
    parser.add_argument("--limit", type=int, default=None, help="Optional max rows per version")
    parser.add_argument("--json", action="store_true", help="Output compact JSON summary")
    args = parser.parse_args(argv)

    versions = ["V2", "V3", "V4"] if args.version.upper() == "ALL" else [args.version.upper()]
    reports = [evaluate_policy_version_cases(v, limit=args.limit) for v in versions]

    if args.json:
        print(json.dumps(reports, indent=2, ensure_ascii=False))
        return 0

    for rep in reports:
        print(
            f"[{rep['version']}] cases={rep['total_cases']} demo_date={rep['demo_date']} "
            f"states={rep['states']} review={rep['human_review_required']} "
            f"masked={rep['identity_protected_masked']} overdue={rep['overdue_as_of_demo_date']} "
            f"missing_fields={rep['cases_with_missing_fields']} invalid_fields={rep['cases_with_invalid_fields']} "
            f"evidence_modes={rep['evidence_modes']} escalation_windows={rep['escalation_windows']}"
        )
        for s in rep["samples"]:
            print(f"  sample: {s}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
