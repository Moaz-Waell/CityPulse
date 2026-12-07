"""``Idempotency-Key`` plumbing (SAD Table 4.1, D6-10, architecture.md §17).

The services keep ``{receipt_id | emergency_id, body_hash}`` in Redis for 24 h under
``<service>:idem:{sub}:{key}`` (civic ``POST /tickets``, emergency ``POST /sos``). Same key + same
body returns the first response; same key + different body → ``422 IDEMPOTENCY_KEY_REUSED``.

Plumbing only, no Redis calls: the services own the adapters (civic stores the record from a Lua
script). ``body_hash`` is the SHA-256 hex of the *validated, normalised* body as canonical JSON:
sorted keys, separators ``,`` and ``:``, UTF-8 without ``\\u`` escapes.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

#: Lifetime of an idempotency record (24 h).
IDEMPOTENCY_TTL_S = 86_400


def canonical_json(obj: Any) -> bytes:
    """Deterministic JSON bytes: sorted keys, no whitespace, UTF-8 (``ensure_ascii=False``)."""
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def body_hash(obj: Any) -> str:
    """SHA-256 hex digest of :func:`canonical_json` of ``obj``."""
    return hashlib.sha256(canonical_json(obj)).hexdigest()


@dataclass(frozen=True, slots=True)
class IdempotencyRecord:
    """The stored value: the id of the first response's resource + the hash of its body.

    ``id_field`` names the resource id in the stored JSON (``receipt_id`` for civic,
    ``emergency_id`` for emergency, architecture.md §4.4).
    """

    resource_id: str
    body_hash: str

    def dumps(self, id_field: str = "resource_id") -> str:
        return json.dumps(
            {id_field: self.resource_id, "body_hash": self.body_hash}, separators=(",", ":")
        )

    @classmethod
    def loads(cls, raw: str | bytes, id_field: str = "resource_id") -> IdempotencyRecord:
        """Parse a stored record. Raises :class:`ValueError` if it is not one."""
        try:
            data = json.loads(raw)
        except ValueError:
            raise ValueError("idempotency record is not JSON") from None
        if not isinstance(data, dict):
            raise ValueError("idempotency record is not a JSON object")
        resource_id, digest = data.get(id_field), data.get("body_hash")
        if not isinstance(resource_id, str) or not isinstance(digest, str):
            raise ValueError(f"idempotency record needs '{id_field}' and 'body_hash' strings")
        return cls(resource_id=resource_id, body_hash=digest)


__all__ = ["IDEMPOTENCY_TTL_S", "IdempotencyRecord", "body_hash", "canonical_json"]
