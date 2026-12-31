from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy import Column, Integer, String, Text
from sqlalchemy.orm import Session

from database import Base
from models import User

ALLOWED_LEGAL_BASES: Dict[str, str] = {
    "VIGILANCE_INQUIRY": "Formal Vigilance / Anti-Corruption Inquiry",
    "COURT_ORDER": "Judicial / Magistrate / Court Order",
    "POLICE_FIR": "Police Investigation / FIR Verification",
    "MALICIOUS_FALSE_CLAIM_PROBE": "Verified False / Defamatory Accusation Probe",
}


class IdentityUnmaskVote(Base):
    __tablename__ = "identity_unmask_votes"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    grievance_id = Column(String, nullable=False, index=True)
    voter_id = Column(String, nullable=False, index=True)
    voter_name = Column(String, nullable=False)
    voter_role = Column(String, nullable=False)
    vote = Column(String, nullable=False)  # APPROVE | REJECT
    legal_basis = Column(String, nullable=False)
    case_reference = Column(String, nullable=False)
    justification = Column(Text, nullable=False)
    created_at = Column(String, nullable=False)


def count_eligible_quorum_voters(db: Session) -> int:
    """
    Eligible quorum = active All-Dept Supervisors (department_id is None)
    + active Senior Officers + built-in Admin (1).
    """
    sup_all_count = (
        db.query(User)
        .filter(
            User.role == "supervisor",
            User.is_active == True,  # noqa: E712
            (User.department_id.is_(None)) | (User.department_id == ""),
        )
        .count()
    )
    senior_count = (
        db.query(User)
        .filter(User.role == "senior", User.is_active == True)  # noqa: E712
        .count()
    )
    return max(2, sup_all_count + senior_count + 1)


def get_quorum_status(db: Session, grievance_id: str) -> Dict[str, Any]:
    rows = (
        db.query(IdentityUnmaskVote)
        .filter(IdentityUnmaskVote.grievance_id == grievance_id)
        .order_by(IdentityUnmaskVote.id.asc())
        .all()
    )
    eligible = count_eligible_quorum_voters(db)
    required = max(2, (eligible // 2) + 1)
    approvals = [r for r in rows if r.vote == "APPROVE"]
    rejections = [r for r in rows if r.vote == "REJECT"]
    unmasked = len(approvals) >= required
    return {
        "grievance_id": grievance_id,
        "eligible_voters": eligible,
        "required_majority": required,
        "approve_count": len(approvals),
        "reject_count": len(rejections),
        "unmasked": unmasked,
        "votes": [
            {
                "id": r.id,
                "voter_id": r.voter_id,
                "voter_name": r.voter_name,
                "voter_role": r.voter_role,
                "vote": r.vote,
                "legal_basis": r.legal_basis,
                "legal_basis_label": ALLOWED_LEGAL_BASES.get(r.legal_basis, r.legal_basis),
                "case_reference": r.case_reference,
                "justification": r.justification,
                "created_at": r.created_at,
            }
            for r in rows
        ],
    }


def is_ticket_unmasked(db: Session, grievance_id: str) -> bool:
    return bool(get_quorum_status(db, grievance_id)["unmasked"])


def is_quorum_voter(role: str, department_id: Optional[str]) -> bool:
    if role in ("admin", "senior"):
        return True
    if role == "supervisor" and not (department_id or "").strip():
        return True
    return False
