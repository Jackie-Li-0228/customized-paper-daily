from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.db.models import Paper, Project, Recommendation, Run
from app.models.schemas import PaperCandidate, RecommendationStatus
from app.services.dedupe import find_existing_paper, title_hash
from app.services.providers.arxiv import ArxivProvider, format_arxiv_error
from app.services.providers.openalex import OpenAlexProvider
from app.services.query_expansion import expand_search_queries
from app.services.rerank import RankedPaper, analyze_project_papers
from app.services.venue_metadata import infer_ccf_from_venue_name, maybe_enrich_paper_metadata


PROVIDERS = [ArxivProvider(), OpenAlexProvider()]


@dataclass
class RefreshResult:
    recommendations: list[Recommendation]
    warnings: list[str]
    queries: list[str]
    fetched_candidates: int
    unique_candidates: int
    analyzed_candidates: int
    source_breakdown: dict[str, int]
    source_policy: str


def _paper_text(paper: Paper) -> str:
    return f"{paper.title} {paper.abstract}".lower()


def _candidate_text(candidate: PaperCandidate) -> str:
    return f"{candidate.title} {candidate.abstract}".lower()


def _topic_matches(text: str, topics: Iterable[str]) -> List[str]:
    return [topic for topic in topics if topic.lower() in text]


def _queries_for_provider(provider_name: str, queries: List[str]) -> List[str]:
    if provider_name != "arxiv":
        return queries
    budget = max(1, get_settings().arxiv_query_budget)
    scored = sorted(queries, key=_arxiv_query_rank, reverse=True)
    return scored[:budget]


def _arxiv_query_rank(query: str) -> tuple[int, int]:
    lowered = query.lower()
    keyword_bonus = sum(
        1
        for token in ["robot", "camera", "view", "video", "synthesis", "manipulation", "gripper"]
        if token in lowered
    )
    ascii_bonus = 1 if query.isascii() else 0
    length_penalty = -len(query.split())
    return (ascii_bonus + keyword_bonus, length_penalty)


def _source_priority(candidate: PaperCandidate) -> int:
    return 2 if candidate.source == "arxiv" else 1


def _is_arxiv_preferred_project(project: Project) -> bool:
    text = " ".join(
        [project.main_goal, project.notes]
        + [topic.topic for topic in project.topics]
    ).lower()
    markers = [
        "llm",
        "large language model",
        "language model",
        "reasoning",
        "transformer",
        "test-time",
        "inference",
        "retrieval",
        "prompt",
        "alignment",
        "agent",
        "robot",
        "robotic",
        "gripper",
        "camera",
        "view",
        "video",
        "vision",
        "manipulation",
        "synthesis",
        "机器人",
        "视角",
        "视频",
        "相机",
        "夹爪",
    ]
    return any(marker in text for marker in markers)


def upsert_paper(db: Session, candidate: PaperCandidate) -> Paper:
    existing = find_existing_paper(db, candidate)
    if existing:
        if candidate.source == "arxiv" and existing.source != "arxiv":
            existing.source = candidate.source
            existing.source_id = candidate.source_id
            existing.url = candidate.url
            if candidate.abstract and len(candidate.abstract) > len(existing.abstract):
                existing.abstract = candidate.abstract
            if candidate.year and not existing.year:
                existing.year = candidate.year
            if candidate.publication_date and not existing.publication_date:
                existing.publication_date = candidate.publication_date
        if candidate.venue_name and not existing.venue_name:
            existing.venue_name = candidate.venue_name
        if candidate.venue_type and not existing.venue_type:
            existing.venue_type = candidate.venue_type
        if candidate.publisher and not existing.publisher:
            existing.publisher = candidate.publisher
        if candidate.presentation_type and not existing.presentation_type:
            existing.presentation_type = candidate.presentation_type
        if candidate.ccf_rank and not existing.ccf_rank:
            existing.ccf_rank = candidate.ccf_rank
        if candidate.ccf_category and not existing.ccf_category:
            existing.ccf_category = candidate.ccf_category
        if candidate.venue_metadata_source and not existing.venue_metadata_source:
            existing.venue_metadata_source = candidate.venue_metadata_source
        if existing.venue_name and not existing.ccf_rank:
            existing.ccf_rank, existing.ccf_category = infer_ccf_from_venue_name(existing.venue_name)
        db.commit()
        db.refresh(existing)
        return existing

    paper = Paper(
        title=candidate.title,
        abstract=candidate.abstract,
        authors=", ".join(candidate.authors),
        year=candidate.year,
        publication_date=candidate.publication_date,
        source=candidate.source,
        source_id=candidate.source_id,
        doi=candidate.doi,
        url=candidate.url,
        title_norm_hash=title_hash(candidate.title),
        venue_name=candidate.venue_name,
        venue_type=candidate.venue_type,
        publisher=candidate.publisher,
        presentation_type=candidate.presentation_type,
        ccf_rank=candidate.ccf_rank,
        ccf_category=candidate.ccf_category,
        venue_metadata_source=candidate.venue_metadata_source,
    )
    if paper.venue_name and not paper.ccf_rank:
        paper.ccf_rank, paper.ccf_category = infer_ccf_from_venue_name(paper.venue_name)
    db.add(paper)
    db.commit()
    db.refresh(paper)
    return paper


