"""Authorize and rank current text chunks, then verify citations server-side."""

import re
from collections import Counter
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import Select, false, func, select
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentGrant
from app.db.research_schema import chunks
from app.security.authorization import workspace_role

WORD = re.compile(r'[^\W_]+', re.UNICODE)
NUMBER = re.compile(r'\d+(?:[.,]\d+)*%?')
STOP = frozenset(['a', 'an', 'and', 'are', 'as', 'at', 'about', 'be', 'by', 'compare', 'did', 'do', 'does', 'for', 'from', 'how', 'i', 'in', 'is', 'it', 'of', 'on', 'or', 'paper', 'papers', 'research', 'show', 'summarize', 'than', 'that', 'the', 'their', 'this', 'to', 'use', 'was', 'what', 'were', 'which', 'who', 'why', 'with'])


class Evidence(BaseModel):
    id: UUID
    document_id: UUID
    title: str
    page: int
    text: str


class Claim(BaseModel):
    text: str = Field(min_length=1, max_length=700)
    source: int = Field(ge=1, le=12)
    quote: str = Field(min_length=12, max_length=600)


class ModelAnswer(BaseModel):
    claims: list[Claim] = Field(max_length=12)


class Finding(BaseModel):
    text: str
    quote: str
    source: Evidence


class Answer(BaseModel):
    findings: list[Finding]
    abstained: bool
    dropped_claims: int = 0


def words(value: str) -> list[str]:
    return [word for word in WORD.findall(value.casefold()) if word not in STOP][:100]


def visible_chunks(db: Session, workspace: UUID, user: UUID) -> Select:
    role = workspace_role(db, user, workspace)
    query = select(
        chunks.c.id, chunks.c.document_id, Document.title, chunks.c.page_start.label('page'), chunks.c.text,
    ).join(Document, (Document.id == chunks.c.document_id) & (Document.workspace_id == chunks.c.workspace_id)
           ).where(chunks.c.workspace_id == workspace, Document.status == 'active',
                   Document.active_version == chunks.c.version)
    if role is None:
        return query.where(false())
    if role != 'owner':
        query = query.join(DocumentGrant, (DocumentGrant.workspace_id == chunks.c.workspace_id)
                           & (DocumentGrant.document_id == chunks.c.document_id)
                           ).where(DocumentGrant.user_id == user)
    return query


def rank_lexically(question: str, candidates: list[Evidence]) -> list[Evidence]:
    terms = set(words(question))
    if not terms:
        return []
    scored = []
    for item in candidates:
        counts = Counter(word for word in WORD.findall((item.title + ' ' + item.text).casefold()) if word in terms)
        score = sum(min(counts[term], 3) for term in terms)
        if score:
            scored.append((score, item))
    return [item for _, item in sorted(scored, key=lambda row: -row[0])]


def lexical(
    db: Session, workspace: UUID, user: UUID, question: str, documents: list[UUID], mode: str,
) -> list[Evidence]:
    query = visible_chunks(db, workspace, user)
    if documents:
        query = query.where(chunks.c.document_id.in_(documents))
    if mode in ('summary', 'comparison'):
        # Give each explicitly selected paper representation in the model context.
        return [Evidence.model_validate(dict(row)) for doc in documents for row in
                db.execute(query.where(chunks.c.document_id == doc)
                           .order_by(chunks.c.ordinal).limit(3)).mappings()]
    terms = list(dict.fromkeys(word for word in words(question) if len(word) > 1))[:24]
    if not terms:
        return []
    if db.get_bind().dialect.name == 'postgresql':
        vector = func.to_tsvector('english', Document.title + ' ' + chunks.c.text)
        tsquery = func.to_tsquery('english', ' | '.join(terms))
        ranked = query.where(vector.bool_op('@@')(tsquery)).order_by(
            func.ts_rank_cd(vector, tsquery).desc(), chunks.c.id,
        ).limit(30)
        return [Evidence.model_validate(dict(row)) for row in db.execute(ranked).mappings()]
    rows = db.execute(query.order_by(chunks.c.id).limit(1000)).mappings()
    return rank_lexically(question, [Evidence.model_validate(dict(row)) for row in rows])[:30]


def fuse(rankings: list[list[Evidence]], limit: int = 8) -> list[Evidence]:
    scores: dict[UUID, float] = {}
    records: dict[UUID, Evidence] = {}
    for ranking in rankings:
        for position, item in enumerate(ranking, 1):
            records[item.id] = item
            scores[item.id] = scores.get(item.id, 0) + 1 / (60 + position)
    return [records[item] for item in sorted(scores, key=lambda item: (-scores[item], str(item)))[:limit]]


def verify(model: ModelAnswer, evidence: list[Evidence]) -> Answer:
    findings = []
    for claim in model.claims:
        if claim.source > len(evidence):
            continue
        source = evidence[claim.source - 1]
        quote = ' '.join(claim.quote.split())
        if len(quote) < 12 or quote not in ' '.join(source.text.split()):
            continue
        if not set(NUMBER.findall(claim.text)).issubset(NUMBER.findall(quote)):
            continue
        findings.append(Finding(text=claim.text, quote=quote, source=source))
    return Answer(findings=findings, abstained=not findings, dropped_claims=len(model.claims) - len(findings))
