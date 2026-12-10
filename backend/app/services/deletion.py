"""Retryable cleanup of current relational and local storage resources.
Future vector/cache/job adapters must be supplied before enabling ingestion.
"""
from collections.abc import Callable
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Document, OutboxEvent, User, Workspace
from app.db.research_schema import (
    chunks,
    claim_evidence,
    evidence_claims,
    report_revisions,
    reports,
)
from app.services.storage import LocalStorage


def process_workspace(db: Session, target: UUID, storage: LocalStorage, purge_derived: Callable[[UUID], None]) -> bool:
    """Caller owns transaction. Derived purge must be idempotent and raise on failure."""
    event = db.scalar(select(OutboxEvent).where(OutboxEvent.kind == 'delete_workspace', OutboxEvent.target_id == target).with_for_update())
    if event is None:
        return False
    workspace = db.scalar(select(Workspace).where(Workspace.id == target).with_for_update())
    if workspace is not None and workspace.status != 'deleting':
        return False
    purge_derived(target)
    for doc in db.scalars(select(Document).where(Document.workspace_id == target)):
        storage.delete(target, doc.id)
    storage.delete_workspace(target)
    if workspace is not None:
        db.delete(workspace)
    db.delete(event)
    db.flush()
    return True


def process_account(db: Session, target: UUID) -> bool:
    event = db.scalar(select(OutboxEvent).where(OutboxEvent.kind == 'delete_account', OutboxEvent.target_id == target).with_for_update())
    if event is None:
        return False
    user = db.scalar(select(User).where(User.id == target).with_for_update())
    if user is not None and user.status != 'disabled':
        return False
    if db.scalar(select(Workspace.id).where(Workspace.owner_id == target).limit(1)) is not None:
        return False
    if user is not None:
        db.delete(user)
    db.delete(event)
    db.flush()
    return True


def process_document(db: Session, workspace_id: UUID, document_id: UUID, storage: LocalStorage,
                     purge_document: Callable[[UUID, UUID], None]) -> bool:
    """Remove one document without touching other documents in its workspace."""
    event = db.scalar(select(OutboxEvent).where(OutboxEvent.kind == 'delete_document',
        OutboxEvent.target_id == document_id, OutboxEvent.workspace_id == workspace_id).with_for_update())
    if event is None:
        return False
    # All future ingestion mutations must acquire this same workspace fence.
    db.scalar(select(Workspace).where(Workspace.id == workspace_id).with_for_update())
    doc = db.scalar(select(Document).where(Document.id == document_id).with_for_update())
    if doc is not None and (doc.workspace_id != workspace_id or doc.status != 'deleting'):
        raise ValueError('Deletion scope mismatch')
    purge_document(workspace_id, document_id)
    storage.delete(workspace_id, document_id)
    if doc is not None:
        affected = select(report_revisions.c.report_id).join(
            evidence_claims, evidence_claims.c.report_revision_id == report_revisions.c.id,
        ).join(claim_evidence, claim_evidence.c.claim_id == evidence_claims.c.id).join(
            chunks, chunks.c.id == claim_evidence.c.chunk_id,
        ).where(report_revisions.c.workspace_id == workspace_id, chunks.c.workspace_id == workspace_id,
                chunks.c.document_id == document_id)
        db.execute(delete(reports).where(reports.c.workspace_id == workspace_id, reports.c.id.in_(affected)))
        db.delete(doc)
    db.delete(event)
    db.flush()
    return True
