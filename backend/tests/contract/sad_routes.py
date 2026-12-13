"""Every REST route of CityPulse, written from the SAD and ``architecture.md`` (P6-04 R1).

One row per method and path. ``source`` names the text a row comes from; the OpenAPI files are
**not** a source, they are what this table is compared with. Where a later decision changed a SAD
row, the later text wins (CLAUDE.md "source of truth order"):

* ADR-011 removed ``POST /twilio/call-status``, and §19.8 says ``502 TELEPHONY_UNAVAILABLE`` is not
  used with WebRTC;
* §21 adds ``DELETE /crews/{id}/members/{user_id}`` and ``include_inactive``;
* §15-§19 add the codes the SAD rows leave open (``SERVICE_UNAVAILABLE``, ``NOT_FOUND``, …).

Path parameters are written as in the SAD (``{id}``); the test compares paths with the parameter
names removed. ``401 AUTH_REQUIRED`` (every route that is not public) and ``403
AUTH_ROLE_FORBIDDEN`` (every route that is not open to all roles) are Table 4.1 rules, so
:attr:`Route.all_codes` adds them. The two WebSocket channels are not part of OpenAPI (§4.1).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

CITIZEN, WORKER, DISPATCHER, MANAGER = "CITIZEN", "WORKER", "DISPATCHER", "MANAGER"
ANY = frozenset({CITIZEN, WORKER, DISPATCHER, MANAGER})
#: No token needed.
PUBLIC: frozenset[str] = frozenset()

_C = frozenset({CITIZEN})
_W = frozenset({WORKER})
_D = frozenset({DISPATCHER})
_M = frozenset({MANAGER})
_DM = frozenset({DISPATCHER, MANAGER})

INVALID = "VALIDATION_FAILED"
UNAVAILABLE = "SERVICE_UNAVAILABLE"

type Codes = Mapping[int, tuple[str, ...]]


@dataclass(frozen=True)
class Route:
    service: str
    method: str
    path: str  # below /api/<service>
    tag: str
    roles: frozenset[str]
    success: tuple[int, ...]
    source: str
    codes: Codes = field(default_factory=dict)
    #: the role is not enough: ``kyc_status`` must be VERIFIED, else ``403 KYC_REQUIRED``
    kyc: bool = False

    @property
    def full_path(self) -> str:
        return f"/api/{self.service}{self.path}"

    @property
    def public(self) -> bool:
        return not self.roles

    @property
    def all_codes(self) -> dict[int, tuple[str, ...]]:
        """``codes`` plus the guard's answers (Table 4.1)."""
        merged = dict(self.codes)
        if not self.public:
            merged[401] = ("AUTH_REQUIRED", *merged.get(401, ()))
        if not self.public and self.roles != ANY:
            merged[403] = ("AUTH_ROLE_FORBIDDEN", *merged.get(403, ()))
        return merged

    def __str__(self) -> str:
        return f"{self.method} {self.full_path}"


def _identity(
    method: str, path: str, tag: str, roles: frozenset[str], success: int, source: str, codes: Codes
) -> Route:
    return Route("identity", method, path, tag, roles, (success,), source, codes)


def _civic(
    method: str,
    path: str,
    tag: str,
    roles: frozenset[str],
    success: int | tuple[int, ...],
    source: str,
    codes: Codes,
    *,
    kyc: bool = False,
) -> Route:
    statuses = success if isinstance(success, tuple) else (success,)
    return Route("civic", method, path, tag, roles, statuses, source, codes, kyc)


def _emergency(
    method: str,
    path: str,
    tag: str,
    roles: frozenset[str],
    success: int | tuple[int, ...],
    source: str,
    codes: Codes,
) -> Route:
    statuses = success if isinstance(success, tuple) else (success,)
    return Route("emergency", method, path, tag, roles, statuses, source, codes)


_ONB, _ADR, _SES, _PRO = "Onboarding", "Address", "Session", "Profile"
_T43 = "SAD Table 4.3"

