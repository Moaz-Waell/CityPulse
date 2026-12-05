"""RS256 Token Issuer: claims, kid, JWKS with the previous key, key files (task P1-03 R2)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey

from citypulse_common.auth import StaticKeySource, jwk_thumbprint, verify_access_token
from citypulse_common.settings import MissingSecretError
from identity.adapters.token_signer import KeyConfigError, RsaTokenSigner
from identity.config import Settings
from identity.domain.users import KycStatus, Role, User

USER = User(
    id=uuid4(),
    phone_number="+201000000009",
    full_name="Sara Citizen",
    password_hash="x",
    role=Role.CITIZEN,
    kyc_status=KycStatus.VERIFIED,
    is_active=True,
)


def private_pem(key: RSAPrivateKey) -> str:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


def public_pem(key: RSAPrivateKey) -> str:
    return (
        key.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )


def test_access_token_claims_and_header(rsa_key: RSAPrivateKey) -> None:
    signer = RsaTokenSigner(rsa_key)
    now = datetime.now(UTC).replace(microsecond=0)
    token = signer.issue_access_token(USER, now)

    header = jwt.get_unverified_header(token)
    assert header == {"alg": "RS256", "kid": signer.kid, "typ": "JWT"}
    claims = jwt.decode(token, rsa_key.public_key(), algorithms=["RS256"], audience="citypulse")
    assert claims["sub"] == str(USER.id)
    assert (claims["role"], claims["kyc_status"], claims["phone"]) == (
        "CITIZEN",
        "VERIFIED",
        "+201000000009",
    )
    assert (claims["iss"], claims["aud"]) == ("citypulse-identity", "citypulse")
    assert claims["exp"] - claims["iat"] == 900 == signer.access_token_ttl_seconds
    assert len(claims["jti"]) == 32


def test_jwks_shape_and_kid_matches_token_header(rsa_key: RSAPrivateKey) -> None:
    signer = RsaTokenSigner(rsa_key)
    (jwk,) = signer.public_jwks()
    assert set(jwk) == {"kty", "n", "e", "kid", "alg", "use"}
    assert jwk["kid"] == jwk_thumbprint(jwk) == signer.kid
    token = signer.issue_access_token(USER, datetime.now(UTC))
    assert jwt.get_unverified_header(token)["kid"] == jwk["kid"]


async def test_previous_key_is_published_and_still_verifies(
    rsa_key: RSAPrivateKey, previous_key: RSAPrivateKey
) -> None:
    old_signer = RsaTokenSigner(previous_key)
    old_token = old_signer.issue_access_token(USER, datetime.now(UTC))

    signer = RsaTokenSigner(rsa_key, previous_public_keys=[previous_key.public_key()])
    kids = [k["kid"] for k in signer.public_jwks()]
    assert kids == [signer.kid, old_signer.kid]

    keys = StaticKeySource(signer.public_keys)
    assert (await verify_access_token(old_token, keys)).sub == USER.id
    new_token = signer.issue_access_token(USER, datetime.now(UTC))
    assert (await verify_access_token(new_token, keys)).sub == USER.id


def test_previous_key_equal_to_current_is_not_duplicated(rsa_key: RSAPrivateKey) -> None:
    signer = RsaTokenSigner(rsa_key, previous_public_keys=[rsa_key.public_key()])
    assert len(signer.public_jwks()) == 1


def _settings(secrets_dir: Path, **extra: str) -> Settings:
    return Settings(secrets_dir=secrets_dir, **extra)  # type: ignore[arg-type]


def test_from_settings_reads_secret_files(
    tmp_path: Path, rsa_key: RSAPrivateKey, previous_key: RSAPrivateKey
) -> None:
    (tmp_path / "jwt_private").write_text(private_pem(rsa_key))
    (tmp_path / "jwt_public").write_text(public_pem(rsa_key))
    signer = RsaTokenSigner.from_settings(_settings(tmp_path))
    assert len(signer.public_jwks()) == 1

    (tmp_path / "jwt_public_previous").write_text(public_pem(previous_key))
    rotated = RsaTokenSigner.from_settings(
        _settings(tmp_path, jwt_public_previous_secret="jwt_public_previous")
    )
    assert [k["kid"] for k in rotated.public_jwks()] == [
        signer.kid,
        RsaTokenSigner(previous_key).kid,
    ]


def test_from_settings_errors_name_files_not_keys(
    tmp_path: Path, rsa_key: RSAPrivateKey, previous_key: RSAPrivateKey
) -> None:
    with pytest.raises(MissingSecretError, match="jwt_private"):
        RsaTokenSigner.from_settings(_settings(tmp_path))

    (tmp_path / "jwt_private").write_text(private_pem(rsa_key))
    (tmp_path / "jwt_public").write_text(public_pem(previous_key))  # mismatched pair
    with pytest.raises(KeyConfigError, match="does not match") as info:
        RsaTokenSigner.from_settings(_settings(tmp_path))
    assert "BEGIN" not in str(info.value)

    (tmp_path / "jwt_public").write_text(public_pem(rsa_key))
    with pytest.raises(MissingSecretError, match="jwt_public_previous"):
        RsaTokenSigner.from_settings(
            _settings(tmp_path, jwt_public_previous_secret="jwt_public_previous")
        )
