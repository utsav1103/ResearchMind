from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, update
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.connection import database
from app.db.models import Base
from app.db.models import Session as LoginSession
from app.discovery.arxiv import ArxivDiscovery
from app.discovery.routes import arxiv_discovery
from app.main import app

ORIGIN = {'Origin': 'http://localhost:5173'}


@pytest.fixture
def clients(monkeypatch):
    from app.security.limits import _windows
    _windows.clear()
    monkeypatch.setenv('RESEARCHMIND_ORIGIN', ORIGIN['Origin'])
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)

    def override():
        with Session(engine, expire_on_commit=False) as db:
            yield db

    app.dependency_overrides[database] = override
    with TestClient(app) as a, TestClient(app) as b:
        yield a, b, engine
    app.dependency_overrides.clear()
    engine.dispose()


def login(client, email):
    body = {'email': email, 'password': 'long-test-password'}
    assert client.post('/api/v1/auth/register', json=body, headers=ORIGIN).status_code == 201
    assert client.post('/api/v1/auth/login', json=body, headers=ORIGIN).status_code == 200


def csrf(client):
    return {**ORIGIN, 'X-CSRF-Token': client.cookies['rm_csrf']}


def test_isolation_and_csrf(clients):
    a, b, _ = clients
    login(a, 'a@example.test')
    login(b, 'b@example.test')
    assert a.post('/api/v1/workspaces', json={'name': 'Private'}, headers=ORIGIN).status_code == 403
    malformed_csrf = [(b'origin', ORIGIN['Origin'].encode()), (b'x-csrf-token', b'\xff')]
    assert a.post('/api/v1/workspaces', json={'name': 'Private'}, headers=malformed_csrf).status_code == 403
    response = a.post('/api/v1/workspaces', json={'name': 'Private'}, headers=csrf(a))
    assert response.status_code == 201
    path = '/api/v1/workspaces/' + response.json()['id']
    assert b.get(path).status_code == 404
    assert b.patch(path, json={'name': 'Stolen'}, headers=csrf(b)).status_code == 404
    assert b.get('/api/v1/workspaces').json() == []
    assert a.patch(path, json={'name': 'Renamed'}, headers=csrf(a)).status_code == 200


def test_rotation_logout(clients):
    a, b, _ = clients
    login(a, 'a@example.test')
    b.cookies.set('rm_session', a.cookies['rm_session'])
    assert a.post('/api/v1/auth/refresh', headers=csrf(a)).status_code == 200
    assert b.get('/api/v1/users/me').status_code == 401
    assert a.post('/api/v1/auth/logout', headers=csrf(a)).status_code == 204
    assert a.get('/api/v1/users/me').status_code == 401


def test_expiry(clients):
    a, _, engine = clients
    login(a, 'a@example.test')
    with Session(engine) as db:
        db.execute(update(LoginSession).values(expires_at=datetime.now(UTC)-timedelta(seconds=1)))
        db.commit()
    assert a.get('/api/v1/users/me').status_code == 401


def test_origin_and_bad_credentials(clients):
    a, _, _ = clients
    body = {'email': 'a@example.test', 'password': 'long-test-password'}
    assert a.post('/api/v1/auth/register', json=body).status_code == 403
    assert a.post('/api/v1/auth/login', json=body, headers=ORIGIN).status_code == 401
    login(a, body['email'])
    assert a.post('/api/v1/auth/register', json=body, headers=ORIGIN).status_code == 409
    assert a.post('/api/v1/auth/logout', headers={**csrf(a), 'Origin': 'https://evil.test'}).status_code == 403


def test_profile_and_safe_validation(clients):
    a, _, _ = clients
    login(a, 'a@example.test')
    secret = 'secret-should-not-be-echoed'
    response = a.patch('/api/v1/users/me', json={'display_name': 'Researcher', 'role': secret}, headers=csrf(a))
    assert response.status_code == 422 and secret not in response.text
    assert response.json()['error']['request_id'] == response.headers['X-Request-ID']
    assert a.patch('/api/v1/users/me', json={'display_name': 'Researcher'}, headers=csrf(a)).json()['display_name'] == 'Researcher'


