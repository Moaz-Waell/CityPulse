"""Presigned panic-audio URLs (ADR-005, §19.4 step 6) with ``citypulse_common.presign``.

Objects live in bucket ``MEDIA_BUCKET`` at ``EMERGENCY_MEDIA_PREFIX`` + the client key
(``emergency-media/sos/{id}/audio.m4a``); URLs are signed locally for ``STORAGE_PUBLIC_ENDPOINT``
and live 15 minutes. Never log a URL.
"""

from __future__ import annotations

from citypulse_common.presign import MAX_EXPIRES_S, presign_get, presign_put
from emergency.config import Settings
from emergency.domain.intake import UploadUrl

URL_TTL_S = MAX_EXPIRES_S  # 15 min


class PresignAudioSigner:
    """:class:`emergency.domain.intake.AudioSigner` with local SigV4 signing."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _object(self, key: str) -> str:
        return f"{self._settings.emergency_media_prefix}{key}"

    def upload_url(self, key: str, content_type: str) -> UploadUrl:
        upload = presign_put(
            self._settings.media_bucket,
            self._object(key),
            content_type=content_type,
            expires_s=URL_TTL_S,
            settings=self._settings,
        )
        return UploadUrl(
            key=key,
            url=upload.url,
            method=upload.method,
            headers=dict(upload.headers),
            expires_at=upload.expires_at,
        )

    def download_url(self, key: str) -> str:
        return presign_get(
            self._settings.media_bucket,
            self._object(key),
            expires_s=URL_TTL_S,
            settings=self._settings,
        )
