import httpx

from app.services.providers.arxiv import format_arxiv_error


def test_format_arxiv_error_summarizes_http_status():
    request = httpx.Request("GET", "https://export.arxiv.org/api/query")
    response = httpx.Response(502, request=request)
    error = httpx.HTTPStatusError("bad gateway", request=request, response=response)
    assert format_arxiv_error(error) == "502 Bad Gateway"
