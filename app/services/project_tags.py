from typing import List

from app.db.models import Project
from app.services.llm import build_async_llm_client, extract_json_object
from app.services.query_expansion import _extract_latin_terms, _project_domain


def fallback_project_tags(project: Project) -> List[str]:
    tags: List[str] = []
    domain = _project_domain(project)
    if domain == "robotics_vision":
        tags.extend(["robotics", "computer vision", "video generation"])
    elif domain == "language_ai":
        tags.extend(["language models", "reasoning", "agent systems"])
    else:
        tags.append("general research")

    tags.extend(topic.topic.strip() for topic in project.topics[:4] if topic.topic.strip())
    tags.extend(_extract_latin_terms(project.main_goal)[:3])

    deduped: List[str] = []
    seen = set()
    for tag in tags:
        normalized = " ".join(tag.split()).strip()
        if not normalized:
            continue
        lowered = normalized.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        deduped.append(normalized)
    return deduped[:6]


async def generate_project_tags(project: Project) -> List[str]:
    client = build_async_llm_client()
    if not client:
        return fallback_project_tags(project)

    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            temperature=0.2,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Summarize a research project into 4 to 6 short English tags. "
                        "Return JSON only with key 'tags'. Tags should be concise noun phrases."
                    ),
                },
                {
                    "role": "user",
                    "content": str(
                        {
                    "main_goal": project.main_goal,
                    "topics": [topic.topic for topic in project.topics],
                    "notes": project.notes,
                }
                    ),
                },
            ],
        )
        payload = extract_json_object(response.choices[0].message.content or "{}")
        tags = payload.get("tags", [])
        if isinstance(tags, list):
            cleaned = []
            seen = set()
            for tag in tags:
                normalized = " ".join(str(tag).split()).strip()
                if not normalized:
                    continue
                lowered = normalized.lower()
                if lowered in seen:
                    continue
                seen.add(lowered)
                cleaned.append(normalized)
            if cleaned:
                return cleaned[:6]
    except Exception:
        pass
    return fallback_project_tags(project)
