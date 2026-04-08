from collections import defaultdict
from typing import Iterable

from app.db.models import Project, ProjectTopic
from app.models.schemas import ProjectQueryProfile


def _format_query_terms(topics: Iterable[ProjectTopic]) -> str:
    return " ".join(sorted({topic.topic.strip() for topic in topics if topic.topic.strip()}))


def build_project_query_profile(project: Project) -> ProjectQueryProfile:
    grouped = defaultdict(list)
    for topic in project.topics:
        grouped[topic.kind].append(topic)

    main_terms = _format_query_terms(grouped["main"])
    side_queries = [topic.topic.strip() for topic in grouped["side"] if topic.topic.strip()]
    negative_terms = [topic.topic.strip() for topic in grouped["negative"] if topic.topic.strip()]

    segments = [project.main_goal.strip()]
    if main_terms:
        segments.append(main_terms)

    return ProjectQueryProfile(
        main_query=" ".join(segment for segment in segments if segment),
        side_queries=side_queries,
        exclude_terms=negative_terms,
    )
