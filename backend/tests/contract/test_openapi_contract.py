"""SAD Tables 4.3-4.5 + the M3 additions against ``docs/api/openapi-*.json`` (P6-04 R1, §21.4).

Both directions: every row of :mod:`sad_routes` exists in OpenAPI with its tag, its success
statuses and its error statuses; every OpenAPI operation has a row, so a new route fails here until
someone adds it to the table. CI keeps the JSON files equal to the code
(``scripts/export_openapi.py --check``).
"""

from __future__ import annotations

import re
from typing import Any

import pytest

from openapi_docs import BACKEND, DEFAULT_422, SERVICES, Key, bare, operations
from sad_routes import ROUTES, Route

PROBLEM_JSON = "application/problem+json"
PROBLEM_REF = {"$ref": "#/components/schemas/Problem"}


def _key(route: Route) -> Key:
    return route.method, bare(route.full_path)


def _documented_errors() -> list[Any]:
    params = []
    for method, path in sorted(operations()):
        name = f"{method} {path}"
        owner = DEFAULT_422.get(name)
        marks = (
            [pytest.mark.xfail(strict=True, reason=f"{owner}: 422 documented as FastAPI's default")]
            if owner
            else []
        )
        params.append(pytest.param((method, path), id=name, marks=marks))
    return params


def test_every_row_is_unique() -> None:
    keys = [_key(route) for route in ROUTES]
    assert len(keys) == len(set(keys))


@pytest.mark.parametrize("route", ROUTES, ids=str)
def test_route_is_documented_as_the_sad_says(route: Route) -> None:
    operation = operations().get(_key(route))
    assert operation is not None, f"{route} ({route.source}) is not in OpenAPI"
    assert operation["tags"] == [route.tag]
    documented = set(operation["responses"])
    missing = {str(status) for status in (*route.success, *route.all_codes)} - documented
    assert not missing, f"{route}: undocumented {sorted(missing)} ({route.source})"
    successes = {status for status in documented if status.startswith("2")}
    assert successes == {str(status) for status in route.success}


@pytest.mark.parametrize("route", ROUTES, ids=str)
def test_openapi_says_who_needs_a_token(route: Route) -> None:
    assert bool(operations()[_key(route)].get("security")) is not route.public


def test_every_openapi_operation_has_a_row(capsys: pytest.CaptureFixture[str]) -> None:
    unknown = set(operations()) - {_key(route) for route in ROUTES}
    assert not unknown, f"add these routes to sad_routes.py: {sorted(unknown)}"
    with capsys.disabled():
        print(f"\ncontract table: {len(ROUTES)} rows = {len(operations())} OpenAPI operations")
    assert len(ROUTES) == len(operations())


@pytest.mark.parametrize("key", _documented_errors())
def test_documented_errors_are_problem_json(key: Key) -> None:
    responses = operations()[key]["responses"]
    wrong = []
    for status, response in responses.items():
        if status[0] not in "45":
            continue
        content = response.get("content", {})
        schemas = [media["schema"] for media in content.values() if "schema" in media]
        if PROBLEM_JSON not in content or schemas != [PROBLEM_REF]:
            wrong.append(status)
    assert not wrong, f"not documented as problem+json: {wrong}"


@pytest.mark.parametrize("key", sorted(operations()), ids=" ".join)
def test_every_route_has_a_summary(key: Key) -> None:
    assert operations()[key].get("summary", "").strip()


@pytest.mark.parametrize("service", SERVICES)
def test_every_code_of_the_table_exists_in_the_code(service: str) -> None:
    """A renamed or invented problem code fails here, not in a client."""
    folders = (BACKEND / "packages" / service / "src", BACKEND / "packages" / "common" / "src")
    source = "\n".join(
        file.read_text(encoding="utf-8") for folder in folders for file in folder.rglob("*.py")
    )
    codes = {
        code
        for route in ROUTES
        if route.service == service
        for group in route.all_codes.values()
        for code in group
    }
    assert {code for code in codes if not re.search(rf'["\']{code}["\']', source)} == set()
