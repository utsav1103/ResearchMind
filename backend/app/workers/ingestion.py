"""Poll the PostgreSQL queue and persist page-aware text chunks."""
import argparse
import json
import logging
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from time import sleep
from typing import cast

from sqlalchemy import delete, insert, or_, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.connection import engine
from app.db.models import Document, Workspace
from app.db.research_schema import chunks, ingestion_jobs
from app.discovery.documents import document_storage
from app.services.storage import LocalStorage

logger = logging.getLogger(__name__)
PARSER_VERSION = 'pypdf-page-text-v1'
CHUNK_SIZE = 2_000


def extract_pages(path: Path) -> list[tuple[int, str]]:
    process = subprocess.run(
        [sys.executable, '-m', 'app.workers.pdf_text', str(path)],
        capture_output=True, timeout=40, check=True,
    )
    return cast(list[tuple[int, str]], json.loads(process.stdout))


def process_one(db: Session, storage: LocalStorage) -> bool:
    jobs = ingestion_jobs
    now = datetime.now(UTC)
    eligible = (
        jobs.c.state.in_(('queued', 'retrying')),
        or_(jobs.c.retry_at.is_(None), jobs.c.retry_at <= now),
        Workspace.status == 'active',
        Document.status == 'active',
    )
    scope = jobs.join(Workspace, Workspace.id == jobs.c.workspace_id).join(
        Document, (Document.id == jobs.c.document_id) & (Document.workspace_id == jobs.c.workspace_id),
    )
    with db.begin():
        # Use the same workspace lock as upload and deletion. A crashed worker rolls back its claim.
        candidate = db.execute(select(jobs.c.id).select_from(scope).where(*eligible)
                               .order_by(jobs.c.created_at, jobs.c.id).limit(1)
                               .with_for_update(of=Workspace, skip_locked=True)).scalar_one_or_none()
        if candidate is None:
            return False
        job = db.execute(select(jobs).select_from(scope).where(jobs.c.id == candidate, *eligible)
                         ).mappings().one_or_none()
        if job is None:
            return True
        document = db.get(Document, job['document_id'])
        assert document is not None
        attempts = job['attempts'] + 1
        try:
            pages = extract_pages(storage.path(document.workspace_id, document.id))
        except subprocess.CalledProcessError:
            db.execute(update(jobs).where(jobs.c.id == candidate).values(
                state='failed', attempts=attempts, retry_at=None,
            ))
            return True
        except (OSError, subprocess.TimeoutExpired):
            db.execute(update(jobs).where(jobs.c.id == candidate).values(
                state='retrying' if attempts < 3 else 'failed', attempts=attempts,
                retry_at=now + timedelta(minutes=attempts) if attempts < 3 else None,
            ))
            return True

        db.execute(delete(chunks).where(
            chunks.c.workspace_id == document.workspace_id, chunks.c.document_id == document.id,
            chunks.c.version == document.active_version,
        ))
        values: list[dict[str, object]] = []
        for number, page_text in pages:
            for offset in range(0, len(page_text), CHUNK_SIZE):
                value = page_text[offset:offset + CHUNK_SIZE]
                values.append({
                    'workspace_id': document.workspace_id, 'document_id': document.id,
                    'version': document.active_version, 'ordinal': len(values),
                    'page_start': number, 'page_end': number, 'text': value,
                    'content_hash': sha256(value.encode()).hexdigest(), 'parser_version': PARSER_VERSION,
                })
        db.execute(insert(chunks), values)
        document.parser_version = PARSER_VERSION
        db.execute(update(jobs).where(jobs.c.id == candidate).values(
            state='succeeded', attempts=attempts, progress=100, retry_at=None,
        ))
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true', help='Process at most one eligible PDF')
    args = parser.parse_args()
    storage = document_storage()
    while True:
        try:
            with Session(engine()) as db:
                did_work = process_one(db, storage)
        except OperationalError:
            if args.once:
                raise
            logger.warning('Database unavailable, retrying ingestion')
            did_work = False
        if args.once:
            return
        if not did_work:
            sleep(3)


if __name__ == '__main__':
    main()
