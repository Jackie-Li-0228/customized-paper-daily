from app.db.models import Paper
from app.models.schemas import PaperCandidate, ProjectCreate, TopicCreate
from app.services.dedupe import title_hash
from app.services.projects import add_topic, create_project, get_project_or_404
from app.services.recommendations import _is_arxiv_preferred_project, score_paper_for_project, upsert_paper
from tests.conftest import build_test_session


def test_ai_project_is_marked_as_arxiv_preferred():
    db = build_test_session()
    project = create_project(
        db,
        ProjectCreate(
            name="Reasoning",
            main_goal="Track test-time scaling for large language model reasoning",
            notes="",
        ),
    )
    add_topic(db, project.id, TopicCreate(topic="reasoning", kind="main", weight=1.0))
    assert _is_arxiv_preferred_project(get_project_or_404(db, project.id)) is True


def test_robotics_project_is_marked_as_arxiv_preferred():
    db = build_test_session()
    project = create_project(
        db,
        ProjectCreate(
            name="EgoGripper",
            main_goal="希望生成机器人夹爪视角的视频并用于下游训练",
            notes="",
        ),
    )
    add_topic(db, project.id, TopicCreate(topic="robot gripper view generation", kind="main", weight=1.0))
    assert _is_arxiv_preferred_project(get_project_or_404(db, project.id)) is True


def test_arxiv_candidate_overwrites_existing_openalex_duplicate():
    db = build_test_session()
    openalex = upsert_paper(
        db,
        PaperCandidate(
            title="Inference-Time Scaling for Reasoning",
            abstract="short abstract",
            authors=["Alice"],
            year=2025,
            source="openalex",
            source_id="W123",
            doi=None,
            url="https://openalex.org/W123",
        ),
    )
    result = upsert_paper(
        db,
        PaperCandidate(
            title="Inference Time Scaling for Reasoning",
            abstract="longer arxiv abstract",
            authors=["Alice"],
            year=2025,
            source="arxiv",
            source_id="2501.12345",
            doi=None,
            url="https://arxiv.org/abs/2501.12345",
        ),
    )
    assert result.id == openalex.id
    assert result.source == "arxiv"
    assert result.source_id == "2501.12345"
    assert result.url == "https://arxiv.org/abs/2501.12345"


def test_arxiv_gets_small_bonus_for_ai_project():
    db = build_test_session()
    project = create_project(
        db,
        ProjectCreate(
            name="Reasoning",
            main_goal="Track reasoning improvements in large language models",
            notes="",
        ),
    )
    add_topic(db, project.id, TopicCreate(topic="reasoning", kind="main", weight=1.0))

    arxiv_paper = Paper(
        title="Reasoning with Test-Time Scaling",
        abstract="reasoning improvements",
        authors="Alice",
        year=2025,
        source="arxiv",
        source_id="2501.00001",
        doi=None,
        url="https://arxiv.org/abs/2501.00001",
        title_norm_hash=title_hash("Reasoning with Test-Time Scaling"),
    )
    openalex_paper = Paper(
        title="Reasoning with Test-Time Scaling",
        abstract="reasoning improvements",
        authors="Alice",
        year=2025,
        source="openalex",
        source_id="W1",
        doi="10.1234/example",
        url="https://openalex.org/W1",
        title_norm_hash=title_hash("Reasoning with Test-Time Scaling"),
    )

    arxiv_score, _, _ = score_paper_for_project(get_project_or_404(db, project.id), arxiv_paper)
    openalex_score, _, _ = score_paper_for_project(get_project_or_404(db, project.id), openalex_paper)
    assert arxiv_score > openalex_score
