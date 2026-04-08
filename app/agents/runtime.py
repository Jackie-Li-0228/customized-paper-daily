import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from openai import AsyncOpenAI
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.schemas import AgentChatResponse, AgentChatTurn, TopicCreate
from app.services.profile import build_project_query_profile
from app.services.projects import add_topic, get_project_or_404
from app.services.recommendations import list_recommendations, refresh_recommendations_for_project
from app.services.project_tags import generate_project_tags


ACTION_GET_PROFILE = "get_profile"
ACTION_ADD_TOPIC = "add_topic"
ACTION_REFRESH_AND_LIST = "refresh_and_list"
ACTION_LIST_RECOMMENDATIONS = "list_recommendations"
ACTION_HELP = "help"


@dataclass
class AgentIntent:
    action: str = ACTION_HELP
    topic: str = ""
    kind: str = "side"
    limit_per_provider: int = 5


def _build_client() -> Optional[AsyncOpenAI]:
    settings = get_settings()
    api_key = settings.resolved_llm_api_key
    if not api_key:
        return None
    kwargs: Dict[str, Any] = {"api_key": api_key}
    if settings.resolved_llm_base_url:
        kwargs["base_url"] = settings.resolved_llm_base_url
    return AsyncOpenAI(**kwargs)


def _extract_json_object(text: str) -> Dict[str, Any]:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def _coerce_intent(payload: Dict[str, Any]) -> AgentIntent:
    action = str(payload.get("action", ACTION_HELP))
    if action not in {
        ACTION_GET_PROFILE,
        ACTION_ADD_TOPIC,
        ACTION_REFRESH_AND_LIST,
        ACTION_LIST_RECOMMENDATIONS,
        ACTION_HELP,
    }:
        action = ACTION_HELP

    kind = str(payload.get("kind", "side"))
    if kind not in {"main", "side", "negative"}:
        kind = "side"

    limit_per_provider = payload.get("limit_per_provider", 5)
    try:
        limit_per_provider = int(limit_per_provider)
    except (TypeError, ValueError):
        limit_per_provider = 5
    limit_per_provider = max(1, min(limit_per_provider, 20))

    return AgentIntent(
        action=action,
        topic=str(payload.get("topic", "")).strip(),
        kind=kind,
        limit_per_provider=limit_per_provider,
    )


async def _infer_intent_with_llm(message: str) -> Optional[AgentIntent]:
    client = _build_client()
    if not client:
        return None

    settings = get_settings()
    system_prompt = (
        "You are an intent parser for a research paper recommendation service. "
        "Return JSON only. Valid actions: get_profile, add_topic, refresh_and_list, "
        "list_recommendations, help. If the user asks to add or track a topic, use "
        "action=add_topic and infer kind as main, side, or negative. If the user asks "
        "for new papers, searching, refresh, latest papers, or recommendations, use "
        "refresh_and_list. If they only want to see existing recommendations, use "
        "list_recommendations. Include topic when relevant. Include limit_per_provider "
        "only when the user asks for a specific count."
    )
    try:
        response = await client.chat.completions.create(
            model=settings.resolved_llm_model,
            temperature=0,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": message},
            ],
        )
        content = response.choices[0].message.content or "{}"
        return _coerce_intent(_extract_json_object(content))
    except Exception:
        return None


def _extract_quoted_text(message: str) -> str:
    for pattern in [r'"([^"]+)"', r"'([^']+)'", r"“([^”]+)”"]:
        match = re.search(pattern, message)
        if match:
            return match.group(1).strip()
    return ""


def _infer_topic_kind(message: str) -> str:
    lower = message.lower()
    if any(token in message for token in ["排除", "不要", "不想看"]) or any(
        token in lower for token in ["exclude", "negative", "avoid"]
    ):
        return "negative"
    if any(token in message for token in ["主线", "主方向"]) or "main" in lower:
        return "main"
    return "side"


