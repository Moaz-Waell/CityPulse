"""Request-scoped access to the use cases wired by ``identity.main`` (no adapters imported here)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Depends, Request

from citypulse_common.problems import ProblemException
from identity.domain.address import AddressService
from identity.domain.devices import DeviceService
from identity.domain.otp import OtpService
from identity.domain.session import SessionService
from identity.domain.signup import SignupService
from identity.domain.staff import StaffService

SESSION_SERVICE_ATTR = "session_service"
OTP_SERVICE_ATTR = "otp_service"
SIGNUP_SERVICE_ATTR = "signup_service"
ADDRESS_SERVICE_ATTR = "address_service"
DEVICE_SERVICE_ATTR = "device_service"
STAFF_SERVICE_ATTR = "staff_service"


def _not_ready() -> ProblemException:
    return ProblemException(
        code="SERVICE_UNAVAILABLE",
        status=503,
        title="Service starting",
        detail="The identity service is not ready yet.",
        retryable=True,
    )


def _get(request: Request, attr: str) -> Any:
    service = getattr(request.app.state, attr, None)
    if service is None:  # app built without its lifespan (e.g. OpenAPI export)
        raise _not_ready()
    return service


def get_session_service(request: Request) -> SessionService:
    service: SessionService = _get(request, SESSION_SERVICE_ATTR)
    return service


def get_otp_service(request: Request) -> OtpService:
    service: OtpService = _get(request, OTP_SERVICE_ATTR)
    return service


def get_signup_service(request: Request) -> SignupService:
    service: SignupService = _get(request, SIGNUP_SERVICE_ATTR)
    return service


def get_address_service(request: Request) -> AddressService:
    service: AddressService = _get(request, ADDRESS_SERVICE_ATTR)
    return service


def get_device_service(request: Request) -> DeviceService:
    service: DeviceService = _get(request, DEVICE_SERVICE_ATTR)
    return service


def get_staff_service(request: Request) -> StaffService:
    service: StaffService = _get(request, STAFF_SERVICE_ATTR)
    return service


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


Sessions = Annotated[SessionService, Depends(get_session_service)]
Otps = Annotated[OtpService, Depends(get_otp_service)]
Signups = Annotated[SignupService, Depends(get_signup_service)]
Addresses = Annotated[AddressService, Depends(get_address_service)]
Devices = Annotated[DeviceService, Depends(get_device_service)]
Staff = Annotated[StaffService, Depends(get_staff_service)]


def validation_problem(field: str, message: str, code: str = "invalid") -> ProblemException:
    """422 ``VALIDATION_FAILED`` for one body field (SAD §4.7 ``errors[]``); never echoes input."""
    return ProblemException(
        code="VALIDATION_FAILED",
        status=422,
        title="Request validation failed",
        detail="One or more fields are invalid.",
        errors=[{"field": field, "code": code, "message": message}],
    )
