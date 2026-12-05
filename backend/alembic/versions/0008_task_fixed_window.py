"""Tasks the student placed at an exact time on the day wheel.

Revision ID: 0008_task_fixed_window
Revises: 0007_routine_snacks
"""
import sqlalchemy as sa
from alembic import op

revision = "0008_task_fixed_window"
down_revision = "0007_routine_snacks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("task_items")}
    if "fixed" not in cols:
        op.add_column("task_items", sa.Column("fixed", sa.Boolean, nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("task_items", "fixed")
