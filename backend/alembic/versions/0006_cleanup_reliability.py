"""Persist deletion retries and add schema metadata and bounds."""
import sqlalchemy as sa

from alembic import op

revision = '0006_cleanup_reliability'
down_revision = '0005_research_schema'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('papers', sa.Column('access_status', sa.String(24), nullable=False, server_default='unknown'))
    op.add_column('papers', sa.Column('open_access_url', sa.String(2048)))
    op.create_check_constraint('ck_paper_access', 'papers', "access_status IN ('unknown','metadata_only','open_access','restricted')")
    op.add_column('chunks', sa.Column('parser_version', sa.String(120)))
    op.add_column('chunks', sa.Column('embedding_version', sa.String(120)))
    op.add_column('documents', sa.Column('size_bytes', sa.BigInteger()))
    op.add_column('documents', sa.Column('parser_version', sa.String(120)))
    op.add_column('documents', sa.Column('embedding_version', sa.String(120)))
    op.create_check_constraint('ck_document_version', 'documents', 'active_version > 0')
    op.create_check_constraint('ck_document_size', 'documents', 'size_bytes IS NULL OR size_bytes > 0')
    op.add_column('outbox_events', sa.Column('workspace_id', sa.Uuid()))
    op.create_check_constraint('ck_outbox_kind', 'outbox_events', "kind IN ('delete_workspace','delete_account','delete_document')")
    op.create_check_constraint('ck_outbox_scope', 'outbox_events', "(kind = 'delete_document' AND workspace_id IS NOT NULL) OR (kind <> 'delete_document' AND workspace_id IS NULL)")
    op.add_column('outbox_events', sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('outbox_events', sa.Column('next_attempt_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.add_column('outbox_events', sa.Column('state', sa.String(16), nullable=False, server_default='pending'))
    op.add_column('outbox_events', sa.Column('last_error', sa.String(64)))
    op.create_check_constraint('ck_outbox_attempts', 'outbox_events', 'attempts >= 0')
    op.create_check_constraint('ck_outbox_state', 'outbox_events', "state IN ('pending','dead')")
    op.create_index('ix_outbox_due', 'outbox_events', ['state', 'next_attempt_at', 'created_at', 'id'])
    op.create_check_constraint('ck_auth_rate_count', 'auth_rate_windows', 'count BETWEEN 1 AND 10')
    op.create_check_constraint('ck_ingestion_state', 'ingestion_jobs', "state IN ('queued','running','retrying','succeeded','failed','cancelled')")
    op.add_column('research_jobs', sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('research_jobs', sa.Column('progress', sa.Integer(), nullable=False, server_default='0'))
    op.create_check_constraint('ck_research_attempts', 'research_jobs', 'attempts >= 0')
    op.create_check_constraint('ck_research_progress', 'research_jobs', 'progress BETWEEN 0 AND 100')
    op.create_check_constraint('ck_research_state', 'research_jobs', "state IN ('queued','running','retrying','awaiting_approval','succeeded','failed','cancelled')")


def downgrade() -> None:
    op.drop_constraint('ck_paper_access', 'papers', type_='check')
    op.drop_column('papers', 'open_access_url')
    op.drop_column('papers', 'access_status')
    op.drop_column('chunks', 'embedding_version')
    op.drop_column('chunks', 'parser_version')
    for table, names in [('research_jobs', ['ck_research_state','ck_research_progress','ck_research_attempts']), ('ingestion_jobs',['ck_ingestion_state']), ('auth_rate_windows',['ck_auth_rate_count']), ('outbox_events',['ck_outbox_state','ck_outbox_attempts','ck_outbox_scope','ck_outbox_kind']), ('documents',['ck_document_size','ck_document_version'])]:
        for name in names:
            op.drop_constraint(name, table, type_='check')
    op.drop_index('ix_outbox_due', table_name='outbox_events')
    for table, columns in [('research_jobs',['progress','attempts']), ('outbox_events',['last_error','state','next_attempt_at','attempts','workspace_id']), ('documents',['embedding_version','parser_version','size_bytes'])]:
        for column in columns:
            op.drop_column(table, column)
