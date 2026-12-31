"""add escalation ladder columns and escalation_history table

Revision ID: 0006_escalation_ladder
Revises: 0005_policy_versioning
Create Date: 2026-12-30 00:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0006_escalation_ladder"
down_revision: Union[str, Sequence[str], None] = "0005_policy_versioning"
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

    if not inspector.has_table("escalation_history"):
        op.create_table(
            "escalation_history",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("grievance_id", sa.String(), nullable=False, index=True),
            sa.Column("trigger_type", sa.String(), nullable=False),
            sa.Column("trigger_key", sa.String(), nullable=False),
            sa.Column("from_level", sa.String(), nullable=False),
            sa.Column("to_level", sa.String(), nullable=False),
            sa.Column("new_owner_role", sa.String(), nullable=False),
            sa.Column("new_owner_id", sa.String(), nullable=True),
            sa.Column("new_owner_name", sa.String(), nullable=False),
            sa.Column("previous_deadline", sa.String(), nullable=True),
            sa.Column("new_deadline", sa.String(), nullable=True),
            sa.Column("escalation_hours_used", sa.Integer(), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.UniqueConstraint("grievance_id", "trigger_key", name="uq_escalation_grievance_trigger"),
        )

    _add_col_if_missing(inspector, "live_grievances", "escalation_level", sa.String(), server_default="OFFICER")
    _add_col_if_missing(inspector, "live_grievances", "escalation_owner_role", sa.String())
    _add_col_if_missing(inspector, "live_grievances", "escalation_owner_id", sa.String())
    _add_col_if_missing(inspector, "live_grievances", "escalation_owner_name", sa.String())
    _add_col_if_missing(inspector, "live_grievances", "level_due_at", sa.String())
    _add_col_if_missing(inspector, "live_grievances", "human_intervention_flagged", sa.Boolean(), nullable=False, server_default=sa.false())


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("escalation_history"):
        op.drop_table("escalation_history")
