"""Workspace PDF intake and persisted ingestion status."""
import os
from asyncio import timeout
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryFile
from time import monotonic
from typing import Annotated, Protocol
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import insert, select
from starlette.concurrency import run_in_threadpool

from app.db.models import Document, DocumentGrant
from app.db.research_schema import ingestion_jobs, workspace_papers
from app.discovery.library import arxiv_identifier
from app.research.labels import label_tables
from app.security.authorization import document_allowed
from app.security.routes import DB, Identity, Mutation, authorized
from app.services.storage import BinaryReader, LocalStorage

router = APIRouter(prefix='/api/v1/workspaces/{workspace_id}/documents')
MAX_PDF_BYTES = 50 * 1024 * 1024


class SeekableBinaryReader(BinaryReader, Protocol):
    def seek(self, offset: int, /) -> int: ...


class DocumentStatus(BaseModel):
    id: UUID
    title: str
    state: str | None
    progress: int | None


def document_storage() -> LocalStorage:
    default = Path(__file__).resolve().parents[2] / 'volumes' / 'pdfs'
    return LocalStorage(Path(os.getenv('RESEARCHMIND_PDF_ROOT', str(default))), MAX_PDF_BYTES)


def queue_pdf(
    db: DB, workspace_id: UUID, actor: Mutation, source: SeekableBinaryReader, title: str, size: int, digest: str,
) -> DocumentStatus:
    if not source.read(8).startswith(b'%PDF-'):
        raise HTTPException(422, 'A PDF file is required')
    source.seek(0)
    authorized(db, actor[0], workspace_id, write=True)
    existing = db.scalar(select(Document).where(
        Document.workspace_id == workspace_id, Document.content_hash == digest,
    ))
    jobs = ingestion_jobs
    if existing is not None:
        if not document_allowed(db, actor[0].id, workspace_id, existing.id):
            raise HTTPException(409, 'A matching document is unavailable')
        status = db.execute(select(jobs.c.state, jobs.c.progress).where(
            jobs.c.workspace_id == workspace_id, jobs.c.document_id == existing.id,
        ).order_by(jobs.c.created_at.desc(), jobs.c.id.desc()).limit(1)).one_or_none()
        return DocumentStatus(id=existing.id, title=existing.title,
                              state=status.state if status else None, progress=status.progress if status else None)

    document = Document(workspace_id=workspace_id, title=title, content_hash=digest, size_bytes=size)
    db.add(document)
    db.flush()
    db.add(DocumentGrant(workspace_id=workspace_id, document_id=document.id, user_id=actor[0].id))
    db.execute(insert(jobs).values(workspace_id=workspace_id, document_id=document.id, state='queued'))
    db.flush()
    document_storage().put(workspace_id, document.id, source)
    result = DocumentStatus(id=document.id, title=title, state='queued', progress=0)
    db.commit()
    return result


@router.get('')
def list_documents(
    workspace_id: UUID, actor: Identity, db: DB, response: Response,
    after: UUID | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 50,
    tag: Annotated[str | None, Query(max_length=120)] = None,
    collection: Annotated[str | None, Query(max_length=120)] = None,
) -> list[DocumentStatus]:
    workspace = authorized(db, actor[0], workspace_id)
    jobs = ingestion_jobs
    latest = select(jobs.c.id).where(
        jobs.c.workspace_id == Document.workspace_id, jobs.c.document_id == Document.id,
    ).order_by(jobs.c.created_at.desc(), jobs.c.id.desc()).limit(1).correlate(Document).scalar_subquery()
    query = select(Document.id, Document.title, jobs.c.state, jobs.c.progress).outerjoin(
        jobs, jobs.c.id == latest,
    ).where(Document.workspace_id == workspace_id, Document.status == 'active')
    if workspace.owner_id != actor[0].id:
        query = query.join(DocumentGrant, (DocumentGrant.workspace_id == Document.workspace_id)
                           & (DocumentGrant.document_id == Document.id)).where(DocumentGrant.user_id == actor[0].id)
    for kind, name in (('tag', tag), ('collection', collection)):
        if name:
            table, link, ref = label_tables(kind)
            query = query.where(Document.id.in_(select(link.c.document_id).join(
                table, (table.c.workspace_id == link.c.workspace_id) & (table.c.id == ref),
            ).where(link.c.workspace_id == workspace_id, table.c.name == name)))
    if after is not None:
        query = query.where(Document.id > after)
    rows = db.execute(query.order_by(Document.id).limit(limit + 1)).mappings().all()
    if len(rows) > limit:
        response.headers['X-Next-Cursor'] = str(rows[limit - 1]['id'])
    return [DocumentStatus.model_validate(dict(row)) for row in rows[:limit]]


@router.post('/upload', status_code=202)
async def upload_pdf(
    workspace_id: UUID, actor: Mutation, db: DB, request: Request,
    title: Annotated[str, Query(min_length=1, max_length=500)],
) -> DocumentStatus:
    title = title.strip()
    if not title:
        raise HTTPException(422, 'A document title is required')
    if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'application/pdf':
        raise HTTPException(415, 'Send a PDF body')
    await run_in_threadpool(authorized, db, actor[0], workspace_id, True)
    size = 0
    digest = sha256()
    with TemporaryFile('w+b') as source:
        try:
            async with timeout(60):
                async for block in request.stream():
                    size += len(block)
                    if size > MAX_PDF_BYTES:
                        raise HTTPException(413, 'PDF exceeds 50 MB')
                    digest.update(block)
                    await run_in_threadpool(source.write, block)
        except TimeoutError:
            raise HTTPException(408, 'PDF upload timed out') from None
        source.seek(0)
        return await run_in_threadpool(queue_pdf, db, workspace_id, actor, source, title, size, digest.hexdigest())


@router.post('/import', status_code=202)
def import_pdf(
    workspace_id: UUID, actor: Mutation, db: DB,
    identifier: Annotated[str, Query(min_length=1, max_length=64)],
) -> DocumentStatus:
    authorized(db, actor[0], workspace_id, write=True)
    identifier = arxiv_identifier(identifier)
    saved = workspace_papers
    title = db.scalar(select(saved.c.title).where(
        saved.c.workspace_id == workspace_id, saved.c.identifier == identifier,
    ))
    if title is None:
        raise HTTPException(404, 'Save the paper to this workspace first')

    size = 0
    digest = sha256()
    deadline = monotonic() + 30
    with TemporaryFile('w+b') as source:
        try:
            with httpx.stream('GET', f'https://arxiv.org/pdf/{identifier}', timeout=8,
                              follow_redirects=False, trust_env=False) as response:
                response.raise_for_status()
                for block in response.iter_bytes(chunk_size=65536):
                    if monotonic() > deadline:
                        raise HTTPException(502, 'arXiv download timed out')
                    size += len(block)
                    if size > MAX_PDF_BYTES:
                        raise HTTPException(413, 'PDF exceeds 50 MB')
                    digest.update(block)
                    source.write(block)
        except httpx.HTTPError:
            raise HTTPException(502, 'arXiv PDF unavailable') from None
        source.seek(0)
        return queue_pdf(db, workspace_id, actor, source, title, size, digest.hexdigest())
