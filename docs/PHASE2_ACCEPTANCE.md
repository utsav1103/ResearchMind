# Phase 2 acceptance (WSL, disposable PostgreSQL only)

The committed Python lock includes the Phase 2 dependencies. Never send actual `.env` files, credentials, private documents, test databases or virtual environments back with the source. PostgreSQL tests are not equivalent to the SQLite tests.

## 1. Install from the lock

From the extracted repository root, in network-enabled WSL Ubuntu:

```bash
cd backend
uv sync --locked --python 3.12
uv run --locked python --version
uv pip check
cd ..
```

The commands below expect Python 3.12 and psycopg. If tools report lint/type errors, keep the actual diagnostics; fix them and rerun before accepting the gate. Do not suppress tests or warnings just to obtain a pass.

## 2. Provision a dedicated database

Use a fresh local PostgreSQL instance or a disposable PostgreSQL container. Example with Ubuntu's PostgreSQL packages (if not already installed):

```bash
sudo apt update
sudo apt install postgresql postgresql-client
sudo service postgresql start
sudo -u postgres createuser --pwprompt researchmind_test_user
sudo -u postgres createdb -O researchmind_test_user researchmind_test
```

Choose a new password at the prompt; if these names already exist, choose a new dedicated test role/database, with database name beginning `researchmind_test`. Never use a database that contains real data. This is local development, not a public deployment guide. Set the URL in your shell (password is entered without echo and URL-encoded):

```bash
export RESEARCHMIND_TEST_POSTGRES_URL="$(python3 -c 'from getpass import getpass; from urllib.parse import quote; print("postgresql+psycopg://researchmind_test_user:" + quote(getpass("Test DB password: "), safe="") + "@127.0.0.1:5432/researchmind_test")')"
```

Adjust role/database names if you chose different ones. Do not print or share this variable.

## 3. Run the acceptance script

```bash
bash backend/scripts/phase2_acceptance.sh
```

The script checks the Python version and requires an empty dedicated database. It upgrades, downgrades to base, upgrades again, runs `alembic check`, then all tests including live PostgreSQL tests, fails on skipped tests, and runs Ruff, mypy and dependency checks. It intentionally stops on failure. The roundtrip is destructive and only for the empty disposable database. If the database is already migrated, do not rerun the roundtrip script against it: use another fresh disposable database or run the following non-destructive checks:

```bash
cd backend
export RESEARCHMIND_DATABASE_URL="$RESEARCHMIND_TEST_POSTGRES_URL"
uv run --locked alembic check
uv run --locked pytest -q -rs
uv run --locked ruff check .
uv run --locked mypy app
uv pip check
```

Five live tests cover migrated-schema parity (including check constraint names), every composite tenant link, concurrent cleanup claims, concurrent shared throttling and login versus disablement. The mutation tests use synthetic data only and clean up their own rows. The cleanup concurrency test requires an empty outbox. The shared counter test may remove expired counters in this dedicated test database. The complete script passed on Python 3.12 against a disposable PostgreSQL 19 beta instance. See PROJECT_STATUS.md for the latest results.

## 4. Return actual evidence

Provide command output, the updated `uv.lock`, any source fixes and the Git bundle or source ZIP (exclude `.git`, `.env`, database files, dependencies and caches). Verify the current commit before editing. Do not overwrite recovered history. A successful run is evidence for this checkpoint; the remaining operational cleanup, real derived-store adapters, future write fencing and full security acceptance must still be reviewed before Phase 3.

## Cleanup operation notes

`cleanup_batch` is a bounded poll, not a deployed scheduler. PostgreSQL claims one due event with `FOR UPDATE SKIP LOCKED`. Retryable errors persist an attempt count and sanitized reason with 30-second exponential delay capped at one hour. Eight failures mark an event dead; logical revocation remains. Account dependencies defer for 30 seconds without consuming failure attempts. An internal `requeue_dead(db, event_id)` helper can be called in an authorized maintenance transaction after investigating an error. It never restores access. Do not enable periodic polling without real, scoped and idempotent purge adapters, bounded I/O timeouts and monitoring. No default no-op purge adapter is provided. Document intents are not polled without an explicit document purge callback. Database and external file/cache/vector changes are not atomically committed together; retries must be idempotent. Future ingestion/index/report services must lock/revalidate active workspace and document versions before publication, and ensure derived content (including generated reports/conversations) is revoked or removed according to policy. Those stores are not implemented yet.
