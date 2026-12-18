import json, os, sys
from pathlib import Path
import httpx

base = os.getenv("API_URL", "http://localhost:8000")
creds = json.loads(os.environ["APP_CREDENTIALS"])
tokens = {v["identity"]: k for k,v in creds.items()}
fixture = Path(sys.argv[1] if len(sys.argv)>1 else "../events.jsonl")
with httpx.Client(timeout=15) as client:
    for number, raw in enumerate(fixture.read_text().splitlines(), 1):
        if not raw.strip(): continue
        item = json.loads(raw)
        token = tokens[item["feed"]]
        response = client.post(base+"/events", json=item["event"], headers={"Authorization":f"Bearer {token}"})
        try: body = response.json()
        except ValueError: body = response.text
        print(f"line={number} http={response.status_code} body={body}")
        if response.status_code >= 500:
            raise SystemExit("server error; stopping replay")
        # Expected 409 fixture conflict is intentionally non-fatal.
