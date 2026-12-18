from concurrent.futures import ThreadPoolExecutor
import pytest
from app.schemas import Event
from app.service import ingest, answer, Conflict
from app.db import transaction


def ev(event_id, doc="d1", rev=1, operation="upsert", supplier="Kite Bearings", visibility="operations", excerpt="Payment terms: net 30 days."):
    data = dict(event_id=event_id, document_id=doc, revision=rev, operation=operation)
    if operation == "upsert": data.update(supplier=supplier, visibility=visibility, excerpt=excerpt)
    return Event(**data)


def test_higher_withdrawal_then_stale_update():
    assert ingest("alder", ev("e1", rev=1))["status"] == "applied"
    assert ingest("alder", ev("e2", rev=4, operation="withdraw"))["status"] == "applied"
    assert ingest("alder", ev("e3", rev=3))["status"] == "stale"
    assert answer("alder", "operations", "Kite Bearings", "What are the payment terms?")["status"] == "insufficient_evidence"
    with transaction() as conn:
        row = conn.execute("SELECT latest_revision,operation FROM documents WHERE company='alder' AND document_id='d1'").fetchone()
    assert row == (4, "withdraw")


def test_retry_and_revision_conflicts():
    event = ev("e1")
    assert ingest("alder", event)["status"] == "applied"
    assert ingest("alder", event)["status"] == "retry"
    with pytest.raises(Conflict): ingest("alder", ev("e1", excerpt="Payment terms: net 60 days."))
    assert ingest("alder", ev("e2"))["status"] == "duplicate_revision"
    with pytest.raises(Conflict): ingest("alder", ev("e3", excerpt="Payment terms: net 90 days."))


def test_company_and_role_isolation_and_latest_visibility():
    ingest("alder", ev("a1", visibility="operations", excerpt="Payment terms: net 30 days."))
    ingest("alder", ev("a2", rev=2, visibility="finance", excerpt="Payment terms: net 45 days."))
    ingest("birch", ev("b1", visibility="operations", excerpt="Payment terms: net 90 days."))
    assert answer("alder", "operations", "Kite Bearings", "What are the payment terms?")["status"] == "insufficient_evidence"
    finance = answer("alder", "finance", "Kite Bearings", "What are the payment terms?")
    assert finance["net_days"] == 45
    birch = answer("birch", "operations", "Kite Bearings", "What are the payment terms?")
    assert birch["net_days"] == 90


def test_conflicting_documents_return_all_citations():
    ingest("alder", ev("e1", doc="d1", excerpt="Payment terms: net 30 days."))
    ingest("alder", ev("e2", doc="d2", excerpt="Payment terms: net 45 days."))
    result = answer("alder", "operations", "Kite Bearings", "What are the payment terms?")
    assert result["status"] == "conflicting_evidence"
    assert len(result["citations"]) == 2
    assert "net_days" not in result


def test_concurrent_same_revision_requests_use_separate_connections():
    def submit(event_id):
        return ingest("alder", ev(event_id, rev=1))["status"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(submit, ["parallel-a", "parallel-b"]))
    assert sorted(statuses) == ["applied", "duplicate_revision"]
    with transaction() as conn:
        assert conn.execute("SELECT count(*) FROM documents WHERE company='alder' AND document_id='d1'").fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM event_receipts WHERE company='alder'").fetchone()[0] == 2


def test_authentication_roles_and_company_scope(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    import json
    credentials = {
        "alder-feed-token": {"identity":"alder_feed","company":"alder","role":"feed"},
        "alder-ops-token": {"identity":"alder_ops","company":"alder","role":"operations"},
        "birch-ops-token": {"identity":"birch_ops","company":"birch","role":"operations"},
    }
    monkeypatch.setenv("APP_CREDENTIALS", json.dumps(credentials))
    client = TestClient(app)
    event = ev("auth-event").model_dump(exclude_none=True)
    assert client.post("/events", json=event, headers={"Authorization":"Bearer alder-ops-token"}).status_code == 403
    assert client.post("/events", json=event, headers={"Authorization":"Bearer alder-feed-token"}).status_code == 200
    body = {"supplier":"Kite Bearings", "question":"What are the payment terms?"}
    assert client.post("/answers", json=body, headers={"Authorization":"Bearer alder-feed-token"}).status_code == 403
    other_company = client.post("/answers", json=body, headers={"Authorization":"Bearer birch-ops-token"})
    assert other_company.status_code == 200
    assert other_company.json()["status"] == "insufficient_evidence"


def test_conflicting_revision_is_rejected_even_when_original_revision_is_stale():
    ingest("alder", ev("e-high", rev=5))
    assert ingest("alder", ev("e-low", rev=2, excerpt="Payment terms: net 20 days."))["status"] == "stale"
    with pytest.raises(Conflict):
        ingest("alder", ev("e-low-conflict", rev=2, excerpt="Payment terms: net 21 days."))
