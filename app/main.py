from fastapi import FastAPI, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from .config import load_credentials, Principal
from .schemas import Event, AnswerRequest
from .service import ingest, answer, Conflict

app = FastAPI(title="Synq Procurement Evidence API", version="1.0.0")


def authenticate(authorization: str | None = Header(default=None)) -> Principal:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Bearer credential required")
    token = authorization[7:]
    principal = load_credentials().get(token)
    if principal is None:
        raise HTTPException(401, "Invalid credential")
    return principal

@app.get("/healthz")
def healthz():
    return {"status": "ok"}

@app.get("/readyz")
def readyz():
    from .db import transaction
    try:
        with transaction() as conn:
            conn.execute("SELECT 1")
        return {"status": "ready", "database": "ok"}
    except Exception:
        raise HTTPException(503, "database unavailable")

@app.post("/events")
def post_event(event: Event, principal: Principal = Depends(authenticate)):
    if principal.role != "feed":
        raise HTTPException(403, "Feed identity required")
    try:
        return ingest(principal.company, event)
    except Conflict as exc:
        raise HTTPException(409, str(exc))

@app.post("/answers")
def post_answer(request: AnswerRequest, principal: Principal = Depends(authenticate)):
    if principal.role not in {"operations", "finance"}:
        raise HTTPException(403, "Reader identity required")
    try:
        return answer(principal.company, principal.role, request.supplier, request.question)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
