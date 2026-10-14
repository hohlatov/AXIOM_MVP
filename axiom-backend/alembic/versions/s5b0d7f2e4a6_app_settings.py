"""Admin panel step 5: settings changed from the admin panel (AI flags and limits)

Revision ID: s5b0d7f2e4a6
Revises: r4a9c6e1d3f5
Create Date: 2026-10-14

docs/architecture/admin-panel.md §6.7: the team switches AI features and daily limits without SSH. A row overrides the
.env value; deleting it returns the .env default.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 's5b0d7f2e4a6'
down_revision = 'r4a9c6e1d3f5'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'app_settings',
        sa.Column('key', sa.String(length=64), primary_key=True),
        sa.Column('value', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('app_settings')
