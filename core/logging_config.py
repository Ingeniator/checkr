import os

import structlog
from logwarden.logging import DEFAULT_SILENCE_PATHS, ENVIRONMENTS, configure

from core.config import settings

_configured = False

SERVICE_NAME = "checkr"
SILENCED_PATHS = frozenset(DEFAULT_SILENCE_PATHS)


def _environment() -> str:
    """DEPLOYMENT_ENVIRONMENT if it is a logwarden environment name, else "development"."""
    env = os.environ.get("DEPLOYMENT_ENVIRONMENT", "").strip().lower()
    return env if env in ENVIRONMENTS else "development"


def setup_logging():
    """Configure structlog + stdlib logging via logwarden (standard-compliant JSON lines).

    Safe to call multiple times. Service name/version/environment come from OTEL_SERVICE_NAME,
    SERVICE_VERSION and DEPLOYMENT_ENVIRONMENT when set; otherwise "checkr", settings.version
    and "development".
    """
    global _configured
    if _configured:
        return structlog.get_logger()

    logger = configure(
        service_name=os.environ.get("OTEL_SERVICE_NAME") or SERVICE_NAME,
        service_version=os.environ.get("SERVICE_VERSION") or settings.version,
        environment=_environment(),
        level=settings.log_level,
        silence_paths=SILENCED_PATHS if settings.silence_probes else (),
    )
    _configured = True
    return logger
