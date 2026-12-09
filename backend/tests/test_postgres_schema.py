"""Opt-in integration checks against a disposable migrated PostgreSQL database."""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event
from uuid import uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import sessionmaker

from app.db.models import Base, OutboxEvent, User, Workspace
from app.services.storage import LocalStorage
from app.workers.cleanup import cleanup_batch


@pytest.fixture
def pg_engine():
    url = os.getenv('RESEARCHMIND_TEST_POSTGRES_URL')
    if not url:
        pytest.skip('Set RESEARCHMIND_TEST_POSTGRES_URL to a migrated disposable test database')
    from sqlalchemy.engine import make_url
    assert (make_url(url).database or '').startswith('researchmind_test'), 'Use a dedicated researchmind_test database'
    engine = create_engine(url)
    assert engine.dialect.name == 'postgresql'
    try:
        yield engine
    finally:
        engine.dispose()


def test_live_postgres_schema(pg_engine):
    with pg_engine.connect() as connection:
        assert connection.execute(text('SELECT version_num FROM alembic_version')).scalar_one() == '0006_cleanup_reliability'
        inspector = inspect(connection)
        assert set(Base.metadata.tables) == set(inspector.get_table_names()) - {'alembic_version'}
        context = MigrationContext.configure(connection, opts={'compare_type': True, 'compare_server_default': True})
        assert compare_metadata(context, Base.metadata) == []
        # Alembic autogenerate does not reliably compare CHECK constraints.
        from sqlalchemy import CheckConstraint
        for table in Base.metadata.tables.values():
            expected = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
            assert expected == {c['name'] for c in inspector.get_check_constraints(table.name)}


def test_live_concurrent_cleanup(pg_engine, tmp_path):
    factory = sessionmaker(pg_engine)
    with factory.begin() as db:
        # The acceptance database must be dedicated; no real jobs may be polled.
        assert db.scalar(select(OutboxEvent.id).limit(1)) is None
        user = User(email=f'{uuid4()}@example.test', password_hash='unused', status='disabled')
        db.add(user)
        db.flush()
        workspaces = [Workspace(owner_id=user.id, name='Synthetic', status='deleting') for _ in range(2)]
        db.add_all(workspaces)
        db.flush()
        uid, first, second = user.id, workspaces[0].id, workspaces[1].id
        now = datetime.now(UTC)
        db.add_all([OutboxEvent(kind='delete_workspace', target_id=first, next_attempt_at=now-timedelta(seconds=2)),
                    OutboxEvent(kind='delete_workspace', target_id=second, next_attempt_at=now-timedelta(seconds=1))])
    entered, release = Event(), Event()
    storage = LocalStorage(tmp_path)
    def slow(target):
        assert target == first
        entered.set()
        assert release.wait(10)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            task = pool.submit(cleanup_batch, factory, storage, slow, 1)
            try:
                assert entered.wait(10)
                calls = []
                assert pool.submit(cleanup_batch, factory, storage, calls.append, 1).result(timeout=10)['completed'] == 1
                assert calls == [second]
            finally:
                release.set()
            assert task.result(timeout=10)['completed'] == 1
        with factory() as db:
            assert db.get(Workspace, first) is None and db.get(Workspace, second) is None
    finally:
        with factory.begin() as db:
            for wid in (first, second):
                intent = db.scalar(select(OutboxEvent).where(OutboxEvent.target_id == wid))
                if intent:
                    db.delete(intent)
                workspace = db.get(Workspace, wid)
                if workspace:
                    db.delete(workspace)
            db.flush()
            user = db.get(User, uid)
            if user:
                db.delete(user)


def test_live_cross_tenant_links(pg_engine):
    from test_tenant_links import exercise_links
    with pg_engine.connect() as connection:
        transaction = connection.begin()
        try:
            exercise_links(connection)
        finally:
            transaction.rollback()


def test_live_shared_rate_limit(pg_engine, monkeypatch):
    from hashlib import sha256
    from time import time

    from fastapi import HTTPException, Request
    from sqlalchemy import delete
    from sqlalchemy.orm import Session

    from app.db.models import AuthRateWindow
    from app.security import shared_limits
    host = str(uuid4())
    key = sha256(f'login:{host}'.encode()).hexdigest()
    fixed = time()
    monkeypatch.setattr(shared_limits, 'time', lambda: fixed)
    def attempt(_):
        request = Request({'type': 'http', 'client': (host, 12345), 'headers': []})
        with Session(pg_engine) as db:
            try:
                shared_limits.admit_shared(db, request, 'login')
                return 200
            except HTTPException as exc:
                return exc.status_code
    try:
        with ThreadPoolExecutor(max_workers=5) as pool:
            outcomes = list(pool.map(attempt, range(15)))
        assert outcomes.count(200) == 10 and outcomes.count(429) == 5
        with Session(pg_engine) as db:
            assert db.get(AuthRateWindow, (key, int(fixed)//60)).count == 10
    finally:
        with pg_engine.begin() as connection:
            connection.execute(delete(AuthRateWindow).where(AuthRateWindow.key == key))


def test_live_login_cannot_issue_after_disable(pg_engine, monkeypatch):
    from fastapi import HTTPException, Request, Response
    from sqlalchemy.orm import Session

    from app.db.models import Session as LoginSession
    from app.security import routes
    from app.security.credentials import hash_password
    password = 'synthetic-test-password'
    factory = sessionmaker(pg_engine)
    with factory.begin() as db:
        user = User(email=f'{uuid4()}@example.test', password_hash=hash_password(password))
        db.add(user); db.flush()
        uid, email = user.id, user.email
    verified, release = Event(), Event()
    original = routes.verify_password
    def pause(password, encoded):
        valid = original(password, encoded)
        verified.set()
        assert release.wait(10)
        return valid
    monkeypatch.setattr(routes, 'verify_password', pause)
    # Shared throttling is independently tested above; isolate the issuance race.
    monkeypatch.setattr(routes, 'admit_shared', lambda *args: None)
    def login():
        with Session(pg_engine) as db:
            request = Request({'type':'http','headers':[]})
            with pytest.raises(HTTPException) as exc:
                routes.login(routes.Credentials(email=email, password=password), db, Response(), request)
            assert exc.value.status_code == 401
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            task = pool.submit(login)
            try:
                assert verified.wait(10)
                with factory.begin() as db:
                    db.get(User, uid).status = 'disabled'
            finally:
                release.set()
            task.result(timeout=10)
        with factory() as db:
            assert db.scalar(select(LoginSession.id).where(LoginSession.user_id == uid)) is None
    finally:
        with factory.begin() as db:
            user = db.get(User, uid)
            if user:
                db.delete(user)
