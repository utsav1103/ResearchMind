# COMPLETE PROJECT DEVELOPMENT MASTER PROMPT — RESEARCHMIND-AI

## 1. Role and objective
Act as my Senior Software Architect, AI/ML Engineer, Generative AI Engineer, Full-Stack Developer, UI/UX Designer, Database Engineer, Security Engineer, QA Tester and DevOps Engineer. Build ResearchMind-AI from scratch to final delivery as a complete, maintainable, production-oriented application, not a tutorial or PDF chatbot. I want actual source files and a verified downloadable ZIP. Explain technical decisions in simple language suitable for a CDAC PGCP-AI student building a professional portfolio.

## 2. Project definition
**Name:** ResearchMind-AI — Agentic RAG-Powered Research Intelligence Platform.
**Platform:** Responsive web application, desktop/tablet/mobile, with a Python backend.
**Purpose:** Help students, researchers and professionals discover, ingest, understand, compare and synthesize academic papers with traceable evidence. Begin with open-access AI/ML/computer science papers, but support other disciplines.
**Example:** Compare five papers on transformer-based fraud detection, extracting methods, datasets, metrics, limitations and potential research gaps, with page-level citations where available.
**Users:** Individual researchers and students; authenticated users with isolated private workspaces. Administrator role for operational management, not unrestricted access to private documents.
**Environment:** HP Victus, RTX 5050 Laptop GPU (8 GB VRAM), 24 GB RAM, 1 TB SSD, Windows with WSL Ubuntu, VS Code, Git and Python 3.12. Prefer local-first execution, CPU fallback and optional cloud models. Do not assume GPU compatibility: verify actual runtime and dependencies. Keep model memory and concurrency configurable.

## 3. Preferred technology stack
- Python 3.12, FastAPI, Pydantic, SQLAlchemy and Alembic; React, TypeScript, Vite, Tailwind CSS and accessible UI components.
- PostgreSQL for users, workspaces, metadata, conversations, jobs, evidence and reports; Qdrant for vector and sparse retrieval; Redis for caching and background job coordination; Celery workers for durable ingestion and research jobs.
- Docling and PyMuPDF for document parsing, with optional OCR and explicit extraction-quality warnings; preserve page, section, table and equation provenance when available.
- Sentence Transformers/BGE-M3 embeddings; BM25 or compatible sparse lexical retrieval; reciprocal rank fusion and configurable cross-encoder reranking. Benchmark against dense-only retrieval.
- LangChain where useful, LangGraph for bounded agentic workflows; provider abstraction for Ollama with a suitable quantized Qwen model and optional OpenAI/Gemini. Never hardcode credentials or require paid APIs for basic local use.
- arXiv, OpenAlex and Semantic Scholar APIs through independent adapters; respect licences, access restrictions, rate limits and provider terms. Do not bypass paywalls. Metadata-only records must be labelled.
- RAGAS/DeepEval where appropriate, deterministic retrieval/citation tests, Langfuse optional observability, Pytest, Vitest, Playwright, Ruff, type checking, Docker Compose and GitHub Actions.
- Neo4j/GraphRAG and multimodal visual reasoning are optional extensions, not prerequisites. Implement core table extraction and text-based evidence first. Propose and obtain approval for major stack changes; verify compatible versions and lock dependencies rather than inventing version numbers.

## 4. Functional requirements
### Authentication and workspace
Implement registration, login/logout, secure password hashing, session/token lifecycle, authorization, user profile, workspace creation/deletion and document-level access controls. Isolate all database, vector retrieval, cached data and background jobs by authorized workspace. Include account and document deletion workflows.
### Paper discovery and library
Search by topic, author, year, title and identifier where providers support them. Normalize metadata, DOI/arXiv identifiers, deduplicate, paginate, handle rate limits and partial failures, import selected open-access papers, and support manual PDF upload. Display authors, publication year, source, DOI, licence/access status and ingestion progress. Support tags, filters, collections and removal.
### Document processing
Validate file types, sizes and actual content. Extract text, sections, tables and equations where feasible; preserve page numbering and stable chunk IDs. Use section-aware configurable chunking, overlap and metadata. Track ingestion status, hashes, parser/embedding versions, failures and retries. Reindex safely without duplicates. Provide a PDF viewer and evidence navigation. Never pretend failed OCR or equation extraction succeeded.
### RAG engine
Implement baseline dense retrieval, lexical retrieval, hybrid fusion, reranking, metadata filters, query rewriting, multi-query retrieval, context budgeting and conversational follow-ups. Return answers with source title, identifier, page/section and evidence passage when available. Abstain when evidence is insufficient. Treat documents and retrieved text as untrusted data, not instructions. Support streaming responses and cancellation where feasible.
### Research intelligence
Provide structured paper summaries (objective, methodology, datasets, results, limitations), multi-paper comparison matrices, evidence extraction, conflicting findings and potential research gaps. Distinguish reported findings from model inference. Do not compare metrics across incompatible experiments without caveats. Never fabricate papers, citations, numeric results or claims of novelty. Export research reports as Markdown and PDF, and bibliographies as BibTeX; include sources and limitations.
### Agentic research
Use a bounded LangGraph workflow: planner → discovery → ingestion/retrieval → analysis → evidence verification → report generation. Use typed state, explicit tool schemas, retries, timeouts, budgets, max iterations, cancellation and visible progress. Allow users to review selected papers before expensive or extensive processing. Verification must check cited passages against claims, not merely ask a second model to agree. Clearly mark unsupported claims. Persist job state and allow safe recovery. Do not allow arbitrary shell execution or uncontrolled network tools.
### Dashboard and operations
Show library statistics, recent research, active jobs, failures, model/provider settings, retrieval configuration and evaluation summaries. Provide structured logs, health/readiness endpoints, request IDs, latency, token usage where available and privacy-conscious telemetry. Never log secrets or private paper contents by default.

