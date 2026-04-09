from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import re
from typing import Optional
from urllib.parse import quote_plus

import httpx
from sqlalchemy.orm import Session

from app.db.models import Paper
from app.services.providers.arxiv import fetch_arxiv_paper_by_id

logger = logging.getLogger(__name__)


@dataclass
class VenueMetadata:
    venue_name: str = ""
    venue_type: str = ""
    publisher: str = ""
    presentation_type: str = ""
    publication_date: str = ""
    ccf_rank: str = ""
    ccf_category: str = ""
    venue_metadata_source: str = ""


CCF_CATALOG = {
    "neurips": ("A", "AI"),
    "nips": ("A", "AI"),
    "conference on neural information processing systems": ("A", "AI"),
    "icml": ("A", "AI"),
    "international conference on machine learning": ("A", "AI"),
    "iclr": ("A", "AI"),
    "international conference on learning representations": ("A", "AI"),
    "aaai": ("A", "AI"),
    "aaai conference on artificial intelligence": ("A", "AI"),
    "ijcai": ("A", "AI"),
    "international joint conference on artificial intelligence": ("A", "AI"),
    "cvpr": ("A", "Computer Vision"),
    "conference on computer vision and pattern recognition": ("A", "Computer Vision"),
    "iccv": ("A", "Computer Vision"),
    "international conference on computer vision": ("A", "Computer Vision"),
    "eccv": ("B", "Computer Vision"),
    "european conference on computer vision": ("B", "Computer Vision"),
    "acm mm": ("A", "Multimedia"),
    "mm": ("A", "Multimedia"),
    "acm international conference on multimedia": ("A", "Multimedia"),
    "siggraph": ("A", "Graphics"),
    "siggraph asia": ("A", "Graphics"),
    "icra": ("B", "Robotics"),
    "international conference on robotics and automation": ("B", "Robotics"),
    "iros": ("C", "Robotics"),
    "international conference on intelligent robots and systems": ("C", "Robotics"),
    "rss": ("B", "Robotics"),
    "robotics science and systems": ("B", "Robotics"),
    "corl": ("C", "Robotics"),
    "conference on robot learning": ("C", "Robotics"),
    "tpami": ("A", "Computer Vision"),
    "ijcv": ("A", "Computer Vision"),
    "ijrr": ("A", "Robotics"),
    "tro": ("A", "Robotics"),
    "ral": ("B", "Robotics"),
    "tmlr": ("C", "AI"),
    "jmlr": ("A", "AI"),
    "tmlr": ("C", "AI"),
    "transactions on pattern analysis and machine intelligence": ("A", "Computer Vision"),
    "international journal of computer vision": ("A", "Computer Vision"),
    "international journal of robotics research": ("A", "Robotics"),
    "ieee transactions on robotics": ("A", "Robotics"),
    "ieee robotics and automation letters": ("B", "Robotics"),
    "journal of machine learning research": ("A", "AI"),
}


PRESENTATION_KEYWORDS = {
    "spotlight": "spotlight",
    "oral": "oral",
    "highlight": "highlight",
    "poster": "poster",
}


def _normalize_venue_name(name: str) -> str:
    lowered = name.lower().strip()
    lowered = re.sub(r"[^a-z0-9+\s]", " ", lowered)
    lowered = re.sub(r"\s+", " ", lowered).strip()
    return lowered


def infer_ccf_from_venue_name(venue_name: str) -> tuple[str, str]:
    normalized = _normalize_venue_name(venue_name)
    if not normalized:
        return "", ""
    for key, value in CCF_CATALOG.items():
        if key == normalized or key in normalized or normalized in key:
            return value
    return "", ""


def infer_presentation_type(text: str) -> str:
    lowered = text.lower()
    for keyword, label in PRESENTATION_KEYWORDS.items():
        if keyword in lowered:
            return label
    return ""


def _parse_openalex_work(item: dict) -> VenueMetadata:
    primary_location = item.get("primary_location") or {}
    source = primary_location.get("source") or {}
    venue_type = (source.get("type") or "").strip()
    venue_name = (source.get("display_name") or "").strip()
    if venue_type == "repository":
        venue_name = ""
    publisher = (source.get("host_organization_name") or source.get("display_name") or "").strip()
    if venue_type == "repository":
        publisher = ""
    ccf_rank, ccf_category = infer_ccf_from_venue_name(venue_name)
    return VenueMetadata(
        venue_name=venue_name,
        venue_type=venue_type,
        publisher=publisher,
        publication_date=(item.get("publication_date") or "").strip(),
        ccf_rank=ccf_rank,
        ccf_category=ccf_category,
        venue_metadata_source="openalex",
    )


