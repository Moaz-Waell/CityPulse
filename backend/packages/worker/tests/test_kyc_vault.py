"""AES-256-GCM vault + National ID HMAC (P2-02 R9)."""

from __future__ import annotations

import base64
import os
from pathlib import Path
from uuid import uuid4

import pytest
from cryptography.exceptions import InvalidTag

from citypulse_common.settings import BaseServiceSettings
from worker.identity.kyc.vault import NONCE_BYTES, Vault, VaultKeyError

NUMBER = "29001011234567"


@pytest.fixture
def vault() -> Vault:
    return Vault(os.urandom(32), os.urandom(32))


def test_round_trip_and_layout(vault: Vault) -> None:
    record = uuid4()
    blob = vault.encrypt(NUMBER.encode(), kyc_record_id=record)
    assert NUMBER.encode() not in blob
    assert len(blob) == NONCE_BYTES + len(NUMBER) + 16  # nonce ‖ ciphertext ‖ tag
    assert vault.decrypt(blob, kyc_record_id=record) == NUMBER.encode()
    assert vault.encrypt(NUMBER.encode(), kyc_record_id=record) != blob  # fresh nonce


def test_tampering_fails(vault: Vault) -> None:
    record = uuid4()
    blob = bytearray(vault.encrypt(NUMBER.encode(), kyc_record_id=record))
    blob[NONCE_BYTES] ^= 0x01
    with pytest.raises(InvalidTag):
        vault.decrypt(bytes(blob), kyc_record_id=record)


def test_blob_bound_to_its_record(vault: Vault) -> None:
    blob = vault.encrypt(NUMBER.encode(), kyc_record_id=uuid4())
    with pytest.raises(InvalidTag):
        vault.decrypt(blob, kyc_record_id=uuid4())


def test_hmac_is_32_raw_bytes_and_deterministic(vault: Vault) -> None:
    mac = vault.national_id_hmac(NUMBER)
    assert len(mac) == 32
    assert mac == vault.national_id_hmac(NUMBER)
    assert mac != vault.national_id_hmac("29001011234568")
    assert mac != Vault(os.urandom(32), os.urandom(32)).national_id_hmac(NUMBER)
    with pytest.raises(ValueError, match="ASCII"):
        vault.national_id_hmac("".join(chr(0x0660 + int(d)) for d in NUMBER))


def test_keys_from_secret_files(tmp_path: Path) -> None:
    for name in ("aes_key", "hmac_key"):
        (tmp_path / name).write_text(base64.b64encode(os.urandom(32)).decode() + "\n")
    vault = Vault.from_settings(BaseServiceSettings(secrets_dir=tmp_path))
    assert "keys hidden" in repr(vault)


@pytest.mark.parametrize(
    ("content", "message"),
    [(None, "missing"), ("not base64!", "base64"), (base64.b64encode(b"short").decode(), "32")],
)
def test_bad_key_files_name_the_file_only(
    tmp_path: Path, content: str | None, message: str
) -> None:
    (tmp_path / "hmac_key").write_text(base64.b64encode(os.urandom(32)).decode())
    if content is not None:
        (tmp_path / "aes_key").write_text(content)
    with pytest.raises(VaultKeyError, match=message) as info:
        Vault.from_settings(BaseServiceSettings(secrets_dir=tmp_path))
    assert "aes_key" in str(info.value)
    if content:
        assert content not in str(info.value)
