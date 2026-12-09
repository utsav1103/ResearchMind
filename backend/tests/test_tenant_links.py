"""Exercise every composite tenant foreign key with real inserts and updates."""
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, insert, update
from sqlalchemy.exc import IntegrityError

from app.db.models import Base


def exercise_links(connection):
    tables = Base.metadata.tables
    rows = []
    for _ in range(2):
        ids = {name: uuid4() for name in tables}
        uid, wid = ids['users'], ids['workspaces']
        values = {
            'users': {'email': f'{uid}@example.test', 'password_hash': 'unused', 'role': 'user', 'status': 'active'},
            'workspaces': {'owner_id': uid, 'name': 'synthetic', 'status': 'active'},
            'memberships': {'user_id': uid, 'role': 'owner'},
            'documents': {'title': 'synthetic', 'content_hash': 'a'*64, 'status': 'active'},
            'document_grants': {'document_id': ids['documents'], 'user_id': uid},
            'chunks': {'document_id': ids['documents'], 'version': 1, 'ordinal': 0, 'page_start': 1, 'page_end': 1, 'text': 'synthetic', 'content_hash': 'b'*64},
            'ingestion_jobs': {'document_id': ids['documents'], 'state': 'queued'},
            'conversations': {'user_id': uid, 'title': 'synthetic'},
            'messages': {'conversation_id': ids['conversations'], 'role': 'user', 'content': 'synthetic'},
            'citations': {'message_id': ids['messages'], 'chunk_id': ids['chunks'], 'passage': 'synthetic', 'page': 1},
            'research_jobs': {'user_id': uid, 'objective': 'synthetic', 'state': 'queued', 'budget': {}},
            'research_job_events': {'job_id': ids['research_jobs'], 'sequence': 0, 'payload': {}},
            'reports': {'job_id': ids['research_jobs'], 'title': 'synthetic'},
            'report_revisions': {'report_id': ids['reports'], 'revision': 1, 'content': 'synthetic'},
            'evidence_claims': {'message_id': ids['messages'], 'claim': 'synthetic', 'status': 'supported'},
            'claim_evidence': {'claim_id': ids['evidence_claims'], 'chunk_id': ids['chunks'], 'passage': 'synthetic'},
            'collections': {'name': 'synthetic'},
            'collection_documents': {'collection_id': ids['collections'], 'document_id': ids['documents']},
            'tags': {'name': 'synthetic'},
            'document_tags': {'tag_id': ids['tags'], 'document_id': ids['documents']},
        }
        for table in Base.metadata.sorted_tables:
            if table.name not in values:
                continue
            v = values[table.name]
            if 'id' in table.c:
                v['id'] = ids[table.name]
            if 'workspace_id' in table.c:
                v['workspace_id'] = wid
            connection.execute(insert(table).values(**v))
        rows.append(values)
    count = 0
    for table in Base.metadata.sorted_tables:
        for fk in table.foreign_key_constraints:
            if len(fk.columns) != 2 or 'workspace_id' not in fk.column_keys:
                continue
            local = next(e for e in fk.elements if e.parent.name != 'workspace_id')
            original = rows[0][table.name]
            other = rows[1][local.column.table.name][local.column.name]
            # Evidence claims support exactly one parent; exercise the alternate branch too.
            changes = {local.parent.name: other}
            if table.name == 'evidence_claims' and local.parent.name == 'report_revision_id':
                changes['message_id'] = None
                with connection.begin_nested():
                    connection.execute(update(table).where(table.c.id == original['id']).values(message_id=None, report_revision_id=rows[0]['report_revisions']['id']))
                    connection.execute(update(table).where(table.c.id == original['id']).values(message_id=original['message_id'], report_revision_id=None))
            stmt = update(table).where(*(c == original[c.name] for c in table.primary_key.columns)).values(**changes)
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(stmt)
            count += 1
    assert count == 20


def test_all_composite_tenant_links():
    engine = create_engine('sqlite://')
    @event.listens_for(engine, 'connect')
    def foreign_keys(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        exercise_links(connection)
    engine.dispose()
