"""
E7 Escalation Ladder & Preserved History Model:
- Escalation levels: OFFICER -> SUPERVISOR -> SENIOR -> HUMAN_INTERVENTION
- Unique (grievance_id, trigger_key) guarantees each trigger is processed once
- Preserves previous deadlines and overall age
"""

from sqlalchemy import Column, Integer, String, Text, UniqueConstraint
from database import Base


class EscalationHistory(Base):
    __tablename__ = "escalation_history"
    __table_args__ = (
        UniqueConstraint("grievance_id", "trigger_key", name="uq_escalation_grievance_trigger"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    grievance_id = Column(String, nullable=False, index=True)
    trigger_type = Column(String, nullable=False)  # DISPUTE | MISSED_SLA
    trigger_key = Column(String, nullable=False)   # e.g. DISPUTE_1 | MISSED_DEADLINE_OFFICER
    from_level = Column(String, nullable=False)
    to_level = Column(String, nullable=False)
    new_owner_role = Column(String, nullable=False)
    new_owner_id = Column(String, nullable=True)
    new_owner_name = Column(String, nullable=False)
    previous_deadline = Column(String, nullable=True)
    new_deadline = Column(String, nullable=True)
    escalation_hours_used = Column(Integer, nullable=True)
    reason = Column(Text, nullable=True)
    created_at = Column(String, nullable=False)
