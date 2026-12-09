"""Add workspace-scoped saved arXiv papers."""
import sqlalchemy as sa

from alembic import op

revision = '0007_workspace_library'
down_revision = '0006_cleanup_reliability'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'workspace_papers',
        sa.Column('workspace_id', sa.Uuid(), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('identifier', sa.String(64), primary_key=True),
        sa.Column('title', sa.String(500), nullable=False),
        sa.Column('authors', sa.JSON(), nullable=False),
        sa.Column('year', sa.Integer()),
        sa.Column('doi', sa.String(255)),
    )


def downgrade() -> None:
    op.drop_table('workspace_papers')