def test_rate_limit(clients):
    a, _, _ = clients
    for _ in range(10):
        assert a.post('/api/v1/auth/login', json={'email': 'missing@example.test', 'password': 'long-test-password'}, headers=ORIGIN).status_code == 401
    response = a.post('/api/v1/auth/login', json={'email': 'missing@example.test', 'password': 'long-test-password'}, headers=ORIGIN)
    assert response.status_code == 429 and 'Retry-After' in response.headers


def test_absolute_deadline(clients):
    a, _, engine = clients
    login(a, 'a@example.test')
    with Session(engine) as db:
        db.execute(update(LoginSession).values(absolute_expires_at=datetime.now(UTC)-timedelta(seconds=1)))
        db.commit()
    assert a.post('/api/v1/auth/refresh', headers=csrf(a)).status_code == 401


def test_deletion_intent(clients):
    from sqlalchemy import select

    from app.db.models import OutboxEvent
    a, b, engine = clients
    login(a, 'a@example.test')
    login(b, 'b@example.test')
    path = '/api/v1/workspaces/' + a.post('/api/v1/workspaces', json={'name': 'Private'}, headers=csrf(a)).json()['id']
    assert b.request('DELETE', path, headers=csrf(b), json={'password': 'long-test-password'}).status_code == 404
    assert a.request('DELETE', path, headers=csrf(a), json={'password': 'long-test-password'}).status_code == 202
    assert a.request('DELETE', path, headers=csrf(a), json={'password': 'long-test-password'}).status_code == 202
    assert a.get(path).status_code == 404
    assert a.request('DELETE', '/api/v1/users/me', headers=csrf(a), json={'password': 'long-test-password'}).status_code == 202
    assert a.get('/api/v1/users/me').status_code == 401
    with Session(engine) as db:
        assert sorted(db.scalars(select(OutboxEvent.kind))) == ['delete_account', 'delete_workspace']


def test_document_grant_isolation(clients):
    from uuid import UUID

    from sqlalchemy import select

    from app.db.models import Document, DocumentGrant, Membership, User
    from app.security.authorization import document_allowed
    a, b, engine = clients
    login(a, 'a@example.test')
    login(b, 'b@example.test')
    wid = UUID(a.post('/api/v1/workspaces', json={'name': 'Private'}, headers=csrf(a)).json()['id'])
    with Session(engine) as db:
        owner = db.scalar(select(User).where(User.email == 'a@example.test'))
        viewer = db.scalar(select(User).where(User.email == 'b@example.test'))
        doc = Document(workspace_id=wid, title='Synthetic', content_hash='a'*64)
        db.add(doc)
        db.flush()
        assert document_allowed(db, owner.id, wid, doc.id)
        assert not document_allowed(db, viewer.id, wid, doc.id)
        db.add(Membership(workspace_id=wid, user_id=viewer.id, role='viewer'))
        db.flush()
        assert not document_allowed(db, viewer.id, wid, doc.id)
        db.add(DocumentGrant(workspace_id=wid, document_id=doc.id, user_id=viewer.id))
        db.flush()
        assert document_allowed(db, viewer.id, wid, doc.id)
        doc.status = 'deleting'
        db.flush()
        assert not document_allowed(db, owner.id, wid, doc.id)


def test_pagination_and_reauthentication(clients):
    a, _, _ = clients
    login(a, 'a@example.test')
    for name in ('One', 'Two', 'Three'):
        assert a.post('/api/v1/workspaces', json={'name': name}, headers=csrf(a)).status_code == 201
    first = a.get('/api/v1/workspaces?limit=2')
    second = a.get('/api/v1/workspaces', params={'after': first.headers['X-Next-Cursor'], 'limit': 2})
    assert len(first.json()) == 2 and len(second.json()) == 1
    assert len({row['id'] for row in first.json()+second.json()}) == 3
    path = '/api/v1/workspaces/' + first.json()[0]['id']
    assert a.delete(path, headers=csrf(a)).status_code == 422
    assert a.request('DELETE', path, headers=csrf(a), json={'password': 'wrong-password-long'}).status_code == 401
    assert a.get(path).status_code == 200


