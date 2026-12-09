"""Bounded extraction in a separately timed process."""
import json
import sys
from pathlib import Path

from pypdf import PdfReader

MAX_PAGES = 500
MAX_TEXT = 2_000_000


def extract(path: Path) -> list[tuple[int, str]]:
    reader = PdfReader(path)
    if reader.is_encrypted or len(reader.pages) > MAX_PAGES:
        raise ValueError('Unsupported PDF')
    pages: list[tuple[int, str]] = []
    size = 0
    for number, page in enumerate(reader.pages, 1):
        value = ' '.join(page.extract_text().replace('\x00', '').split())
        size += len(value)
        if size > MAX_TEXT:
            raise ValueError('PDF text limit exceeded')
        if value:
            pages.append((number, value))
    if not pages:
        raise ValueError('PDF has no extractable text')
    return pages


if __name__ == '__main__':
    print(json.dumps(extract(Path(sys.argv[1]))))
