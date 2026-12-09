"""Roster scheme (VTU 2022 / Autonomous 2025); drop language and package preferences from profiles.

Revision ID: 0012_scheme_roster_drop_prefs
Revises: 0011_email_otps
"""
import sqlalchemy as sa
from alembic import op

revision = "0012_scheme_roster_drop_prefs"
down_revision = "0011_email_otps"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "student_roster" in insp.get_table_names():
        if "scheme_id" not in {c["name"] for c in insp.get_columns("student_roster")}:
            with op.batch_alter_table("student_roster") as b:
                b.add_column(sa.Column("scheme_id", sa.Integer, sa.ForeignKey("schemes.id"), nullable=True))
    if "student_profiles" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("student_profiles")}
        gone = [c for c in ("preferred_language", "keep_tech_terms_english", "target_package_lpa") if c in cols]
        if gone:
            with op.batch_alter_table("student_profiles") as b:
                for c in gone:
                    b.drop_column(c)


def downgrade() -> None:
    with op.batch_alter_table("student_profiles") as b:
        b.add_column(sa.Column("preferred_language", sa.String(40), nullable=False, server_default="English"))
        b.add_column(sa.Column("keep_tech_terms_english", sa.Boolean, nullable=False, server_default=sa.true()))
        b.add_column(sa.Column("target_package_lpa", sa.Float, nullable=True))
    with op.batch_alter_table("student_roster") as b:
        b.drop_column("scheme_id")
