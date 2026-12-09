#!/usr/bin/env bash
# Run only with a fresh, disposable database. Never use real/private data.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../backend"
: "${RESEARCHMIND_TEST_POSTGRES_URL:?Set a fresh disposable researchmind_test PostgreSQL URL}"
export RESEARCHMIND_DATABASE_URL="$RESEARCHMIND_TEST_POSTGRES_URL"
export RESEARCHMIND_ENV=test
# Refuse destructive migration roundtrip if any existing table is present.
uv run --locked --python 3.12 python - <<'PY'
import os
import sys
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url
url = make_url(os.environ['RESEARCHMIND_DATABASE_URL'])
assert sys.version_info[:2] == (3, 12), 'Python 3.12 required'
assert url.drivername == 'postgresql+psycopg', 'psycopg PostgreSQL required'
assert (url.database or '').startswith('researchmind_test'), 'Dedicated researchmind_test database required'
engine = create_engine(url)
try:
    assert not inspect(engine).get_table_names(), 'Database must be empty; refusing destructive roundtrip'
finally:
    engine.dispose()
PY
uv run --locked alembic upgrade head
uv run --locked alembic downgrade base
uv run --locked alembic upgrade head
uv run --locked alembic check
report=$(mktemp)
trap 'rm -f "$report"' EXIT
uv run --locked pytest -q -rs --junitxml="$report"
uv run --locked python - "$report" <<'PY'
import sys
from xml.etree import ElementTree as ET
root = ET.parse(sys.argv[1]).getroot()
assert not root.findall('.//skipped'), 'Acceptance cannot count skipped tests as passes'
PY
uv run --locked ruff check .
uv run --locked mypy app
uv pip check
