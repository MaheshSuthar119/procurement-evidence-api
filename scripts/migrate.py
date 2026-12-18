from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.db import connect

root = Path(__file__).resolve().parents[1]
conn = connect()
try:
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
            for path in sorted((root / "migrations").glob("*.sql")):
                cur.execute("SELECT 1 FROM schema_migrations WHERE version=%s", (path.name,))
                if cur.fetchone():
                    continue
                cur.execute(path.read_text())
                cur.execute("INSERT INTO schema_migrations(version) VALUES (%s)", (path.name,))
                print(f"applied {path.name}")
finally:
    conn.close()