def test_grant_routes(clients):
    from uuid import UUID

    from sqlalchemy import select

    from app.db.models import Document, Membership, User
    from app.security.authorization import document_allowed
    a, b, engine = clients
    login(a, 'a@example.test')
    login(b, 'b@example.test')
    wid = UUID(a.post('/api/v1/workspaces', json={'name': 'Private'}, headers=csrf(a)).json()['id'])
    with Session(engine, expire_on_commit=False) as db:
        viewer = db.scalar(select(User).where(User.email == 'b@example.test'))
        doc = Document(workspace_id=wid, title='Synthetic', content_hash='b'*64)
        db.add_all([doc, Membership(workspace_id=wid, user_id=viewer.id, role='viewer')])
        db.commit()
        did, uid = doc.id, viewer.id
    path = f'/api/v1/workspaces/{wid}/documents/{did}/grants/{uid}'
    assert b.put(path, headers=csrf(b)).status_code == 404
    assert a.put(path, headers=csrf(a)).status_code == 204
    assert a.put(path, headers=csrf(a)).status_code == 204
    with Session(engine) as db:
        assert document_allowed(db, uid, wid, did)
    assert a.delete(path, headers=csrf(a)).status_code == 204
    with Session(engine) as db:
        assert not document_allowed(db, uid, wid, did)


def test_database_outage(clients):
    from sqlalchemy.exc import OperationalError
    a, _, _ = clients
    def unavailable():
        raise OperationalError('private SQL', {}, Exception('private connection'))
    app.dependency_overrides[database] = unavailable
    assert a.get('/api/v1/users/me').status_code == 401
    a.cookies.set('rm_session', 'test-token')
    response = a.get('/api/v1/users/me')
    assert response.status_code == 503
    assert 'private' not in response.text


def test_document_deletion_scope(clients):
    from uuid import UUID

    from sqlalchemy import select

    from app.db.models import Document, OutboxEvent
    from app.security.authorization import document_allowed
    a, b, engine = clients
    login(a, 'a@example.test')
    login(b, 'b@example.test')
    wid = UUID(a.post('/api/v1/workspaces', json={'name': 'Private'}, headers=csrf(a)).json()['id'])
    with Session(engine, expire_on_commit=False) as db:
        doc = Document(workspace_id=wid, title='Synthetic', content_hash='b'*64)
        db.add(doc)
        db.commit()
        did = doc.id
    path = f'/api/v1/workspaces/{wid}/documents/{did}'
    body = {'password': 'long-test-password'}
    assert b.request('DELETE', path, headers=csrf(b), json=body).status_code == 404
    assert a.request('DELETE', path, headers=csrf(a), json=body).status_code == 202
    assert a.request('DELETE', path, headers=csrf(a), json=body).status_code == 202
    with Session(engine) as db:
        intent = db.scalar(select(OutboxEvent))
        assert intent.kind == 'delete_document' and intent.workspace_id == wid
        assert not document_allowed(db, UUID(a.get('/api/v1/users/me').json()['id']), wid, did)


def test_discovery_requires_login_and_returns_provider_metadata(clients, monkeypatch):
    api, _, _ = clients
    path = '/api/v1/discovery/search'
    assert api.get(path, params={'query': 'attention'}).status_code == 401
    login(api, 'discovery@example.test')
    feed = (
        '<feed xmlns="http://www.w3.org/2005/Atom" xmlns:s="http://a9.com/-/spec/opensearch/1.1/">'
        '<s:totalResults>1</s:totalResults><entry><id>https://arxiv.org/abs/1706.03762v1</id>'
        '<title>Attention Is All You Need</title></entry></feed>'
    )
    transport = httpx.MockTransport(lambda _: httpx.Response(200, text=feed))
    with httpx.Client(transport=transport) as client:
        provider = ArxivDiscovery(client)
        monkeypatch.setitem(app.dependency_overrides, arxiv_discovery, lambda: provider)
        response = api.get(path, params={'query': 'attention'})
        assert response.status_code == 200
        assert response.json()['records'][0]['identifier'] == '1706.03762'


