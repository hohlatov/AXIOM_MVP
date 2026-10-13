"""Classrooms: teacher classes, members who joined by code, class assignments

Revision ID: m9b4e1c58d70
Revises: l8a3d0f47b69
Create Date: 2026-10-13

Feature C (teacher cabinet): anyone can create a class; a student joins by the class code and chooses how the
teacher sees them (display_name). The teacher sees only aggregates of members. All rows cascade with the users.
"""
from alembic import op
import sqlalchemy as sa


revision = 'm9b4e1c58d70'
down_revision = 'l8a3d0f47b69'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'classrooms',
        sa.Column('id', sa.UUID(), primary_key=True),
        sa.Column('owner_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(80), nullable=False),
        sa.Column('code', sa.String(12), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_classrooms_owner_id', 'classrooms', ['owner_id'])
    op.create_index('ix_classrooms_code', 'classrooms', ['code'], unique=True)
    op.create_table(
        'class_members',
        sa.Column('class_id', sa.UUID(), sa.ForeignKey('classrooms.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('display_name', sa.String(40), nullable=False),
        sa.Column('joined_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_class_members_user_id', 'class_members', ['user_id'])
    op.create_table(
        'class_assignments',
        sa.Column('id', sa.UUID(), primary_key=True),
        sa.Column('class_id', sa.UUID(), sa.ForeignKey('classrooms.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(120), nullable=False),
        sa.Column('kind', sa.String(24), nullable=False, server_default='oge_variant'),
        sa.Column('due_date', sa.Date(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_class_assignments_class_id', 'class_assignments', ['class_id'])


def downgrade() -> None:
    op.drop_table('class_assignments')
    op.drop_table('class_members')
    op.drop_table('classrooms')
