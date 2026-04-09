import logging
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Paper, Recommendation
from app.services.venue_metadata import maybe_enrich_paper_metadata

logger = logging.getLogger(__name__)


@dataclass
class ProjectMetadataBackfillResult:
    checked_papers: int
    updated_papers: int


async def backfill_project_metadata(
    db: Session,
    project_id: int,
    include_openreview: bool = True,
) -> ProjectMetadataBackfillResult:
    papers = list(
        db.scalars(
            select(Paper)
            .join(Recommendation, Recommendation.paper_id == Paper.id)
            .where(Recommendation.project_id == project_id)
        ).all()
    )

    checked = 0
    updated = 0
    for paper in papers:
        checked += 1
        had_publication_date = bool(paper.publication_date)
        logger.info("Metadata backfill: checking paper %s (%s)", paper.id, paper.title)
        await maybe_enrich_paper_metadata(db, paper, force=True, include_openreview=include_openreview)
        if (not had_publication_date) and paper.publication_date:
            updated += 1
            logger.info(
                "Metadata backfill: filled publication_date for paper %s -> %s",
                paper.id,
                paper.publication_date,
            )
    return ProjectMetadataBackfillResult(checked_papers=checked, updated_papers=updated)
