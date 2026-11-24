"""timetable and hourly slots

Revision ID: 0007
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("start_hour", sa.Integer(), nullable=True))
    op.add_column("tasks", sa.Column("end_hour", sa.Integer(), nullable=True))
    op.create_table(
        "timetable_slots",
        sa.Column("slot_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("day_of_week", sa.Integer(), nullable=False),
        sa.Column("start_hour", sa.Integer(), nullable=False),
        sa.Column("end_hour", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("subject_code", sa.String(length=30), nullable=True),
        sa.Column("slot_type", sa.String(length=30), nullable=False, server_default="class"),
        sa.Column("room", sa.String(length=60), nullable=True),
        sa.Column("specific_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("slot_id"),
    )
    op.create_index(op.f("ix_timetable_slots_user_id"), "timetable_slots", ["user_id"], unique=False)
    op.create_index(op.f("ix_timetable_slots_day_of_week"), "timetable_slots", ["day_of_week"], unique=False)
    op.create_index(op.f("ix_timetable_slots_specific_date"), "timetable_slots", ["specific_date"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_timetable_slots_specific_date"), table_name="timetable_slots")
    op.drop_index(op.f("ix_timetable_slots_day_of_week"), table_name="timetable_slots")
    op.drop_index(op.f("ix_timetable_slots_user_id"), table_name="timetable_slots")
    op.drop_table("timetable_slots")
    op.drop_column("tasks", "end_hour")
    op.drop_column("tasks", "start_hour")
