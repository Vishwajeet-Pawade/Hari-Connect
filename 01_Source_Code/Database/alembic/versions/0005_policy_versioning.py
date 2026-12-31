"""add live policy versioning tables and columns

Revision ID: 0005_policy_versioning
Revises: 0004_user_must_change_password
Create Date: 2026-12-29 18:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0005_policy_versioning"
down_revision: Union[str, Sequence[str], None] = "0004_user_must_change_password"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _add_col_if_missing(inspector, table_name: str, col_name: str, col_type, nullable=True, server_default=None):
    if not inspector.has_table(table_name):
        return
    cols = {c["name"] for c in inspector.get_columns(table_name)}
    if col_name not in cols:
        op.add_column(table_name, sa.Column(col_name, col_type, nullable=nullable, server_default=server_default))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("policy_versions"):
        op.create_table(
            "policy_versions",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("version_name", sa.String(), nullable=False, index=True),
            sa.Column("source_path", sa.String(), nullable=True),
            sa.Column("status", sa.String(), nullable=False, server_default="ACTIVE"),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("activated_at", sa.String(), nullable=False),
            sa.Column("activated_by", sa.String(), nullable=False, server_default="ADMIN"),
            sa.Column("departments_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("categories_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("local_rules_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("fields_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("reevaluated_open_cases", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("summary_json", sa.Text(), nullable=True),
            sa.Column("error_detail", sa.Text(), nullable=True),
        )

    if not inspector.has_table("local_rules"):
        op.create_table(
            "local_rules",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("policy_version", sa.String(), nullable=False, server_default="V1", index=True),
            sa.Column("category_id", sa.String(), nullable=False, index=True),
            sa.Column("taluka", sa.String(), nullable=False, index=True),
            sa.Column("department_id", sa.String(), nullable=False),
            sa.Column("sla_days", sa.Integer(), nullable=False),
            sa.Column("require_review", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.UniqueConstraint("category_id", "taluka", name="uq_local_rule_cat_taluka"),
        )

    if not inspector.has_table("policy_fields"):
        op.create_table(
            "policy_fields",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("field_id", sa.String(), nullable=False, unique=True, index=True),
            sa.Column("prompt", sa.String(), nullable=False),
            sa.Column("field_type", sa.String(), nullable=False),
            sa.Column("constraint", sa.String(), nullable=True),
            sa.Column("policy_version", sa.String(), nullable=False, server_default="V1"),
        )

    if not inspector.has_table("case_answers"):
        op.create_table(
            "case_answers",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("grievance_id", sa.String(), nullable=False, index=True),
            sa.Column("field_id", sa.String(), nullable=False, index=True),
            sa.Column("answer_json", sa.Text(), nullable=False),
            sa.Column("is_valid", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("validation_error", sa.String(), nullable=True),
            sa.Column("policy_version", sa.String(), nullable=False, server_default="V1"),
            sa.Column("updated_at", sa.String(), nullable=False),
            sa.Column("updated_by", sa.String(), nullable=False, server_default="CITIZEN"),
            sa.UniqueConstraint("grievance_id", "field_id", name="uq_case_field_answer"),
        )

    if not inspector.has_table("work_orders"):
        op.create_table(
            "work_orders",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("work_order_id", sa.String(), nullable=False, unique=True),
            sa.Column("grievance_id", sa.String(), nullable=False, index=True),
            sa.Column("department_id", sa.String(), nullable=False, index=True),
            sa.Column("action_type", sa.String(), nullable=False, server_default="WORK_ORDER_DISPATCH"),
            sa.Column("policy_version", sa.String(), nullable=False, server_default="V1"),
            sa.Column("assignee", sa.String(), nullable=True),
            sa.Column("webhook_log_id", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(), nullable=False, server_default="DISPATCHED"),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.Column("updated_at", sa.String(), nullable=False),
            sa.UniqueConstraint("grievance_id", "department_id", "action_type", name="uq_work_order_case_dept_action"),
        )

    _add_col_if_missing(inspector, "categories", "required_fields", sa.Text())
    _add_col_if_missing(inspector, "categories", "evidence_mode", sa.String())
    _add_col_if_missing(inspector, "categories", "escalation_hours", sa.String(), server_default="24|12")
    _add_col_if_missing(inspector, "categories", "policy_version", sa.String(), server_default="V1")

    _add_col_if_missing(inspector, "live_grievances", "policy_version", sa.String(), server_default="V1")
    _add_col_if_missing(inspector, "live_grievances", "required_fields", sa.Text())
    _add_col_if_missing(inspector, "live_grievances", "answers_json", sa.Text())
    _add_col_if_missing(inspector, "live_grievances", "missing_invalid_fields", sa.Text())
    _add_col_if_missing(inspector, "live_grievances", "evidence_mode", sa.String())
    _add_col_if_missing(inspector, "live_grievances", "escalation_hours", sa.String(), server_default="24|12")
    _add_col_if_missing(inspector, "live_grievances", "local_rule_applied", sa.Boolean(), nullable=False, server_default=sa.false())


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for tbl in ("work_orders", "case_answers", "policy_fields", "local_rules", "policy_versions"):
        if inspector.has_table(tbl):
            op.drop_table(tbl)
