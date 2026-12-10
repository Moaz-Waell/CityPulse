"""Lifecycle use cases (architecture.md §19.5, SAD Table 4.5 ``Lifecycle``; FR-06, FR-08).

Every state change goes through :meth:`AlertStore.mutate` with the pure state machine. Reads:
live alerts from Redis; the archive (history, calls, alerts whose hash expired) from PostgreSQL
through :class:`HistoryReader` (SELECT only, D4-6).

A final action that ends an active call (``call_state.end_for_final``) writes the same
``call status`` log line as :class:`~emergency.domain.call_service.CallService`, once, after the
``MULTI`` committed (P4-06 R2). With ``VOICE_PROVIDER=fake`` the change goes through
:func:`call_state.timeline_only`: consoles see only ``call.updated``, the app no call frame.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from emergency.domain import call_state
from emergency.domain.alerts import (
    Alert,
    AlertStatus,
    AlertView,
    Branch,
    CallStatus,
    TrailPoint,
)
from emergency.domain.emergency_state_machine import Action, ActionInput, InvalidInput, apply
from emergency.domain.events import ActorRole
from emergency.domain.intake import AudioSigner
from emergency.domain.ports import (
    AlertNotFound,
    AlertStore,
    CallRecord,
    Change,
    HistoryEntry,
    HistoryQuery,
    HistoryReader,
)

log = logging.getLogger(__name__)

DEFAULT_LIMIT = 20
MAX_LIMIT = 100
DEFAULT_WINDOW = timedelta(days=7)
MAX_WINDOW = timedelta(days=90)


# ------------------------------------------------------------------ cursor (as civic, §17)
def encode_cursor(created_at: datetime, alert_id: str) -> str:
    """Opaque URL-safe base64 (no padding) of ``"<created_at ISO>|<id>"``."""
    raw = f"{created_at.isoformat()}|{alert_id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    """Inverse of :func:`encode_cursor`; anything else → ``422 VALIDATION_FAILED`` (``cursor``)."""
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        moment, ident = raw.split("|")
        created_at = datetime.fromisoformat(moment)
        if created_at.utcoffset() is None:
            raise ValueError("naive")
        return created_at, str(UUID(ident))
    except ValueError, UnicodeDecodeError, binascii.Error:
        raise InvalidInput(
            "cursor", "INVALID", "The cursor is not valid. Start again from page 1."
        ) from None


# ------------------------------------------------------------------ read models
@dataclass(frozen=True, slots=True)
class CallSummary:
    call_id: str
    status: str


@dataclass(frozen=True, slots=True)
class ActiveItem:
    """One row of ``GET /active``."""

    alert: AlertView
    last_position: TrailPoint | None
    signal_lost: bool
    call: CallSummary | None


@dataclass(frozen=True, slots=True)
class AlertDetail:
    """``GET /{id}``."""

    alert: AlertView
    history: list[HistoryEntry]
    calls: list[CallRecord]
    audio_url: str | None


@dataclass(frozen=True, slots=True)
class HistoryFilter:
    since: datetime | None = None
    until: datetime | None = None
    branch: Branch | None = None
    status: AlertStatus | None = None
    limit: int = DEFAULT_LIMIT
    cursor: str | None = None


@dataclass(frozen=True, slots=True)
class AlertPage:
    items: list[AlertView]
    next_cursor: str | None


def _call_of(alert: Alert) -> CallSummary | None:
    if alert.call_id is None or alert.call_status is None:
        return None
    return CallSummary(alert.call_id, alert.call_status.value)


def _log_ended_call(before: Alert, change: Change) -> None:
    """``call status`` (as ``CallService``) when the committed change ended the alert's call.
    Ids, status and reason only: never SDP, phone or token."""
    status = change.fields.get("call_status")
    if status is None or before.call_id is None:
        return
    log.info(
        "call status",
        extra={
            "emergency_id": before.id,
            "call_id": before.call_id,
            "status": CallStatus(status).value,
            "reason": call_state.event_reason(change),
        },
    )


# ------------------------------------------------------------------ service
class LifecycleService:
    def __init__(
        self,
        store: AlertStore,
        history: HistoryReader,
        signer: AudioSigner,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        voice_fake: bool = False,
    ) -> None:
        self._store = store
        self._voice_fake = voice_fake
        self._history = history
        self._signer = signer
        self._clock = clock

    # --- the 6 actions (§19.5)
    async def act(
        self, actor_id: str, action: Action, alert_id: str, body: ActionInput
    ) -> AlertView:
        """Apply ``action``; domain errors propagate (409/403/422/404, 503 ``StoreBusy``)."""
        role = ActorRole.CITIZEN if action is Action.CANCEL else ActorRole.DISPATCHER
        now = self._clock()  # computed once: ``mutate`` may run the function again
        last: list[tuple[Alert, Change]] = []  # the attempt that committed (fn may re-run)

        def fn(alert: Alert) -> Change:
            change = apply(alert, action, actor_id, role, body, now)
            if self._voice_fake:
                change = call_state.timeline_only(change)
            last[:] = [(alert, change)]
            return change

        written = await self._store.mutate(alert_id, fn)
        if last:
            _log_ended_call(*last[0])
        return written.to_view()

    # --- reads
    async def mine_active(self, user_id: str) -> AlertView | None:
        alert = await self._store.get_active_for(user_id)
        return alert.to_view() if alert is not None else None

    async def active(self) -> list[ActiveItem]:
        """Every active alert from Redis, newest first."""
        ids = await self._store.active_ids()
        alerts = await asyncio.gather(*(self._store.get(i) for i in ids))
        live = [a for a in alerts if a is not None and not a.is_final]
        points = await asyncio.gather(*(self._store.last_point(a.id) for a in live))
        items = [
            ActiveItem(a.to_view(), point, a.signal_lost, _call_of(a))
            for a, point in zip(live, points, strict=True)
        ]
        items.sort(key=lambda item: (item.alert.created_at, item.alert.id), reverse=True)
        return items

    async def detail(self, alert_id: str) -> AlertDetail:
        """Redis while the hash lives, PostgreSQL after; history + calls from PostgreSQL."""
        live = await self._store.get(alert_id)
        if live is not None:
            view, key = live.to_view(), live.audio_key
        else:
            archived = await self._history.alert(alert_id)
            if archived is None:
                raise AlertNotFound("Emergency not found.")
            view = archived
            key = await self._history.audio_key(alert_id) if archived.audio_available else None
        history, calls = await asyncio.gather(
            self._history.history(alert_id), self._history.calls(alert_id)
        )
        audio_url = self._signer.download_url(key) if key else None
        return AlertDetail(view, history, calls, audio_url)

    async def search(self, wanted: HistoryFilter) -> AlertPage:
        """``GET /history``: ``created_at`` window ≤ 90 days (default last 7), newest first."""
        until = wanted.until or self._clock()
        since = wanted.since or until - DEFAULT_WINDOW
        if since > until:
            raise InvalidInput("from", "INVALID", "'from' must be before 'to'.")
        if until - since > MAX_WINDOW:
            raise InvalidInput("from", "WINDOW_TOO_LARGE", "The window is at most 90 days.")
        after = decode_cursor(wanted.cursor) if wanted.cursor else None
        page = await self._history.search(
            HistoryQuery(
                since=since,
                until=until,
                limit=wanted.limit,
                branch=wanted.branch,
                status=wanted.status,
                after=after,
            )
        )
        cursor = encode_cursor(*page.next_after) if page.next_after else None
        return AlertPage(page.items, cursor)


__all__ = [
    "DEFAULT_LIMIT",
    "MAX_LIMIT",
    "ActiveItem",
    "AlertDetail",
    "AlertPage",
    "CallSummary",
    "HistoryFilter",
    "LifecycleService",
    "decode_cursor",
    "encode_cursor",
]
