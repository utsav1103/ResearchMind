# ResearchMind-AI

Phase 3 is in progress. The React frontend supports account registration, sign-in, workspace creation and listing, arXiv metadata search, and workspace libraries. See [project status](PROJECT_STATUS.md) for progress.

## Local setup on Windows

Use PowerShell, Python 3.12, Node.js 22, and a development PostgreSQL database.

From the repository root, go to `backend` and create `.env` from the example if you have not already set it up:

```powershell
cd backend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Set `RESEARCHMIND_DATABASE_URL` in `backend/.env`. The app accepts `postgresql://` and `postgresql+psycopg://`. For Supabase, copy the direct URL from **Connect** if your machine can reach it over IPv6. For IPv4, copy the **Session pooler** URL on port 5432, including its project-specific username. Use `sslmode=require` and percent-encode special characters in the database password. Use a dedicated development project with the **Data API** disabled so the public-schema tables are served through FastAPI. [Supabase connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)

Set `RESEARCHMIND_ORIGIN` to the exact frontend URL. The example uses `http://localhost:5173`. Git ignores `.env`.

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

Open [the frontend](http://localhost:5173), register and sign in, create a workspace, and search arXiv. The [API status endpoint](http://127.0.0.1:8000/api/v1/status) reports phase `3`. The [readiness endpoint](http://127.0.0.1:8000/health/ready) returns HTTP 503 if the database is unavailable or uninitialized.

Select a workspace, search arXiv, then choose **Save to library** on a result. The library preserves the paper metadata across sessions. The library also accepts PDF uploads and arXiv PDF imports. AI answers and vector indexing are pending.

## PDF ingestion

Start the worker in a separate PowerShell window from `backend`, using the same `.env` as the API:

```powershell
$python = ".\.venv-pip\Scripts\python.exe"
$dotenv = ".\.venv-pip\Scripts\dotenv.exe"
& $dotenv -f .env run -- $python -m app.workers.ingestion
```

For the uv environment, run `uv run --locked --env-file .env python -m app.workers.ingestion`.

Open **Saved papers**, then choose **Import PDF** on a saved arXiv result or **Upload PDF** for a local file. Use **Refresh ingestion status** to see the result. **Text ready** means page-aware text chunks were saved in PostgreSQL. Scans without a text layer and encrypted PDFs are unsupported. Limits are 50 MB and 500 pages.

The API and worker both use `backend/volumes/pdfs` by default. Set `RESEARCHMIND_PDF_ROOT` to the same private, persistent folder for both processes to override it. Supabase hosts the database in this setup, and the PDFs stay on your machine.

## Checks

From `backend`, run `uv run --locked pytest -q`, `uv run --locked ruff check .`, and `uv run --locked mypy app`. See [database acceptance](docs/PHASE2_ACCEPTANCE.md) for the live PostgreSQL suite. From `frontend`, run `npm run build`.
