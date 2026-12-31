from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy import Column, Integer, String, Text, text
from sqlalchemy.orm import Session

from database import Base


class SlaExtensionRequest(Base):
    __tablename__ = "sla_extension_requests"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    grievance_id = Column(String, nullable=False, index=True)
    department_id = Column(String, nullable=True, index=True)
    requested_by_id = Column(String, nullable=False)
    requested_by_name = Column(String, nullable=False)
    current_due_date = Column(String, nullable=True)
    proposed_due_date = Column(String, nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(String, nullable=False, default="PENDING", index=True)  # PENDING | APPROVED | REJECTED
    reviewed_by = Column(String, nullable=True)
    review_note = Column(Text, nullable=True)
    created_at = Column(String, nullable=False)
    reviewed_at = Column(String, nullable=True)


def parse_due_date_input(raw: Optional[str]) -> Optional[datetime]:
    val = (raw or "").strip()
    if not val:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(val, fmt)
            if fmt == "%Y-%m-%d":
                dt = dt.replace(hour=18, minute=0, second=0)
            return dt
        except ValueError:
            continue
    return None


def serialize_extension_row(row: SlaExtensionRequest, dept_name_map: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    dmap = dept_name_map or {}
    return {
        "id": row.id,
        "grievance_id": row.grievance_id,
        "department_id": row.department_id,
        "department_name": dmap.get(row.department_id or "", row.department_id),
        "requested_by_id": row.requested_by_id,
        "requested_by_name": row.requested_by_name,
        "current_due_date": row.current_due_date,
        "proposed_due_date": row.proposed_due_date,
        "reason": row.reason,
        "status": row.status,
        "reviewed_by": row.reviewed_by,
        "review_note": row.review_note,
        "created_at": row.created_at,
        "reviewed_at": row.reviewed_at,
    }
