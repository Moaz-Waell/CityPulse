"""CityPulse Identity service. Identity & e-KYC Service: onboarding, OTP, e-KYC, sessions (JWT
RS256) and profiles.

Layers (SAD §3.3, CLAUDE.md §4.1; enforced by ``backend/.importlinter``): ``main`` (composition
root) → ``api`` | ``adapters`` → ``domain``.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("citypulse-identity")
except PackageNotFoundError:  # pragma: no cover - only when running from a bare checkout
    __version__ = "0.0.0"

SERVICE_NAME = "identity"

__all__ = ["SERVICE_NAME", "__version__"]
