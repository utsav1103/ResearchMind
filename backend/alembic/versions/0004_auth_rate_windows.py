"""Shared authentication admission counters."""
import sqlalchemy as sa

from alembic import op

revision = '0004_auth_rate_windows'
down_revision = '0003_documents_outbox'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('auth_rate_windows', sa.Column('key', sa.String(64), primary_key=True),
                    sa.Column('window', sa.BigInteger(), primary_key=True),
                    sa.Column('count', sa.Integer(), nullable=False))
    op.create_index('ix_auth_rate_windows_window', 'auth_rate_windows', ['window'])


def downgrade() -> None:
    op.drop_table('auth_rate_windows')
