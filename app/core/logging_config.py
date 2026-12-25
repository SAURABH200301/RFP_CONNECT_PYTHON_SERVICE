import logging
import os
import time
import uuid

from starlette.requests import Request
from starlette.responses import Response


def configure_logging() -> None:
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)

    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=level,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )

    logging.getLogger().setLevel(level)


async def log_http_request(request: Request, call_next) -> Response:
    logger = logging.getLogger("app.request")
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    started_at = time.perf_counter()

    logger.info(
        "Request started method=%s path=%s request_id=%s",
        request.method,
        request.url.path,
        request_id,
    )

    try:
        response = await call_next(request)
    except Exception:
        duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
        logger.exception(
            "Request failed method=%s path=%s request_id=%s duration_ms=%.2f",
            request.method,
            request.url.path,
            request_id,
            duration_ms,
        )
        raise

    duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
    message = (
        "Request completed method=%s path=%s status=%d "
        "duration_ms=%.2f request_id=%s"
    )
    values = (
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
        request_id,
    )

    if response.status_code >= 500:
        logger.error(message, *values)
    elif response.status_code >= 400:
        logger.warning(message, *values)
    else:
        logger.info(message, *values)

    response.headers["X-Request-ID"] = request_id
    return response
