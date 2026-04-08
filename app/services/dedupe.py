import hashlib
import re
from difflib import SequenceMatcher
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Paper
from app.models.schemas import PaperCandidate

NORMALIZE_RE = re.compile(r"[^a-z0-9\s]")
SPACE_RE = re.compile(r"\s+")


def normalize_title(title: str) -> str:
    lowered = title.lower().strip()
    collapsed = NORMALIZE_RE.sub(" ", lowered)
    return SPACE_RE.sub(" ", collapsed).strip()


def title_hash(title: str) -> str:
    return hashlib.sha256(normalize_title(title).encode("utf-8")).hexdigest()


def _first_author(authors: list[str]) -> str:
    return authors[0].strip().lower() if authors else ""


def find_existing_paper(db: Session, candidate: PaperCandidate, similarity_threshold: float = 0.96) -> Optional[Paper]:
    if candidate.doi:
        existing = db.scalar(select(Paper).where(Paper.doi == candidate.doi))
        if existing:
            return existing

    existing = db.scalar(
        select(Paper).where(Paper.source == candidate.source, Paper.source_id == candidate.source_id)
    )
    if existing:
        return existing

    candidate_hash = title_hash(candidate.title)
    existing = db.scalar(select(Paper).where(Paper.title_norm_hash == candidate_hash))
    if existing:
        return existing

    normalized_title = normalize_title(candidate.title)
    first_author = _first_author(candidate.authors)
    close_matches = db.scalars(select(Paper).where(Paper.title_norm_hash.startswith(candidate_hash[:10]))).all()
    for paper in close_matches:
        similarity = SequenceMatcher(None, normalized_title, normalize_title(paper.title)).ratio()
        paper_first_author = paper.authors.split(",")[0].strip().lower() if paper.authors else ""
        if similarity >= similarity_threshold and first_author and first_author == paper_first_author:
            return paper

    broader_matches = db.scalars(select(Paper).where(Paper.year == candidate.year)).all()
    for paper in broader_matches:
        similarity = SequenceMatcher(None, normalized_title, normalize_title(paper.title)).ratio()
        paper_first_author = paper.authors.split(",")[0].strip().lower() if paper.authors else ""
        if similarity >= similarity_threshold and first_author and first_author == paper_first_author:
            return paper

    return None
