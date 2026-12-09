from uuid import UUID

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_liveness():
    assert client.get('/health/live').json() == {'status': 'alive'}


def test_readiness_fails_closed():
    assert client.get('/health/ready').status_code == 503


def test_status_is_honest():
    data = client.get('/api/v1/status').json()
    assert data['status'] == 'incomplete' and data['phase'] == '3'


def test_request_ids_and_headers():
    first = client.get('/health/live', headers={'X-Request-ID': 'untrusted'})
    second = client.get('/health/live')
    assert UUID(first.headers['X-Request-ID']) != UUID(second.headers['X-Request-ID'])
    assert first.headers['X-Content-Type-Options'] == 'nosniff'
    assert first.headers['Cache-Control'] == 'no-store'


def test_unknown_route():
    assert client.get('/api/v1/nonexistent').status_code == 404
