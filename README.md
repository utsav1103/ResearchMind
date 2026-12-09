# ResearchMind-AI
Agentic RAG-powered research intelligence platform. **Incomplete Phase 1 checkpoint**, not production-ready. See PROJECT_STATUS.md and docs/MASTER_SPECIFICATION.md.

## Foundation development
On a network-enabled WSL environment with Python 3.12, uv and Node 22:
```sh
cd backend
uv lock --python 3.12
uv sync --locked --python 3.12
uv run pytest
uv run ruff check .
uv run mypy app
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```
In another terminal:
```sh
cd frontend
npm install
npm run build
npm run dev
```
Open the Vite URL printed in the terminal. This is a backend connectivity screen, not a research dashboard. Readiness intentionally returns 503 until infrastructure is implemented. Commit generated locks after review; subsequent installs use npm ci and uv sync --locked. Docker deployment is pending.

Tailwind 4 integration is configured but not yet built. Environment variables for the current foundation are `RESEARCHMIND_ENV` (local/test/production) and `RESEARCHMIND_LOG_LEVEL` (DEBUG/INFO/WARNING/ERROR). Export them in the shell if overriding defaults; `.env.example` is documentation, not automatically loaded. Production mode does not make this incomplete application production-ready. Infrastructure variables will be introduced with their actual implementations. MIT applies to original code; third-party models, papers and dependencies retain their own licences.
