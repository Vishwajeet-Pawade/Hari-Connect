"""add original_sla_due_date to live_grievances

Revision ID: 0007_original_sla_due_date
Revises: 0006_escalation_ladder
Create Date: 2026-12-30 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0007_original_sla_due_date"
down_revision: Union[str, Sequence[str], None] = "0006_escalation_ladder"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("live_grievances"):
        return
    cols = {c["name"] for c in inspector.get_columns("live_grievances")}
    if "original_sla_due_date" not in cols:
        op.add_column("live_grievances", sa.Column("original_sla_due_date", sa.String(), nullable=True))
    op.execute(
        sa.text(
            "UPDATE live_grievances SET original_sla_due_date = sla_due_date "
            "WHERE original_sla_due_date IS NULL AND sla_due_date IS NOT NULL"
        )
    )


def downgrade() -> None:
    pass
