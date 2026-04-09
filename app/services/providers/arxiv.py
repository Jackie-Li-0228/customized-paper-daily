import asyncio
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from http import HTTPStatus
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote_plus

import httpx

from app.config import get_settings
from app.models.schemas import PaperCandidate


@dataclass
class _CacheEntry:
    expires_at: float
    papers: List[PaperCandidate]


class ArxivProvider:
    name = "arxiv"

    def __init__(self) -> None:
        self._cache: Dict[Tuple[str, int], _CacheEntry] = {}
        self._rate_limit_lock = asyncio.Lock()
        self._last_request_at = 0.0

    async def search(self, query: str, limit: int = 10) -> List[PaperCandidate]:
        settings = get_settings()
        normalized_query = _build_arxiv_query(query)
        cache_key = (normalized_query, limit)
        cached = self._cache.get(cache_key)
        now = time.monotonic()
        if cached and cached.expires_at > now:
            return cached.papers

        encoded_query = quote_plus(normalized_query)
        url = (
            "https://export.arxiv.org/api/query"
            f"?search_query={encoded_query}&start=0&max_results={limit}&sortBy=submittedDate&sortOrder=descending"
        )
        papers = await self._fetch_with_retries(url)
        self._cache[cache_key] = _CacheEntry(
            expires_at=now + settings.arxiv_cache_ttl_seconds,
            papers=papers,
        )
        return papers

    async def _fetch_with_retries(self, url: str) -> List[PaperCandidate]:
        settings = get_settings()
        last_error: Optional[Exception] = None
        attempts = settings.arxiv_retry_count + 1
        for attempt in range(attempts):
            try:
                await self._wait_for_rate_limit(settings.arxiv_request_interval_seconds)
                async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
                    response = await client.get(url)
                    response.raise_for_status()
                return _parse_arxiv_feed(response.text)
            except Exception as exc:
                last_error = exc
                if attempt >= attempts - 1 or not _is_retryable_arxiv_error(exc):
                    raise
                backoff = settings.arxiv_backoff_base_seconds * (2**attempt)
                await asyncio.sleep(backoff)
        if last_error:
            raise last_error
        return []

    async def _wait_for_rate_limit(self, interval_seconds: float) -> None:
        async with self._rate_limit_lock:
            now = time.monotonic()
            wait_seconds = interval_seconds - (now - self._last_request_at)
            if wait_seconds > 0:
                await asyncio.sleep(wait_seconds)
            self._last_request_at = time.monotonic()


def _parse_arxiv_feed(feed_text: str) -> List[PaperCandidate]:
    root = ET.fromstring(feed_text)
    namespace = {"atom": "http://www.w3.org/2005/Atom"}
    papers = []
    for entry in root.findall("atom:entry", namespace):
        authors = [
            author.findtext("atom:name", default="", namespaces=namespace)
            for author in entry.findall("atom:author", namespace)
        ]
        published = entry.findtext("atom:published", default="", namespaces=namespace)
        papers.append(
            PaperCandidate(
                title=entry.findtext("atom:title", default="", namespaces=namespace).strip(),
                abstract=entry.findtext("atom:summary", default="", namespaces=namespace).strip(),
                authors=[author for author in authors if author],
                year=int(published[:4]) if published[:4].isdigit() else None,
                publication_date=published[:10] if len(published) >= 10 else None,
                source="arxiv",
                source_id=entry.findtext("atom:id", default="", namespaces=namespace).rsplit("/", 1)[-1],
                doi=None,
                url=entry.findtext("atom:id", default="", namespaces=namespace),
            )
        )
    return papers


async def fetch_arxiv_paper_by_id(source_id: str) -> Optional[PaperCandidate]:
    normalized = source_id.strip()
    if not normalized:
        return None
    url = f"https://export.arxiv.org/api/query?id_list={quote_plus(normalized)}&max_results=1"
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        response = await client.get(url)
        response.raise_for_status()
    papers = _parse_arxiv_feed(response.text)
    return papers[0] if papers else None


def _build_arxiv_query(query: str) -> str:
    tokens = _content_tokens(query)
    if not tokens:
        return "all:machine learning"

    category_clause = _category_clause_for_query(query)
    concept_clauses = _concept_clauses(query)
    token_clauses = [f"(ti:{token} OR abs:{token})" for token in tokens[:2]]
    clauses = []
    for clause in concept_clauses + token_clauses:
        if clause not in clauses:
            clauses.append(clause)
    if not clauses:
        clauses.append(f'(ti:"{" ".join(tokens[:3])}" OR abs:"{" ".join(tokens[:3])}")')
    return " AND ".join(clauses[:3] + [category_clause])


def _category_clause_for_query(query: str) -> str:
    lowered = query.lower()
    categories = {"cs.AI", "cs.LG"}
    if any(token in lowered for token in ["language model", "llm", "reasoning", "prompt", "agent", "retrieval"]):
        categories.add("cs.CL")
    if any(
        token in lowered
        for token in [
            "robot",
            "robotic",
            "gripper",
            "camera",
            "view",
            "video",
            "vision",
            "manipulation",
            "synthesis",
            "inpainting",
        ]
    ):
        categories.update({"cs.CV", "cs.RO"})
    return "(" + " OR ".join(f"cat:{category}" for category in sorted(categories)) + ")"


def _content_tokens(query: str) -> List[str]:
    stopwords = {
        "for",
        "the",
        "and",
        "with",
        "from",
        "into",
        "using",
        "based",
        "long",
        "multi",
    }
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9+-]*", query.lower())
    deduped = []
    seen = set()
    for token in tokens:
        if token in stopwords or len(token) < 3:
            continue
        if token in seen:
            continue
        seen.add(token)
        deduped.append(token)
    return deduped


def _concept_clauses(query: str) -> List[str]:
    lowered = query.lower()
    concepts = []
    phrase_map = {
        "novel view": '"novel view"',
        "view synthesis": '"view synthesis"',
        "video inpainting": '"video inpainting"',
        "video generation": '"video generation"',
        "camera view": '"camera view"',
        "camera viewpoint": '"camera viewpoint"',
        "robot manipulation": '"robot manipulation"',
        "gripper camera": '"gripper camera"',
        "egocentric robot": '"egocentric robot"',
    }
    for needle, phrase in phrase_map.items():
        if needle in lowered:
            concepts.append(f"(ti:{phrase} OR abs:{phrase})")
    return concepts


def _is_retryable_arxiv_error(exc: Exception) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError, httpx.RemoteProtocolError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in {429, 500, 502, 503, 504}
    return False


def format_arxiv_error(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        try:
            phrase = HTTPStatus(status).phrase
        except ValueError:
            phrase = "HTTP error"
        return f"{status} {phrase}"
    if isinstance(exc, httpx.TimeoutException):
        return "request timed out"
    if isinstance(exc, httpx.ConnectError):
        return "connection failed"
    return str(exc)
