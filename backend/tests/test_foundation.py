from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from app import main
from app.main import app

client = TestClient(app)


def test_liveness():
    assert client.get('/health/live').json() == {'status': 'alive'}


def test_readiness_fails_closed(monkeypatch):
    monkeypatch.delenv('RESEARCHMIND_DATABASE_URL', raising=False)
    assert client.get('/health/ready').status_code == 503


def test_readiness_checks_initialized_database(monkeypatch):
    db = create_engine('sqlite://', poolclass=StaticPool,
                       connect_args={'check_same_thread': False})
    monkeypatch.setattr(main, 'engine', lambda: db)
    try:
        assert client.get('/health/ready').status_code == 503
        with db.begin() as connection:
            connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32))"))
            connection.execute(text("INSERT INTO alembic_version VALUES ('example')"))
        assert client.get('/health/ready').json() == {'status': 'ready'}
    finally:
        db.dispose()


def test_status_is_honest():
    data = client.get('/api/v1/status').json()
    assert data['status'] == 'incomplete' and data['phase'] == 'research'


def test_request_ids_and_headers():
    first = client.get('/health/live', headers={'X-Request-ID': 'untrusted'})
    second = client.get('/health/live')
    assert UUID(first.headers['X-Request-ID']) != UUID(second.headers['X-Request-ID'])
    assert first.headers['X-Content-Type-Options'] == 'nosniff'
    assert first.headers['Cache-Control'] == 'no-store'


def test_unknown_route():
    assert client.get('/api/v1/nonexistent').status_code == 404