def already_recommended(db: Session, project_id: int, paper_id: int) -> bool:
    recommendation = db.scalar(
        select(Recommendation).where(
            Recommendation.project_id == project_id,
            Recommendation.paper_id == paper_id,
        )
    )
    return recommendation is not None


def score_paper_for_project(project: Project, paper: Paper) -> tuple[float, str, str]:
    text = _paper_text(paper)

    main_hits = _topic_matches(text, [topic.topic for topic in project.topics if topic.kind == "main"])
    side_hits = _topic_matches(text, [topic.topic for topic in project.topics if topic.kind == "side"])
    negative_hits = _topic_matches(text, [topic.topic for topic in project.topics if topic.kind == "negative"])

    score = 0.0
    if main_hits:
        score += 5.0
    if side_hits:
        score += 2.0
    if paper.year and paper.year >= datetime.utcnow().year - 2:
        score += 2.0
    if negative_hits:
        score -= 4.0
    if paper.source == "arxiv" and _is_arxiv_preferred_project(project):
        score += 1.5

    tag = "both" if main_hits and side_hits else "main" if main_hits else "side" if side_hits else "exploratory"
    reason_parts = []
    if main_hits:
        reason_parts.append(f"matched main topics: {', '.join(main_hits)}")
    if side_hits:
        reason_parts.append(f"matched side topics: {', '.join(side_hits)}")
    if paper.year:
        reason_parts.append(f"recent paper ({paper.year})")
    if negative_hits:
        reason_parts.append(f"negative topic overlap: {', '.join(negative_hits)}")
    reason = "; ".join(reason_parts) if reason_parts else "broadly related to the current project profile"
    return score, reason, tag


