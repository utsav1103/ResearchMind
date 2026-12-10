"""Metadata-only discovery through fixed OpenAlex and Semantic Scholar APIs."""

import os
import re
from typing import Literal

import httpx

from app.discovery.arxiv import (
    MAX_RESULTS,
    Paper,
    ProviderBusy,
    ProviderUnavailable,
    SearchPage,
)

Provider = Literal['arxiv', 'openalex', 'semantic_scholar']
OPENALEX_ID = re.compile(r'openalex:(w[0-9]{1,20})')
SCHOLAR_ID = re.compile(r'scholar:([0-9a-f]{40})')


def external_link(identifier: str) -> tuple[str, str] | None:
    if match := OPENALEX_ID.fullmatch(identifier):
        return 'openalex', f'https://openalex.org/{match[1].upper()}'
    if match := SCHOLAR_ID.fullmatch(identifier):
        return 'semantic_scholar', f'https://www.semanticscholar.org/paper/{match[1]}'
    return None


def external_search(
    provider: Literal['openalex', 'semantic_scholar'], query: str, cursor: int, limit: int,
    author: str | None, year: int | None,
) -> SearchPage:
    if provider == 'openalex' and cursor % limit:
        return SearchPage(records=[], next_cursor=None)
    page_number = cursor // limit + 1
    max_items = min(limit, MAX_RESULTS - cursor)
    params: dict[str, str | int] = {}
    headers: dict[str, str] = {}
    if provider == 'openalex':
        key = os.getenv('OPENALEX_API_KEY')
        if key:
            params['api_key'] = key
        endpoint = 'https://api.openalex.org/works'
        params.update(search=query, page=page_number, **{'per-page': limit})
        if year is not None:
            params['filter'] = f'publication_year:{year}'
    else:
        key = os.getenv('SEMANTIC_SCHOLAR_API_KEY')
        if key:
            headers['x-api-key'] = key
        endpoint = 'https://api.semanticscholar.org/graph/v1/paper/search'
        params.update(query=query, offset=cursor, limit=limit, fields='paperId,title,year,authors,externalIds')
        if year is not None:
            params['year'] = year

    try:
        response = httpx.get(endpoint, params=params, headers=headers, timeout=8, follow_redirects=False)
        if response.status_code == 429:
            raise ProviderBusy
        response.raise_for_status()
        payload = response.json()
        rows = payload['results'] if provider == 'openalex' else payload['data']
        total = int(payload['meta']['count'] if provider == 'openalex' else payload['total'])
        records = []
        seen = set()
        for row in rows[:max_items]:
            if provider == 'openalex':
                identifier = 'openalex:' + row['id'].rsplit('/', 1)[-1].lower()
                authors = [(author.get('author') or {}).get('display_name') for author in row.get('authorships', [])]
                doi = (row.get('doi') or '').removeprefix('https://doi.org/')
                publication_year = row.get('publication_year')
            else:
                identifier = 'scholar:' + row['paperId'].lower()
                authors = [author.get('name') for author in row.get('authors', [])]
                doi = (row.get('externalIds') or {}).get('DOI')
                publication_year = row.get('year')
            link = external_link(identifier)
            title = (row.get('title') or '').strip()[:500]
            names = [name.strip()[:255] for name in authors[:300] if isinstance(name, str) and name.strip()]
            if link is None or not title or (author and not any(author.casefold() in name.casefold() for name in names)):
                continue
            key_id = doi.strip().lower() if doi else identifier
            if key_id in seen:
                continue
            seen.add(key_id)
            records.append(Paper(
                provider=link[0], identifier=identifier, title=title, authors=names,
                year=publication_year, doi=doi[:255] if doi else None, url=link[1],
            ))
        following = cursor + min(len(rows), max_items)
        return SearchPage(records=records, next_cursor=following if rows and following < min(total, MAX_RESULTS) else None)
    except (httpx.HTTPError, TypeError, KeyError, AttributeError, ValueError) as error:
        raise ProviderUnavailable from error
