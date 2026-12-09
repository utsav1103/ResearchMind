# Approved architecture

Modular FastAPI monolith with React/TypeScript/Vite/Tailwind frontend; PostgreSQL is authoritative, Qdrant derived, Redis/Celery durable work coordination. Local PDF storage uses generated keys. Ollama Qwen3 4B candidate, BGE-M3 embeddings, cross-encoder reranking; optional cloud adapters require explicit opt-in. CPU fallback, one generation job, 8192-token initial budget. Versions and GPU compatibility remain unverified.

```mermaid
flowchart TD
 Browser --> API[FastAPI REST and SSE]
 API --> PG[(PostgreSQL)]
 API --> Q[(Qdrant)]
 API --> Files[Private PDF storage]
 PG --> Outbox --> Redis --> Worker[Celery]
 Worker --> PG
 Worker --> Q
 Worker --> Files
 Worker --> Models[Local or opted-in cloud models]
 API --> Providers[Academic provider adapters]
```

Ingestion: authorize → validate PDF and hash → stage file → transactional document/job/outbox → worker parse → section-aware chunks → embeddings → versioned index → verify → activate. Retry idempotently; reconcile orphan files and vectors. Default 50 MB, 500 pages, 512-token chunks with 80 overlap, three transient retries. OCR optional and failures explicit.

Query: authorize workspace and document grants → rewrite (max 3) → dense and sparse candidates (30 each) → RRF (k=60) → rerank 20 → up to 8 passages → bounded generation → verify canonical citations and semantic/numeric support → persist → stream validated segments. Revalidate active chunk version in PostgreSQL. Abstain on insufficient evidence.

Agent: planner → discovery → human approval → ingestion/retrieval → analysis → verification → report. Persist typed state and events; 10 papers, 50 candidates, 30 transitions, 2 revisions, 30 minutes active execution, one concurrent job/user. No arbitrary tools. Cancellation and recovery at bounded checkpoints.

UI: dashboard, discovery, library, chat, PDF.js evidence viewer, comparison, agent timeline, reports, evaluation, settings. Neutral indigo, light/dark, keyboard/focus, responsive 390/768/1024/1440px, WCAG AA target. Real API data only.

Deployment: Compose private network, Nginx entry, API/worker, PG/Qdrant/Redis persistent volumes, local Ollama host or optional GPU container. TLS and secure secrets required for public deployment. GraphRAG and multimodal reasoning optional after core.

## Ingestion sequence (planned)
```mermaid
sequenceDiagram
 participant U as Browser
 participant A as API
 participant S as Storage
 participant P as PostgreSQL
 participant W as Outbox and worker
 participant Q as Qdrant
 U->>A: Upload PDF
 A->>A: Authorize and validate
 A->>S: Stage and promote file
 A->>P: Document, job and outbox transaction
 A-->>U: 202 and job ID
 P->>W: Dispatch committed event
 W->>S: Parse authorized file
 W->>P: Stage versioned chunks
 W->>Q: Upsert deterministic vectors
 W->>P: Verify and activate version
 U->>A: Resume job events
```

## Query sequence (planned)
```mermaid
sequenceDiagram
 participant U as Browser
 participant A as API
 participant P as PostgreSQL
 participant Q as Qdrant
 participant M as Model adapter
 U->>A: Question and conversation ID
 A->>P: Resolve authorized documents
 A->>Q: Scoped dense and sparse search
 Q-->>A: Ranked candidates
 A->>P: Revalidate chunk versions and grants
 A->>A: Fuse, rerank and budget
 A->>M: Question and untrusted evidence
 M-->>A: Structured draft claims
 A->>P: Resolve canonical passages
 A->>A: Check claim support and abstain if needed
 A->>P: Persist verified answer and citations
 A-->>U: Validated SSE events
```
