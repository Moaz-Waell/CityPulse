"""Redis Streams envelope (CLAUDE.md §4.5). Filled in Phase 1.

Will define the entry envelope ``type``, ``v``, ``producer``, ``trace_id``, ``occurred_at``,
``data`` (JSON) for the streams ``civic.intake``, ``kyc.verify``, ``emergency.archive`` and
``notify.outbound`` (+ ``.dlq``), and the consumer-group helpers (idempotent ``XGROUP CREATE``,
``XACK`` after commit, ``XAUTOCLAIM``, dead-letter after 5 deliveries).
"""
