from unittest.mock import MagicMock
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.pool import StaticPool

from app import main
from app.main import app

client = TestClient(app)


def test_health_missing_configuration(monkeypatch):
    monkeypatch.delenv('RESEARCHMIND_DATABASE_URL', raising=False)
    main.engine.cache_clear()
    response = client.get('/health')
    assert response.status_code == 503
    assert response.json()['checks'] == {
        'api': 'alive', 'database': 'misconfigured', 'migrations': 'not_checked'
    }


def test_health_connection_failure(monkeypatch):
    def unavailable():
        raise main.SQLAlchemyError('private connection details')

    monkeypatch.setattr(main, 'engine', unavailable)
    response = client.get('/health')
    assert response.status_code == 503
    assert response.json()['checks']['database'] == 'unavailable'
    assert 'private' not in response.text


def test_health_missing_table(monkeypatch):
    error = MagicMock(sqlstate='42P01')
    db = MagicMock()
    db.connect.return_value.__enter__.return_value.scalar.side_effect = ProgrammingError(None, None, error)
    monkeypatch.setattr(main, 'engine', lambda: db)
    response = client.get('/health')
    assert response.status_code == 503
    assert response.json()['checks']['migrations'] == 'uninitialized'


def test_health_schema(monkeypatch):
    db = create_engine('sqlite://', poolclass=StaticPool,
                       connect_args={'check_same_thread': False})
    monkeypatch.setattr(main, 'engine', lambda: db)
    try:
        with db.begin() as connection:
            connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32))"))
        assert client.get('/health').json()['checks']['migrations'] == 'uninitialized'
        with db.begin() as connection:
            connection.execute(text("INSERT INTO alembic_version VALUES ('old')"))
        response = client.get('/health')
        assert response.status_code == 503
        assert response.json()['checks']['migrations'] == 'out_of_date'
        with db.begin() as connection:
            connection.execute(text("UPDATE alembic_version SET version_num = :head"),
                               {'head': main.schema_head})
        response = client.get('/health')
        assert response.status_code == 200
        assert response.json() == {
            'status': 'ready', 'service': app.title, 'version': app.version, 'phase': 'research',
            'checks': {'api': 'alive', 'database': 'connected', 'migrations': 'current'}
        }
    finally:
        db.dispose()


def test_legacy_routes_removed():
    for path in ('/health/live', '/health/ready', '/api/v1/status'):
        assert client.get(path).status_code == 404


def test_request_ids_and_headers():
    first = client.get('/health', headers={'X-Request-ID': 'untrusted'})
    second = client.get('/health')
    assert UUID(first.headers['X-Request-ID']) != UUID(second.headers['X-Request-ID'])
    assert first.headers['X-Content-Type-Options'] == 'nosniff'
    assert first.headers['Cache-Control'] == 'no-store'


def test_unknown_route():
    assert client.get('/api/v1/nonexistent').status_code == 404
