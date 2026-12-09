
import pytest
from sqlalchemy import create_engine, event, insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Base, Document, User, Workspace
from app.db.research_schema import chunks


def test_chunk_tenant_and_page_constraints():
    engine = create_engine('sqlite://')
    @event.listens_for(engine, 'connect')
    def enable_fk(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(email='schema@example.test', password_hash='unused')
        db.add(user); db.flush()
        a, b = [Workspace(owner_id=user.id, name=x) for x in ('A', 'B')]
        db.add_all([a,b]); db.flush()
        doc = Document(workspace_id=a.id, title='Synthetic', content_hash='a'*64)
        db.add(doc); db.flush()
        aid, bid, did = a.id, b.id, doc.id
        db.commit()
        values = {'document_id': did, 'version': 1, 'ordinal': 0, 'page_start': 1,
                      'page_end': 1, 'text': 'synthetic', 'content_hash': 'b'*64}
        with pytest.raises(IntegrityError):
            db.execute(insert(chunks).values(workspace_id=bid, **values))
        db.rollback()
        db.execute(insert(chunks).values(workspace_id=aid, **values)); db.commit()
        with pytest.raises(IntegrityError):
            db.execute(insert(chunks).values(workspace_id=aid, **values))
        db.rollback()
        with pytest.raises(IntegrityError):
            db.execute(insert(chunks).values(workspace_id=aid, **(values | {'ordinal':1,'page_end':0})))


def test_schema_inventory():
    assert len(Base.metadata.tables) == 28


def test_new_metadata_bounds():
    from uuid import uuid4

    from sqlalchemy import select

    from app.db.models import OutboxEvent
    from app.db.research_schema import ingestion_jobs, papers
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(email='metadata@example.test', password_hash='unused')
        db.add(user)
        db.flush()
        workspace = Workspace(owner_id=user.id, name='Synthetic')
        db.add(workspace)
        db.flush()
        doc = Document(workspace_id=workspace.id, title='Synthetic', content_hash='a'*64)
        db.add(doc)
        db.flush()
        wid, did = workspace.id, doc.id
        db.commit()
        for invalid in [{'active_version': 0}, {'size_bytes': -1}]:
            with pytest.raises(IntegrityError), db.begin_nested():
                db.execute(Document.__table__.update().where(Document.id == did).values(**invalid))
        for invalid in [{'kind': 'delete_document', 'target_id': did}, {'kind': 'unknown', 'target_id': uuid4()}, {'kind': 'delete_workspace', 'target_id': wid, 'attempts': -1}]:
            with pytest.raises(IntegrityError), db.begin_nested():
                db.execute(insert(OutboxEvent).values(**invalid))
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(insert(ingestion_jobs).values(workspace_id=wid, document_id=did, state='invalid'))
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(insert(papers).values(title='Synthetic', authors=[], access_status='invalid'))
        db.execute(insert(papers).values(title='Synthetic', authors=[]))
        assert db.scalar(select(papers.c.access_status)) == 'unknown'
