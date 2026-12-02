"""CityPulse Civic service. Civic Workflow Service: defect intake, repair workflow, feedback, admin
and analytics.

Layers (SAD §3.3, CLAUDE.md §4.1; enforced by ``backend/.importlinter``): ``main`` (composition
root) → ``api`` | ``adapters`` → ``domain``.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("citypulse-civic")
except PackageNotFoundError:  # pragma: no cover - only when running from a bare checkout
    __version__ = "0.0.0"

SERVICE_NAME = "civic"

__all__ = ["SERVICE_NAME", "__version__"]
