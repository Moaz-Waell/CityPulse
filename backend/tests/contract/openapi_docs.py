"""The committed OpenAPI files, read once (P6-04). Shared by ``test_openapi_contract.py`` and
``tests/security/test_role_matrix.py``."""

from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[2]
API_DOCS = BACKEND.parent / "docs" / "api"
SERVICES = ("identity", "civic", "emergency")
METHODS = frozenset({"get", "post", "put", "patch", "delete", "head", "options", "trace"})

type Key = tuple[str, str]  # method, path without parameter names

#: FastAPI adds its own ``422`` (``HTTPValidationError``, ``application/json``) to a route that has
#: parameters but does not declare one. The running service answers problem+json all the same
#: (tests/security/test_role_matrix.py proves it): only the document is wrong. Route -> owning task.
DEFAULT_422 = {
    "DELETE /api/identity/me/devices/{}": "P2-01",
    "GET /api/civic/receipts/{}": "P3-01",
    "GET /api/civic/tickets/{}": "P3-01",
    "POST /api/emergency/{}/audio-url": "P4-01",
    "GET /api/emergency/{}": "P4-01",
    "POST /api/emergency/{}/call": "P4-03",
}


def bare(path: str) -> str:
    return re.sub(r"\{[^}]*\}", "{}", path)


@cache
def operations() -> dict[Key, dict[str, Any]]:
    found: dict[Key, dict[str, Any]] = {}
    for service in SERVICES:
        document = json.loads((API_DOCS / f"openapi-{service}.json").read_text(encoding="utf-8"))
        for path, item in document["paths"].items():
            for method in METHODS & item.keys():
                found[(method.upper(), bare(path))] = item[method]
    return found
