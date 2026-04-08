import asyncio

from app.models.schemas import PaperCandidate, ProjectCreate
from app.services.projects import create_project, get_project_or_404
from app.services.recommendations import RefreshResult, refresh_recommendations_for_project
from tests.conftest import build_test_session


class FailingProvider:
    name = "failing"

    async def search(self, query: str, limit: int = 10):
        raise RuntimeError("provider offline")


class WorkingProvider:
    name = "working"

    async def search(self, query: str, limit: int = 10):
        return [
            PaperCandidate(
                title="Test-Time Scaling for Reasoning",
                abstract="",
                authors=["Alice"],
                year=2025,
                source="arxiv",
                source_id="2501.12345",
                doi=None,
                url="https://arxiv.org/abs/2501.12345",
            )
        ]


def test_refresh_continues_when_one_provider_fails(monkeypatch):
    db = build_test_session()
    project = create_project(
        db,
        ProjectCreate(
            name="TTS",
            main_goal="test-time scaling reasoning",
            notes="",
        ),
    )
    monkeypatch.setattr(
        "app.services.recommendations.PROVIDERS",
        [FailingProvider(), WorkingProvider()],
    )

    result = asyncio.run(
        refresh_recommendations_for_project(
            db,
            get_project_or_404(db, project.id),
            limit_per_provider=5,
        )
    )

    assert isinstance(result, RefreshResult)
    assert len(result.recommendations) == 1
    assert len(result.warnings) == 1
    assert result.warnings[0] == "failing query failed"


def test_side_topic_label_is_not_used_when_project_has_no_side_topics(monkeypatch):
    db = build_test_session()
    project = create_project(
        db,
        ProjectCreate(
            name="TTS",
            main_goal="test-time scaling reasoning",
            notes="",
        ),
    )
    from app.db.models import Paper
    from app.services.dedupe import title_hash
    from app.services.rerank import _llm_rank

    paper = Paper(
        title="A paper",
        abstract="",
        authors="Alice",
        year=2025,
        source="arxiv",
        source_id="2501.00001",
        doi=None,
        url="https://arxiv.org/abs/2501.00001",
        title_norm_hash=title_hash("A paper"),
    )

    class FakeChoice:
        def __init__(self):
            self.message = type("M", (), {"content": '{"items":[{"paper_id":1,"label":"side_topic","score":80,"reason":"test"}]}'})()

    class FakeResponse:
        choices = [FakeChoice()]

    class FakeClient:
        class chat:
            class completions:
                @staticmethod
                async def create(**kwargs):
                    return FakeResponse()

    monkeypatch.setattr("app.services.rerank.build_async_llm_client", lambda: FakeClient())
    monkeypatch.setattr("app.services.rerank.get_settings", lambda: type("S", (), {"resolved_llm_model": "fake-model"})())

    import asyncio

    ranked = asyncio.run(_llm_rank(project, [paper]))
    assert ranked[0].label == "background"
