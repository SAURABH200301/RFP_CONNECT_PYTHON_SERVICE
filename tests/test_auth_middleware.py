import asyncio

from fastapi.responses import Response
from starlette.requests import Request

from app import main
from app.core.config import settings


def _request(
    path: str,
    headers: tuple[tuple[bytes, bytes], ...] = (),
    method: str = "GET",
) -> Request:
    return Request(
        {
            "type": "http",
            "method": method,
            "path": path,
            "headers": list(headers),
            "query_string": b"",
            "server": ("test", 80),
            "client": ("test", 1234),
            "scheme": "http",
        }
    )


def test_service_token_middleware_rejects_missing_token(monkeypatch):
    monkeypatch.setattr(settings, "service_token", "expected-token")
    next_called = False

    async def call_next(request):
        nonlocal next_called
        next_called = True
        return Response(status_code=200)

    response = asyncio.run(main.service_token_middleware(_request("/v1/query"), call_next))

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert not next_called


def test_service_token_middleware_accepts_bearer_token(monkeypatch):
    monkeypatch.setattr(settings, "service_token", "expected-token")

    async def call_next(request):
        return Response(status_code=200)

    response = asyncio.run(
        main.service_token_middleware(
            _request(
                "/v1/query",
                headers=((b"authorization", b"Bearer expected-token"),),
            ),
            call_next,
        )
    )

    assert response.status_code == 200


def test_service_token_middleware_allows_health_and_preflight():
    async def call_next(request):
        return Response(status_code=204)

    health_response = asyncio.run(main.service_token_middleware(_request("/health"), call_next))
    options_response = asyncio.run(
        main.service_token_middleware(_request("/v1/query", method="OPTIONS"), call_next)
    )

    assert health_response.status_code == 204
    assert options_response.status_code == 204
