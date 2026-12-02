"""CityPulse background worker: Redis Streams consumers and timers (SAD §3.2, §3.6).

Each consumer module is owned by one service and imports only that service's ``domain`` and
``adapters`` packages, ``citypulse_common`` and ``worker.runtime`` (import-linter contract 5):

* ``worker.civic``     — ``civic.intake`` consumer, analytics refresh timer
* ``worker.identity``  — ``kyc.verify`` consumer (Crypto Vault), OTP/notification sending
* ``worker.emergency`` — ``emergency.archive`` consumer, 90-day purge timer
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("citypulse-worker")
except PackageNotFoundError:  # pragma: no cover - only when running from a bare checkout
    __version__ = "0.0.0"

__all__ = ["__version__"]
