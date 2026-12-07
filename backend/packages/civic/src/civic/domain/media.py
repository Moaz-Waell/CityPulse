"""Civic media keys (SAD §4.9, architecture.md §17 "Media keys", ADR-005).

The client sees and sends ``uploads/{sub}/{uuid}.jpg``; the object lives in bucket ``media`` at
``civic-media/`` + that key; ``ticket_media.storage_key`` stores the client key.
"""

from __future__ import annotations

import re
from uuid import UUID

#: SAD §4.9 ``media_keys`` item pattern.
MEDIA_KEY_RE = re.compile(r"^uploads/[0-9a-f-]{36}/[0-9a-f-]{36}\.jpg$")
#: Object prefix of civic media inside bucket ``media``.
OBJECT_PREFIX = "civic-media/"
#: Largest accepted photo (1 MiB); checked by the worker with ``HEAD`` (a presigned PUT cannot).
MAX_BYTES = 1_048_576
CONTENT_TYPE = "image/jpeg"


def new_media_key(user_id: UUID, media_id: UUID) -> str:
    return f"uploads/{user_id}/{media_id}.jpg"


def is_media_key(key: str) -> bool:
    return MEDIA_KEY_RE.fullmatch(key) is not None


def key_owned_by(key: str, sub: UUID | str) -> bool:
    """True if ``key`` is a well-formed media key whose owner segment is ``sub`` (ADR-005)."""
    if not is_media_key(key):
        return False
    return key.split("/", 2)[1] == str(sub).lower()


def object_key(media_key: str) -> str:
    """Storage object key in bucket ``media`` for a client media key."""
    return OBJECT_PREFIX + media_key
