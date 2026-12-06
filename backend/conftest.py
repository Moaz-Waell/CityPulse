"""Workspace-wide pytest setup: makes the fixtures of ``tests/support/pg_harness.py`` available."""

pytest_plugins = ["pg_harness"]
