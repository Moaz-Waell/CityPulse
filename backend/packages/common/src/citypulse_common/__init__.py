"""CityPulse shared kernel (``citypulse_common``).

Cross-cutting plumbing used by every service and the worker: RFC 9457 problem details,
settings (env + ``/run/secrets``), PII-safe JSON logging, trace ids and the ``/healthz`` router.

Rules (CLAUDE.md §4.2 contract 6): this package imports no service package
(``identity``, ``civic``, ``emergency``, ``worker``) and holds **no business rules**.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("citypulse-common")
except PackageNotFoundError:  # pragma: no cover - only when running from a bare checkout
    __version__ = "0.0.0"

__all__ = ["__version__"]
