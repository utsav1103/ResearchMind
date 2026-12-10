# ResearchMind-AI

ResearchMind supports workspace paper discovery, PDF ingestion, evidence-linked research, and report exports. See [project status](PROJECT_STATUS.md) for progress.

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

Open [the frontend](http://localhost:5173), register and sign in, create a workspace, and search arXiv. The [API status endpoint](http://127.0.0.1:8000/api/v1/status) reports the `research` phase. The [readiness endpoint](http://127.0.0.1:8000/health/ready) returns HTTP 503 if the database is unavailable or uninitialized.

Select a workspace, search arXiv, then choose **Save to library** on a result. The library preserves the paper metadata across sessions. The library also accepts PDF uploads and arXiv PDF imports.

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

## Research with citations

Once a PDF shows **Text ready**, open **Research**. Ask a question across the workspace, select one document for a summary, or select two to four for a comparison. The answer links to the PDF and page behind every retained claim. Use **Prepare report job → Approve** for a persisted background report, then download Markdown or PDF. The library exports BibTeX and supports document tags and collections.

The default generation path uses Ollama and the local `qwen3:4b` model. With a Gemini key in `backend/.env`, the research form also offers an opt-in checkbox for sending the question and retrieved excerpts to Gemini. The model is configurable with `RESEARCHMIND_GEMINI_MODEL`. Configure an API key for OpenAlex or Semantic Scholar when the provider requires one.

Run the research worker in a separate PowerShell window from `backend`:

```powershell
& .\.venv-pip\Scripts\dotenv.exe -f .env run -- .\.venv-pip\Scripts\python.exe -m app.workers.research
```

Use `uv run --locked --env-file .env python -m app.workers.research` if you installed with uv. After pulling the patch, rerun the backend dependency install from this README. Keep both workers running alongside the API.

PostgreSQL text retrieval works with Supabase. For hybrid search, run Qdrant, set `RESEARCHMIND_QDRANT_URL`, and run `ollama pull bge-m3`. The research worker builds the index from existing ingested PDFs. Change `RESEARCHMIND_QDRANT_COLLECTION` when rebuilding into a fresh collection. PostgreSQL checks workspace and document visibility before returning any vector result.

See [deployment and operations](docs/DEPLOYMENT.md) and [evaluation results](docs/EVALUATION.md).