IDENTITY: tuple[Route, ...] = (
    _identity(
        "POST",
        "/otp/request",
        _ONB,
        PUBLIC,
        202,
        f"{_T43}; §15 OTP; §16 SERVICE_UNAVAILABLE",
        {
            409: ("PHONE_ALREADY_REGISTERED",),
            422: (INVALID,),
            429: ("OTP_LIMIT",),
            503: (UNAVAILABLE,),
        },
    ),
    _identity(
        "POST",
        "/signup",
        _ONB,
        PUBLIC,
        201,
        _T43,
        {410: ("OTP_EXPIRED",), 422: ("OTP_INVALID", INVALID), 429: ("OTP_ATTEMPTS_EXCEEDED",)},
    ),
    _identity(
        "POST",
        "/kyc/upload-urls",
        _ONB,
        _C,
        200,
        f"{_T43}; §15 e-KYC record life",
        {409: ("KYC_ALREADY_VERIFIED", "KYC_IN_PROGRESS")},
    ),
    _identity(
        "POST",
        "/kyc",
        _ONB,
        _C,
        202,
        f"{_T43}; §16 SERVICE_UNAVAILABLE",
        {
            403: ("KYC_KEY_NOT_OWNED",),
            409: ("KYC_IN_PROGRESS",),
            422: (INVALID,),
            503: (UNAVAILABLE,),
        },
    ),
    _identity("GET", "/kyc/status", _ONB, _C, 200, _T43, {}),
    _identity(
        "GET",
        "/address/lookup",
        _ADR,
        _C,
        200,
        _T43,
        {422: (INVALID,), 503: ("GEOCODING_UNAVAILABLE",)},
    ),
    _identity("PUT", "/me/address", _ADR, _C, 200, _T43, {422: (INVALID,)}),
    _identity(
        "POST",
        "/auth/login",
        _SES,
        PUBLIC,
        200,
        _T43,
        {401: ("INVALID_CREDENTIALS",), 403: ("ACCOUNT_DISABLED",), 422: (INVALID,)},
    ),
    _identity(
        "POST",
        "/auth/refresh",
        _SES,
        PUBLIC,
        200,
        f"{_T43}; §13 mobile offline rule (403)",
        {401: ("TOKEN_REVOKED",), 403: ("ACCOUNT_DISABLED",), 422: (INVALID,)},
    ),
    _identity("POST", "/auth/logout", _SES, ANY, 204, _T43, {422: (INVALID,)}),
    _identity(
        "POST",
        "/auth/password-reset",
        _SES,
        PUBLIC,
        204,
        f"{_T43}; §15 OTP (429)",
        {410: ("OTP_EXPIRED",), 422: ("OTP_INVALID", INVALID), 429: ("OTP_ATTEMPTS_EXCEEDED",)},
    ),
    _identity("GET", "/.well-known/jwks.json", _SES, PUBLIC, 200, f"{_T43}; ADR-008", {}),
    _identity("GET", "/me", _PRO, ANY, 200, _T43, {}),
    _identity("PUT", "/me/devices", _PRO, ANY, 204, _T43, {422: (INVALID,)}),
    _identity("DELETE", "/me/devices/{fcm_token}", _PRO, ANY, 204, _T43, {}),
    _identity("GET", "/staff", _PRO, _M, 200, _T43, {422: (INVALID,)}),
    _identity(
        "POST",
        "/staff",
        _PRO,
        _M,
        201,
        _T43,
        {409: ("PHONE_ALREADY_REGISTERED",), 422: (INVALID,)},
    ),
    _identity("PATCH", "/staff/{user_id}", _PRO, _M, 200, _T43, {422: (INVALID,)}),
)

_INT, _WRK, _FBK, _ADM, _MED = "Intake", "Workflow", "Feedback", "Admin & Analytics", "Media"
_T44 = "SAD Table 4.4"
_MOVE = "TICKET_INVALID_TRANSITION"
_NO_TICKET = "TICKET_NOT_FOUND"

