"""Port of the identity Job Publisher (SAD Table 4.8; task P2-01 R7).

Producers name a template and its params; the worker renders the text (CLAUDE.md §12). Every
method is keyword-only and returns the stream entry id. The adapter is
``identity.adapters.job_publisher.RedisJobPublisher``.

* ``send_sms`` → ``notify.outbound`` ``notify.sms`` v1, ``to = {phone_number}`` (OTP only, D6-8)
  or ``to = {user_id}``: exactly one of the two.
* ``send_push`` → ``notify.outbound`` ``notify.push`` v1.
* ``submit_kyc`` → ``kyc.verify`` ``kyc.submitted`` v1 (called by P2-02).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any, Final, Protocol, TypedDict
from uuid import UUID

# Notify templates (architecture.md §15, D-M3-25).
OTP_SIGNUP: Final = "OTP_SIGNUP"
OTP_RESET: Final = "OTP_RESET"
KYC_VERIFIED: Final = "KYC_VERIFIED"
KYC_REJECTED: Final = "KYC_REJECTED"


class KycKeys(TypedDict):
    id_front: str
    id_back: str
    selfie: str


class Liveness(TypedDict):
    challenge: str
    completed_at: str  # ISO 8601 UTC


class JobPublishError(Exception):
    """The job could not be queued (Redis down). Callers map it to 503 SERVICE_UNAVAILABLE."""


class Jobs(Protocol):
    async def send_sms(
        self,
        *,
        template: str,
        params: Mapping[str, Any],
        dedupe_key: str,
        phone_number: str | None = None,
        user_id: UUID | None = None,
    ) -> str: ...

    async def send_push(
        self,
        *,
        user_id: UUID,
        template: str,
        params: Mapping[str, Any],
        deep_link: str | None = None,
        dedupe_key: str,
    ) -> str: ...

    async def submit_kyc(
        self,
        *,
        kyc_record_id: UUID,
        user_id: UUID,
        keys: KycKeys,
        liveness: Liveness,
        submitted_at: datetime,
    ) -> str: ...
