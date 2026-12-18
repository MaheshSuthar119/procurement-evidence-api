# Synq AI — Forward Deployed Engineer exercise

A deterministic, evidence-backed procurement API. It ingests versioned supplier document events and answers the supported payment-terms question with exact source lines.

## Design

- **Scope:** company is derived only from the authenticated bearer credential. The body has no company field.
- **Roles:** feed credentials may call `/events`; operations and finance credentials may call `/answers`. Operations sees only current `operations` documents; Finance sees both visibilities.
- **Revision model:** `documents` stores one current row per `(company, document_id)`, including withdrawal tombstones. `revision_claims` records the unique business payload for every claimed revision, including stale revisions. `event_receipts` records event-id payloads and outcomes.
- **Concurrency:** ingestion takes a transaction-scoped PostgreSQL advisory lock per company before checking event ID and revision claims. This deliberately serializes a company's feed, making dedupe and max-revision decisions safe across independent connections. The receipt, revision claim and current document change commit or roll back together.
- **Retry:** JSONB equality makes object key order irrelevant. Same ID/same payload returns `retry`; same ID/changed payload is 409. Same document/revision/same business fields under a new ID returns `duplicate_revision`; changed business fields are 409.
- **Answering:** only current upsert rows are queried. Visibility is applied after current-state selection, so an inaccessible newest revision cannot reveal an older revision. Exact full-line matching is used; no fuzzy extraction or model is involved.

## Run locally

Requirements: Docker Compose and Python 3.12+.

```bash
cp .env.example .env
# Generate fresh random demo credentials; copy the APP_CREDENTIALS line into .env.
python scripts/generate_credentials.py
# Start Postgres and API

docker compose up --build -d db
# For a host-run migration, create a venv and install the package first:
python -m venv .venv && . .venv/bin/activate
pip install -e '.[test]'
export DATABASE_URL='postgresql://synq:local_only_change_me@localhost:5433/synq'
python scripts/migrate.py
# Load APP_CREDENTIALS from your private .env into this shell.
set -a && . ./.env && set +a
uvicorn app.main:app --reload
```

Alternatively run the API in Compose after placing `APP_CREDENTIALS=...` in `.env`:

```bash
docker compose up --build -d
# Compose starts API after Postgres; apply migration in the API container:
docker compose exec api python scripts/migrate.py
```

The app uses `DATABASE_URL`. The migration script uses the same variable and same database. Local Compose overrides it to the internal `db` hostname. Do not commit `.env`.

## Replay supplied fixture

Place the supplied `events.jsonl` beside this project (or pass its path). `scripts/replay.py` maps fixture feed labels to generated tokens using the server credential map in `APP_CREDENTIALS`.

```bash
export APP_CREDENTIALS='...same private JSON...'
python scripts/replay.py /path/to/events.jsonl
```

The final Alder 409 is expected; replay continues past 4xx responses and stops on 5xx.

## API examples

```bash
curl -s http://localhost:8000/healthz
curl -s http://localhost:8000/readyz
curl -s -X POST http://localhost:8000/answers \
  -H "Authorization: Bearer $ALDER_FINANCE_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"supplier":"Kite Bearings","question":"What are the payment terms?"}'
```

`APP_CREDENTIALS` is a JSON object keyed by random bearer token. Each value has `identity`, `company`, and `role`. The generator creates two feed credentials and four reader credentials (operations and finance for each company). Tokens are generated at setup time and must remain private. For real deployment, use a managed secret store and rotate credentials.

## Tests

Tests use real PostgreSQL and separate connections; they intentionally skip if `DATABASE_URL` is unset.

```bash
export DATABASE_URL='postgresql://synq:local_only_change_me@localhost:5433/synq'
pip install -e '.[test]'
python -m pytest
```

Coverage includes: higher-revision withdrawal followed by stale upsert; event retries; same-revision duplicate and conflict; wrong-company and wrong-role isolation at the service boundary; latest-revision visibility; conflicting evidence; and simultaneous same-revision submissions through separate PostgreSQL connections.

## Neon deployment and migration rehearsal

1. Create a Neon project and a disposable branch for rehearsal. Use a direct connection for migrations. For the app, use Neon pooled connection string if the host has many short-lived workers; psycopg opens a normal transaction per request. This implementation relies on transaction-scoped advisory locks, not session state, so transaction pooling is compatible.
2. Store the Neon connection string as `DATABASE_URL` and the generated credentials JSON as `APP_CREDENTIALS` in the hosting provider's secret manager. Never paste live secrets into the repo, README, logs, screenshots or public issue tracker.
3. Build and deploy the container. Run `python scripts/migrate.py` as a release step, then check `/readyz` to prove the app can execute a query against Neon.
4. On a disposable Neon branch, run the migration, inspect `schema_migrations` and the three tables, then delete the branch. For a rollback rehearsal, deploy the previous app image while retaining the additive schema. Do not drop newly ingested data as a rollback technique.
5. Run fixture replay against a fresh database/branch, then execute tests with `DATABASE_URL` pointed at a disposable test database.

A smoke check is `curl -f "$API_URL/readyz"`; a successful response is `{"status":"ready","database":"ok"}`. This repository does not claim a live Neon deployment: actual deployment requires the candidate's Neon account and hosting credentials.

## Operations note

- **Readiness:** check `/readyz`, then issue a harmless authenticated answer request. `/healthz` only proves the process is alive; `/readyz` checks the database.
- **Repeated errors after release:** compare deployment version and error rate; inspect sanitized HTTP status and exception class, not request bodies, excerpts, bearer tokens or supplier evidence. Check Neon connectivity, migration version and connection limits. Pause/roll back the app image if needed while preserving the database and new rows.
- **Customer verification:** ask the customer to confirm company, reader role and supplier; compare each returned document ID/revision/line with the source document they are authorized to see. Never share Finance evidence with Operations.
- **Known gaps:** demo bearer tokens are static process configuration; there is no token revocation UI, audit export, rate limiting, pagination, structured observability, secret-manager integration, or production hosting manifest. The advisory lock serializes all events for one company and may limit throughput.
- **Next priority:** add operational audit/metrics and narrow locking to `(company, document_id)` using a collision-safe lock strategy after measuring throughput.
- **Decision to explain:** company-scoped advisory transaction locking was chosen for correctness and simplicity under the exercise's concurrency requirement. The concurrent integration test is designed to catch a race where two connections both observe an unclaimed revision and attempt to apply it.

## Submission evidence checklist

- [ ] Push this source to a private repository or submit a source archive.
- [ ] Deploy to Neon and attach a real `/readyz` smoke-check result.
- [ ] Rehearse migrations on a disposable Neon branch and record the result.
- [ ] Run the fixture replay and attach output, including expected final 409.
- [ ] Run `pytest` against real PostgreSQL and attach output.
- [ ] Share demo credentials privately only if requested.
- [ ] Disclose coding-assistant use and personally verify/explain the transaction and tests.

