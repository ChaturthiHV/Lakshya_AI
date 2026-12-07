"""Email OTPs for registration.

Revision ID: 0011_email_otps
Revises: 0010_routine_free_time_home
"""
import sqlalchemy as sa
from alembic import op

revision = "0011_email_otps"
down_revision = "0010_routine_free_time_home"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "email_otps" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "email_otps",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, index=True),
        sa.Column("purpose", sa.String(30), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("consumed", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("email_otps")
