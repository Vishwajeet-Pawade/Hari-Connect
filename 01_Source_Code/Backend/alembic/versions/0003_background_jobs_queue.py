"""add background_jobs retry queue table

Revision ID: 0003_background_jobs_queue
Revises: 0002_no_officer_status_note
Create Date: 2026-12-26 19:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_background_jobs_queue"
down_revision: Union[str, Sequence[str], None] = "0002_no_officer_status_note"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("background_jobs"):
        return

    op.create_table(
        "background_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_type", sa.String(), nullable=False),
        sa.Column("grievance_id", sa.String(), nullable=True),
        sa.Column("ref_id", sa.Integer(), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("next_retry_at", sa.String(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("background_jobs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_background_jobs_grievance_id"), ["grievance_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_background_jobs_id"), ["id"], unique=False)
        batch_op.create_index(batch_op.f("ix_background_jobs_job_type"), ["job_type"], unique=False)
        batch_op.create_index(batch_op.f("ix_background_jobs_next_retry_at"), ["next_retry_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_background_jobs_status"), ["status"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("background_jobs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_background_jobs_status"))
        batch_op.drop_index(batch_op.f("ix_background_jobs_next_retry_at"))
        batch_op.drop_index(batch_op.f("ix_background_jobs_job_type"))
        batch_op.drop_index(batch_op.f("ix_background_jobs_id"))
        batch_op.drop_index(batch_op.f("ix_background_jobs_grievance_id"))

    op.drop_table("background_jobs")
