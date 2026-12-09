"""Compare explicit upgrade declarations to application metadata without a live DB.

The recorder checks schema declarations, not SQL execution or data migration effects.
"""
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.dialects import postgresql

from alembic import op
from app.db.connection import database_url
from app.db.models import Base


@pytest.mark.parametrize('scheme', ['postgresql', 'postgresql+psycopg'])
def test_database_url_uses_psycopg_and_preserves_options(monkeypatch, scheme):
    monkeypatch.setenv(
        'RESEARCHMIND_DATABASE_URL',
        f'{scheme}://user:sample%40password@db.example.test/researchmind?sslmode=require&channel_binding=require',
    )
    url = database_url()
    assert url.drivername == 'postgresql+psycopg'
    assert url.password == 'sample@password'
    assert url.database == 'researchmind'
    assert dict(url.query) == {'sslmode': 'require', 'channel_binding': 'require'}


def signature(table):
    dialect = postgresql.dialect()
    def default(column):
        value = column.server_default
        if value is None:
            return None
        return str(sa.schema.CreateColumn(column).compile(dialect=dialect)).split(' DEFAULT ', 1)[1].split(' NOT NULL')[0]
    columns = {c.name: (str(c.type.compile(dialect=dialect)), c.nullable, default(c)) for c in table.columns}
    constraints = set()
    for c in table.constraints:
        if isinstance(c, sa.ForeignKeyConstraint):
            constraints.add(('fk', tuple(c.column_keys), tuple(e.target_fullname for e in c.elements), c.ondelete))
        elif isinstance(c, sa.CheckConstraint):
            constraints.add(('check', c.name, str(c.sqltext)))
        elif isinstance(c, sa.UniqueConstraint):
            constraints.add(('unique', tuple(c.columns.keys())))
        elif isinstance(c, sa.PrimaryKeyConstraint):
            constraints.add(('pk', tuple(c.columns.keys())))
    indexes = {(i.name, tuple(i.columns.keys()), bool(i.unique)) for i in table.indexes}
    return columns, constraints, indexes


def test_explicit_migration_metadata_contract(monkeypatch):
    metadata = sa.MetaData()
    def create_table(name, *items):
        return sa.Table(name, metadata, *items)
    def add_column(table, column):
        metadata.tables[table].append_column(column)
    def alter_column(table, column, *, nullable):
        metadata.tables[table].c[column].nullable = nullable
    def create_index(name, table, columns):
        sa.Index(name, *(metadata.tables[table].c[c] for c in columns))
    def create_fk(name, source, target, columns, remote, **kwargs):
        metadata.tables[source].append_constraint(sa.ForeignKeyConstraint(columns, [f'{target}.{c}' for c in remote], name=name, **kwargs))
    def check(name, table, expression):
        metadata.tables[table].append_constraint(sa.CheckConstraint(expression, name=name))
    for name, function in [('create_table', create_table), ('add_column', add_column), ('alter_column', alter_column), ('create_index', create_index), ('create_foreign_key', create_fk), ('create_check_constraint', check), ('execute', lambda statement: None)]:
        monkeypatch.setattr(op, name, function)
    config = Config()
    config.set_main_option('script_location', str(Path(__file__).resolve().parents[1] / 'alembic'))
    scripts = ScriptDirectory.from_config(config)
    for revision in reversed(list(scripts.walk_revisions())):
        revision.module.upgrade()
    assert set(metadata.tables) == set(Base.metadata.tables)
    for name, table in metadata.tables.items():
        assert signature(table) == signature(Base.metadata.tables[name]), name
