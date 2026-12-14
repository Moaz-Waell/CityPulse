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
#: parameters but does not declare one. List such a route here (``"GET /api/…/{}": "<task>"``)
#: and its contract test becomes a strict xfail. Empty since P7-01: every route declares its ``422``
#: with ``problem_responses(…, 422)``.
DEFAULT_422: dict[str, str] = {}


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