async def _fetch_openalex_metadata(paper: Paper) -> VenueMetadata:
    if paper.doi:
        doi = paper.doi
        if doi.startswith("https://doi.org/"):
            doi = doi.removeprefix("https://doi.org/")
        url = f"https://api.openalex.org/works?filter=doi:https://doi.org/{quote_plus(doi)}&per-page=1"
    else:
        url = f"https://api.openalex.org/works?search={quote_plus(paper.title)}&per-page=5"

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(url)
        response.raise_for_status()
    payload = response.json()
    for item in payload.get("results", []):
        title = (item.get("title") or "").strip().lower()
        if title and (title == paper.title.strip().lower() or paper.title.strip().lower() in title):
            return _parse_openalex_work(item)
    return VenueMetadata()


async def _fetch_openreview_presentation_type(paper: Paper) -> str:
    url = (
        "https://api2.openreview.net/notes/search"
        f"?query={quote_plus(paper.title)}&content=title&type=exact"
    )
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url)
        response.raise_for_status()
    payload = response.json()
    notes = payload.get("notes") or payload.get("results") or []
    for note in notes:
        content = note.get("content") or {}
        values = []
        if isinstance(content, dict):
            for item in content.values():
                if isinstance(item, dict) and "value" in item:
                    values.append(str(item["value"]))
                else:
                    values.append(str(item))
        values.append(str(note.get("venue") or ""))
        combined = " ".join(values)
        presentation_type = infer_presentation_type(combined)
        if presentation_type:
            return presentation_type
    return ""


async def enrich_paper_metadata(paper: Paper, include_openreview: bool = True) -> VenueMetadata:
    metadata = VenueMetadata()
    if paper.source == "arxiv" and (not paper.publication_date or not paper.abstract):
        try:
            arxiv_paper = await fetch_arxiv_paper_by_id(paper.source_id)
            if arxiv_paper:
                metadata.publication_date = arxiv_paper.publication_date or ""
        except Exception as exc:
            logger.warning(
                "Metadata enrich: arXiv lookup failed for paper %s (%s): %s",
                paper.id,
                paper.source_id,
                exc,
            )

    try:
        openalex_metadata = await _fetch_openalex_metadata(paper)
        if openalex_metadata.venue_name:
            metadata.venue_name = openalex_metadata.venue_name
        if openalex_metadata.venue_type:
            metadata.venue_type = openalex_metadata.venue_type
        if openalex_metadata.publisher:
            metadata.publisher = openalex_metadata.publisher
        if openalex_metadata.publication_date and not metadata.publication_date:
            metadata.publication_date = openalex_metadata.publication_date
        if openalex_metadata.ccf_rank:
            metadata.ccf_rank = openalex_metadata.ccf_rank
        if openalex_metadata.ccf_category:
            metadata.ccf_category = openalex_metadata.ccf_category
        if openalex_metadata.venue_metadata_source:
            metadata.venue_metadata_source = openalex_metadata.venue_metadata_source
    except Exception as exc:
        logger.warning(
            "Metadata enrich: OpenAlex lookup failed for paper %s (%s): %s",
            paper.id,
            paper.title,
            exc,
        )

    if not metadata.ccf_rank and metadata.venue_name:
        metadata.ccf_rank, metadata.ccf_category = infer_ccf_from_venue_name(metadata.venue_name)

    if include_openreview and not metadata.presentation_type:
        try:
            metadata.presentation_type = await _fetch_openreview_presentation_type(paper)
            if metadata.presentation_type and not metadata.venue_metadata_source:
                metadata.venue_metadata_source = "openreview"
        except Exception as exc:
            logger.warning(
                "Metadata enrich: OpenReview lookup failed for paper %s (%s): %s",
                paper.id,
                paper.title,
                exc,
            )

    return metadata


async def maybe_enrich_paper_metadata(
    db: Session,
    paper: Paper,
    force: bool = False,
    include_openreview: bool = True,
) -> Paper:
    if (not force) and paper.metadata_updated_at and paper.metadata_updated_at >= datetime.utcnow() - timedelta(days=30):
        return paper

    metadata = await enrich_paper_metadata(paper, include_openreview=include_openreview)
    if metadata.venue_name:
        paper.venue_name = metadata.venue_name
    if metadata.venue_type:
        paper.venue_type = metadata.venue_type
    if metadata.publisher:
        paper.publisher = metadata.publisher
    if metadata.presentation_type:
        paper.presentation_type = metadata.presentation_type
    if metadata.publication_date:
        paper.publication_date = metadata.publication_date
    if metadata.ccf_rank:
        paper.ccf_rank = metadata.ccf_rank
    if metadata.ccf_category:
        paper.ccf_category = metadata.ccf_category
    if metadata.venue_metadata_source:
        paper.venue_metadata_source = metadata.venue_metadata_source
    paper.metadata_updated_at = datetime.utcnow()
    db.commit()
    db.refresh(paper)
    return paper
