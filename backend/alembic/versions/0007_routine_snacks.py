"""Add evening snacks time to daily routine profiles.

Revision ID: 0007_routine_snacks
Revises: 0006_drive_domain_skills
"""
import sqlalchemy as sa
from alembic import op

revision = "0007_routine_snacks"
down_revision = "0006_drive_domain_skills"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("daily_routine_profiles")}
    if "snacks_time" not in cols:
        op.add_column("daily_routine_profiles", sa.Column("snacks_time", sa.String(10), nullable=False, server_default="17:30"))
    if "snacks_mins" not in cols:
        op.add_column("daily_routine_profiles", sa.Column("snacks_mins", sa.Integer, nullable=False, server_default="20"))


def downgrade() -> None:
    op.drop_column("daily_routine_profiles", "snacks_mins")
    op.drop_column("daily_routine_profiles", "snacks_time")