def test_workspace_library_is_scoped_paginated_and_idempotent(clients):
    owner, outsider, _ = clients
    login(owner, 'library-owner@example.test')
    login(outsider, 'library-outsider@example.test')
    workspace = owner.post('/api/v1/workspaces', json={'name': 'Library'}, headers=csrf(owner))
    assert workspace.status_code == 201
    path = '/api/v1/workspaces/' + workspace.json()['id'] + '/library'
    paper = {'identifier': 'hep-th/9901001v2', 'title': 'Example', 'authors': ['Author']}
    assert outsider.get(path).status_code == 404
    assert outsider.put(path, json=paper, headers=csrf(outsider)).status_code == 404
    assert owner.put(path, json=paper, headers=ORIGIN).status_code == 403
    assert owner.put(path, json={**paper, 'identifier': 'https://example.com'}, headers=csrf(owner)).status_code == 422
    assert owner.put(path, json=paper, headers=csrf(owner)).status_code == 204
    assert owner.put(path, json=paper, headers=csrf(owner)).status_code == 204
    assert owner.put(path, json={**paper, 'identifier': '1706.03762'}, headers=csrf(owner)).status_code == 204
    first = owner.get(path, params={'limit': 1})
    second = owner.get(path, params={'after': first.headers['X-Next-Cursor']})
    assert first.json()[0]['identifier'] == '1706.03762'
    assert [row['url'] for row in second.json()] == ['https://arxiv.org/abs/hep-th/9901001']
    assert owner.delete(path, params={'identifier': paper['identifier']}, headers=csrf(owner)).status_code == 204
    assert [row['identifier'] for row in owner.get(path).json()] == ['1706.03762']


def test_pdf_intake_and_worker(clients, tmp_path, monkeypatch):
    from io import BytesIO

    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    from sqlalchemy import select

    from app.db.research_schema import chunks
    from app.discovery.documents import document_storage
    from app.workers.ingestion import process_one

    monkeypatch.setenv('RESEARCHMIND_PDF_ROOT', str(tmp_path))
    owner, outsider, engine = clients
    login(owner, 'pdf-owner@example.test')
    login(outsider, 'pdf-outsider@example.test')
    workspace = owner.post('/api/v1/workspaces', json={'name': 'PDFs'}, headers=csrf(owner)).json()
    base = '/api/v1/workspaces/' + workspace['id']
    path = base + '/documents'
    headers = {**csrf(owner), 'Content-Type': 'application/pdf'}

    writer = PdfWriter()
    for text in ('First page', 'Second page'):
        page = writer.add_blank_page(width=300, height=300)
        stream = DecodedStreamObject()
        stream.set_data(f'BT /F1 12 Tf 20 20 Td ({text}) Tj ET'.encode())
        page.replace_contents(stream)
        page[NameObject('/Resources')] = DictionaryObject({
            NameObject('/Font'): DictionaryObject({
                NameObject('/F1'): DictionaryObject({
                    NameObject('/Type'): NameObject('/Font'),
                    NameObject('/Subtype'): NameObject('/Type1'),
                    NameObject('/BaseFont'): NameObject('/Helvetica'),
                }),
            }),
        })
    buffer = BytesIO()
    writer.write(buffer)
    pdf = buffer.getvalue()

    assert outsider.get(path).status_code == 404
    assert owner.post(path + '/upload?title=test', headers=headers, content=b'not a pdf').status_code == 422
    response = owner.post(path + '/upload?title=Example', headers=headers, content=pdf)
    assert response.status_code == 202
    queued = response.json()
    assert queued['state'] == 'queued'
    assert owner.post(path + '/upload?title=Duplicate', headers=headers, content=pdf).json() == queued
    assert owner.get(path).json() == [queued]

    with Session(engine) as db:
        assert process_one(db, document_storage()) is True
        assert process_one(db, document_storage()) is False
        assert db.execute(select(chunks.c.page_start, chunks.c.text).order_by(chunks.c.ordinal)).all() == [
            (1, 'First page'), (2, 'Second page'),
        ]
    assert owner.get(path).json() == [{**queued, 'state': 'succeeded', 'progress': 100}]

    response = owner.post(path + '/upload?title=Broken', headers=headers, content=b'%PDF-1.7\nbroken')
    assert response.status_code == 202
    failed_id = response.json()['id']
    with Session(engine) as db:
        assert process_one(db, document_storage()) is True
    failed = next(doc for doc in owner.get(path).json() if doc['id'] == failed_id)
    assert failed['state'] == 'failed'


