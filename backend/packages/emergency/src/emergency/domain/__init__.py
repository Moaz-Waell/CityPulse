"""Emergency domain layer: entities, state machines, rules, ports (``typing.Protocol``) and use
cases.

Pure Python. Must not import ``fastapi``, ``starlette``, ``sqlalchemy``, ``asyncpg``, ``redis``,
``boto3``, ``httpx`` or ``firebase_admin``, nor the ``api``/``adapters``/``main`` modules
(import-linter contracts 2 and 4). Type-checked with ``mypy --strict``.
"""