CIVIC: tuple[Route, ...] = (
    # GET /categories?include_inactive=true is MANAGER only (§21.1): see INCLUDE_INACTIVE.
    _civic("GET", "/categories", _ADM, ANY, 200, f"{_T44}; §21.1", {403: ("AUTH_ROLE_FORBIDDEN",)}),
    _civic(
        "POST",
        "/media/upload-urls",
        _MED,
        frozenset({CITIZEN, WORKER}),
        200,
        f"{_T44}; §17 media keys",
        {403: ("KYC_REQUIRED", "NOT_TICKET_REPORTER", "NOT_ASSIGNED_CREW"), 422: (INVALID,)},
    ),
    _civic(
        "GET",
        "/tickets/nearby",
        _INT,
        _C,
        200,
        _T44,
        {403: ("KYC_REQUIRED",), 422: (INVALID,)},
        kyc=True,
    ),
    _civic(
        "POST",
        "/tickets",
        _INT,
        _C,
        202,
        f"{_T44}; §17 idempotency",
        {
            403: ("KYC_REQUIRED", "MEDIA_KEY_NOT_OWNED"),
            422: (INVALID, "IDEMPOTENCY_KEY_REUSED"),
            503: ("INTAKE_UNAVAILABLE",),
        },
        kyc=True,
    ),
    _civic(
        "GET",
        "/receipts/{receipt_id}",
        _INT,
        _C,
        200,
        f"{_T44}; §18 (503)",
        {404: ("RECEIPT_NOT_FOUND",), 503: (UNAVAILABLE,)},
    ),
    _civic("GET", "/tickets/mine", _INT, _C, 200, f"{_T44}; §17 cursor", {422: (INVALID,)}),
    _civic("GET", "/tickets/{id}", _INT, ANY, 200, f"{_T44}; §17", {404: (_NO_TICKET,)}),
    _civic("GET", "/tickets", _WRK, _DM, 200, f"{_T44}; §17 cursor", {422: (INVALID,)}),
    _civic(
        "POST",
        "/tickets/{id}/triage",
        _WRK,
        _DM,
        200,
        f"{_T44}; §20.3",
        {404: (_NO_TICKET,), 409: (_MOVE,), 422: (INVALID,)},
    ),
    _civic(
        "POST",
        "/tickets/{id}/reject",
        _WRK,
        _DM,
        200,
        f"{_T44}; §20.3",
        {404: (_NO_TICKET,), 409: (_MOVE,), 422: (INVALID,)},
    ),
    _civic(
        "POST",
        "/tickets/{id}/assignments",
        _WRK,
        _DM,
        201,
        f"{_T44}; §20.3",
        {404: (_NO_TICKET,), 409: ("ACTIVE_WORK_ORDER_EXISTS", _MOVE), 422: ("CREW_INACTIVE",)},
    ),
    _civic("GET", "/work-orders/mine", _WRK, _W, 200, f"{_T44}; §20.3", {422: (INVALID,)}),
    _civic(
        "POST",
        "/work-orders/{id}/status",
        _WRK,
        _W,
        200,
        f"{_T44}; §20.3",
        {403: ("NOT_ASSIGNED_CREW",), 409: (_MOVE,), 422: (INVALID,)},
    ),
    _civic(
        "POST",
        "/work-orders/{id}/completion",
        _WRK,
        _W,
        200,
        f"{_T44}; §20.3",
        {
            403: ("NOT_ASSIGNED_CREW", "MEDIA_KEY_NOT_OWNED"),
            409: (_MOVE,),
            422: ("OUTSIDE_GEOFENCE", "PHOTO_TOO_OLD", INVALID),
        },
    ),
    _civic(
        "POST",
        "/tickets/{id}/confirmation",
        _FBK,
        _C,
        201,
        f"{_T44}; §20.4",
        {
            403: ("NOT_TICKET_REPORTER",),
            404: (_NO_TICKET,),
            409: (_MOVE,),
            422: (INVALID,),
        },
    ),
    _civic(
        "POST",
        "/tickets/{id}/disputes",
        _FBK,
        _C,
        201,
        f"{_T44}; §20.4",
        {
            403: ("NOT_TICKET_REPORTER", "MEDIA_KEY_NOT_OWNED"),
            404: (_NO_TICKET,),
            409: ("DISPUTE_EXISTS", _MOVE),
            422: (INVALID,),
        },
    ),
    _civic("GET", "/disputes", _FBK, _M, 200, f"{_T44}; §20.4", {422: (INVALID,)}),
    _civic(
        "POST",
        "/disputes/{id}/decision",
        _FBK,
        _M,
        200,
        f"{_T44}; §20.4",
        {404: ("NOT_FOUND",), 409: ("DISPUTE_ALREADY_DECIDED", _MOVE), 422: (INVALID,)},
    ),
    _civic("GET", "/departments", _ADM, _M, 200, f"{_T44}; §21.1", {}),
    _civic(
        "POST",
        "/departments",
        _ADM,
        _M,
        201,
        f"{_T44}; §21.1",
        {409: ("CODE_ALREADY_EXISTS",), 422: (INVALID,)},
    ),
    _civic(
        "PATCH",
        "/departments/{id}",
        _ADM,
        _M,
        200,
        f"{_T44}; §21.1",
        {404: ("NOT_FOUND",), 422: (INVALID,)},
    ),
    _civic(
        "POST",
        "/categories",
        _ADM,
        _M,
        201,
        f"{_T44}; §21.1",
        {409: ("CODE_ALREADY_EXISTS",), 422: (INVALID,)},
    ),
    _civic(
        "PATCH",
        "/categories/{id}",
        _ADM,
        _M,
        200,
        f"{_T44}; §21.1",
        {404: ("NOT_FOUND",), 422: (INVALID,)},
    ),
    _civic("GET", "/zones", _ADM, _M, 200, f"{_T44}; §17, §21.1", {}),
    _civic(
        "POST",
        "/zones",
        _ADM,
        _M,
        201,
        f"{_T44}; §21.1",
        {422: ("INVALID_GEOMETRY", INVALID)},
    ),
    _civic(
        "PATCH",
        "/zones/{id}",
        _ADM,
        _M,
        200,
        f"{_T44}; §21.1",
        {404: ("NOT_FOUND",), 422: ("INVALID_GEOMETRY", INVALID)},
    ),
    _civic("GET", "/crews", _ADM, _M, 200, f"{_T44}; §20.3, §21.1", {}),
    _civic("POST", "/crews", _ADM, _M, 201, f"{_T44}; §21.1", {422: (INVALID,)}),
    _civic(
        "PATCH",
        "/crews/{id}",
        _ADM,
        _M,
        200,
        f"{_T44}; §21.1",
        {404: ("NOT_FOUND",), 422: (INVALID,)},
    ),
    _civic("GET", "/crews/{id}/members", _ADM, _M, 200, f"{_T44}; §21.1", {404: ("NOT_FOUND",)}),
    _civic(
        "POST",
        "/crews/{id}/members",
        _ADM,
        _M,
        (201, 200),
        f"{_T44}; §21.1",
        {404: ("NOT_FOUND",), 422: (INVALID,)},
    ),
    _civic(
        "DELETE",
        "/crews/{id}/members/{user_id}",
        _ADM,
        _M,
        204,
        "§21, §21.1 (the only route added in Phase 6)",
        {404: ("NOT_FOUND",)},
    ),
    _civic(
        "GET",
        "/analytics/heatmap",
        _ADM,
        _M,
        200,
        f"{_T44}; §21.2",
        {422: (INVALID,), 503: (UNAVAILABLE,)},
    ),
    _civic(
        "GET",
        "/analytics/response-times",
        _ADM,
        _M,
        200,
        f"{_T44}; §21.2",
        {422: (INVALID,), 503: (UNAVAILABLE,)},
    ),
    _civic(
        "GET",
        "/analytics/crew-ratings",
        _ADM,
        _M,
        200,
        f"{_T44}; §21.2",
        {422: (INVALID,), 503: (UNAVAILABLE,)},
    ),
)

