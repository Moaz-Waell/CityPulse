"""CityPulse Emergency service. Emergency Realtime Service: SOS intake, live tracking, dispatcher
lifecycle and calls.

Layers (SAD §3.3, CLAUDE.md §4.1; enforced by ``backend/.importlinter``): ``main`` (composition
root) → ``api`` | ``adapters`` → ``domain``.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("citypulse-emergency")
except PackageNotFoundError:  # pragma: no cover - only when running from a bare checkout
    __version__ = "0.0.0"

SERVICE_NAME = "emergency"

__all__ = ["SERVICE_NAME", "__version__"]