def test_import_pdf_requires_saved_arxiv_record(clients, tmp_path, monkeypatch):
    from app.discovery import documents

    monkeypatch.setenv('RESEARCHMIND_PDF_ROOT', str(tmp_path))
    owner, outsider, _ = clients
    login(owner, 'import-owner@example.test')
    login(outsider, 'import-outsider@example.test')
    workspace = owner.post('/api/v1/workspaces', json={'name': 'Imports'}, headers=csrf(owner)).json()
    base = '/api/v1/workspaces/' + workspace['id']
    path = base + '/documents/import?identifier=1706.03762'
    assert owner.post(path, headers=csrf(owner)).status_code == 404
    paper = {'identifier': '1706.03762', 'title': 'Saved paper', 'authors': ['Author']}
    assert owner.put(base + '/library', json=paper, headers=csrf(owner)).status_code == 204

    def stream(method, url, **kwargs):
        assert method == 'GET'
        assert url == 'https://arxiv.org/pdf/1706.03762'
        assert kwargs['follow_redirects'] is False

        class Download:
            def __enter__(self):
                return httpx.Response(200, content=b'%PDF-1.7\nmock', request=httpx.Request(method, url))

            def __exit__(self, *args):
                return None

        return Download()

    monkeypatch.setattr(documents.httpx, 'stream', stream)
    assert outsider.post(path, headers=csrf(outsider)).status_code == 404
    response = owner.post(path, headers=csrf(owner))
    assert response.status_code == 202
    assert response.json()['title'] == 'Saved paper'
    assert response.json()['state'] == 'queued'


