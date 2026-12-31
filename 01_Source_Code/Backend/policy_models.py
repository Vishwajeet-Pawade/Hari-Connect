"""
E1 Live Policy Versioning, Local Rules, Field Definitions, Case Answers, and Work Orders.
"""

from sqlalchemy import Column, Integer, String, Boolean, Text, UniqueConstraint
from database import Base


class PolicyVersion(Base):
    __tablename__ = "policy_versions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    version_name = Column(String, index=True, nullable=False)
    source_path = Column(String, nullable=True)
    status = Column(String, nullable=False, default="ACTIVE")  # ACTIVE | SUPERSEDED | REJECTED
    is_active = Column(Boolean, nullable=False, default=False)
    activated_at = Column(String, nullable=False)
    activated_by = Column(String, nullable=False, default="ADMIN")
    departments_count = Column(Integer, nullable=False, default=0)
    categories_count = Column(Integer, nullable=False, default=0)
    local_rules_count = Column(Integer, nullable=False, default=0)
    fields_count = Column(Integer, nullable=False, default=0)
    reevaluated_open_cases = Column(Integer, nullable=False, default=0)
    summary_json = Column(Text, nullable=True)
    error_detail = Column(Text, nullable=True)


class PolicyLocalRule(Base):
    __tablename__ = "local_rules"
    __table_args__ = (
        UniqueConstraint("category_id", "taluka", name="uq_local_rule_cat_taluka"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    policy_version = Column(String, index=True, nullable=False, default="V1")
    category_id = Column(String, index=True, nullable=False)
    taluka = Column(String, index=True, nullable=False)
    department_id = Column(String, nullable=False)
    sla_days = Column(Integer, nullable=False)
    require_review = Column(Boolean, nullable=False, default=False)


class PolicyFieldDefinition(Base):
    __tablename__ = "policy_fields"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    field_id = Column(String, unique=True, index=True, nullable=False)
    prompt = Column(String, nullable=False)
    field_type = Column(String, nullable=False)  # text | integer | boolean | enum
    constraint = Column(String, nullable=True)
    policy_version = Column(String, nullable=False, default="V1")


class CaseFieldAnswer(Base):
    __tablename__ = "case_answers"
    __table_args__ = (
        UniqueConstraint("grievance_id", "field_id", name="uq_case_field_answer"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    grievance_id = Column(String, index=True, nullable=False)
    field_id = Column(String, index=True, nullable=False)
    answer_json = Column(Text, nullable=False)
    is_valid = Column(Boolean, nullable=False, default=True)
    validation_error = Column(String, nullable=True)
    policy_version = Column(String, nullable=False, default="V1")
    updated_at = Column(String, nullable=False)
    updated_by = Column(String, nullable=False, default="CITIZEN")


class PolicyWorkOrder(Base):
    __tablename__ = "work_orders"
    __table_args__ = (
        UniqueConstraint("grievance_id", "department_id", "action_type", name="uq_work_order_case_dept_action"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    work_order_id = Column(String, unique=True, nullable=False)
    grievance_id = Column(String, index=True, nullable=False)
    department_id = Column(String, index=True, nullable=False)
    action_type = Column(String, nullable=False, default="WORK_ORDER_DISPATCH")
    policy_version = Column(String, nullable=False, default="V1")
    assignee = Column(String, nullable=True)
    webhook_log_id = Column(Integer, nullable=True)
    status = Column(String, nullable=False, default="DISPATCHED")
    created_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)
