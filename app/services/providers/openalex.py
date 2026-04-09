from typing import List
from urllib.parse import quote_plus

import httpx

from app.config import get_settings
from app.models.schemas import PaperCandidate


class OpenAlexProvider:
    name = "openalex"

    async def search(self, query: str, limit: int = 10) -> List[PaperCandidate]:
        settings = get_settings()
        params = {
            "search": query,
            "per-page": str(limit),
            "sort": "publication_date:desc",
            "mailto": settings.openalex_email,
        }
        query_string = "&".join(f"{key}={quote_plus(value)}" for key, value in params.items() if value)
        url = f"https://api.openalex.org/works?{query_string}"
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(url)
            response.raise_for_status()
        payload = response.json()
        papers = []
        for item in payload.get("results", []):
            authors = [
                authorship.get("author", {}).get("display_name", "")
                for authorship in item.get("authorships", [])
                if authorship.get("author", {}).get("display_name")
            ]
            title = (item.get("title") or "").strip()
            source_id = (item.get("id") or "").rsplit("/", 1)[-1]
            primary_location = item.get("primary_location") or {}
            url = primary_location.get("landing_page_url") or item.get("id") or ""
            source = primary_location.get("source") or {}
            source_type = (source.get("type") or "").strip()
            venue_name = (source.get("display_name") or "").strip() or None
            publisher = (
                source.get("host_organization_name")
                or source.get("display_name")
                or ""
            ).strip() or None
            if source_type == "repository":
                venue_name = None
                publisher = None
            if not title or not source_id:
                continue
            papers.append(
                PaperCandidate(
                    title=title,
                    abstract="",
                    authors=authors,
                    year=item.get("publication_year"),
                    publication_date=item.get("publication_date"),
                    source=self.name,
                    source_id=source_id,
                    doi=item.get("doi"),
                    url=url,
                    venue_name=venue_name,
                    venue_type=source_type or None,
                    publisher=publisher,
                    venue_metadata_source="openalex",
                )
            )
        return papers
