# Synq AI — Forward Deployed Engineer Exercise

A deterministic, evidence-backed procurement API. It ingests versioned supplier document events and answers the supported payment-terms question with exact source lines.

## Live Deployment

- **Production API:** https://synq-procurement-api.onrender.com
- **Interactive API documentation:** https://synq-procurement-api.onrender.com/docs
- **Readiness endpoint:** https://synq-procurement-api.onrender.com/readyz
- **Hosting:** Render (Docker)
- **Database:** Neon PostgreSQL (`production-api` branch)

The service is deployed and has passed live database connectivity, fixture replay, and authenticated answer verification.

The root `/` path does not serve a homepage. Use `/docs` for interactive API documentation and `/readyz` for database readiness.

## Design

- **Scope:** Company is derived only from the authenticated bearer credential. The request body has no company field.
- **Roles:** Feed credentials may call `/events`; operations and finance credentials may call `/answers`. Operations sees only current `operations` documents; Finance sees both visibilities.
- **Revision model:** `documents` stores one current row per `(company, document_id)`, including withdrawal tombstones. `revision_claims` records the unique business payload for every claimed revision, including stale revisions. `event_receipts` records event-ID payloads and outcomes.
- **Concurrency:** Ingestion takes a transaction-scoped PostgreSQL advisory lock per company before checking event ID and revision claims. This deliberately serializes a company's feed, making deduplication and maximum-revision decisions safe across independent connections. The receipt, revision claim, and current document change commit or roll back together.
- **Retry:** JSONB equality makes object key order irrelevant. Same ID/same payload returns `retry`; same ID/changed payload returns HTTP 409. Same document/revision/same business fields under a new ID returns `duplicate_revision`; changed business fields return HTTP 409.
- **Answering:** Only current upsert rows are queried. Visibility is applied after current-state selection, so an inaccessible newest revision cannot reveal an older revision. Exact full-line matching is used; no fuzzy extraction or language model is involved.

## Run Locally

Requirements: Docker Compose and Python 3.12+.

### 1. Configure credentials

```bash
cp .env.example .env
python scripts/generate_credentials.py
```

Copy the generated `APP_CREDENTIALS` JSON into your private `.env` file. Never commit `.env` or expose generated tokens.

### 2. Start PostgreSQL

```bash
docker compose up --build -d db
```

### 3. Install dependencies and migrate

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'

export DATABASE_URL='postgresql://synq:local_only_change_me@localhost:5433/synq'
python scripts/migrate.py
```

### 4. Load environment variables and start the API

```bash
set -a && . ./.env && set +a
uvicorn app.main:app --reload
```

Alternatively, run the API in Docker Compose after placing `APP_CREDENTIALS=...` in `.env`:

```bash
docker compose up --build -d
docker compose exec api python scripts/migrate.py
```

The application uses `DATABASE_URL`. The migration script uses the same variable and same database. Local Compose overrides it to the internal `db` hostname.

**Do not commit `.env`.**

## Replay Supplied Fixture

Place the supplied `events.jsonl` beside this project (or pass its path). `scripts/replay.py` maps fixture feed labels to generated tokens using the server credential map in `APP_CREDENTIALS`.

```bash
export APP_CREDENTIALS='...same private JSON...'
python scripts/replay.py /path/to/events.jsonl
```

The final Alder HTTP 409 is expected. Replay continues past 4xx responses and stops on 5xx responses.

## API Examples

```bash
curl -s http://localhost:8000/healthz
curl -s http://localhost:8000/readyz

curl -s -X POST http://localhost:8000/answers \
  -H "Authorization: Bearer $ALDER_FINANCE_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"supplier":"Kite Bearings","question":"What are the payment terms?"}'
