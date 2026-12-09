# Relational design and implementation status
UUID primary keys, UTC timestamps. Workspace-scoped rows use composite foreign keys to prevent cross-tenant relationships.

| Entity | Relationships and constraints |
|---|---|
| users | unique normalized email, password hash, role/status |
| sessions | user FK, unique token hash, expiry |
| workspaces | owner FK, status |
| memberships | unique workspace/user, role |
| papers | normalized DOI, title, authors, year, licence |
| paper_identifiers | paper FK, unique provider/identifier |
| documents | workspace/paper FK, unique workspace/hash, storage key, active version |
| document_grants | document/user FK, permission |
| chunks | workspace/document FK, unique document/version/ordinal, page, section, text/hash |
| ingestion_jobs | workspace/document FK, state, retry, progress |
| conversations | workspace/user FK |
| messages | conversation FK, role/content |
| citations | message/chunk FK, passage/page |
| research_jobs | workspace/user FK, objective/state/budget |
| research_job_events | job FK, unique job/sequence |
| reports | workspace/research job FK |
| report_revisions | report FK, unique report/revision |
| evidence_claims | message or report revision FK, status |
| claim_evidence | claim/chunk FK, passage |
| evaluation_runs | workspace FK, dataset/config/metrics |
| collections, tags | workspace FK, unique workspace/name |
| collection_documents, document_tags | scoped association FKs |
| workspace_settings | unique workspace FK |
| outbox_events | scoped event, state, retry |
| audit_events | actor, action, resource, timestamp; no content |

Index workspace IDs, job status/retry, conversation/time. Alembic migrations only. Deletion revokes access immediately, then cleans dependent evidence, files, vectors and caches through retryable jobs. Qdrant payload: workspace/document/paper/chunk IDs, index version, page, section, year, embedding version, content hash. Server filters plus relational revalidation mandatory.

## Logical ER diagram (planned)
```mermaid
erDiagram
 USERS ||--o{ SESSIONS : owns
 USERS ||--o{ WORKSPACES : owns
 USERS ||--o{ MEMBERSHIPS : joins
 WORKSPACES ||--o{ MEMBERSHIPS : contains
 WORKSPACES ||--o{ DOCUMENTS : contains
 PAPERS ||--o{ DOCUMENTS : describes
 PAPERS ||--o{ PAPER_IDENTIFIERS : identifies
 DOCUMENTS ||--o{ DOCUMENT_GRANTS : restricts
 USERS ||--o{ DOCUMENT_GRANTS : receives
 DOCUMENTS ||--o{ CHUNKS : contains
 DOCUMENTS ||--o{ INGESTION_JOBS : processes
 WORKSPACES ||--o{ CONVERSATIONS : contains
 CONVERSATIONS ||--o{ MESSAGES : contains
 MESSAGES ||--o{ CITATIONS : cites
 CHUNKS ||--o{ CITATIONS : supports
 WORKSPACES ||--o{ RESEARCH_JOBS : contains
 RESEARCH_JOBS ||--o{ RESEARCH_JOB_EVENTS : records
 RESEARCH_JOBS ||--o{ REPORTS : produces
 REPORTS ||--o{ REPORT_REVISIONS : versions
 WORKSPACES ||--o{ EVALUATION_RUNS : measures
 EVIDENCE_CLAIMS ||--o{ CLAIM_EVIDENCE : links
 CHUNKS ||--o{ CLAIM_EVIDENCE : supports
```

Workspace-scoped child references must include the workspace key, including citation and claim evidence links. Use restrictive deletion for shared paper metadata; workspace-owned associations are removed during authorized cleanup. A deleted or inactive document is excluded from all retrieval immediately, even if vector cleanup is delayed. Final column types and migration tests belong to Phase 2.

## Phase 2E implementation note
Revision 0005 introduces the remaining named research tables as SQLAlchemy Core tables in `app/db/research_schema.py`. This is an initial schema implementation, not a completed research workflow. Workspace-owned tables cascade on workspace deletion; shared papers are restricted while referenced. Membership-linked conversations and jobs cascade on membership deletion. Review retention policy before enabling sharing. Job state transitions, richer retry metadata and migration parity require further verification.

## Phase 2F implementation note
Revision 0006 adds document size and parser/embedding version fields, chunk provenance version fields, public paper access status/URL, job state/progress/attempt checks, and outbox retry state, due index and scoped document deletion intents. Blob keys are derived from workspace/document UUIDs (`<workspace>/<document>.pdf`); no redundant caller-controlled storage path is persisted. Existing records may have unknown/null extraction metadata. Outbox target IDs deliberately survive physical deletion (no target FK); document events carry their workspace UUID and the service checks it against any existing target. Workspace and account events use the target UUID as their scope. Outbox event kinds are limited to current deletion events; future event types require a migration. Shared paper records must contain public metadata only. FK integrity does not replace authorized service queries. The offline migration contract test compares declared column types/nullability/defaults, constraints and indexes across the six revisions; actual PostgreSQL reflection and migration execution remain required.
