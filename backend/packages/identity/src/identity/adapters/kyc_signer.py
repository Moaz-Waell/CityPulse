"""``UploadSigner`` on ``citypulse_common.presign`` (local SigV4, 15 minutes, public endpoint)."""

from __future__ import annotations

from citypulse_common.presign import presign_put
from citypulse_common.settings import BaseServiceSettings
from identity.domain.kyc_ports import UploadTicket


class PresignUploadSigner:
    """Signs PUTs into the ``kyc-private`` bucket (SAD Table 3.19)."""

    def __init__(self, settings: BaseServiceSettings) -> None:
        self._settings = settings

    def presign_put(self, key: str) -> UploadTicket:
        upload = presign_put(self._settings.kyc_bucket, key, settings=self._settings)
        return UploadTicket(
            url=upload.url,
            key=upload.key,
            method=upload.method,
            headers=dict(upload.headers),
            expires_at=upload.expires_at,
        )
