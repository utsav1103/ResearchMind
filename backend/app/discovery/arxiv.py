"""Bounded arXiv metadata discovery through the public Atom API."""

import re
from threading import Lock
from time import monotonic
from xml.etree.ElementTree import ParseError

import httpx
from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from pydantic import BaseModel

ENDPOINT = 'https://export.arxiv.org/api/query'
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_RESULTS = 1000
NAMESPACES = {
    'atom': 'http://www.w3.org/2005/Atom',
    'arxiv': 'http://arxiv.org/schemas/atom',
    'search': 'http://a9.com/-/spec/opensearch/1.1/',
}
ARXIV_ID = re.compile(
    r'https?://arxiv\.org/abs/((?:\d{4}\.\d{4,5}|[a-z][a-z.-]*/\d{7}))(?:v\d+)?',
    re.IGNORECASE,
)


class ProviderUnavailable(Exception):
    """The provider returned an unavailable or invalid response."""


class ProviderBusy(Exception):
    """The provider or this process is limiting requests."""


class Paper(BaseModel):
    provider: str = 'arxiv'
    identifier: str
    title: str
    authors: list[str]
    year: int | None
    doi: str | None
    url: str
    access_status: str = 'metadata_only'


class SearchPage(BaseModel):
    records: list[Paper]
    next_cursor: int | None


class ArxivDiscovery:
    def __init__(self, client: httpx.Client) -> None:
        self.client = client
        self._lock = Lock()
        self._next_request = 0.0

    def search(self, query: str, cursor: int, limit: int) -> SearchPage:
        # Send a literal phrase rather than accepting arbitrary provider query syntax.
        phrase = ' '.join(query.replace('"', ' ').replace('\\', ' ').split())
        if not phrase or cursor >= MAX_RESULTS:
            return SearchPage(records=[], next_cursor=None)

        with self._lock:
            now = monotonic()
            if now < self._next_request:
                raise ProviderBusy
            self._next_request = now + 3

        limit = min(limit, MAX_RESULTS - cursor)
        try:
            with self.client.stream(
                'GET',
                ENDPOINT,
                params={'search_query': f'all:"{phrase}"', 'start': cursor, 'max_results': limit},
            ) as response:
                if response.status_code == 429:
                    raise ProviderBusy
                response.raise_for_status()
                content = bytearray()
                for chunk in response.iter_bytes(chunk_size=65536):
                    content.extend(chunk)
                    if len(content) > MAX_RESPONSE_BYTES:
                        raise ProviderUnavailable
            root = fromstring(bytes(content), forbid_dtd=True)
            total = int(root.findtext('search:totalResults', namespaces=NAMESPACES) or '')
        except (httpx.HTTPError, ParseError, DefusedXmlException, ValueError) as error:
            raise ProviderUnavailable from error

        entries = root.findall('atom:entry', NAMESPACES)
        records: list[Paper] = []
        seen: set[str] = set()
        for entry in entries:
            identifier_url = entry.findtext('atom:id', '', NAMESPACES)
            match = ARXIV_ID.fullmatch(identifier_url)
            title = ' '.join(entry.findtext('atom:title', '', NAMESPACES).split())
            if match is None or not title:
                continue
            identifier = match[1].lower()
            if identifier in seen:
                continue
            seen.add(identifier)
            published = entry.findtext('atom:published', '', NAMESPACES)
            year = published[:4]
            doi = entry.findtext('arxiv:doi', '', NAMESPACES).strip().lower()
            records.append(Paper(
                identifier=identifier,
                title=title,
                authors=[
                    name for author in entry.findall('atom:author', NAMESPACES)
                    if (name := ' '.join(author.findtext('atom:name', '', NAMESPACES).split()))
                ],
                year=int(year) if re.fullmatch(r'[0-9]{4}', year) else None,
                doi=doi or None,
                url=f'https://arxiv.org/abs/{identifier}',
            ))

        following = cursor + len(entries)
        return SearchPage(
            records=records,
            next_cursor=following if entries and following < min(total, MAX_RESULTS) else None,
        )
