# API contract
Implemented: GET /health/live, /health/ready (503 until infrastructure), /api/v1/status. All remaining endpoints below are planned, not available.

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
