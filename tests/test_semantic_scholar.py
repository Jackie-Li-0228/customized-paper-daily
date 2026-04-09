import asyncio
from unittest.mock import AsyncMock

import httpx

from app.services.semantic_scholar import _is_retryable_semantic_scholar_error, _request_with_retries


def test_semantic_scholar_retryable_errors_include_429_and_timeout():
    request = httpx.Request("GET", "https://api.semanticscholar.org/test")
    response = httpx.Response(429, request=request)
    http_error = httpx.HTTPStatusError("too many requests", request=request, response=response)
    timeout_error = httpx.ReadTimeout("timed out", request=request)
    assert _is_retryable_semantic_scholar_error(http_error) is True
    assert _is_retryable_semantic_scholar_error(timeout_error) is True


def test_request_with_retries_eventually_returns_response(monkeypatch):
    request = httpx.Request("GET", "https://api.semanticscholar.org/test")
    rate_limit_response = httpx.Response(429, request=request)
    ok_response = httpx.Response(200, request=request, json={"data": []})

    client = type("Client", (), {})()
    client.get = AsyncMock(side_effect=[rate_limit_response, ok_response])

    monkeypatch.setattr(
        "app.services.semantic_scholar.get_settings",
        lambda: type(
            "S",
            (),
            {
                "semantic_scholar_retry_count": 1,
                "semantic_scholar_request_interval_seconds": 0,
                "semantic_scholar_backoff_base_seconds": 0,
            },
        )(),
    )

    response = asyncio.run(_request_with_retries(client, "https://api.semanticscholar.org/test"))
    assert response.status_code == 200
