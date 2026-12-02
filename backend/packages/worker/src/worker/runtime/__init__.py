"""Worker runtime: consumer loop, consumer-group setup, retries, DLQ and timers. Filled in Phase 1.

Service-neutral plumbing shared by ``worker.civic``, ``worker.identity`` and ``worker.emergency``;
it must not import any service package.
"""
