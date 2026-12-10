"""Authorized research, evidence viewing, and downloadable reports."""

from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import insert, select, update

from app.db.models import Document
from app.db.research_schema import (
    report_revisions,
    reports,
    research_jobs,
    workspace_papers,
)
from app.discovery.documents import document_storage
from app.discovery.providers import external_link
from app.research.evidence import Answer
from app.research.models import ModelUnavailable, cloud_enabled
from app.research.reports import bibtex_field, markdown, pdf_report
from app.research.workflow import ResearchInput, run_research, valid_sources
from app.security.authorization import document_allowed
from app.security.routes import DB, Identity, Mutation, authorized
from app.security.shared_limits import admit_shared

router = APIRouter(prefix='/api/v1/workspaces/{workspace_id}')


class JobStatus(BaseModel):
    id: UUID
    objective: str
    state: str
    progress: int
    attempts: int


@router.get('/research/settings')
def settings(workspace_id: UUID, actor: Identity, db: DB) -> dict[str, bool]:
    authorized(db, actor[0], workspace_id)
    return {'gemini_configured': cloud_enabled()}


@router.post('/research/answer')
def answer(workspace_id: UUID, body: ResearchInput, actor: Mutation, db: DB, request: Request) -> Answer:
    authorized(db, actor[0], workspace_id)
    user_id = actor[0].id
    admit_shared(db, request, 'research_answer')
    db.commit()
    try:
        return run_research(db, workspace_id, user_id, body)
    except ModelUnavailable:
        raise HTTPException(502, 'The configured generation model is unavailable') from None


@router.post('/research/jobs', status_code=201)
def start_job(workspace_id: UUID, body: ResearchInput, actor: Mutation, db: DB, request: Request) -> JobStatus:
    authorized(db, actor[0], workspace_id)
    admit_shared(db, request, 'research_enqueue')
    job_id = uuid4()
    db.execute(insert(research_jobs).values(
        id=job_id, workspace_id=workspace_id, user_id=actor[0].id, objective=body.question,
        state='awaiting_approval', budget=body.model_dump(mode='json'),
    ))
    db.commit()
    return JobStatus(id=job_id, objective=body.question, state='awaiting_approval', progress=0, attempts=0)


@router.get('/research/jobs')
def list_jobs(
    workspace_id: UUID, actor: Identity, db: DB, limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[JobStatus]:
    authorized(db, actor[0], workspace_id)
    jobs = research_jobs
    rows = db.execute(select(jobs).where(jobs.c.workspace_id == workspace_id, jobs.c.user_id == actor[0].id)
                      .order_by(jobs.c.created_at.desc(), jobs.c.id.desc()).limit(limit)).mappings()
    return [JobStatus.model_validate(dict(row)) for row in rows]


@router.post('/research/jobs/{job_id}/{action}', status_code=204)
def transition(
    workspace_id: UUID, job_id: UUID, action: Literal['approve', 'cancel', 'retry'], actor: Mutation, db: DB,
) -> None:
    authorized(db, actor[0], workspace_id)
    jobs = research_jobs
    scope = (jobs.c.workspace_id == workspace_id, jobs.c.user_id == actor[0].id, jobs.c.id == job_id)
    allowed = {
        'approve': ('awaiting_approval',),
        'cancel': ('awaiting_approval', 'queued', 'running', 'retrying'),
        'retry': ('failed',),
    }[action]
    values: dict[str, object] = {'state': 'cancelled' if action == 'cancel' else 'queued', 'retry_at': None}
    if action == 'retry':
        values.update(attempts=0, progress=0)
    result = db.scalar(update(jobs).where(*scope, jobs.c.state.in_(allowed)).values(**values).returning(jobs.c.id))
    if result is None:
        if db.scalar(select(jobs.c.id).where(*scope)) is None:
            raise HTTPException(404, 'Research job not found')
        raise HTTPException(409, 'Research job cannot make that transition')
    db.commit()


@router.get('/research/jobs/{job_id}/report/{format}')
def report(
    workspace_id: UUID, job_id: UUID, format: Literal['json', 'md', 'pdf'], actor: Identity, db: DB,
) -> Response:
    authorized(db, actor[0], workspace_id)
    jobs = research_jobs
    row = db.execute(select(reports.c.title, report_revisions.c.content).select_from(
        jobs.join(reports, (reports.c.workspace_id == jobs.c.workspace_id) & (reports.c.job_id == jobs.c.id))
        .join(report_revisions, (report_revisions.c.workspace_id == reports.c.workspace_id)
              & (report_revisions.c.report_id == reports.c.id)),
    ).where(jobs.c.workspace_id == workspace_id, jobs.c.id == job_id, jobs.c.user_id == actor[0].id,
            jobs.c.state == 'succeeded').order_by(report_revisions.c.revision.desc()).limit(1)).one_or_none()
    if row is None:
        raise HTTPException(404, 'Research report not found')
    result = Answer.model_validate_json(row.content)
    if not valid_sources(db, workspace_id, actor[0].id, result):
        raise HTTPException(404, 'Report evidence is no longer available')
    if format == 'json':
        return Response(result.model_dump_json(), media_type='application/json')
    content = markdown(row.title, result) if format == 'md' else pdf_report(row.title, result)
    return Response(content, media_type='text/markdown' if format == 'md' else 'application/pdf',
                    headers={'Content-Disposition': f'attachment; filename="researchmind-report.{format}"'})


@router.get('/research/bibliography')
def bibliography(workspace_id: UUID, actor: Identity, db: DB) -> Response:
    authorized(db, actor[0], workspace_id)
    table = workspace_papers
    rows = db.execute(select(table).where(table.c.workspace_id == workspace_id)
                      .order_by(table.c.identifier).limit(1000)).mappings()
    lines = []
    for index, row in enumerate(rows, 1):
        fields = {'title': row['title'], 'author': ' and '.join(row['authors']),
                  'year': str(row['year'] or ''), 'doi': row['doi'] or ''}
        link = external_link(row['identifier'])
        if link:
            fields['url'] = link[1]
        else:
            fields.update(eprint=row['identifier'], archivePrefix='arXiv')
        formatted = ',\n'.join(f'  {name} = {{{bibtex_field(value)}}}' for name, value in fields.items() if value)
        lines.append(f'@misc{{researchmind{index},\n{formatted}\n}}')
    return Response('\n\n'.join(lines) + '\n', media_type='text/plain',
                    headers={'Content-Disposition': 'attachment; filename="researchmind.bib"'})


@router.get('/documents/{document_id}/pdf')
def view_pdf(workspace_id: UUID, document_id: UUID, actor: Identity, db: DB) -> FileResponse:
    if not document_allowed(db, actor[0].id, workspace_id, document_id):
        raise HTTPException(404, 'Document not found')
    document = db.get(Document, document_id)
    assert document is not None
    path = document_storage().path(workspace_id, document_id)
    if not path.is_file():
        raise HTTPException(404, 'PDF is unavailable')
    return FileResponse(path, media_type='application/pdf', headers={
        'Content-Disposition': 'inline', 'Content-Security-Policy': "sandbox; default-src 'none'",
    })
