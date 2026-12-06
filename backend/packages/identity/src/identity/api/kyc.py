"""Onboarding Controller, e-KYC part (SAD Table 4.3, tag ``Onboarding``; FR-02).

``POST /kyc/upload-urls`` → three presigned PUTs (no row), ``POST /kyc`` → PENDING + job,
``GET /kyc/status`` → the user's status. CITIZEN only. Logs carry ids only, never keys or URLs.
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from citypulse_common.auth import Principal, require_roles
from citypulse_common.problems import (
    NOT_FOUND,
    VALIDATION_FAILED,
    FieldError,
    ProblemException,
    problem_responses,
)
from identity.api.schemas.kyc import (
    KycStatusResponse,
    KycSubmitRequest,
    KycSubmitResponse,
    KycUploads,
    KycUploadUrlsResponse,
    PresignedUploadOut,
)
from identity.domain.kyc import (
    KycAlreadyVerifiedError,
    KycError,
    KycInProgressError,
    KycKeyNotOwnedError,
    KycQueueUnavailableError,
    KycRecordIdUsedError,
    KycService,
    KycUserNotFoundError,
    Liveness,
)
from identity.domain.kyc_ports import UploadTicket

KYC_SERVICE_ATTR = "kyc_service"

router = APIRouter(tags=["Onboarding"])
logger = logging.getLogger("identity.kyc")

Citizen = Annotated[Principal, Depends(require_roles("CITIZEN"))]


def get_kyc_service(request: Request) -> KycService:
    service: KycService | None = getattr(request.app.state, KYC_SERVICE_ATTR, None)
    if service is None:
        raise ProblemException(
            code="SERVICE_UNAVAILABLE",
            status=503,
            title="Service starting",
            detail="The identity service is not ready yet.",
            retryable=True,
        )
    return service


Kyc = Annotated[KycService, Depends(get_kyc_service)]


def _problem(exc: KycError) -> ProblemException:
    match exc:
        case KycAlreadyVerifiedError():
            return ProblemException(
                code="KYC_ALREADY_VERIFIED",
                status=409,
                title="Identity already verified",
                detail="Your identity is already verified. No new attempt is needed.",
            )
        case KycInProgressError():
            return ProblemException(
                code="KYC_IN_PROGRESS",
                status=409,
                title="Verification in progress",
                detail="Your last attempt is still being checked. Wait for the result.",
            )
        case KycKeyNotOwnedError():
            return ProblemException(
                code="KYC_KEY_NOT_OWNED",
                status=403,
                title="Attempt belongs to another account",
                detail="This verification attempt was not started by your account.",
            )
        case KycRecordIdUsedError():
            return ProblemException(
                code=VALIDATION_FAILED,
                status=422,
                title="Validation failed",
                detail="This verification attempt was already submitted. Start a new attempt.",
                errors=[
                    FieldError(
                        field="kyc_record_id",
                        code="ALREADY_USED",
                        message="Start a new attempt to get a new id.",
                    ).model_dump()
                ],
            )
        case KycQueueUnavailableError():
            return ProblemException(
                code="SERVICE_UNAVAILABLE",
                status=503,
                title="Verification queue unavailable",
                detail="We could not queue your verification. Nothing was saved; try again.",
                retryable=True,
                headers={"Retry-After": "5"},
            )
        case KycUserNotFoundError():
            return ProblemException(
                code=NOT_FOUND,
                status=404,
                title="Not Found",
                detail="The account no longer exists.",
            )
    return ProblemException(code="INTERNAL_ERROR", status=500)  # pragma: no cover


def _upload_out(ticket: UploadTicket) -> PresignedUploadOut:
    return PresignedUploadOut(
        url=ticket.url,
        key=ticket.key,
        method="PUT",
        headers=dict(ticket.headers),
        expires_at=ticket.expires_at,
    )


@router.post(
    "/kyc/upload-urls",
    summary="Start an e-KYC attempt: presigned upload URLs for ID front, ID back and selfie",
    response_model=KycUploadUrlsResponse,
    responses=problem_responses(401, 403, 409, 422),
)
async def upload_urls(principal: Citizen, kyc: Kyc) -> KycUploadUrlsResponse:
    """Returns a new ``kyc_record_id`` and three 15-minute PUT URLs under
    ``kyc-private/{user_id}/{kyc_record_id}/``. Creates no row. 409 ``KYC_ALREADY_VERIFIED`` /
    ``KYC_IN_PROGRESS``."""
    try:
        result = await kyc.upload_urls(principal.sub)
    except KycError as exc:
        raise _problem(exc) from None
    logger.info("kyc upload urls issued", extra={"kyc_record_id": str(result.kyc_record_id)})
    return KycUploadUrlsResponse(
        kyc_record_id=result.kyc_record_id,
        uploads=KycUploads(
            id_front=_upload_out(result.uploads["id_front"]),
            id_back=_upload_out(result.uploads["id_back"]),
            selfie=_upload_out(result.uploads["selfie"]),
        ),
    )


@router.post(
    "/kyc",
    summary="Submit the uploaded ID and selfie for background verification",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=KycSubmitResponse,
    responses=problem_responses(401, 403, 409, 422, 503),
)
async def submit(
    body: KycSubmitRequest, request: Request, principal: Citizen, kyc: Kyc
) -> KycSubmitResponse:
    """Records the attempt as PENDING and queues ``kyc.verify``; the object keys are rebuilt from
    the token's ``sub``. 403 ``KYC_KEY_NOT_OWNED``, 409 ``KYC_IN_PROGRESS`` /
    ``KYC_ALREADY_VERIFIED``, 422 ``VALIDATION_FAILED``, 503 ``SERVICE_UNAVAILABLE`` (retryable,
    nothing saved)."""
    try:
        await kyc.submit(
            principal.sub,
            body.kyc_record_id,
            Liveness(challenge=body.liveness.challenge, completed_at=body.liveness.completed_at),
            ip_address=request.client.host if request.client else None,
        )
    except KycError as exc:
        raise _problem(exc) from None
    logger.info("kyc submitted", extra={"kyc_record_id": str(body.kyc_record_id)})
    return KycSubmitResponse(kyc_record_id=body.kyc_record_id, status="PENDING")


@router.get(
    "/kyc/status",
    summary="The caller's e-KYC status (poll after submitting)",
    response_model=KycStatusResponse,
    response_model_exclude_none=True,
    responses=problem_responses(401, 403, 404),
)
async def kyc_status(principal: Citizen, kyc: Kyc) -> KycStatusResponse:
    """``rejection_code`` only when ``status`` is REJECTED. After VERIFIED the app refreshes its
    tokens to get the new ``kyc_status`` claim (D7-2)."""
    try:
        view = await kyc.status(principal.sub)
    except KycError as exc:
        raise _problem(exc) from None
    return KycStatusResponse.model_validate(
        {
            "status": view.status.value,
            "rejection_code": view.rejection_code,
            "updated_at": view.updated_at,
        }
    )
