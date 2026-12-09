import os

from sqlalchemy import create_engine, pool
from sqlalchemy.engine import make_url

from alembic import context
from app.db.models import Base

url = make_url(os.environ['RESEARCHMIND_DATABASE_URL'])
if url.get_backend_name() != 'postgresql':
    raise ValueError('PostgreSQL is required for migrations')

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
