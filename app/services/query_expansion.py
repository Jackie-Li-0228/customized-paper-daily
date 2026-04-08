import hashlib
import re
from typing import List

from app.config import get_settings
from app.db.models import Project
from app.services.llm import build_async_llm_client, extract_json_object
from app.services.profile import build_project_query_profile


def project_profile_fingerprint(project: Project) -> str:
    parts = [
        project.main_goal.strip(),
        "|".join(
            sorted(f"{topic.kind}:{topic.topic.strip()}:{topic.weight:.3f}" for topic in project.topics)
        ),
    ]
    return hashlib.sha256("||".join(parts).encode("utf-8")).hexdigest()


def _dedupe_queries(items: List[str], limit: int) -> List[str]:
    seen = set()
    queries = []
    for item in items:
        normalized = " ".join(item.split()).strip()
        if not normalized:
            continue
        lowered = normalized.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        queries.append(normalized)
        if len(queries) >= limit:
            break
    return queries


LATIN_TERM_RE = re.compile(r"[A-Za-z][A-Za-z0-9._+-]*(?:\s+[A-Za-z][A-Za-z0-9._+-]*)*")


def _extract_latin_terms(text: str) -> List[str]:
    return [match.group(0).strip() for match in LATIN_TERM_RE.finditer(text) if match.group(0).strip()]


def _project_domain(project: Project) -> str:
    text = " ".join([project.main_goal, project.notes] + [topic.topic for topic in project.topics]).lower()
    if any(token in text for token in ["robot", "robotic", "gripper", "camera", "view", "video", "vision", "manipulation"]):
        return "robotics_vision"
    if any(token in text for token in ["llm", "language model", "reasoning", "agent", "prompt", "retrieval"]):
        return "language_ai"
    return "general"


def fallback_expand_queries(project: Project, query_override: str = "") -> List[str]:
    settings = get_settings()
    if query_override.strip():
        return [query_override.strip()]

    profile = build_project_query_profile(project)
    mains = [topic.topic.strip() for topic in project.topics if topic.kind == "main" and topic.topic.strip()]
    sides = [topic.topic.strip() for topic in project.topics if topic.kind == "side" and topic.topic.strip()]
    english_terms = _extract_latin_terms(project.main_goal)
    domain = _project_domain(project)

    seeds = []
    if domain == "robotics_vision":
        topic_text = " ".join(mains + english_terms).lower()
        if "novel view" in topic_text:
            seeds.append("robot novel view synthesis")
        if "video" in topic_text and "inpainting" in topic_text:
            seeds.append("robot video inpainting")
        if "video" in topic_text and ("generation" in topic_text or "synthesis" in topic_text):
            seeds.append("robot video generation")
        if "camera" in topic_text or "gripper" in topic_text:
            seeds.append("robot camera viewpoint")
            seeds.append("gripper camera view synthesis")
        seeds.extend(
            [
                "robot manipulation view synthesis",
                "egocentric robot video",
            ]
        )

    seeds.append(" ".join(mains[:3]).strip())
    if english_terms:
        seeds.append(" ".join(english_terms[:4]).strip())
    if mains and sides:
        seeds.append(f"{' '.join(mains[:2])} {sides[0]}".strip())
    if len(mains) >= 2:
        seeds.append(f"{mains[0]} {mains[1]}")
    if domain == "language_ai" and mains:
        seeds.append(f"{mains[0]} large language models")
    if domain == "robotics_vision":
        seeds.extend(
            [
                "robot manipulation novel view synthesis",
                "robot camera view generation",
                "egocentric robot video generation",
                "robot gripper view synthesis",
            ]
        )
    if domain == "general" and english_terms:
        seeds.append(" ".join(english_terms[:2]).strip())
    seeds.extend(profile.side_queries[:2])
    return _dedupe_queries(seeds, settings.query_expansion_limit)


async def expand_search_queries(project: Project, query_override: str = "") -> List[str]:
    settings = get_settings()
    if query_override.strip():
        return [query_override.strip()]

    client = build_async_llm_client()
    if not client:
        return fallback_expand_queries(project, query_override)

    profile = build_project_query_profile(project)
    system = (
        "You generate short English search queries for academic paper discovery. "
        "Return JSON only with key 'queries'. Produce diverse but relevant queries "
        "for literature search. Each query should be 3 to 12 words."
    )
    user = {
        "main_goal": project.main_goal,
        "main_topics": [topic.topic for topic in project.topics if topic.kind == "main"],
        "side_topics": [topic.topic for topic in project.topics if topic.kind == "side"],
        "negative_topics": profile.exclude_terms,
        "limit": settings.query_expansion_limit,
    }
    try:
        response = await client.chat.completions.create(
            model=settings.resolved_llm_model,
            temperature=0.2,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": str(user)},
            ],
        )
        content = response.choices[0].message.content or "{}"
        payload = extract_json_object(content)
        queries = payload.get("queries", [])
        if isinstance(queries, list):
            cleaned = _dedupe_queries([str(item) for item in queries], settings.query_expansion_limit)
            if cleaned:
                return cleaned
    except Exception:
        pass
    return fallback_expand_queries(project, query_override)
