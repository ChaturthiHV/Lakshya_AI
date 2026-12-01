"""Add user phone/usn and the student_roster table.

Revision ID: 0002_roster_contact
Revises: 0001_initial
"""
import sqlalchemy as sa
from alembic import op

revision = "0002_roster_contact"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("users")}
    if "phone" not in cols:
        op.add_column("users", sa.Column("phone", sa.String(20), nullable=True))
    if "usn" not in cols:
        op.add_column("users", sa.Column("usn", sa.String(20), nullable=True))
        op.create_index("ix_users_usn", "users", ["usn"])
    if "student_roster" not in insp.get_table_names():
        op.create_table(
            "student_roster",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("batch_year", sa.Integer, nullable=False),
            sa.Column("semester", sa.Integer, nullable=False, index=True),
            sa.Column("branch", sa.String(20), nullable=False, index=True),
            sa.Column("usn", sa.String(20), nullable=False, index=True),
            sa.Column("name", sa.String(150), nullable=False),
            sa.Column("phone", sa.String(20), nullable=False),
            sa.Column("email", sa.String(255), nullable=False, unique=True),
            sa.Column("registered_user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        )


def downgrade() -> None:
    op.drop_table("student_roster")
