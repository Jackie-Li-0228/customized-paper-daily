from dataclasses import dataclass
from typing import Dict, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Paper, PaperAnalysis, Project
from app.services.llm import build_async_llm_client, extract_json_object
from app.services.query_expansion import project_profile_fingerprint


@dataclass
class RankedPaper:
    paper: Paper
    label: str
    score: float
    reason: str
    model_name: str


def _fallback_rank(project: Project, papers: List[Paper]) -> List[RankedPaper]:
    main_topics = [topic.topic.lower() for topic in project.topics if topic.kind == "main"]
    side_topics = [topic.topic.lower() for topic in project.topics if topic.kind == "side"]
    negative_topics = [topic.topic.lower() for topic in project.topics if topic.kind == "negative"]
    ranked = []
    for paper in papers:
        text = f"{paper.title} {paper.abstract}".lower()
        main_hits = [topic for topic in main_topics if topic in text]
        side_hits = [topic for topic in side_topics if topic in text]
        negative_hits = [topic for topic in negative_topics if topic in text]
        score = 35.0
        if main_hits:
            score += 25.0
        if side_hits:
            score += 12.0
        if paper.year and paper.year >= 2024:
            score += 8.0
        if negative_hits:
            score -= 30.0
        label = "highly_relevant" if main_hits else "side_topic" if side_hits else "background"
        if negative_hits or score < 20:
            label = "irrelevant"
        reasons = []
        if main_hits:
            reasons.append(f"mentions main topics: {', '.join(main_hits)}")
        if side_hits:
            reasons.append(f"mentions side topics: {', '.join(side_hits)}")
        if paper.year:
            reasons.append(f"publication year {paper.year}")
        if negative_hits:
            reasons.append(f"negative overlap: {', '.join(negative_hits)}")
        ranked.append(
            RankedPaper(
                paper=paper,
                label=label,
                score=max(0.0, min(score, 100.0)),
                reason="; ".join(reasons) if reasons else "heuristically related to the project profile",
                model_name="heuristic",
            )
        )
    return ranked


async def _llm_rank(project: Project, papers: List[Paper]) -> List[RankedPaper]:
    client = build_async_llm_client()
    if not client:
        return _fallback_rank(project, papers)

    settings = get_settings()
    items = [
        {
            "paper_id": paper.id,
            "title": paper.title,
            "abstract": paper.abstract[:1800],
            "year": paper.year,
            "source": paper.source,
        }
        for paper in papers
    ]
    system = (
        "You rank paper candidates for a research project. Return JSON only with key "
        "'items'. Each item must contain paper_id, label, score, reason. Allowed labels: "
        "highly_relevant, side_topic, background, irrelevant. Score must be 0-100."
    )
    user = {
        "project": {
            "main_goal": project.main_goal,
            "main_topics": [topic.topic for topic in project.topics if topic.kind == "main"],
            "side_topics": [topic.topic for topic in project.topics if topic.kind == "side"],
            "negative_topics": [topic.topic for topic in project.topics if topic.kind == "negative"],
            "notes": project.notes,
        },
        "candidates": items,
    }
    has_side_topics = bool(user["project"]["side_topics"])
    try:
        response = await client.chat.completions.create(
            model=settings.resolved_llm_model,
            temperature=0.1,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": str(user)},
            ],
        )
        content = response.choices[0].message.content or "{}"
        payload = extract_json_object(content)
        raw_items = payload.get("items", [])
        if not isinstance(raw_items, list):
            raise ValueError("items is not a list")
        by_id = {paper.id: paper for paper in papers}
        ranked = []
        for item in raw_items:
            paper = by_id.get(int(item["paper_id"]))
            if not paper:
                continue
            label = str(item.get("label", "background"))
            if label not in {"highly_relevant", "side_topic", "background", "irrelevant"}:
                label = "background"
            if label == "side_topic" and not has_side_topics:
                label = "background"
            score = float(item.get("score", 0))
            ranked.append(
                RankedPaper(
                    paper=paper,
                    label=label,
                    score=max(0.0, min(score, 100.0)),
                    reason=str(item.get("reason", "")).strip() or "project-aware ranking",
                    model_name=settings.resolved_llm_model,
                )
            )
        if ranked:
            return ranked
    except Exception:
        pass
    return _fallback_rank(project, papers)


async def analyze_project_papers(db: Session, project: Project, papers: List[Paper]) -> List[RankedPaper]:
    if not papers:
        return []

    fingerprint = project_profile_fingerprint(project)
    cached_records = db.scalars(
        select(PaperAnalysis).where(
            PaperAnalysis.project_id == project.id,
            PaperAnalysis.profile_fingerprint == fingerprint,
            PaperAnalysis.paper_id.in_([paper.id for paper in papers]),
        )
    ).all()
    cached_by_paper_id: Dict[int, PaperAnalysis] = {record.paper_id: record for record in cached_records}

    ranked = []
    missing = []
    for paper in papers:
        cached = cached_by_paper_id.get(paper.id)
        if cached:
            ranked.append(
                RankedPaper(
                    paper=paper,
                    label=cached.label,
                    score=cached.score,
                    reason=cached.reason,
                    model_name=cached.model_name,
                )
            )
        else:
            missing.append(paper)

    if missing:
        fresh = await _llm_rank(project, missing)
        for item in fresh:
            db.add(
                PaperAnalysis(
                    project_id=project.id,
                    paper_id=item.paper.id,
                    profile_fingerprint=fingerprint,
                    label=item.label,
                    score=item.score,
                    reason=item.reason,
                    model_name=item.model_name,
                )
            )
        db.commit()
        ranked.extend(fresh)

    return sorted(ranked, key=lambda item: item.score, reverse=True)
