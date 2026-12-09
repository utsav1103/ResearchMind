# ResearchMind-AI
Agentic RAG-powered research intelligence platform. **Phase 3 in progress.** See PROJECT_STATUS.md and docs/MASTER_SPECIFICATION.md.

## Foundation development
On a network-enabled WSL environment with Python 3.12, uv and Node 22:
```sh
cd backend
uv sync --locked --python 3.12
uv run pytest
uv run ruff check .
uv run mypy app
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```
In another terminal:
```sh
cd frontend
npm ci
npm run build
npm run dev
```
Open the Vite URL printed in the terminal. This is a backend connectivity screen, not a research dashboard. Readiness intentionally returns 503 until infrastructure is implemented. Both dependency lockfiles are current. Docker deployment is pending.

The frontend production build includes Tailwind 4. Environment variables for the current foundation are `RESEARCHMIND_ENV` (local/test/production) and `RESEARCHMIND_LOG_LEVEL` (DEBUG/INFO/WARNING/ERROR). Export them in the shell if overriding defaults; `.env.example` is documentation, not automatically loaded. Production mode does not make this incomplete application production-ready. Infrastructure variables will be introduced with their actual implementations. MIT applies to original code; third-party models, papers and dependencies retain their own licences.

### Database and paper discovery

Set `RESEARCHMIND_DATABASE_URL` to a local PostgreSQL URL using the `postgresql+psycopg` driver. Run `uv run --locked alembic upgrade head` from `backend`. Set `RESEARCHMIND_ORIGIN` to the exact UI origin when testing authentication. See [Phase 2 acceptance](docs/PHASE2_ACCEPTANCE.md) for a disposable database test run.

After logging in, call `GET /api/v1/discovery/search?query=attention&limit=10` with the session cookie. The API returns arXiv metadata and an optional `next_cursor`. Paper import, PDF uploads, and background ingestion are pending.
