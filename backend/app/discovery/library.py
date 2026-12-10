from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import delete, func, insert, or_, select

from app.db.research_schema import workspace_papers
from app.discovery.arxiv import ARXIV_ID, Paper
from app.discovery.providers import external_link
from app.security.routes import DB, Identity, Mutation, authorized

router = APIRouter(prefix='/api/v1/workspaces/{workspace_id}/library')


class SavePaper(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    identifier: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=500)
    authors: list[Annotated[str, StringConstraints(min_length=1, max_length=255)]] = Field(max_length=300)
    year: int | None = Field(default=None, ge=1, le=9999)
    doi: str | None = Field(default=None, max_length=255)


def arxiv_identifier(identifier: str) -> str:
    normalized = identifier.lower()
    match = ARXIV_ID.fullmatch(f'https://arxiv.org/abs/{normalized}')
    if match is None:
        raise HTTPException(422, 'Invalid arXiv identifier')
    return match[1]


def saved_identifier(raw: str) -> str:
    identifier = raw.lower()
    return identifier if external_link(identifier) else arxiv_identifier(identifier)


def saved_paper(identifier: str, title: str, authors: list[str], year: int | None, doi: str | None) -> Paper:
    provider, url = external_link(identifier) or ('arxiv', f'https://arxiv.org/abs/{identifier}')
    return Paper(provider=provider, identifier=identifier, title=title, authors=authors, year=year, doi=doi, url=url)


@router.get('')
def list_papers(
    workspace_id: UUID, actor: Identity, db: DB, response: Response,
    after: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[Paper]:
    authorized(db, actor[0], workspace_id)
    table = workspace_papers
    query = select(table).where(table.c.workspace_id == workspace_id)
    if after is not None:
        query = query.where(table.c.identifier > saved_identifier(after))
    rows = db.execute(query.order_by(table.c.identifier).limit(limit + 1)).mappings().all()
    if len(rows) > limit:
        response.headers['X-Next-Cursor'] = rows[limit - 1]['identifier']
    return [saved_paper(row['identifier'], row['title'], row['authors'], row['year'], row['doi'])
            for row in rows[:limit]]


@router.put('', status_code=204)
def save_paper(workspace_id: UUID, body: SavePaper, actor: Mutation, db: DB) -> None:
    authorized(db, actor[0], workspace_id, write=True)
    identifier = saved_identifier(body.identifier)
    table = workspace_papers
    existing = db.scalar(select(table.c.identifier).where(
        table.c.workspace_id == workspace_id,
        or_(table.c.identifier == identifier, func.lower(table.c.doi) == body.doi.lower())
        if body.doi else table.c.identifier == identifier,
    ))
    if existing is None:
        db.execute(insert(table).values(workspace_id=workspace_id, **body.model_dump(exclude={'identifier'}),
                                        identifier=identifier))
        db.commit()


@router.delete('', status_code=204)
def remove_paper(
    workspace_id: UUID, actor: Mutation, db: DB,
    identifier: Annotated[str, Query(min_length=1, max_length=64)],
) -> None:
    authorized(db, actor[0], workspace_id, write=True)
    table = workspace_papers
    db.execute(delete(table).where(table.c.workspace_id == workspace_id,
                                   table.c.identifier == saved_identifier(identifier)))
    db.commit()