_SOS, _LIF, _CAL = "SOS Intake", "Lifecycle", "Call"
_T45 = "SAD Table 4.5"
_NO_ALERT = "EMERGENCY_NOT_FOUND"
_BAD_MOVE = "EMERGENCY_INVALID_TRANSITION"


def _handler_action(action: str) -> Route:
    return _emergency(
        "POST",
        f"/{{id}}/{action}",
        _LIF,
        _D,
        200,
        f"{_T45}; §19.5",
        {
            403: ("NOT_HANDLER",),
            404: (_NO_ALERT,),
            409: (_BAD_MOVE,),
            422: (INVALID,),
            503: (UNAVAILABLE,),
        },
    )


EMERGENCY: tuple[Route, ...] = (
    _emergency(
        "POST",
        "/sos",
        _SOS,
        _C,
        (201, 200),
        f"{_T45}; §19.4",
        {
            413: ("SOS_PAYLOAD_TOO_LARGE",),
            422: (INVALID, "IDEMPOTENCY_KEY_REUSED"),
            503: ("SOS_UNAVAILABLE",),
        },
    ),
    _emergency(
        "POST",
        "/{id}/audio-url",
        _SOS,
        _C,
        200,
        f"{_T45}; §19.4 step 6",
        {403: ("NOT_ALERT_OWNER",), 404: (_NO_ALERT,), 409: ("ALERT_FINAL",)},
    ),
    _emergency(
        "POST",
        "/{id}/audio",
        _SOS,
        _C,
        204,
        f"{_T45}; §19.4 step 6, §19.5 write path",
        {
            403: ("NOT_ALERT_OWNER",),
            404: (_NO_ALERT,),
            422: (INVALID,),
            503: (UNAVAILABLE,),
        },
    ),
    _emergency(
        "POST",
        "/{id}/cancel",
        _LIF,
        _C,
        200,
        f"{_T45}; §19.5",
        {
            403: ("NOT_ALERT_OWNER",),
            404: (_NO_ALERT,),
            409: (_BAD_MOVE,),
            422: (INVALID,),
            503: (UNAVAILABLE,),
        },
    ),
    _emergency("GET", "/mine/active", _LIF, _C, (200, 204), f"{_T45}; §19.5", {}),
    _emergency("GET", "/active", _LIF, _D, 200, f"{_T45}; §19.5", {}),
    _emergency("GET", "/{id}", _LIF, _DM, 200, f"{_T45}; §19.5", {404: (_NO_ALERT,)}),
    _emergency("GET", "/history", _LIF, _DM, 200, f"{_T45}; §19.5", {422: (INVALID,)}),
    _emergency(
        "POST",
        "/{id}/acknowledge",
        _LIF,
        _D,
        200,
        f"{_T45}; §19.5",
        {
            404: (_NO_ALERT,),
            409: (_BAD_MOVE, "ALREADY_HANDLED_BY_OTHER"),
            422: (INVALID,),
            503: (UNAVAILABLE,),
        },
    ),
    _handler_action("dispatch"),
    _handler_action("on-scene"),
    _handler_action("close"),
    _handler_action("false-alarm"),
    _emergency(
        "POST",
        "/{id}/call",
        _CAL,
        _D,
        202,
        f"{_T45}; ADR-011; §19.8; §19.5 write path",
        {
            404: (_NO_ALERT,),
            409: ("CALL_IN_PROGRESS", "ALERT_FINAL"),
            503: (UNAVAILABLE,),
        },
    ),
)

ROUTES: tuple[Route, ...] = IDENTITY + CIVIC + EMERGENCY

#: §21.1: this query value narrows ``GET /categories`` from every role to MANAGER.
INCLUDE_INACTIVE = ("GET /api/civic/categories", {"include_inactive": "true"}, _M)
