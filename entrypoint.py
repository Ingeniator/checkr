"""Main application entrypoint.

Configures logging, creates FastAPI app, and starts the server.
"""

from core.app import create_app
from core.config import settings
from core.logging_config import setup_logging

# Configure logging (once, at startup)
setup_logging()

import structlog
logger = structlog.get_logger(__name__)

# Create FastAPI application
app = create_app()

if __name__ == "__main__":
    import uvicorn

    logger.info("server_starting", **{"server.address": settings.host, "server.port": settings.port})
    uvicorn.run(
        "entrypoint:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level="debug" if settings.debug else "info",
        log_config=None,  # keep the logwarden logging setup for uvicorn's loggers
    )
