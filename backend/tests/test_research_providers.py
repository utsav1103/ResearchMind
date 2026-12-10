import json

import httpx

from app.research import models
from app.research.evidence import Evidence
from app.research.vectors import VectorIndex


def test_gemini_explicit_opt_in_and_local_default(monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY', 'synthetic-test-key')
    monkeypatch.delenv('RESEARCHMIND_GEMINI_MODEL', raising=False)
    monkeypatch.delenv('RESEARCHMIND_OLLAMA_URL', raising=False)
    evidence = Evidence.model_validate({
        'id': '00000000-0000-0000-0000-000000000001',
        'document_id': '00000000-0000-0000-0000-000000000002',
        'title': 'Synthetic study', 'page': 1, 'text': 'Synthetic evidence passage.',
    })
    seen = []

    def respond(request):
        seen.append(request.url.host)
        if request.url.host == 'generativelanguage.googleapis.com':
            assert request.headers['x-goog-api-key'] == 'synthetic-test-key'
            assert request.url.path.endswith('gemini-3.5-flash-lite:generateContent')
            payload = json.loads(request.content)
            assert 'Synthetic evidence passage.' in payload['contents'][0]['parts'][0]['text']
            return httpx.Response(200, json={'candidates': [{'content': {'parts': [{'text': '{"claims": []}'}]}}]})
        assert 'x-goog-api-key' not in request.headers
        assert request.url.path == '/api/chat'
        return httpx.Response(200, json={'message': {'content': '{"claims": []}'}})

    client_cls = httpx.Client
    monkeypatch.setattr(models.httpx, 'Client', lambda **kwargs: client_cls(
        transport=httpx.MockTransport(respond), **kwargs,
    ))
    models.generate('What was reported?', 'answer', [evidence], False)
    models.generate('What was reported?', 'answer', [evidence], True)
    assert seen == ['127.0.0.1', 'generativelanguage.googleapis.com']


def test_vector_purge_is_workspace_and_document_scoped(monkeypatch):
    from uuid import UUID

    workspace, document = UUID(int=3), UUID(int=7)
    monkeypatch.setenv('RESEARCHMIND_QDRANT_URL', 'http://qdrant.example')
    monkeypatch.setenv('RESEARCHMIND_QDRANT_COLLECTION', 'research_test')
    calls = []

    def respond(request):
        assert request.url.path == '/collections/research_test/points/delete'
        calls.append(json.loads(request.content)['filter']['must'])
        return httpx.Response(200)

    client_cls = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: client_cls(transport=httpx.MockTransport(respond), **kwargs))
    index = VectorIndex()
    index.purge(workspace, document)
    index.purge(workspace)
    assert calls == [
        [{'key': 'workspace_id', 'match': {'value': str(workspace)}},
         {'key': 'document_id', 'match': {'value': str(document)}}],
        [{'key': 'workspace_id', 'match': {'value': str(workspace)}}],
    ]
