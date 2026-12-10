"""Run research jobs, vector indexing, and deletion cleanup."""

import argparse
import logging
from time import sleep

from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.db.connection import engine
from app.db.models import Document, Workspace
from app.discovery.documents import document_storage
from app.research.jobs import process_research_job
from app.research.vectors import VectorIndex, VectorUnavailable
from app.workers.cleanup import cleanup_batch

logger = logging.getLogger(__name__)


def index_one(vectors: VectorIndex) -> bool:
    with Session(engine()) as db, db.begin():
        if not vectors.enabled:
            return False
        document = db.scalar(select(Document).join(Workspace, Workspace.id == Document.workspace_id).where(
            Workspace.status == 'active', Document.status == 'active', Document.parser_version.is_not(None),
            or_(Document.embedding_version.is_(None), Document.embedding_version != vectors.version),
        ).order_by(Document.id).limit(1).with_for_update(of=Workspace, skip_locked=True))
        if document is None:
            return False
        vectors.index(db, document)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    storage = document_storage()
    vectors = VectorIndex()
    while True:
        work = False
        try:
            bind = engine()
            work = process_research_job(bind)
            cleanup = cleanup_batch(sessionmaker(bind), storage, vectors.purge, limit=3, purge_document=vectors.purge)
            work = bool(cleanup['completed']) or work
            work = index_one(vectors) or work
        except (SQLAlchemyError, VectorUnavailable):
            if args.once:
                raise
            logger.warning('Research worker waiting after database or vector service failure')
            sleep(10)
        if args.once:
            return
        if not work:
            sleep(3)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    main()
