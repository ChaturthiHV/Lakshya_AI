"""learning tables

Revision ID: 0004
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = None
branch_labels = ("learning",)
depends_on = "0001"  # users must exist first


def upgrade() -> None:

    op.create_table('courses',
    sa.Column('course_id', sa.String(length=60), nullable=False),
    sa.Column('skill_id', sa.String(length=60), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('provider', sa.String(length=160), nullable=False),
    sa.Column('url', sa.String(length=500), nullable=False),
    sa.Column('duration_hours', sa.Float(), nullable=True),
    sa.Column('cost', sa.String(length=60), nullable=False),
    sa.Column('level', sa.String(length=20), nullable=False),
    sa.Column('language', sa.String(length=40), nullable=False),
    sa.Column('source_url', sa.String(length=500), nullable=False),
    sa.Column('source_name', sa.String(length=200), nullable=False),
    sa.Column('date_checked', sa.Date(), nullable=True),
    sa.PrimaryKeyConstraint('course_id')
    )
    op.create_index(op.f('ix_courses_skill_id'), 'courses', ['skill_id'], unique=False)
    op.create_table('link_check_log',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('url', sa.String(length=500), nullable=False),
    sa.Column('checked_on', sa.Date(), nullable=False),
    sa.Column('status_code', sa.Integer(), nullable=True),
    sa.Column('note', sa.String(length=300), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_link_check_log_url'), 'link_check_log', ['url'], unique=False)
    op.create_table('links',
    sa.Column('link_id', sa.String(length=60), nullable=False),
    sa.Column('subject_code', sa.String(length=20), nullable=False),
    sa.Column('module_no', sa.Integer(), nullable=True),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('url', sa.String(length=500), nullable=False),
    sa.Column('link_type', sa.String(length=30), nullable=False),
    sa.Column('provider_or_channel', sa.String(length=160), nullable=False),
    sa.Column('level', sa.String(length=20), nullable=False),
    sa.Column('language', sa.String(length=40), nullable=False),
    sa.Column('duration_min', sa.Integer(), nullable=True),
    sa.Column('source_url', sa.String(length=500), nullable=False),
    sa.Column('source_name', sa.String(length=200), nullable=False),
    sa.Column('date_checked', sa.Date(), nullable=True),
    sa.PrimaryKeyConstraint('link_id')
    )
    op.create_index(op.f('ix_links_subject_code'), 'links', ['subject_code'], unique=False)
    op.create_table('projects',
    sa.Column('project_id', sa.String(length=60), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('project_type', sa.String(length=10), nullable=False),
    sa.Column('difficulty_level', sa.String(length=20), nullable=False),
    sa.Column('min_semester', sa.Integer(), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('repo_url', sa.String(length=500), nullable=False),
    sa.Column('licence', sa.String(length=80), nullable=False),
    sa.Column('source_url', sa.String(length=500), nullable=False),
    sa.Column('source_name', sa.String(length=200), nullable=False),
    sa.Column('date_checked', sa.Date(), nullable=True),
    sa.PrimaryKeyConstraint('project_id')
    )
    op.create_table('vtu_links',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('url', sa.String(length=500), nullable=False),
    sa.Column('resource_type', sa.String(length=60), nullable=False),
    sa.Column('source_url', sa.String(length=500), nullable=False),
    sa.Column('source_name', sa.String(length=200), nullable=False),
    sa.Column('date_checked', sa.Date(), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('url')
    )
    op.create_table('copilot_messages',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('role', sa.String(length=12), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_copilot_messages_user_id'), 'copilot_messages', ['user_id'], unique=False)
    op.create_table('project_skills',
    sa.Column('project_id', sa.String(length=60), nullable=False),
    sa.Column('skill_id', sa.String(length=60), nullable=False),
    sa.Column('source_url', sa.String(length=500), nullable=False),
    sa.Column('source_name', sa.String(length=200), nullable=False),
    sa.Column('date_checked', sa.Date(), nullable=True),
    sa.ForeignKeyConstraint(['project_id'], ['projects.project_id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('project_id', 'skill_id')
    )
    


def downgrade() -> None:

    op.drop_table('project_skills')
    op.drop_index(op.f('ix_copilot_messages_user_id'), table_name='copilot_messages')
    op.drop_table('copilot_messages')
    op.drop_table('vtu_links')
    op.drop_table('projects')
    op.drop_index(op.f('ix_links_subject_code'), table_name='links')
    op.drop_table('links')
    op.drop_index(op.f('ix_link_check_log_url'), table_name='link_check_log')
    op.drop_table('link_check_log')
    op.drop_index(op.f('ix_courses_skill_id'), table_name='courses')
    op.drop_table('courses')
    
