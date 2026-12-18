import os
from contextlib import contextmanager
import psycopg


def connect():
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL is required")
    # psycopg uses transaction-scoped advisory locks only; no session state is relied upon.
    return psycopg.connect(dsn, connect_timeout=10)

@contextmanager
def transaction():
    conn = connect()
    try:
        with conn.transaction():
            yield conn
    finally:
        conn.close()
