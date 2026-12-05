"""Emergency API layer: the API Router & Auth Guard and thin controllers (one OpenAPI tag each).

Rule: parse/validate → call a domain use case → map the result or exception to a response. No SQL,
no Redis, no business rules. ``api`` must not import ``sqlalchemy``, ``asyncpg``, ``redis`` or the
``adapters`` package (import-linter contracts 2 and 3); adapters are wired in ``main``.
"""
