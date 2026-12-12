# API contract
GET `/health` reports the service name, version, project phase, and checks for the API, database, and migrations. HTTP 200 means the database is reachable and its revision matches the bundled Alembic head. HTTP 503 means the service is not ready. See `checks.database` and `checks.migrations` for the cause.

## Workspace library

Authenticated workspace members can list saved arXiv metadata with `GET /api/v1/workspaces/{workspace_id}/library`. Use `limit` and the `X-Next-Cursor` response value as `after` for additional pages.

Workspace owners and editors can save metadata with `PUT` on the same path. The JSON body accepts `identifier`, `title`, `authors`, and optional `year` and `doi`. Repeated saves of the same arXiv paper return HTTP 204. Use `DELETE` on the same path with the `identifier` query parameter to remove a saved paper. Both writes require the session, Origin, and CSRF protections.

Prefix /api/v1: POST auth/register, auth/login, auth/logout, auth/refresh; GET/PATCH/DELETE users/me; GET/POST workspaces; GET/PATCH/DELETE workspaces/{id}.

Workspace prefix /api/v1/workspaces/{workspace_id}:
- GET discovery/search; POST documents/import, documents/upload; GET documents, documents/{id}, documents/{id}/pdf, documents/{id}/chunks; PATCH/DELETE documents/{id}; POST documents/{id}/reindex.
- GET/POST collections and tags; PATCH/DELETE collections/{id}; DELETE tags/{id}.
- GET/POST conversations; GET/DELETE conversations/{id}; POST conversations/{id}/messages; GET messages/{id}/events; POST messages/{id}/cancel; GET citations/{id}.
- POST research/summarize, research/compare, research/extract-evidence, research/jobs; GET research/jobs/{id}; POST research/jobs/{id}/approve, /cancel, /retry.
- GET reports, reports/{id}, reports/{id}/export; PATCH/DELETE reports/{id}; GET jobs, jobs/{id}, jobs/{id}/events; POST jobs/{id}/retry, /cancel; GET dashboard, settings, evaluations; PATCH settings.

Planned opaque cookie sessions and CSRF, cursor pagination, multipart PDF upload, 202 job IDs, resumable SSE with progress/verified segments/citations/warnings/terminal events, structured error code/message/request ID, no unauthorized resource disclosure. OpenAPI schemas evolve with implementation.

## Planned contract details
- Session cookie: opaque token, HttpOnly, SameSite=Lax, Secure under TLS; mutations require CSRF header and allowed origin. Refresh rotates session; logout revokes it.
- Job creation: 202 with `job_id`, `status`, `events_url`; idempotency key scoped to actor/workspace/operation. Duplicate conflicting payload returns 409.
- Job event stream: monotonically increasing event IDs; resume using Last-Event-ID; authorize on connect and recheck during stream. Terminal events: completed, failed, cancelled.
- Error envelope: `code`, `message`, `request_id`, optional safe `details`. 401 unauthenticated, 404 inaccessible resource, 409 conflict, 422 invalid input, 429 rate limit, 503 unavailable dependency.
- Discovery filters: query, author, year range, provider, cursor; response includes normalized records, next cursor and provider warnings. Metadata-only records are not eligible for full-text retrieval.
- Report export format parameter: markdown, pdf or bibtex; authorize source evidence and report before generating.

These contracts are design commitments, not implemented endpoints.

## Phase 2B implementation update
Implemented POST auth/register (201), login, refresh, logout (204), GET users/me, GET/POST workspaces, GET/PATCH workspaces/{id}. Exact Origin required on auth writes; authenticated mutations also require X-CSRF-Token from rm_csrf cookie. Session expires after eight hours and refresh rotates the token. Workspace list currently capped at 100 without pagination. Deletion and profile updates remain unimplemented. Error envelope still uses FastAPI defaults. This supersedes the initial planned-only status for these routes.

