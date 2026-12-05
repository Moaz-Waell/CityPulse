"""``Idempotency-Key`` handling (SAD Table 4.1, D6-10). Filled in Phase 1.

Will store ``{receipt_id | emergency_id, body_hash}`` in Redis for 24 h for
``POST /api/civic/tickets`` and ``POST /api/emergency/sos``. Same key + same body returns the
first response; same key + different body → ``422 IDEMPOTENCY_KEY_REUSED``.
Plumbing only: the services own the Redis adapters that use it.
"""