```

`APP_CREDENTIALS` is a JSON object keyed by random bearer token. Each value has `identity`, `company`, and `role`. The generator creates two feed credentials and four reader credentials (operations and finance for each company).

Tokens are generated at setup time and must remain private. For real deployment, use a managed secret store and rotate credentials.

## Tests

Tests use real PostgreSQL and separate connections; they intentionally skip if `DATABASE_URL` is unset.

```bash
export DATABASE_URL='postgresql://synq:local_only_change_me@localhost:5433/synq'
pip install -e '.[test]'
python -m pytest
```

**Local verification result:** 7 tests passed.

Coverage includes:

- Higher-revision withdrawal followed by stale upsert.
- Event retries.
- Same-revision duplicate and conflict.
- Wrong-company and wrong-role isolation at the service boundary.
- Latest-revision visibility.
- Conflicting evidence.
- Simultaneous same-revision submissions through separate PostgreSQL connections.

## Neon Deployment and Migration Rehearsal

The project was deployed using Render and Neon PostgreSQL.

### Migration rehearsal

A disposable Neon branch named `migration-rehearsal` was created from the production branch.

The migration script successfully applied `001_initial.sql`. The migration record and expected tables were verified:

- `documents`
- `event_receipts`
- `revision_claims`
- `schema_migrations`

### Live database

A separate Neon branch named `production-api` was created with a clean schema. The migration script successfully applied `001_initial.sql`, and the migration record and expected tables were verified.

### Render deployment

The application was deployed from the GitHub repository using its Dockerfile.

- Docker image built successfully.
- Uvicorn started successfully.
- Render health checks against `/readyz` returned HTTP 200.
- The deployed application successfully connected to Neon.

### Live readiness verification

Request:

```bash
curl -f https://synq-procurement-api.onrender.com/readyz
```

Verified response:

```json
{
  "status": "ready",
  "database": "ok"
}
```

### Live fixture replay

The supplied 12-event fixture was replayed against the deployed Render API.

Observed outcomes:

| Result | Count |
|---|---:|
| `applied` | 7 |
| `stale` | 2 |
| `retry` | 1 |
| `duplicate_revision` | 1 |
| Expected HTTP 409 conflict | 1 |

The final HTTP 409 was expected because the fixture attempts to reuse a document revision with different business fields.

### Live answer verification

An authenticated request to the deployed `POST /answers` endpoint was made for:

- Supplier: `Kite Bearings`
- Question: `What are the payment terms?`

Verified response:

```json
{
  "status": "answered",
  "net_days": 30,
  "citations": [
    {
      "document_id": "terms-02",
      "revision": 1,
      "line": "Payment terms: net 30 days."
    }
  ]
}
```

This confirms that the live API can retrieve the payment-term answer and return its supporting evidence citation from the Neon database.

### Deployment security

The following environment variables are configured through the hosting provider's environment settings:

- `DATABASE_URL`
- `APP_CREDENTIALS`

Actual credentials and database connection strings are not included in the repository.

## Operations Note

- **Readiness:** Check `/readyz`, then issue a harmless authenticated answer request. `/healthz` only proves the process is alive; `/readyz` checks the database.
- **Repeated errors after release:** Compare deployment version and error rate; inspect sanitized HTTP status and exception class, not request bodies, excerpts, bearer tokens, or supplier evidence. Check Neon connectivity, migration version, and connection limits. Pause or roll back the app image if needed while preserving the database and new rows.
- **Customer verification:** Ask the customer to confirm company, reader role, and supplier; compare each returned document ID/revision/line with the source document they are authorized to see. Never share Finance evidence with Operations.
- **Known gaps:** Demo bearer tokens are static process configuration; there is no token revocation UI, audit export, rate limiting, pagination, structured observability, secret-manager integration, or production hosting manifest. The advisory lock serializes all events for one company and may limit throughput.
- **Next priority:** Add operational audit/metrics and narrow locking to `(company, document_id)` using a collision-safe lock strategy after measuring throughput.
- **Decision to explain:** Company-scoped advisory transaction locking was chosen for correctness and simplicity under the exercise's concurrency requirement. The concurrent integration test is designed to catch a race where two connections both observe an unclaimed revision and attempt to apply it.

## Submission Evidence Checklist

- [x] Push source code to a private GitHub repository.
- [x] Deploy the API to Render.
- [x] Connect the deployed API to Neon PostgreSQL.
- [x] Apply migration on a disposable Neon rehearsal branch.
- [x] Verify migration on the live database branch.
- [x] Run the fixture replay against the deployed API, including the expected final HTTP 409.
- [x] Run pytest against real PostgreSQL (7 passed).
- [x] Verify live `/readyz`.
- [x] Verify live authenticated `/answers` with an evidence citation.
- [ ] Share demo credentials privately only if requested.
- [ ] Disclose coding-assistant use and personally verify/explain the transaction and tests.

## Submission Links

- **GitHub repository:** https://github.com/MaheshSuthar119/procurement-evidence-api
- **Live API:** https://synq-procurement-api.onrender.com
- **API documentation:** https://synq-procurement-api.onrender.com/docs
- **Readiness check:** https://synq-procurement-api.onrender.com/readyz
