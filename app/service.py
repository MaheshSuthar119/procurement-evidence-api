import json
import re
from psycopg.types.json import Jsonb
from .db import transaction
from .schemas import Event

TERM_LINE = re.compile(r"^Payment terms: net ([1-9][0-9]*) days\.$")

class Conflict(Exception):
    pass


def ingest(company: str, event: Event) -> dict:
    business = {"operation": event.operation}
    if event.operation == "upsert":
        business.update(supplier=event.supplier, visibility=event.visibility, excerpt=event.excerpt)
    payload = event.model_dump(exclude_none=True)
    with transaction() as conn:
        with conn.cursor() as cur:
            # Serialize all ingestion for a company. This is intentionally conservative and
            # makes event-id and revision checks race-safe across independent connections.
            cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (company,))
            cur.execute("SELECT payload, status FROM event_receipts WHERE company=%s AND event_id=%s", (company, event.event_id))
            previous = cur.fetchone()
            if previous:
                if previous[0] != payload:
                    raise Conflict("event_id already exists with different contents")
                return {"status": "retry"}

            cur.execute("""SELECT business_fields FROM revision_claims
                           WHERE company=%s AND document_id=%s AND revision=%s""",
                        (company, event.document_id, event.revision))
            claim = cur.fetchone()
            if claim:
                if claim[0] != business:
                    raise Conflict("document revision already exists with different business fields")
                cur.execute("INSERT INTO event_receipts(company,event_id,document_id,revision,payload,status) VALUES (%s,%s,%s,%s,%s,%s)",
                            (company,event.event_id,event.document_id,event.revision,Jsonb(payload),"duplicate_revision"))
                return {"status": "duplicate_revision"}

            cur.execute("INSERT INTO revision_claims(company,document_id,revision,business_fields,first_event_id) VALUES (%s,%s,%s,%s,%s)",
                        (company,event.document_id,event.revision,Jsonb(business),event.event_id))
            cur.execute("SELECT latest_revision FROM documents WHERE company=%s AND document_id=%s FOR UPDATE",
                        (company,event.document_id))
            current = cur.fetchone()
            if current is None or event.revision > current[0]:
                cur.execute("""INSERT INTO documents(company,document_id,latest_revision,operation,supplier,visibility,excerpt)
                               VALUES (%s,%s,%s,%s,%s,%s,%s)
                               ON CONFLICT(company,document_id) DO UPDATE SET
                               latest_revision=EXCLUDED.latest_revision, operation=EXCLUDED.operation,
                               supplier=EXCLUDED.supplier, visibility=EXCLUDED.visibility, excerpt=EXCLUDED.excerpt,
                               updated_at=now()""",
                            (company,event.document_id,event.revision,event.operation,event.supplier,event.visibility,event.excerpt))
                status = "applied"
            else:
                status = "stale"
            cur.execute("INSERT INTO event_receipts(company,event_id,document_id,revision,payload,status) VALUES (%s,%s,%s,%s,%s,%s)",
                        (company,event.event_id,event.document_id,event.revision,Jsonb(payload),status))
            return {"status": status}


def answer(company: str, role: str, supplier: str, question: str) -> dict:
    if question.strip().casefold() != "what are the payment terms?":
        raise ValueError("Only the question 'What are the payment terms?' is supported")
    with transaction() as conn:
        with conn.cursor() as cur:
            # Visibility is applied to the current document state, never to historical events.
            cur.execute("""SELECT document_id, latest_revision, excerpt FROM documents
                           WHERE company=%s AND operation='upsert'
                           AND lower(btrim(supplier))=lower(btrim(%s))
                           AND (%s='finance' OR visibility='operations')
                           ORDER BY document_id""", (company,supplier,role))
            rows = cur.fetchall()
    citations = []
    values = set()
    for document_id, revision, excerpt in rows:
        for line in excerpt.splitlines():
            match = TERM_LINE.fullmatch(line)
            if match:
                values.add(int(match.group(1)))
                citations.append({"document_id": document_id, "revision": revision, "line": line})
    if not citations:
        return {"status": "insufficient_evidence", "citations": []}
    if len(values) > 1:
        return {"status": "conflicting_evidence", "citations": citations}
    return {"status": "answered", "net_days": next(iter(values)), "citations": citations}
