import logging
import asyncio
import re
import time
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import List, Optional
from urllib.parse import quote_plus

import httpx

from app.config import get_settings
from app.db.models import Paper

logger = logging.getLogger(__name__)
_RATE_LIMIT_LOCK = asyncio.Lock()
_LAST_REQUEST_AT = 0.0


@dataclass
class SemanticScholarAuthor:
    name: str
    author_id: str
    citation_count: Optional[int]
    h_index: Optional[int]


@dataclass
class SemanticScholarPaper:
    title: str
    year: Optional[int]
    authors: List[SemanticScholarAuthor]


def _normalize_text(text: str) -> str:
    lowered = text.lower().strip()
    lowered = re.sub(r"[^a-z0-9\s]", " ", lowered)
    lowered = re.sub(r"\s+", " ", lowered).strip()
    return lowered


def title_similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, _normalize_text(left), _normalize_text(right)).ratio()


def normalize_person_name(name: str) -> str:
    lowered = name.lower().strip()
    lowered = re.sub(r"[^a-z0-9\s]", " ", lowered)
    parts = [part for part in lowered.split() if part]
    return " ".join(parts)


def _name_variants(name: str) -> set[str]:
    normalized = normalize_person_name(name)
    if not normalized:
        return set()
    parts = normalized.split()
    variants = {normalized}
    if len(parts) >= 2:
        variants.add(f"{parts[0][0]} {' '.join(parts[1:])}")
        variants.add(f"{parts[0]} {parts[-1][0]}")
        variants.add(f"{parts[0][0]} {parts[-1]}")
    return variants


def author_name_matches(left: str, right: str) -> bool:
    left_variants = _name_variants(left)
    right_variants = _name_variants(right)
    return bool(left_variants.intersection(right_variants))


async def fetch_semantic_scholar_paper(paper: Paper) -> Optional[SemanticScholarPaper]:
    settings = get_settings()
    headers = {}
    if settings.semantic_scholar_api_key:
        headers["x-api-key"] = settings.semantic_scholar_api_key

    fields = "title,year,authors.name,authors.authorId,authors.citationCount,authors.hIndex"
    async with httpx.AsyncClient(timeout=20.0, headers=headers) as client:
        if paper.doi:
            doi = paper.doi
            if doi.startswith("https://doi.org/"):
                doi = doi.removeprefix("https://doi.org/")
            url = f"https://api.semanticscholar.org/graph/v1/paper/DOI:{quote_plus(doi)}?fields={fields}"
            try:
                response = await _request_with_retries(client, url)
                response.raise_for_status()
                return _parse_semantic_scholar_paper(response.json())
            except Exception as exc:
                logger.warning("Semantic Scholar DOI lookup failed for paper %s: %s", paper.id, exc)

        search_url = (
            "https://api.semanticscholar.org/graph/v1/paper/search"
            f"?query={quote_plus(paper.title)}&limit=5&fields={fields}"
        )
        response = await _request_with_retries(client, search_url)
        response.raise_for_status()
        payload = response.json()
        for item in payload.get("data", []):
            similarity = title_similarity(item.get("title", ""), paper.title)
            year = item.get("year")
            if similarity >= 0.95 and (not paper.year or not year or abs(int(year) - int(paper.year)) <= 1):
                return _parse_semantic_scholar_paper(item)
    return None


async def _request_with_retries(client: httpx.AsyncClient, url: str) -> httpx.Response:
    settings = get_settings()
    attempts = settings.semantic_scholar_retry_count + 1
    last_error: Optional[Exception] = None
    for attempt in range(attempts):
        try:
            await _wait_for_rate_limit(settings.semantic_scholar_request_interval_seconds)
            response = await client.get(url)
            if response.status_code in {429, 500, 502, 503, 504}:
                raise httpx.HTTPStatusError(
                    f"HTTP {response.status_code}",
                    request=response.request,
                    response=response,
                )
            return response
        except Exception as exc:
            last_error = exc
            if attempt >= attempts - 1 or not _is_retryable_semantic_scholar_error(exc):
                raise
            backoff = settings.semantic_scholar_backoff_base_seconds * (2**attempt)
            await asyncio.sleep(backoff)
    if last_error:
        raise last_error
    raise RuntimeError("Semantic Scholar request failed without an exception")


async def _wait_for_rate_limit(interval_seconds: float) -> None:
    global _LAST_REQUEST_AT
    async with _RATE_LIMIT_LOCK:
        now = time.monotonic()
        wait_seconds = interval_seconds - (now - _LAST_REQUEST_AT)
        if wait_seconds > 0:
            await asyncio.sleep(wait_seconds)
        _LAST_REQUEST_AT = time.monotonic()


def _is_retryable_semantic_scholar_error(exc: Exception) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError, httpx.RemoteProtocolError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in {429, 500, 502, 503, 504}
    return False


def _parse_semantic_scholar_paper(payload: dict) -> SemanticScholarPaper:
    authors = []
    for author in payload.get("authors", []) or []:
        authors.append(
            SemanticScholarAuthor(
                name=author.get("name", ""),
                author_id=str(author.get("authorId", "")),
                citation_count=author.get("citationCount"),
                h_index=author.get("hIndex"),
            )
        )
    return SemanticScholarPaper(
        title=payload.get("title", ""),
        year=payload.get("year"),
        authors=authors,
    )