def test_research_answers_jobs_and_exports(clients, monkeypatch):
    from io import BytesIO
    from uuid import UUID

    from pypdf import PdfReader
    from sqlalchemy import insert

    from app.db.models import Document
    from app.db.research_schema import chunks
    from app.research import workflow
    from app.research.evidence import Claim, ModelAnswer
    from app.research.jobs import process_research_job

    owner, outsider, engine = clients
    login(owner, 'research-owner@example.test')
    login(outsider, 'research-outsider@example.test')
    workspace = owner.post('/api/v1/workspaces', json={'name': 'Research'}, headers=csrf(owner)).json()
    space = UUID(workspace['id'])
    base = '/api/v1/workspaces/' + str(space) + '/research'
    headers = csrf(owner)
    question = {'question': 'What accuracy did the model report?', 'allow_cloud': True}
    assert owner.post(base + '/answer', json=question, headers=headers).json()['abstained']
    assert outsider.post(base + '/answer', json=question, headers=csrf(outsider)).status_code == 404

    with Session(engine) as db, db.begin():
        document = Document(workspace_id=space, title='Accuracy study', content_hash='a' * 64)
        db.add(document)
        db.flush()
        document_id = document.id
        db.execute(insert(chunks).values(
            workspace_id=space, document_id=document_id, version=1, ordinal=0, page_start=2, page_end=2,
            text='The model reported 92% accuracy on the test dataset.', content_hash='b' * 64,
        ))

    document_path = '/api/v1/workspaces/' + str(space) + '/documents'
    label_path = document_path + '/' + str(document_id) + '/labels'
    label = {'kind': 'tag', 'name': 'Accuracy'}
    assert owner.put(label_path, json=label, headers=headers).status_code == 204
    assert owner.get(label_path).json() == [label]
    assert len(owner.get(document_path, params={'tag': 'Accuracy'}).json()) == 1
    assert owner.get(document_path, params={'tag': 'Other'}).json() == []
    assert outsider.get(label_path).status_code == 404
    assert owner.request('DELETE', label_path, json=label, headers=headers).status_code == 204
    assert owner.get(label_path).json() == []

    def generate(objective, mode, evidence, allow_cloud):
        assert objective == question['question']
        assert allow_cloud is True
        assert evidence[0].page == 2
        return ModelAnswer(claims=[
            Claim(text='The model reported 92% accuracy.', source=1, quote='The model reported 92% accuracy'),
            Claim(text='The model reported 99% accuracy.', source=1, quote='The model reported 92% accuracy'),
            Claim(text='The paper used a second dataset.', source=7, quote='The model reported 92% accuracy'),
        ])

    monkeypatch.setattr(workflow, 'generate', generate)
    response = owner.post(base + '/answer', json=question, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data['dropped_claims'] == 2
    assert data['findings'][0]['source']['page'] == 2

    first = owner.post(base + '/jobs', json=question, headers=headers).json()
    assert first['state'] == 'awaiting_approval'
    job = base + '/jobs/' + first['id']
    assert process_research_job(engine) is False
    assert owner.post(job + '/cancel', headers=headers).status_code == 204
    assert owner.post(job + '/approve', headers=headers).status_code == 409
    second = owner.post(base + '/jobs', json=question, headers=headers).json()
    job = base + '/jobs/' + second['id']
    assert outsider.post(job + '/approve', headers=csrf(outsider)).status_code == 404
    assert owner.post(job + '/approve', headers=headers).status_code == 204
    assert process_research_job(engine) is True
    assert owner.get(job + '/report/json').json() == data
    assert 'Accuracy study, page 2' in owner.get(job + '/report/md').text
    pdf = owner.get(job + '/report/pdf')
    assert pdf.status_code == 200
    assert 'Accuracy study, page 2' in PdfReader(BytesIO(pdf.content)).pages[0].extract_text()
    assert outsider.get(job + '/report/md').status_code == 404
    with Session(engine) as db, db.begin():
        db.execute(update(Document).where(Document.id == document_id).values(status='deleting'))
    assert owner.get(job + '/report/md').status_code == 404


def test_external_discovery_can_save_metadata(clients, monkeypatch):
    from app.discovery import providers

    owner, _, _ = clients
    login(owner, 'openalex-owner@example.test')
    workspace = owner.post('/api/v1/workspaces', json={'name': 'Discovery'}, headers=csrf(owner)).json()

    def get(url, **kwargs):
        assert url == 'https://api.openalex.org/works'
        assert kwargs['params']['filter'] == 'publication_year:2021'
        return httpx.Response(200, request=httpx.Request('GET', url), json={
            'meta': {'count': 1},
            'results': [{
                'id': 'https://openalex.org/W123', 'title': 'Synthetic study', 'publication_year': 2021,
                'authorships': [{'author': {'display_name': 'Synthetic Author'}}],
            }],
        })

    monkeypatch.setattr(providers.httpx, 'get', get)
    response = owner.get('/api/v1/discovery/search', params={
        'query': 'synthetic', 'provider': 'openalex', 'year': 2021, 'author': 'Synthetic',
    })
    assert response.status_code == 200
    result = response.json()['records'][0]
    assert result['url'] == 'https://openalex.org/W123'
    saved = {key: result[key] for key in ('identifier', 'title', 'authors', 'year', 'doi')}
    target = '/api/v1/workspaces/' + workspace['id']
    assert owner.put(target + '/library', json=saved, headers=csrf(owner)).status_code == 204
    assert owner.get(target + '/library').json() == [result]
    assert 'openalex.org/W123' in owner.get(target + '/research/bibliography').text
