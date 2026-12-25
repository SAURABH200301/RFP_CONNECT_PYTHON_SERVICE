import asyncio
import logging

from starlette.requests import Request
from starlette.responses import Response

from app.core.logging_config import log_http_request


def _request(path: str = "/v1/health") -> Request:
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": path,
            "headers": [(b"x-request-id", b"test-request-id")],
        }
    )


def test_request_logging_adds_request_id():
    async def call_next(request):
        return Response(status_code=200)

    response = asyncio.run(log_http_request(_request(), call_next))

    assert response.headers["X-Request-ID"] == "test-request-id"


def test_request_logging_warns_for_client_errors(caplog):
    async def call_next(request):
        return Response(status_code=404)

    with caplog.at_level(logging.WARNING, logger="app.request"):
        asyncio.run(log_http_request(_request("/v1/documents/missing"), call_next))

    assert "status=404" in caplog.text


def test_request_logging_logs_unhandled_errors(caplog):
    async def call_next(request):
        raise RuntimeError("boom")

    with caplog.at_level(logging.ERROR, logger="app.request"):
        try:
            asyncio.run(log_http_request(_request("/v1/query"), call_next))
        except RuntimeError:
            pass

    assert "Request failed" in caplog.text