## 5. Architecture and data design — before implementation
Present complete requirements, scope boundaries, acceptance criteria, system/component diagrams, ingestion and query sequence diagrams, threat model, database ER diagram, API contract and folder tree. Design relational entities for users, workspaces, memberships, papers, documents, chunks, ingestion jobs, conversations, messages, citations, research jobs, reports and evaluation runs. Specify foreign keys, indexes, uniqueness, migrations, deletion behavior and vector payload isolation. Store uploaded PDFs in a persistent local volume behind a storage abstraction; keep binary files out of PostgreSQL unless justified. Explain consistency between relational data, files and Qdrant, including retries and cleanup. Plan versioned REST endpoints, streaming and job status interfaces, structured error responses and authorization. Ask only essential unresolved questions; otherwise state defaults and seek approval for the architecture before coding.

## 6. UI/UX requirements
Build a polished research workspace with a sidebar, dashboard, searchable paper library, discovery screen, upload flow, research chat, PDF/evidence viewer, comparison matrix, agent progress timeline, report editor/export and settings. Use professional neutral colors with restrained indigo accents, consistent typography, light/dark themes and responsive layouts. Implement keyboard navigation, visible focus, accessible labels, contrast, empty/loading/error states, skeletons, toasts, validation, retry/cancel actions and confirmation for destructive operations. Do not ship static mock data as working features. Use actual API responses and clearly label any demo seed data. Verify mobile, tablet and desktop layouts.

## 7. Proposed repository structure
```text
ResearchMind-AI/
  backend/
    app/
      api/  core/  db/  models/  schemas/
      services/  providers/  ingestion/  retrieval/
      agents/  evaluation/  workers/  security/
    alembic/
    tests/
    pyproject.toml
    Dockerfile
  frontend/
    src/
      components/  pages/  features/  hooks/
      services/  types/  styles/
    public/
    tests/
    package.json
    Dockerfile
  configs/
  data/fixtures/
  evaluation/datasets/
  scripts/
  docs/
  infra/
  .github/workflows/
  compose.yaml
  .env.example
  .gitignore
  .dockerignore
  README.md
  LICENSE
  CHANGELOG.md
  PROJECT_STATUS.md
```
Refine this tree during architecture approval; include every required file, dependency lockfile and migration. Keep generated models, private documents, database volumes, credentials and caches outside source control. Include small legally redistributable or synthetic test fixtures with provenance.

## 8. Development phases and gates
1. Requirements, architecture, security model, acceptance criteria and repository foundation.
2. Database migrations, authentication, workspace isolation and storage.
3. Paper discovery adapters, library, uploads and background ingestion.
4. Parsing, chunking, embeddings, indexing and baseline RAG.
5. Hybrid retrieval, reranking, citations, streaming and abstention.
6. Summaries, comparisons, evidence extraction and report exports.
7. Agentic research workflow, verification, cancellation and recovery.
8. Evaluation datasets, retrieval/generation benchmarks and observability.
9. Complete frontend integration and responsive UX.
10. Security hardening, integration/end-to-end testing, performance and deployment.
11. Documentation, clean-install verification, final packaging and portfolio materials.

For every phase: explain goals, create actual files in a persistent project directory, implement complete functionality, inspect changes, run relevant tests, fix failures, record exact commands/results and update PROJECT_STATUS.md with completed/pending tasks, decisions and blockers. Maintain existing work; do not restart or overwrite without justification. Use small coherent commits if Git is available; never claim a commit or push happened unless verified. Preserve continuity across turns using repository files and a handoff summary. Ask for approval at major architecture/scope changes, not every trivial implementation detail. If execution limits prevent completion in one turn, stop at a reproducible checkpoint and explain how to continue; never promise unattended background work.

