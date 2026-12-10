from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query

from app.discovery.arxiv import (
    MAX_RESULTS,
    ArxivDiscovery,
    ProviderBusy,
    ProviderUnavailable,
    SearchPage,
)
from app.discovery.providers import Provider, external_search
from app.security.routes import identity

router = APIRouter(prefix='/api/v1/discovery', dependencies=[Depends(identity)])
_discovery = ArxivDiscovery(httpx.Client(timeout=8, follow_redirects=False, trust_env=False))


def arxiv_discovery() -> ArxivDiscovery:
    return _discovery


@router.get('/search')
def search(
    query: Annotated[str, Query(min_length=1, max_length=200)],
    arxiv: Annotated[ArxivDiscovery, Depends(arxiv_discovery)],
    cursor: Annotated[int, Query(ge=0, lt=MAX_RESULTS)] = 0,
    limit: Annotated[int, Query(ge=1, le=25)] = 10,
    provider: Provider = 'arxiv',
    author: Annotated[str | None, Query(max_length=100)] = None,
    year: Annotated[int | None, Query(ge=1000, le=9999)] = None,
) -> SearchPage:
    if not query.strip():
        raise HTTPException(422, 'Search query is required')
    try:
        if provider != 'arxiv':
            return external_search(provider, query, cursor, limit, author, year)
        page = arxiv.search(query, cursor, limit)
        if author or year:
            page.records = [paper for paper in page.records if
                            (year is None or paper.year == year) and
                            (not author or any(author.casefold() in name.casefold() for name in paper.authors))]
        return page
    except ProviderBusy:
        raise HTTPException(429, 'Paper discovery is rate limited', headers={'Retry-After': '3'}) from None
    except ProviderUnavailable:
        raise HTTPException(502, 'Paper discovery provider unavailable') from None
