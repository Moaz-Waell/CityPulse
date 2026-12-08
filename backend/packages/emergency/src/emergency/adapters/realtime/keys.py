"""Redis key names and lifetimes of the emergency service (SAD Table 3.18, architecture §19.3)."""

from __future__ import annotations

ALERT_PREFIX = "emergency:alert:"
ACTIVE_PREFIX = "emergency:active:"
IDEM_PREFIX = "emergency:idem:"
POS_PREFIX = "emergency:pos:"
TRAIL_PREFIX = "emergency:trail:"
#: GEO set: latest position per active alert; its members = the active alert ids.
LIVE = "emergency:live"
#: Pub/Sub channel of :class:`~emergency.domain.dispatch.DispatchMessage` JSON.
DISPATCH_CHANNEL = "emergency:dispatch"

#: ``emergency:pos:{id}`` lifetime; its expiry = signal lost (D6-9).
POS_TTL_S = 15
#: The alert hash lives this long after a final state.
FINAL_ALERT_TTL_S = 86_400
#: Safety net for the trail after a final state (the archive consumer deletes it).
FINAL_TRAIL_TTL_S = 604_800
#: ``LTRIM -TRAIL_MAX_POINTS -1`` after every ``RPUSH``.
TRAIL_MAX_POINTS = 2_000


def alert_key(alert_id: str) -> str:
    return f"{ALERT_PREFIX}{alert_id}"


def active_key(user_id: str) -> str:
    return f"{ACTIVE_PREFIX}{user_id}"


def idem_key(user_id: str, key: str) -> str:
    return f"{IDEM_PREFIX}{user_id}:{key}"


def pos_key(alert_id: str) -> str:
    return f"{POS_PREFIX}{alert_id}"


def trail_key(alert_id: str) -> str:
    return f"{TRAIL_PREFIX}{alert_id}"
