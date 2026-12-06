"""Tag tasks made by the AI planner so a re-plan can replace them without touching the student's own tasks.

Revision ID: 0009_task_source
Revises: 0008_task_fixed_window
"""
import sqlalchemy as sa
from alembic import op

revision = "0009_task_source"
down_revision = "0008_task_fixed_window"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("task_items")}
    if "source" not in cols:
        op.add_column("task_items", sa.Column("source", sa.String(10), nullable=False, server_default="manual"))


def downgrade() -> None:
    op.drop_column("task_items", "source")
