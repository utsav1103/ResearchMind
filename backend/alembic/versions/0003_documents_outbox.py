"""Tenant-bound document grants and durable deletion intent."""
import sqlalchemy as sa

from alembic import op

revision = '0003_documents_outbox'
down_revision = '0002_session_profile'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('documents', sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('workspace_id', sa.Uuid(), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(500), nullable=False), sa.Column('content_hash', sa.String(64), nullable=False),
        sa.Column('status', sa.String(16), nullable=False), sa.UniqueConstraint('workspace_id', 'id'),
        sa.UniqueConstraint('workspace_id', 'content_hash'), sa.CheckConstraint("status in ('active','deleting')", name='ck_document_status'))
    op.create_index('ix_documents_workspace_id', 'documents', ['workspace_id'])
    op.create_table('document_grants', sa.Column('workspace_id', sa.Uuid(), primary_key=True),
        sa.Column('document_id', sa.Uuid(), primary_key=True), sa.Column('user_id', sa.Uuid(), primary_key=True),
        sa.ForeignKeyConstraint(['workspace_id', 'document_id'], ['documents.workspace_id', 'documents.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id', 'user_id'], ['memberships.workspace_id', 'memberships.user_id'], ondelete='CASCADE'))
    op.create_table('outbox_events', sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('kind', sa.String(64), nullable=False), sa.Column('target_id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('kind', 'target_id'))


def downgrade() -> None:
    for table in ('outbox_events', 'document_grants', 'documents'):
        op.drop_table(table)
