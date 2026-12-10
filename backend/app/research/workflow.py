"""Bounded research graph over explicitly selected workspace evidence."""

from collections.abc import Callable
from typing import TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

from app.research.evidence import (
    Answer,
    Evidence,
    ModelAnswer,
    fuse,
    lexical,
    verify,
    visible_chunks,
)
from app.research.models import generate
from app.research.vectors import VectorIndex


class ResearchInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    question: str = Field(min_length=2, max_length=1200)
    mode: str = Field(default='answer', pattern='^(answer|summary|comparison)$')
    documents: list[UUID] = Field(default_factory=list, max_length=4)
    # Accept payloads saved before Gemini became the only generation provider.
    allow_cloud: bool = Field(default=False, exclude=True)
    previous_question: str = Field(default='', max_length=1200)

    @model_validator(mode='after')
    def check_documents(self) -> 'ResearchInput':
        if len(set(self.documents)) != len(self.documents):
            raise ValueError('Select distinct papers')
        if self.mode == 'summary' and len(self.documents) != 1:
            raise ValueError('Select one PDF for a summary')
        if self.mode == 'comparison' and len(self.documents) < 2:
            raise ValueError('Select at least two PDFs for a comparison')
        return self


class State(TypedDict, total=False):
    evidence: list[Evidence]
    generated: ModelAnswer
    answer: Answer


class ResearchCancelled(Exception):
    """The worker no longer owns the active job."""


def valid_sources(db: Session, workspace: UUID, user: UUID, answer: Answer) -> bool:
    wanted = {item.source.id for item in answer.findings}
    query = visible_chunks(db, workspace, user)
    found = set(db.scalars(query.with_only_columns(query.selected_columns.id)
                          .where(query.selected_columns.id.in_(wanted))).all())
    return wanted == found


def run_research(
    db: Session, workspace: UUID, user: UUID, spec: ResearchInput,
    progress: Callable[[int], bool] | None = None,
) -> Answer:
    def checkpoint(value: int) -> None:
        if progress is not None and not progress(value):
            raise ResearchCancelled

    def retrieve(state: State) -> dict[str, object]:
        checkpoint(15)
        sparse = lexical(db, workspace, user, spec.question, spec.documents, spec.mode)
        if spec.mode == 'answer':
            expanded = f'{spec.question} {spec.previous_question}'.strip()
            dense = VectorIndex().search(db, workspace, user, expanded, spec.documents)
            rankings = [sparse, dense]
            if spec.previous_question:
                rankings.append(lexical(db, workspace, user, expanded, spec.documents, spec.mode))
            return {'evidence': fuse(rankings)}
        covered = {item.document_id for item in sparse}
        return {'evidence': sparse if covered == set(spec.documents) else []}

    def analyze(state: State) -> dict[str, object]:
        checkpoint(45)
        evidence = state['evidence']
        objective = spec.question
        if spec.previous_question and spec.mode == 'answer':
            objective = f'Previous question: {spec.previous_question}\nCurrent question: {objective}'
        return {'generated': generate(objective, spec.mode, evidence)
                if evidence else ModelAnswer(claims=[])}

    def validate(state: State) -> dict[str, object]:
        checkpoint(80)
        answer = verify(state['generated'], state['evidence'])
        if not valid_sources(db, workspace, user, answer):
            return {'answer': Answer(findings=[], abstained=True)}
        return {'answer': answer}

    graph = StateGraph(State)
    graph.add_node('retrieve', retrieve)
    graph.add_node('analyze', analyze)
    graph.add_node('verify', validate)
    graph.add_edge(START, 'retrieve')
    graph.add_edge('retrieve', 'analyze')
    graph.add_edge('analyze', 'verify')
    graph.add_edge('verify', END)
    with tracing_context(enabled=False):
        return graph.compile().invoke({}, config={'recursion_limit': 8})['answer']
