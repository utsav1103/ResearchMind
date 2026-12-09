# Threat model and security plan
Untrusted boundaries: browser, PDFs, academic APIs, model outputs, job queue. Argon2id, hashed opaque session tokens, HttpOnly cookies, CSRF and origin checks, Redis rate limits, parameterized SQL, tenant-scoped authorization including vector and cache filters. Admin operational access excludes private content. Upload limits, generated paths, isolated resource-limited parsing; outbound allowlisted downloads with DNS/IP and redirect checks against SSRF. No arbitrary agent tools; evidence is data, never instructions. Safe rendering, no secret/content logs, bounded retries and concurrency. Local-first; cloud disclosure and explicit opt-in. TLS, secret management, backup/restore and deletion tests required before public deployment.

Implemented in foundation only: generated request IDs, no-store and nosniff response headers, no permissive CORS, readiness fails closed. All other controls pending.

## Threat acceptance checks (planned)
| Boundary | Adversarial check | Required outcome |
|---|---|---|
| Browser/API | Missing session, CSRF, foreign workspace ID | Reject without exposing private resource |
| Worker | Stale job after deletion or revoked grant | Stop before reading or publishing evidence |
| Vector/cache | Foreign tenant candidate or stale version | Reject at relational revalidation |
| Download | Private IP, redirect to private IP, DNS rebinding | Reject; connect only to validated destination |
| Parser | Oversized, malformed or resource-exhausting PDF | Bounded failure and no ready index |
| Model | Embedded instruction requesting secrets or tools | No tool execution or secret disclosure |
| Reports | HTML/script in extracted or generated content | Render as safe text or sanitized markup |

Foundation request logging emits only event, timestamp, severity, request ID, status and duration. Run Uvicorn with `--no-access-log` to avoid its separate URL access logs. Production logging, exception redaction and reverse proxy logging require later verification.
