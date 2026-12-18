import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pytest
from app.db import connect
from scripts_migrate_helper import apply_migrations

@pytest.fixture(scope="session", autouse=True)
def schema():
    if not os.getenv("DATABASE_URL"):
        pytest.skip("Set DATABASE_URL to a disposable PostgreSQL database for integration tests")
    apply_migrations()

@pytest.fixture(autouse=True)
def clean_tables(schema):
    conn = connect()
    try:
        with conn.transaction():
            conn.execute("TRUNCATE event_receipts, revision_claims, documents")
    finally:
        conn.close()
