"""Liveness rule of architecture.md §15: challenge ``BLINK``, ``completed_at`` within the window
around the submission, and exactly one face in the selfie. Pure Python (the face count comes from
:mod:`worker.identity.kyc.face`)."""

from __future__ import annotations

from datetime import datetime

from identity.domain.kyc import LIVENESS_CHALLENGE, liveness_window_ok


def parse_utc(value: str) -> datetime | None:
    """ISO 8601 with an offset (``Z`` allowed); ``None`` if missing, naive or not a time."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except AttributeError, ValueError:
        return None
    return parsed if parsed.utcoffset() is not None else None


def claims_ok(challenge: str, completed_at: str, submitted_at: datetime) -> bool:
    """The part of the rule that needs no image: challenge + timestamp window."""
    done = parse_utc(completed_at)
    return (
        challenge == LIVENESS_CHALLENGE
        and done is not None
        and liveness_window_ok(done, submitted_at)
    )


def passed(challenge: str, completed_at: str, submitted_at: datetime, selfie_faces: int) -> bool:
    return claims_ok(challenge, completed_at, submitted_at) and selfie_faces == 1
