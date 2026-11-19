"""academics tables

Revision ID: 0003
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = None
branch_labels = ("academics",)
depends_on = "0001"  # users must exist first


def upgrade() -> None:

    op.create_table('career_goals',
    sa.Column('goal_id', sa.String(length=60), nullable=False),
    sa.Column('name', sa.String(length=160), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('branches', sa.String(length=300), nullable=False),
    sa.Column('source_url', sa.String(length=500), nullable=False),
    sa.Column('source_name', sa.String(length=200), nullable=False),
    sa.Column('date_checked', sa.Date(), nullable=True),
    sa.PrimaryKeyConstraint('goal_id')
    )
    op.create_table('skills',
    sa.Column('skill_id', sa.String(length=60), nullable=False),
    sa.Column('name', sa.String(length=160), nullable=False),
    sa.Column('category', sa.String(length=80), nullable=False),
    sa.Column('source_url', sa.String(length=500), nullable=False),
    sa.Column('source_name', sa.String(length=200), nullable=False),
    sa.Column('date_checked', sa.Date(), nullable=True),
    sa.PrimaryKeyConstraint('skill_id')
    )
    op.create_table('subjects',
    sa.Column('subject_id', sa.String(length=60), nullable=False),
    sa.Column('code', sa.String(length=20), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('credits', sa.Integer(), nullable=False),
    sa.Column('type', sa.String(length=30), nullable=False),
    sa.Column('scheme_year', sa.Integer(), nullable=False),
    sa.Column('branch_code', sa.String(length=20), nullable=False),
    sa.Column('branch_name', sa.String(length=120), nullable=False),
    sa.Column('semester', sa.Integer(), nullable=False),
    sa.Column('source_url', sa.String(length=500), nullable=False),
    sa.Column('source_name', sa.String(length=200), nullable=False),
    sa.Column('date_checked', sa.Date(), nullable=True),
    sa.PrimaryKeyConstraint('subject_id')
    )
    op.create_index(op.f('ix_subjects_branch_code'), 'subjects', ['branch_code'], unique=False)
    op.create_index(op.f('ix_subjects_code'), 'subjects', ['code'], unique=False)
    op.create_index(op.f('ix_subjects_semester'), 'subjects', ['semester'], unique=False)
    op.create_table('attendance',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('subject_id', sa.String(length=60), nullable=False),
    sa.Column('held', sa.Integer(), nullable=False),
    sa.Column('attended', sa.Integer(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['subject_id'], ['subjects.subject_id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'subject_id')
    )
    op.create_table('career_goal_skills',
    sa.Column('goal_id', sa.String(length=60), nullable=False),
    sa.Column('skill_id', sa.String(length=60), nullable=False),
    sa.Column('target_level', sa.Integer(), nullable=False),
    sa.Column('importance', sa.String(length=16), nullable=False),
    sa.Column('source_url', sa.String(length=500), nullable=False),
    sa.Column('source_name', sa.String(length=200), nullable=False),
    sa.Column('date_checked', sa.Date(), nullable=True),
    sa.ForeignKeyConstraint(['goal_id'], ['career_goals.goal_id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['skill_id'], ['skills.skill_id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('goal_id', 'skill_id')
    )
    op.create_table('skill_prerequisites',
    sa.Column('skill_id', sa.String(length=60), nullable=False),
    sa.Column('prerequisite_id', sa.String(length=60), nullable=False),
    sa.Column('source_url', sa.String(length=500), nullable=False),
    sa.Column('source_name', sa.String(length=200), nullable=False),
    sa.Column('date_checked', sa.Date(), nullable=True),
    sa.ForeignKeyConstraint(['prerequisite_id'], ['skills.skill_id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['skill_id'], ['skills.skill_id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('skill_id', 'prerequisite_id')
    )
    op.create_table('subject_inputs',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('subject_id', sa.String(length=60), nullable=False),
    sa.Column('difficulty', sa.Integer(), nullable=True),
    sa.Column('internal_score', sa.Float(), nullable=True),
    sa.Column('assignment_score', sa.Float(), nullable=True),
    sa.Column('exam_date', sa.Date(), nullable=True),
    sa.Column('internal_date', sa.Date(), nullable=True),
    sa.Column('assignment_date', sa.Date(), nullable=True),
    sa.ForeignKeyConstraint(['subject_id'], ['subjects.subject_id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'subject_id')
    )
    op.create_table('subject_modules',
    sa.Column('subject_id', sa.String(length=60), nullable=False),
    sa.Column('module_no', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('source_url', sa.String(length=500), nullable=False),
    sa.Column('source_name', sa.String(length=200), nullable=False),
    sa.Column('date_checked', sa.Date(), nullable=True),
    sa.ForeignKeyConstraint(['subject_id'], ['subjects.subject_id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('subject_id', 'module_no')
    )
    op.create_table('subject_skills',
    sa.Column('subject_id', sa.String(length=60), nullable=False),
    sa.Column('skill_id', sa.String(length=60), nullable=False),
    sa.Column('source_url', sa.String(length=500), nullable=False),
    sa.Column('source_name', sa.String(length=200), nullable=False),
    sa.Column('date_checked', sa.Date(), nullable=True),
    sa.ForeignKeyConstraint(['skill_id'], ['skills.skill_id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['subject_id'], ['subjects.subject_id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('subject_id', 'skill_id')
    )
    


def downgrade() -> None:

    op.drop_table('subject_skills')
    op.drop_table('subject_modules')
    op.drop_table('subject_inputs')
    op.drop_table('skill_prerequisites')
    op.drop_table('career_goal_skills')
    op.drop_table('attendance')
    op.drop_index(op.f('ix_subjects_semester'), table_name='subjects')
    op.drop_index(op.f('ix_subjects_code'), table_name='subjects')
    op.drop_index(op.f('ix_subjects_branch_code'), table_name='subjects')
    op.drop_table('subjects')
    op.drop_table('skills')
    op.drop_table('career_goals')
    
