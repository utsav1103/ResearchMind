"""Persist approved research work with a bounded lease and cancellation."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import insert, or_, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db.models import Workspace
from app.db.research_schema import (
    claim_evidence,
    evidence_claims,
    report_revisions,
    reports,
    research_jobs,
)
from app.research.models import ModelUnavailable
from app.research.workflow import (
    ResearchCancelled,
    ResearchInput,
    run_research,
    valid_sources,
)
from app.security.authorization import workspace_role

MAX_ATTEMPTS = 3
LEASE_SECONDS = 120


def process_research_job(bind: Engine) -> bool:
    jobs = research_jobs
    now = datetime.now(UTC)
    with Session(bind) as db, db.begin():
        due = or_(jobs.c.retry_at.is_(None), jobs.c.retry_at <= now)
        db.execute(update(jobs).where(
            jobs.c.state == 'running', jobs.c.retry_at <= now, jobs.c.attempts >= MAX_ATTEMPTS,
        ).values(state='failed', retry_at=None))
        row = db.execute(select(jobs).join(Workspace, Workspace.id == jobs.c.workspace_id).where(
            jobs.c.state.in_(('queued', 'running', 'retrying')), jobs.c.attempts < MAX_ATTEMPTS,
            Workspace.status == 'active', due,
        ).order_by(jobs.c.created_at, jobs.c.id).limit(1)
            .with_for_update(of=jobs, skip_locked=True)).mappings().one_or_none()
        if row is None:
            return False
        job_id = row['id']
        workspace_id = row['workspace_id']
        user_id = row['user_id']
        spec = ResearchInput.model_validate(row['budget'])
        attempt = row['attempts'] + 1
        db.execute(update(jobs).where(jobs.c.id == job_id).values(
            state='running', attempts=attempt, progress=5, retry_at=now + timedelta(seconds=LEASE_SECONDS),
        ))

    owned = (jobs.c.id == job_id, jobs.c.state == 'running', jobs.c.attempts == attempt)

    def progress(value: int) -> bool:
        with Session(bind) as db, db.begin():
            return db.scalar(update(jobs).where(*owned).values(progress=value).returning(jobs.c.id)) is not None

    try:
        with Session(bind) as db:
            if workspace_role(db, user_id, workspace_id) is None:
                raise ResearchCancelled
            answer = run_research(db, workspace_id, user_id, spec, progress)
        with Session(bind) as db, db.begin():
            workspace = db.scalar(select(Workspace).where(
                Workspace.id == workspace_id, Workspace.status == 'active',
            ).with_for_update())
            if workspace is None or workspace_role(db, user_id, workspace_id) is None:
                raise ResearchCancelled
            if not valid_sources(db, workspace_id, user_id, answer):
                raise ResearchCancelled
            completed = db.scalar(update(jobs).where(*owned).values(
                state='succeeded', progress=100, retry_at=None,
            ).returning(jobs.c.id))
            if completed is not None:
                report_id = uuid4()
                db.execute(insert(reports).values(
                    id=report_id, workspace_id=workspace_id, job_id=job_id, title=spec.question[:500],
                ))
                revision_id = uuid4()
                db.execute(insert(report_revisions).values(
                    id=revision_id, workspace_id=workspace_id, report_id=report_id,
                    revision=1, content=answer.model_dump_json(),
                ))
                for finding in answer.findings:
                    claim_id = uuid4()
                    db.execute(insert(evidence_claims).values(
                        id=claim_id, workspace_id=workspace_id, report_revision_id=revision_id,
                        claim=finding.text, status='partial',
                    ))
                    db.execute(insert(claim_evidence).values(
                        workspace_id=workspace_id, claim_id=claim_id, chunk_id=finding.source.id, passage=finding.quote,
                    ))
    except ResearchCancelled:
        with Session(bind) as db, db.begin():
            db.execute(update(jobs).where(*owned).values(state='cancelled', retry_at=None))
    except ModelUnavailable:
        with Session(bind) as db, db.begin():
            retry = attempt < MAX_ATTEMPTS
            db.execute(update(jobs).where(*owned).values(
                state='retrying' if retry else 'failed',
                retry_at=datetime.now(UTC) + timedelta(seconds=15 * attempt) if retry else None,
            ))
    return True
