"""Add drives.domain, skills_text and other_skills_text (on-campus drive details).

Revision ID: 0006_drive_domain_skills
Revises: 0005_opening_skills
"""
import sqlalchemy as sa
from alembic import op

revision = "0006_drive_domain_skills"
down_revision = "0005_opening_skills"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("drives")}
    if "domain" not in cols:
        op.add_column("drives", sa.Column("domain", sa.String(200), nullable=False, server_default=""))
    if "skills_text" not in cols:
        op.add_column("drives", sa.Column("skills_text", sa.JSON, nullable=False, server_default="[]"))
    if "other_skills_text" not in cols:
        op.add_column("drives", sa.Column("other_skills_text", sa.JSON, nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("drives", "other_skills_text")
    op.drop_column("drives", "skills_text")
    op.drop_column("drives", "domain")
