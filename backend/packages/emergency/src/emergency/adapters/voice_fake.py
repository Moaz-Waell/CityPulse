"""``VOICE_PROVIDER=fake`` (CLAUDE.md §9, architecture.md §19.8): the call status advances on
timers counted from ``call_requested_at`` — RINGING after 1 s, IN_PROGRESS after 3 s, COMPLETED
after 8 s (``duration_sec`` ≈ 5) — and no frame goes to the app.

The timeline is a pure function of the alert hash, driven by :class:`CallService`'s 1 s tick, so it
survives a service restart and needs no timer per call. It uses only public kernel transitions
(``delivered`` → ``connected`` from both sides → ``hangup``), so the events and ``call.updated``
frames are exactly those of a real call. Expect up to 1 s of jitter per step.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from emergency.domain import call_state
from emergency.domain.alerts import Alert, CallStatus
from emergency.domain.call_state import Side
from emergency.domain.ports import NO_CHANGE, Change

RINGING_AFTER_S = 1
IN_PROGRESS_AFTER_S = 3
COMPLETED_AFTER_S = 8


class FakeVoice:
    """Implements :class:`emergency.domain.call_service.FakeTimeline`."""

    def step(self, alert: Alert, now: datetime) -> Change:
        call_id, requested = alert.call_id, alert.call_requested_at
        if call_id is None or requested is None or not alert.has_active_call:
            return NO_CHANGE
        elapsed = now - requested
        status = alert.call_status
        if status is CallStatus.QUEUED and elapsed >= timedelta(seconds=RINGING_AFTER_S):
            return call_state.delivered(alert, call_id, now)
        if status is CallStatus.RINGING and elapsed >= timedelta(seconds=IN_PROGRESS_AFTER_S):
            return call_state.connected(
                alert, call_id, Side.CONSOLE, now, peers_connected=frozenset({Side.CITIZEN})
            )
        if status is CallStatus.IN_PROGRESS and elapsed >= timedelta(seconds=COMPLETED_AFTER_S):
            return call_state.hangup(alert, call_id, now)
        return NO_CHANGE


__all__ = ["COMPLETED_AFTER_S", "IN_PROGRESS_AFTER_S", "RINGING_AFTER_S", "FakeVoice"]
