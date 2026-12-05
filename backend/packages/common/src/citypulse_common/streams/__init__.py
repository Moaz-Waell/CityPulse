"""Redis Streams plumbing shared by producers and the worker (SAD §4.6, Tables 3.18 and 4.8).

* :class:`Envelope` — the fields every entry carries (``to_fields`` / ``from_fields``).
* :func:`publish` — ``XADD`` with the stream's default ``MAXLEN ~`` cap.
* Stream and consumer-group names. The consuming side lives in ``worker.runtime``.

Nothing here imports ``redis`` (the client is a Protocol), so the import contracts for ``*.api``
and ``*.domain`` hold for code that uses :class:`Envelope`.
"""

from citypulse_common.streams.envelope import ENVELOPE_FIELDS, Envelope, EnvelopeError
from citypulse_common.streams.publisher import (
    CIVIC_INTAKE,
    DEFAULT_MAXLEN,
    EMERGENCY_ARCHIVE,
    GROUPS,
    KYC_VERIFY,
    NOTIFY_OUTBOUND,
    StreamWriter,
    default_maxlen,
    dlq,
    publish,
)

__all__ = [
    "CIVIC_INTAKE",
    "DEFAULT_MAXLEN",
    "EMERGENCY_ARCHIVE",
    "ENVELOPE_FIELDS",
    "GROUPS",
    "KYC_VERIFY",
    "NOTIFY_OUTBOUND",
    "Envelope",
    "EnvelopeError",
    "StreamWriter",
    "default_maxlen",
    "dlq",
    "publish",
]
