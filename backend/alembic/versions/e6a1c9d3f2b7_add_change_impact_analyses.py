"""Add change-impact analyses (shared engine for code review and test generation).

Revision ID: e6a1c9d3f2b7
Revises: d4f8a2c6e1b3
Create Date: 2026-12-03
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e6a1c9d3f2b7"
down_revision: Union[str, Sequence[str], None] = "d4f8a2c6e1b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "change_impact_analyses",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("head_sha", sa.String(length=40), nullable=False),
        sa.Column("requested_base_sha", sa.String(length=40), nullable=True),
        sa.Column("base_sha", sa.String(length=40), nullable=True),
        sa.Column("source", sa.String(length=20), nullable=False, server_default="commit"),
        sa.Column("pull_request_number", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("stage", sa.String(length=30), nullable=True),
        sa.Column("celery_task_id", sa.String(length=255), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("celery_task_id", name="uq_change_impact_analyses_celery_task_id"),
    )
    op.create_index("ix_change_impact_analyses_id", "change_impact_analyses", ["id"])
    op.create_index("ix_change_impact_analyses_project_id", "change_impact_analyses", ["project_id"])
    op.create_index("ix_change_impact_analyses_head_sha", "change_impact_analyses", ["head_sha"])
    op.create_index("ix_change_impact_analyses_status", "change_impact_analyses", ["status"])
    op.create_index(
        "ix_change_impact_analyses_project_head",
        "change_impact_analyses",
        ["project_id", "head_sha", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_change_impact_analyses_project_head", table_name="change_impact_analyses")
    op.drop_index("ix_change_impact_analyses_status", table_name="change_impact_analyses")
    op.drop_index("ix_change_impact_analyses_head_sha", table_name="change_impact_analyses")
    op.drop_index("ix_change_impact_analyses_project_id", table_name="change_impact_analyses")
    op.drop_index("ix_change_impact_analyses_id", table_name="change_impact_analyses")
    op.drop_table("change_impact_analyses")
