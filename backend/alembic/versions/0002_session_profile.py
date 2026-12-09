"""Profile and absolute session deadline; existing sessions cannot extend their original expiry."""
import sqlalchemy as sa

from alembic import op

revision = '0002_session_profile'
down_revision = '0001_identity'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('display_name', sa.String(120), nullable=True))
    op.add_column('sessions', sa.Column('absolute_expires_at', sa.DateTime(timezone=True), nullable=True))
    op.execute('UPDATE sessions SET absolute_expires_at = expires_at')
    op.alter_column('sessions', 'absolute_expires_at', nullable=False)


def downgrade() -> None:
    op.drop_column('sessions', 'absolute_expires_at')
    op.drop_column('users', 'display_name')
