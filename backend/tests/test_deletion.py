from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.db.models import Base, Document, OutboxEvent, User, Workspace
from app.services.deletion import process_account, process_workspace
from app.services.storage import LocalStorage


def test_cleanup_retry_and_account_order(tmp_path):
    engine = create_engine('sqlite://')
    @event.listens_for(engine, 'connect')
    def foreign_keys(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine)
    storage = LocalStorage(tmp_path)
    with Session(engine, expire_on_commit=False) as db:
        user = User(email='synthetic@example.test', password_hash='unused', status='disabled')
        db.add(user)
        db.flush()
        workspace = Workspace(owner_id=user.id, name='Synthetic', status='deleting')
        db.add(workspace)
        db.flush()
        doc = Document(workspace_id=workspace.id, title='Synthetic', content_hash='a'*64)
        db.add(doc)
        db.flush()
        uid, wid, did = user.id, workspace.id, doc.id
        db.add_all([OutboxEvent(kind='delete_workspace', target_id=wid), OutboxEvent(kind='delete_account', target_id=uid)])
        db.commit()
        path = storage.put(wid, did, BytesIO(b'synthetic'))
        assert not process_account(db, uid)
        def fail(_):
            raise RuntimeError('derived store unavailable')
        with pytest.raises(RuntimeError):
            process_workspace(db, wid, storage, fail)
        db.rollback()
        assert path.exists()
        assert process_workspace(db, wid, storage, lambda _: None)
        db.commit()
        db.expire_all()
        assert not path.exists() and db.get(Document, did) is None
        assert not process_workspace(db, wid, storage, lambda _: None)
        assert process_account(db, uid)
        db.commit()
        assert db.get(User, uid) is None


def test_cleanup_batch_retries(tmp_path):
    from sqlalchemy.orm import sessionmaker

    from app.workers.cleanup import cleanup_batch

    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    with factory.begin() as db:
        user = User(email='worker@example.test', password_hash='unused')
        db.add(user)
        db.flush()
        workspace = Workspace(owner_id=user.id, name='Synthetic', status='deleting')
        db.add(workspace)
        db.flush()
        db.add(OutboxEvent(kind='delete_workspace', target_id=workspace.id))
    def fail(_):
        raise RuntimeError('temporary failure')
    storage = LocalStorage(tmp_path)
    now = datetime.now(UTC) + timedelta(seconds=1)
    assert cleanup_batch(factory, storage, fail, clock=lambda: now)['failed'] == 1
    assert cleanup_batch(factory, storage, lambda _: None, clock=lambda: now)['completed'] == 0
    assert cleanup_batch(factory, storage, lambda _: None, clock=lambda: now + timedelta(seconds=31))['completed'] == 1
    assert cleanup_batch(factory, storage, lambda _: None)['completed'] == 0


def test_backoff_fairness_and_dead_letter(tmp_path):
    from sqlalchemy import select
    from sqlalchemy.orm import sessionmaker

    from app.workers.cleanup import MAX_ATTEMPTS, cleanup_batch

    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    now = datetime.now(UTC)
    with factory.begin() as db:
        user = User(email='fair@example.test', password_hash='unused')
        db.add(user)
        db.flush()
        first, second = [Workspace(owner_id=user.id, name=name, status='deleting') for name in ('A','B')]
        db.add_all([first, second])
        db.flush()
        bad, good = first.id, second.id
        db.add_all([OutboxEvent(kind='delete_workspace', target_id=bad, next_attempt_at=now-timedelta(seconds=2)),
                    OutboxEvent(kind='delete_workspace', target_id=good, next_attempt_at=now-timedelta(seconds=1))])
    storage = LocalStorage(tmp_path)
    orphan = storage.put(good, uuid4(), BytesIO(b'orphan'))
    def purge(target):
        if target == bad:
            raise RuntimeError('private information')
    assert cleanup_batch(factory, storage, purge, limit=1, clock=lambda: now)['failed'] == 1
    assert cleanup_batch(factory, storage, purge, limit=1, clock=lambda: now)['completed'] == 1
    assert not orphan.exists()
    with factory() as db:
        row = db.scalar(select(OutboxEvent))
        assert row.attempts == 1 and row.last_error == 'cleanup_failed'
    for _ in range(MAX_ATTEMPTS - 1):
        now += timedelta(hours=2)
        counts = cleanup_batch(factory, storage, purge, clock=lambda now=now: now)
        assert counts['failed'] == 1
    with factory() as db:
        row = db.scalar(select(OutboxEvent))
        assert row.state == 'dead' and row.attempts == MAX_ATTEMPTS
        assert db.get(Workspace, bad).status == 'deleting'
    assert cleanup_batch(factory, storage, purge, clock=lambda: now + timedelta(days=1))['failed'] == 0
    from app.workers.cleanup import requeue_dead
    with factory.begin() as db:
        row = db.scalar(select(OutboxEvent))
        assert requeue_dead(db, row.id, now=now)
        assert row.state == 'pending' and row.attempts == 0 and row.last_error is None
    assert cleanup_batch(factory, storage, lambda _: None, clock=lambda: now)['completed'] == 1


def test_document_cleanup_preserves_other_blobs(tmp_path):
    from sqlalchemy.orm import sessionmaker

    from app.workers.cleanup import cleanup_batch
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    with factory.begin() as db:
        user = User(email='document@example.test', password_hash='unused')
        db.add(user); db.flush()
        workspace = Workspace(owner_id=user.id, name='Synthetic')
        db.add(workspace); db.flush()
        docs = [Document(workspace_id=workspace.id, title='Synthetic', content_hash=x*64, status=status)
                for x, status in [('a','deleting'),('b','active')]]
        db.add_all(docs); db.flush()
        wid, target, keep = workspace.id, docs[0].id, docs[1].id
        db.add(OutboxEvent(kind='delete_document', workspace_id=wid, target_id=target))
    storage = LocalStorage(tmp_path)
    first = storage.put(wid, target, BytesIO(b'delete'))
    second = storage.put(wid, keep, BytesIO(b'keep'))
    assert cleanup_batch(factory, storage, lambda _: None)['completed'] == 0
    calls = []
    assert cleanup_batch(factory, storage, lambda _: None, purge_document=lambda w,d: calls.append((w,d)))['completed'] == 1
    assert calls == [(wid,target)] and not first.exists() and second.exists()
    with factory() as db:
        assert db.get(Document, target) is None and db.get(Document, keep) is not None
