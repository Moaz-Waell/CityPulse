"""R4: push providers. FCM with a fake ``firebase_admin.messaging`` (no network): one message per
token, dead-token deletion, zero tokens, missing/placeholder service account, transient errors."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from worker.identity.notify.push import PushMessage
from worker.identity.notify.push_fcm import FcmPushSender, is_service_account
from worker.identity.notify.push_log import LogPushSender
from worker.identity.notify.resilience import (
    FAILURE_THRESHOLD,
    BreakerState,
    ProviderUnavailableError,
    TransientError,
)

USER = UUID("9d1a0000-0000-4000-8000-000000000001")
MESSAGE = PushMessage(
    user_id=USER,
    template="KYC_REJECTED",
    title="We couldn't verify your ID",
    body="Your selfie didn't match the photo on your ID card. Open the app to try again.",
    data={"rejection_code": "FACE_MISMATCH", "template": "KYC_REJECTED", "deep_link": ""},
)


# firebase_admin error hierarchy, by name (the sender matches class names in the MRO).
class FirebaseError(Exception): ...


class NotFoundError(FirebaseError): ...


class UnregisteredError(NotFoundError): ...


class SenderIdMismatchError(FirebaseError): ...


class InvalidArgumentError(FirebaseError): ...


class UnavailableError(FirebaseError): ...


class FakeMessaging:
    """Stands in for ``firebase_admin.messaging``."""

    def __init__(self, outcomes: dict[str, list[Exception | None]] | None = None) -> None:
        self.outcomes = outcomes or {}
        self.sent: list[Any] = []
        self.apps: list[Any] = []

    @staticmethod
    def Message(**kwargs: Any) -> SimpleNamespace:  # noqa: N802 - firebase_admin's names
        return SimpleNamespace(**kwargs)

    @staticmethod
    def Notification(**kwargs: Any) -> SimpleNamespace:  # noqa: N802
        return SimpleNamespace(**kwargs)

    @staticmethod
    def AndroidConfig(**kwargs: Any) -> SimpleNamespace:  # noqa: N802
        return SimpleNamespace(**kwargs)

    def send(self, message: Any, app: Any = None) -> str:
        self.apps.append(app)
        queue = self.outcomes.get(message.token, [])
        error = queue.pop(0) if queue else None
        if error is not None:
            raise error
        self.sent.append(message)
        return f"projects/p/messages/{len(self.sent)}"


class FakeFirebase:
    inits = 0

    def __init__(self, messaging: FakeMessaging) -> None:
        self.messaging = messaging

    def initialize_app(self, credentials_path: Path) -> Any:
        FakeFirebase.inits += 1
        return "app"


@pytest.fixture
def service_account(tmp_path: Path) -> Path:
    path = tmp_path / "fcm_service_account"
    doc = {"type": "service_account", "private_key": "-----BEGIN…", "client_email": "a@b.iam"}
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def sender(tokens: Any, path: Path, messaging: FakeMessaging) -> FcmPushSender:
    async def no_sleep(_s: float) -> None:
        return None

    return FcmPushSender(
        tokens=tokens,
        credentials_path=path,
        firebase=lambda: FakeFirebase(messaging),
        sleep=no_sleep,
    )


async def test_one_message_per_token_with_notification_data_and_high_priority(
    fx: Any, service_account: Path
) -> None:
    messaging = FakeMessaging()
    tokens = fx.Tokens({USER: ["tok-a", "tok-b"]})
    await sender(tokens, service_account, messaging).send(MESSAGE)
    assert [m.token for m in messaging.sent] == ["tok-a", "tok-b"]
    first = messaging.sent[0]
    assert (first.notification.title, first.notification.body) == (MESSAGE.title, MESSAGE.body)
    assert first.data == dict(MESSAGE.data)
    assert first.android.priority == "high"
    assert messaging.apps == ["app", "app"]
    assert tokens.deleted == []


@pytest.mark.parametrize("error", [UnregisteredError(), NotFoundError(), SenderIdMismatchError()])
async def test_dead_token_is_deleted_and_the_others_still_get_it(
    fx: Any, service_account: Path, error: Exception
) -> None:
    messaging = FakeMessaging({"tok-dead": [error]})
    tokens = fx.Tokens({USER: ["tok-dead", "tok-live"]})
    await sender(tokens, service_account, messaging).send(MESSAGE)
    assert tokens.deleted == ["tok-dead"]
    assert [m.token for m in messaging.sent] == ["tok-live"]


async def test_invalid_argument_skips_the_device_and_keeps_its_token(
    fx: Any, service_account: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """FCM raises it for a malformed *message* too: one bad payload must not delete every token of
    the user (P6-04 R7). A retry cannot help, so there is none, and the other devices still get
    the push."""
    messaging = FakeMessaging({"tok-bad": [InvalidArgumentError()] * 4})
    tokens = fx.Tokens({USER: ["tok-bad", "tok-live"]})
    await sender(tokens, service_account, messaging).send(MESSAGE)
    assert tokens.deleted == []
    assert [m.token for m in messaging.sent] == ["tok-live"]
    assert len(messaging.outcomes["tok-bad"]) == 3  # one attempt
    assert "tok-bad" not in caplog.text


async def test_invalid_argument_never_opens_the_shared_breaker(
    fx: Any, service_account: Path
) -> None:
    """``PUT /me/devices`` accepts any text as a token: one user's bad token must not stop the
    pushes of everybody else."""
    messaging = FakeMessaging({"tok-bad": [InvalidArgumentError()] * 50})
    tokens = fx.Tokens({USER: ["tok-bad"]})
    push = sender(tokens, service_account, messaging)
    for _ in range(FAILURE_THRESHOLD + 1):
        await push.send(MESSAGE)
    assert push.breaker.state is BreakerState.CLOSED


async def test_zero_tokens_sends_nothing(fx: Any, service_account: Path) -> None:
    messaging = FakeMessaging()
    await sender(fx.Tokens(), service_account, messaging).send(MESSAGE)
    assert messaging.sent == []


async def test_fcm_unavailable_is_retried_then_raised(fx: Any, service_account: Path) -> None:
    messaging = FakeMessaging({"tok": [UnavailableError()] * 4})
    tokens = fx.Tokens({USER: ["tok"]})
    with pytest.raises(TransientError):
        await sender(tokens, service_account, messaging).send(MESSAGE)
    assert tokens.deleted == []


async def test_fcm_transient_error_then_success(fx: Any, service_account: Path) -> None:
    messaging = FakeMessaging({"tok": [UnavailableError()]})
    await sender(fx.Tokens({USER: ["tok"]}), service_account, messaging).send(MESSAGE)
    assert len(messaging.sent) == 1


async def test_app_is_initialised_once(fx: Any, service_account: Path) -> None:
    FakeFirebase.inits = 0
    push = sender(fx.Tokens({USER: ["tok"]}), service_account, FakeMessaging())
    await push.send(MESSAGE)
    await push.send(MESSAGE)
    assert FakeFirebase.inits == 1


@pytest.mark.parametrize("content", [None, "", "{}", "not json", '{"type": "service_account"}'])
async def test_missing_or_placeholder_service_account_is_unavailable_and_logged_once(
    fx: Any, tmp_path: Path, caplog: pytest.LogCaptureFixture, content: str | None
) -> None:
    path = tmp_path / "fcm_service_account"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    assert not is_service_account(path)
    push = sender(fx.Tokens({USER: ["tok"]}), path, FakeMessaging())
    for _ in range(3):
        with pytest.raises(ProviderUnavailableError):
            await push.send(MESSAGE)
    assert caplog.text.count("fcm unavailable") == 1


async def test_fcm_logs_no_token_title_body_or_data(
    fx: Any, service_account: Path, caplog: pytest.LogCaptureFixture
) -> None:
    messaging = FakeMessaging({"tok-SENTINEL-dead": [UnregisteredError("tok-SENTINEL-dead")]})
    tokens = fx.Tokens({USER: ["tok-SENTINEL-dead", "tok-SENTINEL-live"]})
    await sender(tokens, service_account, messaging).send(MESSAGE)
    raw = fx.raw_logs(caplog)
    for secret in ("tok-SENTINEL", MESSAGE.title, MESSAGE.body, "FACE_MISMATCH"):
        assert secret not in raw
    assert "push sent (fcm)" in raw


async def test_log_provider_logs_template_and_user_id_only(
    fx: Any, caplog: pytest.LogCaptureFixture
) -> None:
    user = uuid4()
    await LogPushSender().send(
        PushMessage(user, "KYC_VERIFIED", "Identity verified", "body-SENTINEL", {"p": "p-SENTINEL"})
    )
    record = next(r for r in caplog.records if r.getMessage() == "push sent (log)")
    assert record.template == "KYC_VERIFIED"  # type: ignore[attr-defined]
    assert record.user_id == str(user)  # type: ignore[attr-defined]
    assert "SENTINEL" not in fx.raw_logs(caplog)