def _extract_topic_from_message(message: str) -> str:
    quoted = _extract_quoted_text(message)
    if quoted:
        return quoted

    patterns = [
        r"(?:关注|添加|加入|跟踪)\s*([^，。,\n]+)",
        r"(?:side topic|main topic|negative topic)\s*[:：]?\s*([^\n,]+)",
        r"(?:track|add)\s+([^\n,]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, message, flags=re.IGNORECASE)
        if match:
            topic = match.group(1).strip()
            topic = re.split(r"(作为|设为|为|as)\s+(?:main|side|negative|主线|旁支|周边)", topic, maxsplit=1)[0].strip()
            return topic
    return ""


def _parse_slash_command(message: str) -> Optional[AgentIntent]:
    stripped = message.strip()
    if not stripped.startswith("/"):
        return None

    parts = stripped.split(maxsplit=1)
    command = parts[0].lower()
    argument = parts[1].strip() if len(parts) > 1 else ""

    if command in {"/profile", "/status"}:
        return AgentIntent(action=ACTION_GET_PROFILE)
    if command in {"/refresh", "/find"}:
        limit = 5
        if argument:
            try:
                limit = int(argument)
            except ValueError:
                limit = 5
        return AgentIntent(action=ACTION_REFRESH_AND_LIST, limit_per_provider=limit)
    if command in {"/list", "/recommendations"}:
        return AgentIntent(action=ACTION_LIST_RECOMMENDATIONS)
    if command in {"/add-topic", "/topic"}:
        topic = _extract_topic_from_message(argument) or argument
        return AgentIntent(action=ACTION_ADD_TOPIC, topic=topic.strip(), kind=_infer_topic_kind(argument))
    if command in {"/help", "/commands"}:
        return AgentIntent(action=ACTION_HELP)
    return AgentIntent(action=ACTION_HELP)


def _format_profile(db: Session, project_id: int) -> AgentChatResponse:
    project = get_project_or_404(db, project_id)
    profile = build_project_query_profile(project)
    topic_lines = [f"- {topic.kind}: {topic.topic} (weight={topic.weight})" for topic in project.topics]
    message = "\n".join(
        [
            f"Project: {project.name}",
            f"Goal: {project.main_goal}",
            f"Main query: {profile.main_query or '(empty)'}",
            f"Side queries: {', '.join(profile.side_queries) or '(none)'}",
            f"Excluded: {', '.join(profile.exclude_terms) or '(none)'}",
            "Topics:",
            *(topic_lines or ["- none"]),
        ]
    )
    return AgentChatResponse(message=message, actions=[ACTION_GET_PROFILE])


def _format_recommendations(db: Session, project_id: int, action: str) -> AgentChatResponse:
    recommendations = list_recommendations(db, project_id)[:5]
    if not recommendations:
        return AgentChatResponse(
            message="No recommendations are stored yet. Refresh the project first.",
            actions=[action],
        )
    lines = []
    for record in recommendations:
        lines.append(
            f"{record.paper.title} ({record.paper.year})\n"
            f"score={record.score:.1f}, status={record.status}\n"
            f"{record.reason}\n"
            f"{record.paper.url}"
        )
    return AgentChatResponse(message="\n\n".join(lines), actions=[action])


def _recommendation_context_block(db: Session, project_id: int) -> str:
    recommendations = list_recommendations(db, project_id)[:8]
    if not recommendations:
        return "No recommendations stored yet."
    lines = []
    for index, record in enumerate(recommendations, start=1):
        paper = record.paper
        lines.append(
            "\n".join(
                [
                    f"[{index}] {paper.title}",
                    f"source={paper.source}; date={paper.publication_date or paper.year or 'unknown'}; venue={paper.venue_name or 'unknown'}; ccf={paper.ccf_rank or 'unknown'}; presentation={paper.presentation_type or 'unknown'}",
                    f"authors={paper.authors or 'unknown'}",
                    f"recommendation_reason={record.reason}",
                    f"abstract={paper.abstract[:1400] if paper.abstract else 'abstract unavailable'}",
                ]
            )
        )
    return "\n\n".join(lines)


async def _conversational_response(
    db: Session,
    project_id: int,
    message: str,
    history: List[AgentChatTurn],
) -> AgentChatResponse:
    client = _build_client()
    project = get_project_or_404(db, project_id)
    profile = build_project_query_profile(project)
    tags = await generate_project_tags(project)
    recommendation_context = _recommendation_context_block(db, project_id)

    if not client:
        fallback = (
            "LLM provider is not configured. The current project context is available, but natural-language discussion "
            "needs an API key. Use the project controls for now."
        )
        return AgentChatResponse(message=fallback, actions=["fallback"])

    settings = get_settings()
    system_prompt = (
        "You are a research project copilot embedded in a paper discovery app. "
        "Your job is to answer questions and reason using the current project's status and the already-found papers. "
        "Prefer concrete references to the listed papers. If the user asks what to read next, compare the current "
        "recommendations. If the user asks for strategic advice, ground it in the project goal and retrieved papers. "
        "Keep responses concise but useful. Do not invent unseen papers."
    )
    context_block = (
        f"Project name: {project.name}\n"
        f"Main goal: {project.main_goal}\n"
        f"Notes: {project.notes or '(none)'}\n"
        f"Generated tags: {', '.join(tags) or '(none)'}\n"
        f"Main query: {profile.main_query or '(none)'}\n"
        f"Side queries: {', '.join(profile.side_queries) or '(none)'}\n"
        f"Excluded topics: {', '.join(profile.exclude_terms) or '(none)'}\n"
        "Current recommendations and abstracts:\n"
        f"{recommendation_context}"
    )
    messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
    messages.append({"role": "system", "content": context_block})
    for turn in history[-10:]:
        messages.append({"role": turn.role, "content": turn.content})
    messages.append({"role": "user", "content": message})

    try:
        response = await client.chat.completions.create(
            model=settings.resolved_llm_model,
            temperature=0.3,
            messages=messages,
        )
        content = response.choices[0].message.content or ""
        return AgentChatResponse(message=content.strip() or "No response generated.", actions=["chat"])
    except Exception:
        fallback_lines = [
            f"Project: {project.name}",
            f"Goal: {project.main_goal}",
            f"Current tags: {', '.join(tags) or '(none)'}",
            "The chat model is temporarily unavailable, but you can still use the current project context and recommendations shown in the page.",
        ]
        return AgentChatResponse(message="\n".join(fallback_lines), actions=["fallback"])


async def chat_with_project_agent(
    db: Session, project_id: int, message: str, history: Optional[List[AgentChatTurn]] = None
) -> AgentChatResponse:
    get_project_or_404(db, project_id)
    history = history or []
    intent = _parse_slash_command(message)

    if intent and intent.action == ACTION_GET_PROFILE:
        return _format_profile(db, project_id)

    if intent and intent.action == ACTION_ADD_TOPIC:
        if not intent.topic:
            return AgentChatResponse(
                message='I could not determine the topic to add. Use `/add-topic side "inference efficiency"`.',
                actions=[ACTION_ADD_TOPIC],
            )
        created = add_topic(
            db,
            project_id,
            TopicCreate(topic=intent.topic, kind=intent.kind, weight=1.0),
        )
        return AgentChatResponse(
            message=f"Added {created.kind} topic: {created.topic}",
            actions=[ACTION_ADD_TOPIC],
        )

    if intent and intent.action == ACTION_REFRESH_AND_LIST:
        project = get_project_or_404(db, project_id)
        result = await refresh_recommendations_for_project(
            db,
            project,
            limit_per_provider=intent.limit_per_provider,
        )
        response = _format_recommendations(db, project_id, ACTION_REFRESH_AND_LIST)
        stats = (
            f"\n\nRefresh stats:\n"
            f"queries={len(result.queries)}\n"
            f"fetched={result.fetched_candidates}\n"
            f"unique_candidates={result.unique_candidates}\n"
            f"analyzed={result.analyzed_candidates}"
        )
        if result.queries:
            stats += "\nused_queries:\n" + "\n".join(f"- {query}" for query in result.queries)
        response.message += stats
        if result.warnings:
            response.message += "\n\nWarnings:\n" + "\n".join(result.warnings)
        return response

    if intent and intent.action == ACTION_LIST_RECOMMENDATIONS:
        return _format_recommendations(db, project_id, ACTION_LIST_RECOMMENDATIONS)

    if intent and intent.action == ACTION_HELP:
        return AgentChatResponse(
            message=(
                "Slash commands:\n"
                "/profile\n"
                "/refresh [limit]\n"
                "/list\n"
                '/add-topic side "topic name"\n'
                '/add-topic main "topic name"\n'
                '/add-topic negative "topic name"\n'
                "/help"
            ),
            actions=[ACTION_HELP],
        )

    return await _conversational_response(db, project_id, message, history)
