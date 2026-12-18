import json
import os
from dataclasses import dataclass

@dataclass(frozen=True)
class Principal:
    identity: str
    company: str
    role: str


def load_credentials() -> dict[str, Principal]:
    """Load opaque bearer tokens mapped to server-side identities."""
    raw = os.getenv("APP_CREDENTIALS", "{}")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("APP_CREDENTIALS must be valid JSON") from exc
    result: dict[str, Principal] = {}
    for token, item in data.items():
        if not token or not isinstance(item, dict):
            raise RuntimeError("Invalid credential configuration")
        role = item.get("role")
        if role not in {"feed", "operations", "finance"}:
            raise RuntimeError(f"Invalid role for identity {item.get('identity')}")
        result[token] = Principal(item["identity"], item["company"], role)
    return result
