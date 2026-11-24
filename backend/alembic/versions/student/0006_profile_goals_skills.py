"""profile: up to three career goals and self-selected skills

Revision ID: 0006
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("student_profiles", sa.Column("career_goal_ids", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("student_profiles", sa.Column("skill_ids", sa.JSON(), nullable=False, server_default="[]"))
    # Existing students keep their single goal as a list of one.
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT user_id, career_goal_id FROM student_profiles WHERE career_goal_id IS NOT NULL")).fetchall()
    for user_id, goal in rows:
        bind.execute(
            sa.text("UPDATE student_profiles SET career_goal_ids = :ids WHERE user_id = :uid").bindparams(
                sa.bindparam("ids", type_=sa.JSON), sa.bindparam("uid", type_=sa.Uuid)
            ),
            {"ids": [goal], "uid": user_id},
        )


def downgrade() -> None:
    op.drop_column("student_profiles", "skill_ids")
    op.drop_column("student_profiles", "career_goal_ids")