### Phase 2C additions
PATCH /users/me accepts display_name (1–120 characters), authenticated with CSRF. DELETE /users/me and DELETE /workspaces/{id} return 202 for durable deletion intent, not physical deletion. Workspace deletion requires actual owner. Errors use {error: {code, message, request_id}}; validation input is never echoed. Login/register have process-local per-IP admission limits (10/minute each); 429 includes Retry-After. Sessions have an absolute 24-hour deadline. Physical cleanup and distributed limits are pending; not production-ready.

### Phase 2D contract changes
Workspace GET list accepts `limit` (1–100) and `after` (UUID); response remains an array, with `X-Next-Cursor` when more rows exist. Account and workspace DELETE require JSON `{ "password": "current password" }` in addition to session and CSRF. Owner-only PUT/DELETE `/workspaces/{workspace_id}/documents/{document_id}/grants/{user_id}` return 204; PUT requires active document and active member. These are backend contracts, not yet frontend features.

### Phase 2F contract additions
Owner-only DELETE `/workspaces/{workspace_id}/documents/{document_id}` accepts the current password in the JSON body plus session, Origin and CSRF. Returns 202 with `{"status":"deleting"}`. Repeated requests before physical removal are idempotent. Access is revoked immediately and a tenant-scoped deletion intent is persisted. A missing or foreign target returns 404. The current status endpoint reports phase `3` and status `incomplete`. Derived-store cleanup is pending.

### arXiv metadata search

`GET /api/v1/discovery/search` requires a valid session cookie. Pass a literal `query` of up to 200 characters, an optional `limit` from 1 to 25 (default 10), and the returned integer `next_cursor` as `cursor` for subsequent pages. The API searches the first 1,000 provider results. Results contain a canonical arXiv ID, title, authors, publication year, DOI when present, and abstract-page URL. Results are marked `metadata_only`. Versioned IDs are deduplicated within each page. A 429 indicates throttling and a 502 indicates provider failure.

This first adapter uses the [arXiv Atom API](https://info.arxiv.org/help/api/user-manual.html). OpenAlex, Semantic Scholar, cross-provider deduplication, and advanced filters are pending.

### PDF intake and ingestion status

- `POST /api/v1/workspaces/{id}/documents/upload?title=...` accepts a raw `application/pdf` request body.
- `POST /api/v1/workspaces/{id}/documents/import?identifier=...` downloads the PDF for an arXiv record already saved in that workspace. Writes require workspace edit permission and CSRF validation.
- `GET /api/v1/workspaces/{id}/documents` lists accessible documents with their latest ingestion status. It supports `limit` and an `after` cursor returned in `X-Next-Cursor`.
- Intake returns HTTP 202 with the document status. Identical bytes are deduplicated within a workspace. The separate ingestion worker persists page-aware text and marks the job as succeeded, retrying, or failed.

### Research and reports

- `POST /api/v1/workspaces/{id}/research/answer` accepts `question`, `mode` (`answer`, `summary`, `comparison`), up to four `documents`, and `allow_cloud`. Responses contain page-linked findings, quotes, and abstention.
- `POST /api/v1/workspaces/{id}/research/jobs` stores a draft. Use `POST .../jobs/{job_id}/approve`, `cancel`, or `retry` to change its state. `GET .../jobs` reports the requesting member's jobs.
- `GET .../jobs/{job_id}/report/{json|md|pdf}` returns the completed result when all its source chunks remain accessible. `GET .../research/bibliography` downloads the workspace's saved metadata as BibTeX.
- `GET /api/v1/workspaces/{id}/documents/{document_id}/pdf` reads the private PDF with current document authorization. The labels endpoints at `.../documents/{document_id}/labels` support GET, PUT, and DELETE with `kind` (`tag` or `collection`) and `name` for writes.
- `GET /api/v1/discovery/search` accepts `provider=arxiv|openalex|semantic_scholar`, `author`, and `year`. External metadata records link to their source; use the upload flow for PDFs obtained separately.
