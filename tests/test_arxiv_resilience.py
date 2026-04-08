import httpx

from app.models.schemas import PaperCandidate
from app.services.providers.arxiv import ArxivProvider, _is_retryable_arxiv_error
from app.services.recommendations import _queries_for_provider


def test_queries_for_provider_respects_arxiv_budget(monkeypatch):
    monkeypatch.setattr("app.services.recommendations.get_settings", lambda: type("S", (), {"arxiv_query_budget": 2})())
    queries = ["q1", "q2", "q3", "q4"]
    assert len(_queries_for_provider("arxiv", queries)) == 2
    assert _queries_for_provider("openalex", queries) == queries


def test_queries_for_provider_prioritizes_short_english_robotics_queries(monkeypatch):
    monkeypatch.setattr("app.services.recommendations.get_settings", lambda: type("S", (), {"arxiv_query_budget": 2})())
    queries = [
        "希望生成机器人夹爪视角的视频",
        "robot camera viewpoint",
        "robot manipulation view synthesis",
        "pipeline depth camera extrinsics finetuning",
    ]
    chosen = _queries_for_provider("arxiv", queries)
    assert "robot camera viewpoint" in chosen
    assert "robot manipulation view synthesis" in chosen


def test_arxiv_provider_uses_cache(monkeypatch):
    provider = ArxivProvider()
    calls = {"count": 0}

    async def fake_fetch(url):
        calls["count"] += 1
        return [
            PaperCandidate(
                title="Paper",
                abstract="",
                authors=["Alice"],
                year=2025,
                source="arxiv",
                source_id="2501.00001",
                doi=None,
                url="https://arxiv.org/abs/2501.00001",
            )
        ]

    monkeypatch.setattr(provider, "_fetch_with_retries", fake_fetch)
    monkeypatch.setattr(
        "app.services.providers.arxiv.get_settings",
        lambda: type("S", (), {"arxiv_cache_ttl_seconds": 1800})(),
    )

    import asyncio

    asyncio.run(provider.search("robot view generation", limit=3))
    asyncio.run(provider.search("robot view generation", limit=3))
    assert calls["count"] == 1


def test_retryable_arxiv_errors_include_429_and_timeout():
    request = httpx.Request("GET", "https://export.arxiv.org/api/query")
    response = httpx.Response(429, request=request)
    http_error = httpx.HTTPStatusError("too many requests", request=request, response=response)
    timeout_error = httpx.ReadTimeout("timed out", request=request)
    assert _is_retryable_arxiv_error(http_error) is True
    assert _is_retryable_arxiv_error(timeout_error) is True
