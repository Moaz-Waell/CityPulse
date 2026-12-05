"""Shared fixtures for integration tests (testcontainers PostgreSQL + Redis), added in Phase 1.

Every test collected under ``tests/integration`` gets the ``integration`` marker, so a run can
select or skip them with ``-m integration`` / ``-m "not integration"``. Tests that need Docker
must skip cleanly when it is unavailable, so ``uv run pytest -q`` stays green without Docker.
"""

from __future__ import annotations

from pathlib import Path

import pytest

_HERE = Path(__file__).parent


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if _HERE in Path(str(item.path)).parents:
            item.add_marker(pytest.mark.integration)
