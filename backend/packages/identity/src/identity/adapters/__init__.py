"""Identity adapters: the ONLY code that touches PostgreSQL, Redis, storage signing or external
APIs.

Adapters implement the ports declared in ``identity.domain``. They must not import ``identity.api``
(import-linter contract 2). Wired into the domain by the composition root ``identity.main``.
"""
