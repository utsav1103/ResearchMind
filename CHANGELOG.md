# Changelog
## 0.1.0 (unreleased)
- Approved architecture documentation and initial API/frontend connectivity foundation.
- Five backend foundation tests pass in available Python 3.13 runtime.
- Dependency locks, frontend build and infrastructure pending.
- Added validated foundation settings, privacy-conscious JSON request logging, four additional test cases, Tailwind Vite configuration, architecture sequence/ER diagrams, threat acceptance checks and MIT licence.

- Integrated user-generated dependency locks and Ruff corrections; local WSL verification reported successful. Original Git history recovery remains blocked.

- Authorized Git history recovery from exact integrated snapshot; Phase 1 accepted.
- Phase 2 checkpoint A: identity ORM/migration, credential primitives, workspace membership query, bounded private storage and unit tests. Not yet an authenticated application.

- Phase 2B partial: PostgreSQL connection dependency, identity and workspace API routes, session rotation and CSRF, four API regression tests; dependency lock refresh blocked.

## Phase 2C (incomplete)
- Add session absolute expiry, profile editing, local authentication throttling and sanitized errors.
- Add document grants and durable logical deletion requests; physical cleanup pending.
- Add five regression/adversarial tests and two migrations.

- Phase 2D: shared PostgreSQL admission counter migration, password confirmation for deletion, mutation row locks, workspace pagination, document grant endpoints and retryable local cleanup service. Acceptance remains blocked.

### Phase 2E (incomplete)
- Added research relational tables and explicit migration 0005; tenant-bound relationships and selected constraints.
- Added bounded cleanup polling and schema/retry tests; live PostgreSQL test opt-in.

### Phase 2F (incomplete)
- Revision 0006 extends metadata, job bounds, scoped deletion intents and persistent retry state.
- Add document deletion API and scoped cleanup; workspace orphan cleanup, per-event claims, exponential backoff, dead-event requeue and account deferral.
- Recheck login state after password verification; lock/revalidate workspace authorization before mutation.
- Add offline migration declaration parity, all 20 composite FK checks, cleanup/adversarial regression tests and five opt-in live PostgreSQL tests; WSL acceptance script.
