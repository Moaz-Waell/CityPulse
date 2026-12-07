"""Who may get which presigned upload URL (FR-04, ADR-005, architecture.md §17 "Media keys").

* ``INITIAL`` → a CITIZEN with ``kyc_status = VERIFIED`` (else ``KYC_REQUIRED``);
* ``DISPUTE`` → the reporter of ``ticket_id`` (else ``NOT_TICKET_REPORTER``, unknown ticket too);
* ``COMPLETION`` → a WORKER in the crew of the ticket's ``ACTIVE`` work order (else
  ``NOT_ASSIGNED_CREW``, unknown ticket too);
* a role that cannot use the type → ``AUTH_ROLE_FORBIDDEN``.

Keys are always ``uploads/{sub}/{uuid4}.jpg``; the URLs are signed locally (no storage call).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from uuid import UUID, uuid4

from civic.domain.access import (
    AUTH_ROLE_FORBIDDEN,
    CITIZEN,
    KYC_REQUIRED,
    NOT_ASSIGNED_CREW,
    NOT_TICKET_REPORTER,
    VERIFIED,
    WORKER,
    Caller,
    ForbiddenError,
    InvalidInputError,
)
from civic.domain.media import MAX_BYTES, new_media_key
from civic.domain.tickets import MediaType

MIN_COUNT, MAX_COUNT = 1, 3
#: Role allowed to request each media type.
ROLE_FOR_TYPE = {
    MediaType.INITIAL: CITIZEN,
    MediaType.DISPUTE: CITIZEN,
    MediaType.COMPLETION: WORKER,
}


@dataclass(frozen=True, slots=True)
class UploadUrl:
    key: str
    url: str = field(repr=False)  # a presigned URL is a secret in transit: never log it
    method: str
    headers: dict[str, str]
    expires_at: datetime
    max_bytes: int = MAX_BYTES


@dataclass(frozen=True, slots=True)
class DownloadUrl:
    url: str = field(repr=False)
    expires_at: datetime


class MediaSigner(Protocol):
    def upload_url(self, media_key: str) -> UploadUrl: ...
    def download_url(self, media_key: str) -> DownloadUrl: ...


class TicketAccess(Protocol):
    async def is_reporter(self, ticket_id: UUID, user_id: UUID) -> bool: ...
    async def in_active_crew(self, ticket_id: UUID, user_id: UUID) -> bool: ...


class MediaUploadService:
    def __init__(
        self,
        signer: MediaSigner,
        access: TicketAccess,
        new_id: Callable[[], UUID] = uuid4,
    ) -> None:
        self._signer = signer
        self._access = access
        self._new_id = new_id

    async def upload_urls(
        self, caller: Caller, media_type: MediaType, count: int, ticket_id: UUID | None
    ) -> list[UploadUrl]:
        await self.authorize(caller, media_type, count, ticket_id)
        keys = [new_media_key(caller.sub, self._new_id()) for _ in range(count)]
        return [self._signer.upload_url(key) for key in keys]

    async def authorize(
        self, caller: Caller, media_type: MediaType, count: int, ticket_id: UUID | None
    ) -> None:
        if not MIN_COUNT <= count <= MAX_COUNT:
            raise InvalidInputError("count", f"Ask for {MIN_COUNT} to {MAX_COUNT} upload URLs.")
        if caller.role != ROLE_FOR_TYPE[media_type]:
            raise ForbiddenError(AUTH_ROLE_FORBIDDEN, "Your account role cannot upload this photo.")
        if media_type is MediaType.INITIAL:
            if caller.kyc_status != VERIFIED:
                raise ForbiddenError(
                    KYC_REQUIRED, "Verify your National ID in the app before reporting."
                )
            return
        if ticket_id is None:
            raise InvalidInputError("ticket_id", "ticket_id is required for this media type.")
        if media_type is MediaType.DISPUTE:
            if not await self._access.is_reporter(ticket_id, caller.sub):
                raise ForbiddenError(
                    NOT_TICKET_REPORTER, "Only the reporter can dispute this ticket."
                )
            return
        if not await self._access.in_active_crew(ticket_id, caller.sub):
            raise ForbiddenError(NOT_ASSIGNED_CREW, "Your crew is not assigned to this ticket.")