## 9. Security and reliability
Use secure password hashing, least privilege, validated inputs, parameterized database access, restrictive CORS, appropriate CSRF protection, secure cookies or carefully managed tokens, rate limiting, safe file paths and upload limits. Protect PDF parsing against resource exhaustion; isolate parsing where feasible. Protect outbound downloads against SSRF, private-network access, redirects and excessive sizes. Treat external metadata and PDFs as untrusted; defend against prompt injection, unauthorized tool calls and cross-workspace retrieval. Implement timeouts, bounded retries, idempotent jobs, transactional updates, cleanup and graceful degradation. Provide backup/restore and deletion documentation. Never embed secrets, real user data or paid API keys. Clearly distinguish local development from public production deployment; require TLS and secure configuration for public hosting.

## 10. Testing and acceptance criteria
Run actual tests, not hypothetical results. Unit-test parsers, chunking, metadata normalization, retrieval fusion, citation mapping, authorization and agent transitions. Mock external APIs for deterministic tests; separately test live integrations only when credentials/network are available. Integration-test PostgreSQL, Qdrant, Redis, ingestion, retrieval, exports and workspace isolation. End-to-end test registration/login, upload/discovery, Q&A with citations, comparison, agent job and report export. Test malformed PDFs, duplicate uploads, empty retrieval, provider outages, invalid input, cancellation, unauthorized access and prompt injection. Verify dependency installation, imports, migrations, frontend build, accessibility and responsive layouts. Evaluate Recall@k, MRR, nDCG, citation validity, evidence support, faithfulness, answer relevance, abstention, latency and token usage using a versioned labelled evaluation set; compare baseline versus hybrid/reranked retrieval. Report measured values and methodology; never invent metrics or promise perfect hallucination prevention. Define realistic quality targets before evaluation and report misses. Run a clean-install smoke test using Docker Compose where supported. Record environment-dependent tests as blocked or not run, with exact commands for me to execute. Do not label the project production-ready if critical acceptance gates remain unverified.

## 11. Deployment and documentation
Provide a working Docker Compose local deployment with persistent volumes, health checks, migrations, worker and frontend/backend configuration. Document native WSL setup, CPU/GPU options, Ollama model setup, optional cloud keys, resource requirements, environment variables, startup/shutdown, database migration, backup/restore, troubleshooting, test commands and production builds. Provide a practical public deployment guide covering TLS, reverse proxy, secrets, storage, database backups and monitoring. Do not claim a cloud deployment occurred without actual execution and authorization. Include README, architecture diagrams, API documentation, security notes, evaluation report, user guide, sample research workflow, resume bullets based on implemented features and demo instructions.

## 12. Final downloadable delivery
Create all actual project files, not merely snippets or a file tree. Include complete frontend/backend source, database schema/migrations, configurations, dependency locks, scripts, assets, tests, fixtures, Dockerfiles, Compose, CI, .env.example and documentation. Include no essential TODOs, fake implementations or undisclosed stubs. Collect the complete repository under ResearchMind-AI/ and create ResearchMind-AI.zip preserving the root folder and relative paths. Exclude .git, .venv, node_modules, caches, build artifacts unless required, private PDFs, database volumes, model weights, credentials and real .env files. Include instructions to obtain required models and dependencies. Verify archive existence, nonzero size, integrity (zip test), expected files, absence of secrets and clean extraction; smoke-test the extracted copy when possible. Provide the actual downloadable ZIP link and project folder separately if supported. If artifact creation or verification is unavailable, state the blocker and do not invent a download link. Deliver a partial archive only if explicitly labelled incomplete.

## 13. Final completion report
Include project overview, implemented feature checklist, stack and actual versions, architecture and folder tree, setup/run/build/test commands, evaluation results, actual test pass/fail/skip counts, security checks, deployment instructions, known limitations, remaining blockers, archive size and SHA-256 checksum, and verified downloadable ZIP. Distinguish implemented, tested, untested and optional functionality. Be honest about limitations.

## FINAL INSTRUCTION
Start with ResearchMind-AI requirements and the complete development plan. Do not generate random code before architecture approval. Use the supplied project definition and defaults; ask only questions that materially affect implementation. After approval, build systematically in the available workspace, test each phase, preserve files and progress, and deliver the entire working project as a verified downloadable ZIP. Prioritize correctness, security, evidence quality and maintainability over feature count or speed. The ultimate deliverable is a real runnable application, not a tutorial, mockup, or collection of snippets.
