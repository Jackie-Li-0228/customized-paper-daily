import logging
from dataclasses import dataclass
from typing import Callable, List, Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Paper, PaperAuthorCitationMatch, Recommendation
from app.services.semantic_scholar import author_name_matches, fetch_semantic_scholar_paper, title_similarity

logger = logging.getLogger(__name__)


@dataclass
class ScholarBackfillResult:
    checked_papers: int
    updated_papers: int
    unknown_papers: int


async def backfill_project_scholar_metrics(db: Session, project_id: int) -> ScholarBackfillResult:
    return await backfill_project_scholar_metrics_with_progress(db, project_id)


async def backfill_project_scholar_metrics_with_progress(
    db: Session,
    project_id: int,
    progress_callback: Optional[Callable[[int, int, str, str, Optional[str], Optional[str]], None]] = None,
) -> ScholarBackfillResult:
    papers: List[Paper] = (
        db.query(Paper)
        .join(Recommendation, Recommendation.paper_id == Paper.id)
        .filter(Recommendation.project_id == project_id)
        .all()
    )

    checked = 0
    updated = 0
    unknown = 0
    total = len(papers) or 1

    def report(current: int, phase: str, message: str, paper_title: Optional[str] = None, author_name: Optional[str] = None):
        if progress_callback:
            progress_callback(current, total, phase, message, paper_title, author_name)

    for paper in papers:
        checked += 1
        report(checked - 1, "paper", f"Checking paper {checked}/{total}", paper.title, None)
        logger.info("Scholar backfill: checking paper %s (%s)", paper.id, paper.title)
        paper_authors = [name.strip() for name in paper.authors.split(",") if name.strip()]
        paper.total_author_count = len(paper_authors) or None
        db.execute(
            delete(PaperAuthorCitationMatch).where(
                PaperAuthorCitationMatch.paper_id == paper.id,
                PaperAuthorCitationMatch.data_source == "semantic_scholar",
            )
        )
        try:
            ss_paper = await fetch_semantic_scholar_paper(paper)
        except Exception as exc:
            paper.citation_sum_verified = None
            paper.verified_author_count = 0
            paper.citation_match_quality = "unknown"
            unknown += 1
            updated += 1
            logger.error(
                "Scholar backfill: Semantic Scholar lookup failed for paper %s (%s): %s",
                paper.id,
                paper.title,
                exc,
            )
            continue

        if not ss_paper:
            paper.citation_sum_verified = None
            paper.verified_author_count = 0
            paper.citation_match_quality = "unknown"
            unknown += 1
            updated += 1
            logger.warning(
                "Scholar backfill: unresolved paper %s; no verified Semantic Scholar paper match",
                paper.id,
            )
            continue

        similarity = title_similarity(ss_paper.title, paper.title)
        if similarity < 0.95:
            paper.citation_sum_verified = None
            paper.verified_author_count = 0
            paper.citation_match_quality = "unknown"
            unknown += 1
            updated += 1
            logger.warning(
                "Scholar backfill: unresolved paper %s; title similarity %.3f below threshold",
                paper.id,
                similarity,
            )
            continue

        verified_count = 0
        citation_sum = 0
        unknown_count = 0
        for index, paper_author in enumerate(paper_authors):
            report(checked - 1, "author", f"Matching author {index + 1}/{len(paper_authors)}", paper.title, paper_author)
            candidates = [author for author in ss_paper.authors if author_name_matches(paper_author, author.name)]
            if len(candidates) == 1:
                candidate = candidates[0]
                verified_count += 1
                citation_sum += candidate.citation_count or 0
                match = PaperAuthorCitationMatch(
                    paper_id=paper.id,
                    author_position=index,
                    paper_author_name_raw=paper_author,
                    matched_author_name_raw=candidate.name,
                    matched_author_id=candidate.author_id or None,
                    citation_count=candidate.citation_count,
                    h_index=candidate.h_index,
                    match_status="verified",
                    verification_reason="semantic scholar paper match verified via title and unique author name alignment",
                    data_source="semantic_scholar",
                )
                db.add(match)
            else:
                unknown_count += 1
                db.add(
                    PaperAuthorCitationMatch(
                        paper_id=paper.id,
                        author_position=index,
                        paper_author_name_raw=paper_author,
                        matched_author_name_raw=None,
                        matched_author_id=None,
                        citation_count=None,
                        h_index=None,
                        match_status="unknown",
                        verification_reason="could not uniquely align author to the verified paper record",
                        data_source="semantic_scholar",
                    )
                )

        paper.verified_author_count = verified_count
        paper.citation_sum_verified = citation_sum if verified_count > 0 else None
        if verified_count == len(paper_authors) and verified_count > 0:
            paper.citation_match_quality = "verified"
        elif verified_count > 0:
            paper.citation_match_quality = "partial"
        else:
            paper.citation_match_quality = "unknown"
            unknown += 1

        updated += 1
        logger.info(
            "Scholar backfill: paper %s verified_authors=%s/%s citation_sum=%s quality=%s",
            paper.id,
            verified_count,
            len(paper_authors),
            paper.citation_sum_verified,
            paper.citation_match_quality,
        )
        report(checked, "paper", f"Finished paper {checked}/{total}", paper.title, None)

    db.commit()
    report(total, "completed", "Citation backfill completed.", None, None)
    return ScholarBackfillResult(
        checked_papers=checked,
        updated_papers=updated,
        unknown_papers=unknown,
    )
