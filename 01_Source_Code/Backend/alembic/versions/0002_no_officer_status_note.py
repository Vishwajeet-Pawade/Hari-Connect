"""add no-officer status_note and alert timestamp columns

Revision ID: 0002_no_officer_status_note
Revises: 0001_initial
Create Date: 2026-12-26 19:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_no_officer_status_note"
down_revision: Union[str, Sequence[str], None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {c["name"] for c in inspector.get_columns("live_grievances")} if inspector.has_table("live_grievances") else set()
    with op.batch_alter_table("live_grievances", schema=None) as batch_op:
        if "status_note" not in existing_cols:
            batch_op.add_column(sa.Column("status_note", sa.Text(), nullable=True))
        if "last_no_officer_alert_at" not in existing_cols:
            batch_op.add_column(sa.Column("last_no_officer_alert_at", sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("live_grievances", schema=None) as batch_op:
        batch_op.drop_column("last_no_officer_alert_at")
        batch_op.drop_column("status_note")
