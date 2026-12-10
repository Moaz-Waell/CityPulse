"""SOS Intake use cases (architecture.md §19.4, SAD Table 4.5 ``SOS Intake``; FR-06, QA 5.1).

* :meth:`SosService.submit`: validate, build the alert, one ``AlertStore.create`` (``WATCH`` +
  one ``MULTI``, D7-1). No PostgreSQL on this path (QA 5.1, D4-6).
* :meth:`SosService.audio_upload_url` / :meth:`SosService.attach_audio`: panic audio (C-07).

``reporter_phone`` comes from the JWT and goes only into the alert hash and the archive snapshot;
nothing returned from here carries it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, ClassVar, Protocol
from uuid import uuid4

from citypulse_common.idempotency import body_hash
from emergency.domain import dispatch, events
from emergency.domain.alerts import (
    Alert,
    AlertStatus,
    Branch,
    EmergencyError,
    Priority,
    default_priority,
    iso_z,
    sub_type_fits,
)
from emergency.domain.call_state import AlertFinalError
from emergency.domain.emergency_state_machine import InvalidInput, NotAlertOwner
from emergency.domain.ports import (
    NO_CHANGE,
    AlertNotFound,
    AlertStore,
    Change,
    CreateOutcome,
    RealtimeUnavailable,
)

#: ``track_url`` of the SOS receipt (SAD Table 4.5).
TRACK_URL = "/ws/emergency/{id}/track"
#: Client key of the panic clip; the object is ``EMERGENCY_MEDIA_PREFIX`` + this (§19.4 step 6).
AUDIO_KEY = "sos/{id}/audio.m4a"
AUDIO_CONTENT_TYPE = "audio/mp4"


def track_url(alert_id: str) -> str:
    return TRACK_URL.format(id=alert_id)


def audio_key(alert_id: str) -> str:
    return AUDIO_KEY.format(id=alert_id)


# ------------------------------------------------------------------ errors (SAD Table 4.10)
class SosPayloadTooLarge(EmergencyError):  # noqa: N818 - code-named like the kernel errors
    code: ClassVar[str] = "SOS_PAYLOAD_TOO_LARGE"
    status: ClassVar[int] = 413


class IdempotencyKeyReused(EmergencyError):  # noqa: N818 - code-named like the kernel errors
    code: ClassVar[str] = "IDEMPOTENCY_KEY_REUSED"
    status: ClassVar[int] = 422


class SosUnavailable(EmergencyError):  # noqa: N818 - code-named like the kernel errors
    """Redis down or slow → the app shows the direct-dial screen (``503``, retryable)."""

    code: ClassVar[str] = "SOS_UNAVAILABLE"
    status: ClassVar[int] = 503


def check_payload_size(raw_size: int, max_bytes: int) -> None:
    """§19.4 step 1: checked on the raw body **before** JSON parsing."""
    if raw_size > max_bytes:
        raise SosPayloadTooLarge(
            f"The SOS body is {raw_size} bytes; the limit is {max_bytes} bytes."
        )


# ------------------------------------------------------------------ input / output
@dataclass(frozen=True, slots=True)
class Reporter:
    """The signed-in citizen (JWT ``sub``, ``phone``, ``kyc_status``). ``phone`` never logged."""

    user_id: str
    phone: str | None
    kyc_status: str

    def __repr__(self) -> str:
        return f"Reporter(user_id={self.user_id!r})"


@dataclass(frozen=True, slots=True)
class SosRequest:
    """The validated ``POST /sos`` body (unknown fields already dropped)."""

    branch: Branch
    sub_type: str | None
    lat: float
    lng: float
    accuracy_m: float
    client_time: datetime

    def canonical(self) -> dict[str, Any]:
        """The normalised body the idempotency hash is taken over (D6-10)."""
        return {
            "branch": self.branch.value,
            "sub_type": self.sub_type,
            "location": {"lat": self.lat, "lng": self.lng, "accuracy_m": self.accuracy_m},
            "client_time": iso_z(self.client_time),
        }


@dataclass(frozen=True, slots=True)
class SosReceipt:
    """``{emergency_id, status, priority, track_url}``; ``created`` → 201, else 200."""

    emergency_id: str
    status: AlertStatus
    priority: Priority
    track_url: str
    created: bool
    outcome: CreateOutcome


@dataclass(frozen=True, slots=True)
class UploadUrl:
    key: str
    url: str
    method: str
    headers: dict[str, str]
    expires_at: datetime


class AudioSigner(Protocol):
    """Presigned URLs for ``bucket media`` + ``emergency-media/`` + key (adapter: presign)."""

    def upload_url(self, key: str, content_type: str) -> UploadUrl: ...

    def download_url(self, key: str) -> str: ...


# ------------------------------------------------------------------ service
class SosService:
    def __init__(
        self,
        store: AlertStore,
        signer: AudioSigner,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        new_id: Callable[[], str] = lambda: str(uuid4()),
    ) -> None:
        self._store = store
        self._signer = signer
        self._clock = clock
        self._new_id = new_id

    async def submit(self, reporter: Reporter, request: SosRequest, idem_key: str) -> SosReceipt:
        """§19.4 steps 2 to 5. Raises :class:`InvalidInput`, :class:`IdempotencyKeyReused`,
        :class:`SosUnavailable` (Redis down: the caller must answer at once)."""
        if not sub_type_fits(request.branch, request.sub_type):
            raise InvalidInput(
                "sub_type", "BRANCH_MISMATCH", "The sub-type does not belong to the branch."
            )
        priority = default_priority(request.branch, request.sub_type)
        alert = Alert(
            id=self._new_id(),
            reporter_id=reporter.user_id,
            reporter_phone=reporter.phone,
            reporter_kyc_status=reporter.kyc_status,
            branch=request.branch,
            sub_type=request.sub_type,
            priority=priority,
            status=AlertStatus.RECEIVED,
            lat=request.lat,
            lng=request.lng,
            accuracy_m=request.accuracy_m,
            created_at=self._clock(),
        )
        try:
            result = await self._store.create(alert, idem_key, body_hash(request.canonical()))
        except RealtimeUnavailable:
            raise SosUnavailable("The SOS service is temporarily unavailable.") from None

        if result.outcome is CreateOutcome.KEY_REUSED or result.emergency_id is None:
            raise IdempotencyKeyReused(
                "This Idempotency-Key was already used with a different body."
            )
        if result.outcome is CreateOutcome.ACTIVE_EXISTS and result.alert is not None:
            active = result.alert  # re-attach: the alert as it is now
            return SosReceipt(
                active.id,
                active.status,
                active.priority,
                track_url(active.id),
                created=False,
                outcome=result.outcome,
            )
        # NEW, or REPLAY: the first 201 body again. The hash matched, so the body is the same
        # and so is its default priority (the stored alert may since have been reclassified).
        return SosReceipt(
            result.emergency_id,
            AlertStatus.RECEIVED,
            priority,
            track_url(result.emergency_id),
            created=True,
            outcome=result.outcome,
        )

    async def audio_upload_url(self, reporter_id: str, alert_id: str) -> UploadUrl:
        """§19.4 step 6: owner only; a final alert → ``409 ALERT_FINAL``."""
        alert = await self._store.get(alert_id)
        if alert is None:
            raise AlertNotFound("Emergency not found.")
        if alert.reporter_id != reporter_id:
            raise NotAlertOwner("Only the reporter can upload audio for this alert.")
        if alert.is_final:
            raise AlertFinalError("The alert is already final.")
        return self._signer.upload_url(audio_key(alert_id), AUDIO_CONTENT_TYPE)

    async def attach_audio(self, reporter_id: str, alert_id: str, key: str) -> None:
        """``AUDIO_ATTACHED`` through ``mutate``; allowed on a final alert. Same key twice →
        no second event.

        The same ``mutate`` publishes ``alert.updated`` (the usual frame, ``seq`` of this write) to
        every console, so an open drawer refetches ``GET /{id}`` and shows the player (P4-06 R6).
        Consoles only: the app is not told and its sockets are not closed again."""

        def attach(alert: Alert) -> Change:
            if alert.reporter_id != reporter_id:
                raise NotAlertOwner("Only the reporter can attach audio to this alert.")
            expected = audio_key(alert.id)
            if key != expected:
                raise InvalidInput(
                    "key", "INVALID", "The key is not the one issued for this alert."
                )
            if alert.audio_key == expected:
                return NO_CHANGE
            change = Change(
                fields={"audio_key": expected}, events=(events.audio_attached(expected),)
            )
            frame = dispatch.alert_updated_frame(change.applied_to(alert))
            return change.then(
                Change(messages=(dispatch.DispatchMessage(alert.id, console=frame),))
            )

        await self._store.mutate(alert_id, attach)


__all__ = [
    "AUDIO_CONTENT_TYPE",
    "AUDIO_KEY",
    "TRACK_URL",
    "AudioSigner",
    "IdempotencyKeyReused",
    "Reporter",
    "SosPayloadTooLarge",
    "SosReceipt",
    "SosRequest",
    "SosService",
    "SosUnavailable",
    "UploadUrl",
    "audio_key",
    "check_payload_size",
    "track_url",
]
