CREATE TABLE IF NOT EXISTS revision_claims (
    company TEXT NOT NULL,
    document_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0),
    business_fields JSONB NOT NULL,
    first_event_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (company, document_id, revision)
);

CREATE TABLE IF NOT EXISTS event_receipts (
    company TEXT NOT NULL,
    event_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0),
    payload JSONB NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('applied','stale','duplicate_revision')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (company, event_id)
);

CREATE TABLE IF NOT EXISTS documents (
    company TEXT NOT NULL,
    document_id TEXT NOT NULL,
    latest_revision INTEGER NOT NULL CHECK (latest_revision > 0),
    operation TEXT NOT NULL CHECK (operation IN ('upsert','withdraw')),
    supplier TEXT,
    visibility TEXT CHECK (visibility IN ('operations','finance')),
    excerpt TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (company, document_id),
    CHECK ((operation='withdraw' AND supplier IS NULL AND visibility IS NULL AND excerpt IS NULL)
        OR (operation='upsert' AND supplier IS NOT NULL AND visibility IS NOT NULL AND excerpt IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS documents_supplier_idx ON documents(company, lower(btrim(supplier))) WHERE operation='upsert';
