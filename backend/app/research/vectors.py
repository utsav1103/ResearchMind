"""Optional Ollama embeddings and Qdrant retrieval."""

import os
from math import isfinite
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document
from app.db.research_schema import chunks
from app.research.evidence import Evidence, visible_chunks


class VectorUnavailable(Exception):
    """The optional vector index is unavailable."""


class VectorIndex:
    def __init__(self) -> None:
        self.url = os.getenv('RESEARCHMIND_QDRANT_URL', '').rstrip('/')
        self.collection = os.getenv('RESEARCHMIND_QDRANT_COLLECTION', 'researchmind_bge_m3_v1')
        self.model = os.getenv('RESEARCHMIND_EMBED_MODEL', 'bge-m3')
        self.ollama = os.getenv('RESEARCHMIND_OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
        key = os.getenv('RESEARCHMIND_QDRANT_API_KEY')
        self.headers = {'api-key': key} if key else {}

    @property
    def enabled(self) -> bool:
        return bool(self.url)

    @property
    def version(self) -> str:
        return f'ollama:{self.model}:{self.collection}'[:120]

    def embeddings(self, client: httpx.Client, passages: list[str]) -> list[list[float]]:
        response = client.post(self.ollama + '/api/embed', json={'model': self.model, 'input': passages})
        response.raise_for_status()
        vectors = response.json()['embeddings']
        if len(vectors) != len(passages) or not vectors:
            raise VectorUnavailable
        result = [[float(value) for value in vector] for vector in vectors]
        dimensions = len(result[0])
        if not dimensions or any(len(vector) != dimensions or not all(map(isfinite, vector)) for vector in result):
            raise VectorUnavailable
        return result

    def index(self, db: Session, document: Document) -> None:
        if not self.enabled:
            return
        path = f'{self.url}/collections/{self.collection}'
        try:
            with httpx.Client(timeout=25, trust_env=False) as client:
                cursor = -1
                while True:
                    rows = db.execute(select(chunks.c.id, chunks.c.text, chunks.c.ordinal).where(
                        chunks.c.workspace_id == document.workspace_id, chunks.c.document_id == document.id,
                        chunks.c.version == document.active_version, chunks.c.ordinal > cursor,
                    ).order_by(chunks.c.ordinal).limit(16)).all()
                    if not rows:
                        break
                    vectors = self.embeddings(client, [row.text for row in rows])
                    if cursor == -1:
                        current = client.get(path, headers=self.headers)
                        if current.status_code == 404:
                            created = client.put(path, headers=self.headers,
                                                 json={'vectors': {'size': len(vectors[0]), 'distance': 'Cosine'}})
                            if created.status_code != 409:
                                created.raise_for_status()
                        else:
                            current.raise_for_status()
                    points = [{'id': str(row.id), 'vector': vector, 'payload': {
                        'workspace_id': str(document.workspace_id), 'document_id': str(document.id),
                    }} for row, vector in zip(rows, vectors, strict=True)]
                    client.put(path + '/points', params={'wait': 'true'}, headers=self.headers,
                               json={'points': points}).raise_for_status()
                    cursor = rows[-1].ordinal
            document.embedding_version = self.version
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            raise VectorUnavailable from error

    def search(self, db: Session, workspace: UUID, user: UUID, question: str, docs: list[UUID]) -> list[Evidence]:
        if not self.enabled:
            return []
        query = visible_chunks(db, workspace, user)
        if docs:
            query = query.where(chunks.c.document_id.in_(docs))
        allowed = db.scalars(query.with_only_columns(chunks.c.document_id).distinct().limit(1000)).all()
        if not allowed:
            return []
        try:
            with httpx.Client(timeout=12, trust_env=False) as client:
                vector = self.embeddings(client, [question])[0]
                response = client.post(f'{self.url}/collections/{self.collection}/points/query',
                                       headers=self.headers, json={
                    'query': vector, 'limit': 30, 'score_threshold': 0.35,
                    'filter': {'must': [
                        {'key': 'workspace_id', 'match': {'value': str(workspace)}},
                        {'key': 'document_id', 'match': {'any': [str(doc) for doc in allowed]}},
                    ]},
                })
                if response.status_code == 404:
                    return []
                response.raise_for_status()
                ids = [UUID(row['id']) for row in response.json()['result']['points']]
        except (httpx.HTTPError, KeyError, TypeError, ValueError, VectorUnavailable):
            return []
        records = {row['id']: Evidence.model_validate(dict(row)) for row in
                   db.execute(query.where(chunks.c.id.in_(ids))).mappings()}
        return [records[item] for item in ids if item in records]

    def purge(self, workspace: UUID, document: UUID | None = None) -> None:
        if not self.enabled:
            return
        must = [{'key': 'workspace_id', 'match': {'value': str(workspace)}}]
        if document is not None:
            must.append({'key': 'document_id', 'match': {'value': str(document)}})
        with httpx.Client(timeout=10, trust_env=False) as client:
            response = client.post(f'{self.url}/collections/{self.collection}/points/delete',
                                   params={'wait': 'true'}, headers=self.headers, json={'filter': {'must': must}})
            if response.status_code != 404:
                response.raise_for_status()
