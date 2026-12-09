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
from app.security.routes import identity

router = APIRouter(prefix='/api/v1/discovery', dependencies=[Depends(identity)])
_discovery = ArxivDiscovery(httpx.Client(timeout=8, follow_redirects=False, trust_env=False))


def arxiv_discovery() -> ArxivDiscovery:
    return _discovery


@router.get('/search')
def search(
    query: Annotated[str, Query(min_length=1, max_length=200)],
    provider: Annotated[ArxivDiscovery, Depends(arxiv_discovery)],
    cursor: Annotated[int, Query(ge=0, lt=MAX_RESULTS)] = 0,
    limit: Annotated[int, Query(ge=1, le=25)] = 10,
) -> SearchPage:
    if not query.strip():
        raise HTTPException(422, 'Search query is required')
    try:
        return provider.search(query, cursor, limit)
    except ProviderBusy:
        raise HTTPException(429, 'Paper discovery is rate limited', headers={'Retry-After': '3'}) from None
    except ProviderUnavailable:
        raise HTTPException(502, 'Paper discovery provider unavailable') from None
