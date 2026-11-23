import structlog
import logging
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
import time

logger = structlog.get_logger()

class LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        """Middleware to log detailed request and response information"""
        # Bind request_id to structlog context so every log line includes it
        request_id = request.headers.get("x-request-id", "")
        structlog.contextvars.clear_contextvars()
        if request_id:
            structlog.contextvars.bind_contextvars(request_id=request_id)

        start_time = time.time()
        is_debug = logging.getLogger().isEnabledFor(logging.DEBUG)

        # Request details (debug only). Never the headers: they carry credentials.
        log_data = {"http.request.method": request.method, "url.path": request.url.path}
        if request.url.query:
            log_data["url.query"] = request.url.query

        if is_debug:
            body = await request.body()
            if body:
                log_data["request_body"] = body.decode("utf-8", errors="replace")

        logger.debug("request_received", **log_data)

        # Process the request
        response = await call_next(request)

        duration_ms = round((time.time() - start_time) * 1000, 2)
        logger.debug(
            "response_sent",
            duration_ms=duration_ms,
            **{"http.response.status_code": response.status_code},
        )

        return response
