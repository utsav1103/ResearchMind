# ResearchMind-AI

Phase 3 is in progress. The FastAPI backend supports login, workspaces, and arXiv metadata search. The React frontend currently checks the API connection. See [project status](PROJECT_STATUS.md) for progress.

## Local setup on Windows

Use PowerShell, Python 3.12, Node.js 22, and a development PostgreSQL database.

From the repository root, go to `backend` and create `.env` from the example if you have not already set it up:

```powershell
cd backend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Set `RESEARCHMIND_DATABASE_URL` in `backend/.env`. For Neon, copy the direct URL and change the prefix to `postgresql+psycopg://`. Keep the database name and SSL options Neon provides. Set `RESEARCHMIND_ORIGIN` to the exact frontend URL. The example uses `http://localhost:5173`. Git ignores `.env`.

### Backend with Python and pip

```powershell
py -3.12 -m venv .venv-pip
$python = ".\.venv-pip\Scripts\python.exe"
$dotenv = ".\.venv-pip\Scripts\dotenv.exe"

& $python -c "import subprocess, sys, tomllib; deps = tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies']; subprocess.check_call([sys.executable, '-m', 'pip', 'install', *deps, 'python-dotenv[cli]'])"
& $dotenv -f .env run -- $python -m alembic upgrade head
& $dotenv -f .env run -- $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

### Backend with uv

Alternatively, run these commands from `backend` to install from the lockfile:

```powershell
uv sync --locked --python 3.12
uv run --locked --env-file .env alembic upgrade head
uv run --locked --env-file .env uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

### Frontend and smoke test

Open a second PowerShell window at the repository root:

```powershell
cd frontend
npm ci
npm run dev
```

Open [the frontend](http://localhost:5173) and check for `Backend 0.1.0 — 3 (incomplete)`. The [API status endpoint](http://127.0.0.1:8000/api/v1/status) should report phase `3`. Readiness currently returns HTTP 503 while the remaining infrastructure is pending.

After login, call `GET /api/v1/discovery/search?query=attention&limit=10` with the session cookie. The API returns arXiv metadata and a cursor when another page is available. PDF import, uploads, background ingestion, and AI generation are pending.

## Checks

From `backend`, run `uv run --locked pytest -q`, `uv run --locked ruff check .`, and `uv run --locked mypy app`. See [database acceptance](docs/PHASE2_ACCEPTANCE.md) for the live PostgreSQL suite. From `frontend`, run `npm run build`.
