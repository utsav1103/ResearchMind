"""Fail-closed workspace lookup; administrator role grants no bypass."""
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Membership, User, Workspace


def workspace_role(db: Session, user_id: UUID, workspace_id: UUID) -> str | None:
    return db.scalar(
        select(Membership.role)
        .join(Workspace, Workspace.id == Membership.workspace_id)
        .join(User, User.id == Membership.user_id)
        .where(Membership.user_id == user_id, Membership.workspace_id == workspace_id,
               Workspace.status == 'active', User.status == 'active')
    )


def document_allowed(db: Session, user_id: UUID, workspace_id: UUID, document_id: UUID) -> bool:
    from app.db.models import Document, DocumentGrant

    role = workspace_role(db, user_id, workspace_id)
    if role is None:
        return False
    query = select(Document.id).where(Document.id == document_id, Document.workspace_id == workspace_id, Document.status == 'active')
    if role != 'owner':
        query = query.join(DocumentGrant, (DocumentGrant.workspace_id == Document.workspace_id) & (DocumentGrant.document_id == Document.id)).where(DocumentGrant.user_id == user_id)
    return db.scalar(query) is not None
