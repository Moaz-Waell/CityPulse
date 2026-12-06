"""Onboarding Controller (SAD Table 3.6 / 4.3, tag ``Onboarding``): OTP request and sign-up.

The KYC endpoints of the same controller live in ``api/kyc.py`` (P2-02).
"""

from __future__ import annotations

from fastapi import APIRouter, Request, status

from citypulse_common.problems import ProblemException, problem_responses
from identity.api.deps import Otps, Signups, client_ip, validation_problem
from identity.api.schemas.onboarding import (
    OtpRequest,
    OtpRequestResponse,
    SignupRequest,
    SignupResponse,
)
from identity.api.schemas.session import UserSummary
from identity.domain.jobs import JobPublishError
from identity.domain.otp import (
    OtpAttemptsExceededError,
    OtpError,
    OtpExpiredError,
    OtpInvalidError,
    OtpLimitError,
    OtpPurpose,
)
from identity.domain.passwords import WeakPasswordError
from identity.domain.users import (
    InvalidFullNameError,
    InvalidPhoneNumberError,
    PhoneAlreadyRegisteredError,
    normalize_phone,
)

router = APIRouter(tags=["Onboarding"])

PHONE_ALREADY_REGISTERED = "PHONE_ALREADY_REGISTERED"
OTP_LIMIT = "OTP_LIMIT"
OTP_INVALID = "OTP_INVALID"
OTP_EXPIRED = "OTP_EXPIRED"
OTP_ATTEMPTS_EXCEEDED = "OTP_ATTEMPTS_EXCEEDED"


def phone_or_422(raw: str, field: str = "phone_number") -> str:
    try:
        return normalize_phone(raw)
    except InvalidPhoneNumberError as exc:
        raise validation_problem(field, str(exc), "invalid_phone") from None


def phone_taken() -> ProblemException:
    return ProblemException(
        code=PHONE_ALREADY_REGISTERED,
        status=409,
        title="Phone number already registered",
        detail="An account with this phone number already exists. Sign in instead.",
    )


def weak_password(field: str, exc: WeakPasswordError) -> ProblemException:
    return validation_problem(field, f"Password {exc.reason}.", "weak_password")


def otp_problem(exc: OtpError) -> ProblemException:
    """Shared by ``/signup`` and ``/auth/password-reset``."""
    if isinstance(exc, OtpExpiredError):
        return ProblemException(
            code=OTP_EXPIRED,
            status=410,
            title="Code expired",
            detail="This code has expired. Ask for a new one.",
        )
    if isinstance(exc, OtpAttemptsExceededError):
        return ProblemException(
            code=OTP_ATTEMPTS_EXCEEDED,
            status=429,
            title="Too many wrong codes",
            detail="Too many wrong codes for this request. Ask for a new code.",
        )
    if isinstance(exc, OtpInvalidError):
        return ProblemException(
            code=OTP_INVALID,
            status=422,
            title="Wrong or unknown code",
            detail="The code is wrong, already used, or was not sent for this request.",
        )
    raise exc  # pragma: no cover - OtpLimitError is handled by /otp/request only


def queue_unavailable() -> ProblemException:
    return ProblemException(
        code="SERVICE_UNAVAILABLE",
        status=503,
        title="Service temporarily unavailable",
        detail="The code could not be sent. Try again shortly.",
        retryable=True,
        headers={"Retry-After": "5"},
    )


@router.post(
    "/otp/request",
    summary="Send a one-time code by SMS (sign-up or password reset)",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=OtpRequestResponse,
    responses=problem_responses(409, 422, 429, 503),
)
async def request_otp(body: OtpRequest, otps: Otps) -> OtpRequestResponse:
    """Public. Queues a 6-digit code (valid 300 s) on `notify.outbound`.

    409 `PHONE_ALREADY_REGISTERED` (SIGNUP for a registered phone); 429 `OTP_LIMIT` (a code for
    the same phone and purpose in the last 60 s, or 5 codes for the phone in the last hour; see
    `Retry-After`). RESET for a phone with no account answers the same 202 and sends nothing.
    """
    phone = phone_or_422(body.phone_number)
    try:
        issued = await otps.request(phone, OtpPurpose(body.purpose))
    except PhoneAlreadyRegisteredError:
        raise phone_taken() from None
    except OtpLimitError as exc:
        raise ProblemException(
            code=OTP_LIMIT,
            status=429,
            title="Too many codes requested",
            detail="Wait before asking for another code.",
            retryable=True,
            headers={"Retry-After": str(exc.retry_after_s)},
        ) from None
    except JobPublishError:
        raise queue_unavailable() from None
    return OtpRequestResponse(
        otp_id=issued.otp_id, expires_in=issued.expires_in, resend_after=issued.resend_after
    )


@router.post(
    "/signup",
    summary="Create a citizen account with a verified phone number",
    status_code=status.HTTP_201_CREATED,
    response_model=SignupResponse,
    responses=problem_responses(409, 410, 422, 429),
)
async def signup(body: SignupRequest, request: Request, signups: Signups) -> SignupResponse:
    """Public. Role CITIZEN, `kyc_status` UNVERIFIED; returns a session like login.

    422 `OTP_INVALID` (unknown/used code, other phone or purpose, wrong code); 410 `OTP_EXPIRED`;
    429 `OTP_ATTEMPTS_EXCEEDED` (5 tries used); 422 `VALIDATION_FAILED` (weak password, name);
    409 `PHONE_ALREADY_REGISTERED`.
    """
    phone = phone_or_422(body.phone_number)
    try:
        result = await signups.signup(
            otp_id=body.otp_id,
            code=body.code,
            full_name=body.full_name,
            phone_number=phone,
            password=body.password,
            ip_address=client_ip(request),
        )
    except InvalidFullNameError as exc:
        raise validation_problem("full_name", str(exc)) from None
    except WeakPasswordError as exc:
        raise weak_password("password", exc) from None
    except OtpError as exc:
        raise otp_problem(exc) from None
    except PhoneAlreadyRegisteredError:
        raise phone_taken() from None
    user = result.user
    return SignupResponse(
        user=UserSummary(
            id=user.id,
            full_name=user.full_name,
            role=user.role.value,
            kyc_status=user.kyc_status.value,
        ),
        access_token=result.tokens.access_token,
        refresh_token=result.tokens.refresh_token,
    )
