# Deployment and operations

## Windows with Supabase

Keep your existing `backend/.env` and the Supabase direct or session-mode PostgreSQL URL. Run Alembic on the development project. Start the FastAPI API, Vite frontend, ingestion worker, and research worker as described in the README. Use Gemini opt-in for public or synthetic papers, or install Ollama and pull `qwen3:4b` for local generation. Qdrant and BGE-M3 are optional for local text search.

Use the dedicated database for application data. Use a local or private persistent folder for PDFs and share it between application and deletion workers. Keep actual API keys out of source control. Restrict the PostgreSQL URL to the API and worker hosts. On a dedicated Supabase project, disable the Data API so FastAPI is the access boundary for the application's public-schema tables.

## Docker Compose

From the repository root, run:

```sh
docker compose up --build
```

Open `http://localhost:5173`. Compose initializes a disposable local development database, applies migrations, starts the API and both workers, and serves the React build behind Nginx. PostgreSQL and PDFs have separate persistent volumes. For Supabase, set `RESEARCHMIND_DATABASE_URL` in the root Compose environment. To send requests to Gemini, set `GEMINI_API_KEY` there as well. For local Ollama, the containers need to reach the Ollama host or a private Ollama service. Don't expose the Ollama API publicly.

To include local vectors, set `RESEARCHMIND_QDRANT_URL=http://qdrant:6333`, make BGE-M3 available to Ollama, and use `docker compose --profile vectors up --build`. Qdrant is reachable only over the Compose network.

## Operations

Use `docker compose logs api ingestion research` to see service state and request identifiers. Test against a disposable database before applying changes to a persistent one. Back up PostgreSQL and the PDF volume together. Qdrant is a derived index and can be regenerated in a fresh collection. Keep separate encrypted backups where document retention permits.

The Compose frontend is bound to loopback. For a public deployment, configure a TLS reverse proxy, set the exact HTTPS origin and production cookie mode, use a private persistent file volume, and validate cleanup, restore, and access controls before adding real users. Verify provider quotas and terms. Agent approval controls when the scheduled model call starts. Cancellation stops subsequent stages and publication. An already dispatched provider request can run until its timeout.