async def refresh_recommendations_for_project(
    db: Session,
    project: Project,
    limit_per_provider: int = 10,
    query_override: str = "",
    progress_callback: Optional[Callable[[int, int, str, str], None]] = None,
) -> RefreshResult:
    run = Run(project_id=project.id, run_type="refresh", status="running")
    db.add(run)
    db.commit()
    db.refresh(run)

    queries = await expand_search_queries(project, query_override)
    recommendations = []
    warnings = []
    fetched_candidates = 0
    aggregated_candidates: Dict[Tuple[str, str], PaperCandidate] = {}
    source_breakdown = {"arxiv": 0, "openalex": 0}
    arxiv_preferred = _is_arxiv_preferred_project(project)
    warning_counts = defaultdict(int)
    total_steps = max(5, len(queries) * len(PROVIDERS) + 5)
    current_step = 0

    def advance(phase: str, message: str) -> None:
        nonlocal current_step
        current_step += 1
        if progress_callback:
            progress_callback(current_step, total_steps, phase, message)

    if progress_callback:
        progress_callback(0, total_steps, "planning", "Preparing refresh plan.")

    try:
        advance("planning", f"Prepared {len(queries)} search queries.")
        prepared_queries = [query for query in queries if query.strip()]
        for provider in PROVIDERS:
            provider_queries = _queries_for_provider(provider.name, prepared_queries)
            for query in provider_queries:
                try:
                    provider_limit = limit_per_provider
                    if provider.name == "arxiv" and arxiv_preferred:
                        provider_limit = max(
                            limit_per_provider,
                            int(round(limit_per_provider * get_settings().arxiv_limit_multiplier)),
                        )
                    candidates = await provider.search(query, limit=provider_limit)
                except Exception as exc:
                    warning_counts[provider.name] += 1
                    if provider.name == "arxiv":
                        warnings.append(f"arXiv query failed ({format_arxiv_error(exc)})")
                    else:
                        warnings.append(f"{provider.name} query failed")
                    advance("fetching", f"Processed {provider.name} query.")
                    continue

                for candidate in candidates:
                    fetched_candidates += 1
                    if candidate.source in source_breakdown:
                        source_breakdown[candidate.source] += 1
                    if not candidate.title.strip() or not candidate.source_id.strip():
                        continue
                    dedupe_key = (candidate.doi or "", title_hash(candidate.title))
                    existing = aggregated_candidates.get(dedupe_key)
                    if not existing or _source_priority(candidate) > _source_priority(existing):
                        aggregated_candidates[dedupe_key] = candidate
                advance("fetching", f"Processed {provider.name} query.")

        candidate_papers = []
        negative_topics = [topic.topic.lower() for topic in project.topics if topic.kind == "negative"]
        for candidate in aggregated_candidates.values():
            text = _candidate_text(candidate)
            if any(term in text for term in negative_topics):
                continue
            paper = upsert_paper(db, candidate)
            if already_recommended(db, project.id, paper.id):
                continue
            candidate_papers.append(paper)
        advance("filtering", f"Prepared {len(candidate_papers)} unique candidate papers.")

        heuristic_ranked = []
        for paper in candidate_papers:
            heuristic_score, heuristic_reason, heuristic_tag = score_paper_for_project(project, paper)
            heuristic_ranked.append((paper, heuristic_score, heuristic_reason, heuristic_tag))
        heuristic_ranked.sort(key=lambda item: item[1], reverse=True)

        shortlist_limit = get_settings().rerank_candidate_limit
        shortlist = [item[0] for item in heuristic_ranked[:shortlist_limit]]
        analyses = await analyze_project_papers(db, project, shortlist)
        advance("analyzing", f"Analyzed {len(analyses)} shortlisted papers.")
        analyses_by_paper_id = {item.paper.id: item for item in analyses}

        for paper, heuristic_score, heuristic_reason, heuristic_tag in heuristic_ranked:
            analysis = analyses_by_paper_id.get(paper.id)
            if not analysis:
                continue
            if analysis.label == "irrelevant":
                continue
            recommendation = Recommendation(
                project_id=project.id,
                paper_id=paper.id,
                reason=_compose_reason(analysis, heuristic_reason, heuristic_tag),
                score=round((analysis.score * 0.7) + (heuristic_score * 0.3), 2),
                status="new",
            )
            db.add(recommendation)
            db.commit()
            db.refresh(recommendation)
            recommendations.append(recommendation)
        advance("saving", f"Saved {len(recommendations)} recommendations.")

        for recommendation in recommendations:
            await maybe_enrich_paper_metadata(db, recommendation.paper)
        advance("metadata", f"Enriched venue metadata for {len(recommendations)} papers.")

        run.status = "completed"
        run.finished_at = datetime.utcnow()
        notes = [
            f"created {len(recommendations)} recommendations",
            f"queries: {len(queries)}",
            f"fetched: {fetched_candidates}",
            f"unique_candidates: {len(aggregated_candidates)}",
            f"analyzed: {len(analyses) if 'analyses' in locals() else 0}",
            f"source_breakdown: arxiv={source_breakdown['arxiv']}, openalex={source_breakdown['openalex']}",
            f"source_policy: {'arxiv_preferred' if arxiv_preferred else 'balanced'}",
        ]
        if warnings:
            warning_summary = ", ".join(
                f"{provider} failures={count}" for provider, count in sorted(warning_counts.items())
            )
            notes.append("warnings: " + warning_summary)
        run.notes = "; ".join(notes)
        db.commit()
        advance("completed", "Refresh completed.")
    except Exception as exc:
        run.status = "failed"
        run.finished_at = datetime.utcnow()
        run.notes = str(exc)
        db.commit()
        raise

    warnings = _compress_warnings(warnings)
    return RefreshResult(
        recommendations=recommendations,
        warnings=warnings,
        queries=queries,
        fetched_candidates=fetched_candidates,
        unique_candidates=len(aggregated_candidates),
        analyzed_candidates=len(analyses) if "analyses" in locals() else 0,
        source_breakdown=source_breakdown,
        source_policy="arxiv_preferred" if arxiv_preferred else "balanced",
    )


