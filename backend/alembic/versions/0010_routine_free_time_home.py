"""Daily routine: back-home time and a protected free-time block.

Revision ID: 0010_routine_free_time_home
Revises: 0009_task_source
"""
import sqlalchemy as sa
from alembic import op

revision = "0010_routine_free_time_home"
down_revision = "0009_task_source"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("daily_routine_profiles")}
    if "back_home_time" not in cols:
        op.add_column("daily_routine_profiles", sa.Column("back_home_time", sa.String(10), nullable=True))
    if "free_time_start" not in cols:
        op.add_column("daily_routine_profiles", sa.Column("free_time_start", sa.String(10), nullable=False, server_default="21:00"))
    if "free_time_mins" not in cols:
        op.add_column("daily_routine_profiles", sa.Column("free_time_mins", sa.Integer, nullable=False, server_default="30"))


def downgrade() -> None:
    op.drop_column("daily_routine_profiles", "free_time_mins")
    op.drop_column("daily_routine_profiles", "free_time_start")
    op.drop_column("daily_routine_profiles", "back_home_time")
