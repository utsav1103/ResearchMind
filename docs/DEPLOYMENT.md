# Deployment and operations

## Windows with Supabase

Keep your existing `backend/.env` and the Supabase direct or session-mode PostgreSQL URL. Run Alembic on the development project. Start the FastAPI API, Vite frontend, ingestion worker, and research worker as described in the README. Use Gemini opt-in for public or synthetic papers, or install Ollama and pull `qwen3:4b` for local generation. Qdrant and BGE-M3 are optional for local text search.

Use the dedicated database for application data. Use a local or private persistent folder for PDFs and share it between application and deletion workers. Keep actual API keys out of source control. Restrict the PostgreSQL URL to the API and worker hosts. On a dedicated Supabase project, disable the Data API so FastAPI is the access boundary for the application's public-schema tables.

## Render backend and Vercel frontend

In Render, set **Root Directory** to `backend`, **Dockerfile Path** to `Dockerfile`, and **Docker Build Context Directory** to `.`. These Docker paths are relative to the service root. Set the health check path to `/health/ready`. Provide the database URL and Gemini key in Render environment settings, set `RESEARCHMIND_ORIGIN` to your exact Vercel HTTPS origin, and set `RESEARCHMIND_ENV=production`. Apply Alembic migrations to the target database before serving requests.

In Vercel, select **Vite** with root directory `frontend`. Set the destination in `frontend/vercel.json` to your Render service URL. The Render API deployment does not start the ingestion or research workers. For those workflows, run the backend and workers with shared persistent PDF storage.

## Local Docker Compose backend

From the repository root, run:

```sh
cd backend
docker compose up --build
```

Compose starts PostgreSQL, applies migrations, and runs the API and both workers. The API is available at `http://127.0.0.1:8000`. PostgreSQL and PDFs use persistent volumes. Compose reads optional overrides such as `RESEARCHMIND_DATABASE_URL` and `GEMINI_API_KEY` from `backend/.env`.

In a separate terminal, enter `frontend`, run `npm ci` and `npm run dev`, and open `http://localhost:5173`. Vite forwards `/api` to the backend.

To include local vectors, set `RESEARCHMIND_QDRANT_URL=http://qdrant:6333`, make BGE-M3 available to Ollama, and use `docker compose --profile vectors up --build` from `backend`. Qdrant is reachable only over the Compose network.

## Operations

Use `docker compose logs api ingestion research` to see service state and request identifiers. Test against a disposable database before applying changes to a persistent one. Back up PostgreSQL and the PDF volume together. Qdrant is a derived index and can be regenerated in a fresh collection. Keep separate encrypted backups where document retention permits.

The Compose API is bound to loopback. For a public deployment, configure a TLS reverse proxy, set the exact HTTPS origin and production cookie mode, use a private persistent file volume, and validate cleanup, restore, and access controls before adding real users. Verify provider quotas and terms. Agent approval controls when the scheduled model call starts. Cancellation stops subsequent stages and publication. An already dispatched provider request can run until its timeout.
