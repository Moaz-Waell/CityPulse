"""Placeholder so the integration folder and marker exist before Phase 1 adds real tests."""

from __future__ import annotations

import pytest


def test_integration_marker_is_applied(request: pytest.FixtureRequest) -> None:
    assert request.node.get_closest_marker("integration") is not None
