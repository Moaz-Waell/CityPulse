"""Runtime hooks added in P2-03: PermanentError, the optional ``scrub`` hook, XDEL of the source.

Without ``scrub`` (e.g. P2-02's ``kyc.verify``) nothing changes: the dead letter gets the raw
fields, ``delete_source`` is ``False`` and no ``XDEL`` is issued.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest

from citypulse_common.streams import Envelope
from worker.runtime import Consumer, HandlerContext, PermanentError, RuntimeConfig, Scrubber
from worker.runtime import consumer as consumer_module
from worker.runtime.consumer import ConsumerRunner
from worker.runtime.dlq import dead_letter

BOOM = RuntimeError("boom")
FIELDS = Envelope(type="t", producer="identity", data={"params": {"code": "123456"}}).to_fields()


class Harness:
    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        *,
        error: Exception | None = BOOM,
        scrub: Scrubber | None = None,
    ) -> None:
        self.dead_letter = AsyncMock()
        self.redis: Any = Mock(xack=AsyncMock(), xdel=AsyncMock())
        monkeypatch.setattr(consumer_module, "dead_letter", self.dead_letter)
        self.calls = 0

        async def handle(envelope: Envelope, ctx: HandlerContext) -> None:
            self.calls += 1
            if error is not None:
                raise error

        engine: Any = Mock()
        self.runner = ConsumerRunner(
            Consumer("s", "g", handle, scrub=scrub),
            redis=self.redis,
            engine=engine,
            logger=logging.getLogger("worker.test"),
            name="me",
            config=RuntimeConfig(),
        )

    async def deliver(self, deliveries: int = 1) -> None:
        self.runner._hold("1-0", FIELDS, deliveries)
        task = self.runner._held["1-0"].task
        assert task is not None
        await task

    @property
    def dead_kwargs(self) -> dict[str, Any]:
        self.dead_letter.assert_awaited_once()
        return dict(self.dead_letter.await_args_list[0].kwargs)


async def test_without_scrub_the_dead_letter_is_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    h = Harness(monkeypatch)
    await h.deliver(deliveries=5)
    kwargs = h.dead_kwargs
    assert kwargs["fields"] == FIELDS
    assert kwargs["delete_source"] is False
    assert kwargs["error"] == "RuntimeError"
    h.redis.xdel.assert_not_awaited()


async def test_ordinary_failures_are_still_retried_until_the_fifth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    h = Harness(monkeypatch)
    await h.deliver(deliveries=4)
    h.dead_letter.assert_not_awaited()
    h.redis.xack.assert_not_awaited()


async def test_permanent_error_is_dead_lettered_on_the_first_delivery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    h = Harness(monkeypatch, error=PermanentError("no retry can fix it"))
    await h.deliver(deliveries=1)
    assert h.calls == 1
    assert (h.dead_kwargs["error"], h.dead_kwargs["deliveries"]) == ("PermanentError", 1)


async def test_scrub_output_is_dead_lettered_and_the_source_deleted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def scrub(fields: Mapping[str, str]) -> tuple[Mapping[str, str], bool]:
        return {**fields, "data": "{}"}, True

    h = Harness(monkeypatch, scrub=scrub)
    await h.deliver(deliveries=5)
    assert h.dead_kwargs["fields"]["data"] == "{}"
    assert h.dead_kwargs["delete_source"] is True


async def test_a_failing_scrub_fails_closed(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def scrub(fields: Mapping[str, str]) -> tuple[Mapping[str, str], bool]:
        raise ValueError("bad")

    h = Harness(monkeypatch, scrub=scrub)
    await h.deliver(deliveries=5)
    assert "data" not in h.dead_kwargs["fields"]
    assert h.dead_kwargs["fields"]["type"] == "t"
    assert h.dead_kwargs["delete_source"] is True
    assert "scrub failed" in caplog.text


class _Pipe:
    def __init__(self) -> None:
        self.ops: list[str] = []

    async def __aenter__(self) -> _Pipe:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    def xadd(self, *args: Any, **kwargs: Any) -> None:
        self.ops.append("xadd")

    def xack(self, *args: Any) -> None:
        self.ops.append("xack")

    def xdel(self, *args: Any) -> None:
        self.ops.append("xdel")

    async def execute(self) -> list[Any]:
        return []


@pytest.mark.parametrize(
    ("delete_source", "ops"), [(False, ["xadd", "xack"]), (True, ["xadd", "xack", "xdel"])]
)
async def test_dead_letter_deletes_the_source_only_when_asked(
    delete_source: bool, ops: list[str]
) -> None:
    pipe = _Pipe()
    redis: Any = MagicMock()
    redis.pipeline.return_value = pipe
    kwargs: dict[str, Any] = {} if not delete_source else {"delete_source": True}
    await dead_letter(
        redis,
        stream="s",
        group="g",
        entry_id="1-0",
        fields=FIELDS,
        error="E",
        deliveries=5,
        **kwargs,
    )
    redis.pipeline.assert_called_once_with(transaction=True)
    assert pipe.ops == ops
