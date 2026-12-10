"""Workspace labels for uploaded and imported documents."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StringConstraints
from sqlalchemy import Column, Table, delete, insert, select

from app.db.research_schema import (
    collection_documents,
    collections,
    document_tags,
    tags,
)
from app.security.authorization import document_allowed
from app.security.routes import DB, Identity, Mutation, authorized

router = APIRouter(prefix='/api/v1/workspaces/{workspace_id}/documents/{document_id}')


class Label(BaseModel):
    kind: Literal['tag', 'collection']
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


def label_tables(kind: str) -> tuple[Table, Table, Column[UUID]]:
    if kind == 'tag':
        return tags, document_tags, document_tags.c.tag_id
    return collections, collection_documents, collection_documents.c.collection_id


@router.get('/labels')
def read_labels(workspace_id: UUID, document_id: UUID, actor: Identity, db: DB) -> list[Label]:
    if not document_allowed(db, actor[0].id, workspace_id, document_id):
        raise HTTPException(404, 'Document not found')
    result: list[Label] = []
    for kind in ('tag', 'collection'):
        table, link, ref = label_tables(kind)
        rows = db.scalars(select(table.c.name).join(link, link.c.workspace_id == table.c.workspace_id)
                          .where(table.c.id == ref, link.c.workspace_id == workspace_id,
                                 link.c.document_id == document_id).order_by(table.c.name).limit(50))
        result.extend(Label.model_validate({'kind': kind, 'name': name}) for name in rows)
    return result


@router.put('/labels', status_code=204)
@router.delete('/labels', status_code=204)
def change_label(workspace_id: UUID, document_id: UUID, body: Label, actor: Mutation, db: DB,
                 request: Request) -> None:
    authorized(db, actor[0], workspace_id, write=True)
    if not document_allowed(db, actor[0].id, workspace_id, document_id):
        raise HTTPException(404, 'Document not found')
    table, link, ref = label_tables(body.kind)
    label_id = db.scalar(select(table.c.id).where(table.c.workspace_id == workspace_id, table.c.name == body.name))
    if request.method == 'DELETE':
        if label_id is not None:
            db.execute(delete(link).where(link.c.workspace_id == workspace_id,
                                         link.c.document_id == document_id, ref == label_id))
    else:
        if label_id is None:
            label_id = db.scalar(insert(table).values(workspace_id=workspace_id, name=body.name).returning(table.c.id))
        if db.scalar(select(link.c.id).where(link.c.workspace_id == workspace_id,
                                           link.c.document_id == document_id, ref == label_id)) is None:
            db.execute(insert(link).values(**{'workspace_id': workspace_id, 'document_id': document_id,
                                              ref.name: label_id}))
    db.commit()
