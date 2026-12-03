"""Add off_campus_openings.interview_date.

Revision ID: 0004_opening_interview
Revises: 0003_subject_priority
"""
import sqlalchemy as sa
from alembic import op

revision = "0004_opening_interview"
down_revision = "0003_subject_priority"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("off_campus_openings")}
    if "interview_date" not in cols:
        op.add_column("off_campus_openings", sa.Column("interview_date", sa.String(20), nullable=True))


def downgrade() -> None:
    op.drop_column("off_campus_openings", "interview_date")
