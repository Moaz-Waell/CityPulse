"""Presigned civic media URLs (ADR-005): the one shared signer, ``citypulse_common.presign``.

Objects live in bucket ``media`` at ``civic-media/`` + the client key; URLs are signed locally
for ``STORAGE_PUBLIC_ENDPOINT`` and live 15 minutes. Never log a URL.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from citypulse_common.presign import MAX_EXPIRES_S, presign_get, presign_put
from citypulse_common.settings import BaseServiceSettings
from civic.domain.media import CONTENT_TYPE, object_key
from civic.domain.media_rules import DownloadUrl, UploadUrl

URL_TTL_S = MAX_EXPIRES_S  # 15 min


class PresignMediaSigner:
    """:class:`civic.domain.media_rules.MediaSigner` with local SigV4 signing."""

    def __init__(
        self,
        settings: BaseServiceSettings,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._settings = settings
        self._clock = clock

    def upload_url(self, media_key: str) -> UploadUrl:
        upload = presign_put(
            self._settings.media_bucket,
            object_key(media_key),
            content_type=CONTENT_TYPE,
            expires_s=URL_TTL_S,
            settings=self._settings,
        )
        return UploadUrl(
            key=media_key,
            url=upload.url,
            method=upload.method,
            headers=dict(upload.headers),
            expires_at=upload.expires_at,
        )

    def download_url(self, media_key: str) -> DownloadUrl:
        expires_at = self._clock().replace(microsecond=0) + timedelta(seconds=URL_TTL_S)
        url = presign_get(
            self._settings.media_bucket,
            object_key(media_key),
            expires_s=URL_TTL_S,
            settings=self._settings,
        )
        return DownloadUrl(url=url, expires_at=expires_at)