def _compose_reason(analysis: RankedPaper, heuristic_reason: str, heuristic_tag: str) -> str:
    label = analysis.label.replace("_", " ")
    return f"[{heuristic_tag} · {label}] {analysis.reason} ({heuristic_reason})"


def _compress_warnings(warnings: list[str]) -> list[str]:
    if not warnings:
        return []
    counts = defaultdict(int)
    for warning in warnings:
        counts[warning] += 1
    return [
        f"{warning} x{count}" if count > 1 else warning
        for warning, count in sorted(counts.items())
    ]


def _recommendation_sort_clause(sort_by: str):
    if sort_by == "date":
        return [Paper.publication_date.desc(), Paper.year.desc(), Recommendation.recommended_at.desc()]
    if sort_by == "citations":
        return [Paper.citation_sum_verified.desc().nullslast(), Recommendation.score.desc(), Recommendation.recommended_at.desc()]
    return [Recommendation.score.desc(), Recommendation.recommended_at.desc()]


def list_recommendations(db: Session, project_id: int, sort_by: str = "score") -> list[Recommendation]:
    stmt = (
        select(Recommendation)
        .join(Paper, Paper.id == Recommendation.paper_id)
        .options(selectinload(Recommendation.paper))
        .where(Recommendation.project_id == project_id)
        .where(Recommendation.status == "new")
        .order_by(*_recommendation_sort_clause(sort_by))
    )
    return list(db.scalars(stmt).all())


def list_paper_library(
    db: Session,
    project_id: int,
    status: str = "all",
    query: str = "",
    sort_by: str = "score",
) -> list[Recommendation]:
    stmt = (
        select(Recommendation)
        .join(Paper, Paper.id == Recommendation.paper_id)
        .options(selectinload(Recommendation.paper))
        .where(Recommendation.project_id == project_id)
    )

    if status == "all":
        stmt = stmt.where(
            or_(
                Recommendation.starred.is_(True),
                Recommendation.status.in_(["already_read", "rejected"]),
            )
        )
    elif status == "starred":
        stmt = stmt.where(Recommendation.starred.is_(True))
    elif status in {"already_read", "rejected"}:
        stmt = stmt.where(Recommendation.status == status)

    normalized_query = query.strip()
    if normalized_query:
        like = f"%{normalized_query}%"
        stmt = stmt.where(
            or_(
                Paper.title.ilike(like),
                Paper.authors.ilike(like),
                Paper.venue_name.ilike(like),
            )
        )

    stmt = stmt.order_by(*_recommendation_sort_clause(sort_by))
    return list(db.scalars(stmt).all())


def update_recommendation_status(
    db: Session,
    recommendation_id: int,
    status: Optional[RecommendationStatus] = None,
    starred: Optional[bool] = None,
) -> Recommendation:
    recommendation = db.scalar(
        select(Recommendation)
        .options(selectinload(Recommendation.paper))
        .where(Recommendation.id == recommendation_id)
    )
    if not recommendation:
        raise ValueError(f"Recommendation {recommendation_id} not found")
    if status is not None:
        recommendation.status = status
    if starred is not None:
        recommendation.starred = starred
    db.commit()
    db.refresh(recommendation)
    return recommendation
