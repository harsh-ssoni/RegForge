"""Add test generation runs (differential tests run in the Podman sandbox).

Revision ID: f2b8d4e7a1c5
Revises: e6a1c9d3f2b7
Create Date: 2026-12-03
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2b8d4e7a1c5"
down_revision: Union[str, Sequence[str], None] = "e6a1c9d3f2b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "test_generation_runs",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "impact_analysis_id", sa.Integer(),
            sa.ForeignKey("change_impact_analyses.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("head_sha", sa.String(length=40), nullable=False),
        sa.Column("base_sha", sa.String(length=40), nullable=True),
        sa.Column("target_ids", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(length=30), nullable=True),
        sa.Column("progress", sa.JSON(), nullable=True),
        sa.Column("celery_task_id", sa.String(length=255), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("celery_task_id", name="uq_test_generation_runs_celery_task_id"),
    )
    op.create_index("ix_test_generation_runs_id", "test_generation_runs", ["id"])
    op.create_index("ix_test_generation_runs_project_id", "test_generation_runs", ["project_id"])
    op.create_index("ix_test_generation_runs_impact_analysis_id", "test_generation_runs", ["impact_analysis_id"])
    op.create_index("ix_test_generation_runs_status", "test_generation_runs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_test_generation_runs_status", table_name="test_generation_runs")
    op.drop_index("ix_test_generation_runs_impact_analysis_id", table_name="test_generation_runs")
    op.drop_index("ix_test_generation_runs_project_id", table_name="test_generation_runs")
    op.drop_index("ix_test_generation_runs_id", table_name="test_generation_runs")
    op.drop_table("test_generation_runs")
