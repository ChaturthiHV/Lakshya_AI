"""Add subjects.priority (admin-set study priority, 1-10).

Revision ID: 0003_subject_priority
Revises: 0002_roster_contact
"""
import sqlalchemy as sa
from alembic import op

revision = "0003_subject_priority"
down_revision = "0002_roster_contact"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("subjects")}
    if "priority" not in cols:
        op.add_column("subjects", sa.Column("priority", sa.Integer, nullable=False, server_default="5"))


def downgrade() -> None:
    op.drop_column("subjects", "priority")
