"""Add off_campus_openings.skills_text and link_verified_at.

Revision ID: 0005_opening_skills
Revises: 0004_opening_interview
"""
import sqlalchemy as sa
from alembic import op

revision = "0005_opening_skills"
down_revision = "0004_opening_interview"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("off_campus_openings")}
    if "skills_text" not in cols:
        op.add_column("off_campus_openings", sa.Column("skills_text", sa.JSON, nullable=False, server_default="[]"))
    if "link_verified_at" not in cols:
        op.add_column("off_campus_openings", sa.Column("link_verified_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("off_campus_openings", "link_verified_at")
    op.drop_column("off_campus_openings", "skills_text")
