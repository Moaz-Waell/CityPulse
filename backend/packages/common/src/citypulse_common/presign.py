"""Presigned storage URLs (ADR-005). Filled in Phase 1.

Will sign S3-compatible (MinIO) PUT/GET URLs **locally** (no network call), valid 15 minutes,
using ``STORAGE_PUBLIC_ENDPOINT`` as the host the phone/browser can reach. Every object key must
embed the caller's ``sub`` (or the alert id) and is re-checked when the key is submitted.
Presigned URLs are secrets in transit: never log them (``citypulse_common.logging`` masks them).
"""
