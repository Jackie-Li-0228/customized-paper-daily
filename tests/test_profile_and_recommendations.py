from app.db.models import Paper, Recommendation
from app.models.schemas import ProjectCreate, TopicCreate
from app.services.dedupe import title_hash
from app.services.profile import build_project_query_profile
from app.services.projects import add_topic, create_project, get_project_or_404
from app.services.recommendations import (
    already_recommended,
    score_paper_for_project,
    update_recommendation_status,
    upsert_paper,
)
from app.models.schemas import PaperCandidate
from tests.conftest import build_test_session


def test_build_project_query_profile_collects_main_side_and_negative_topics():
    db = build_test_session()
    project = create_project(
        db,
        ProjectCreate(name="TTS", main_goal="Improve test-time scaling for reasoning", notes=""),
    )
    add_topic(db, project.id, TopicCreate(topic="test-time scaling", kind="main", weight=1.0))
    add_topic(db, project.id, TopicCreate(topic="inference efficiency", kind="side", weight=0.8))
    add_topic(db, project.id, TopicCreate(topic="multimodal", kind="negative", weight=1.0))

    profile = build_project_query_profile(get_project_or_404(db, project.id))
    assert "Improve test-time scaling for reasoning" in profile.main_query
    assert "test-time scaling" in profile.main_query
    assert profile.side_queries == ["inference efficiency"]
    assert profile.exclude_terms == ["multimodal"]


def test_score_paper_for_project_prefers_main_and_side_topics():
    db = build_test_session()
    project = create_project(
        db,
        ProjectCreate(name="TTS", main_goal="Improve test-time scaling for reasoning", notes=""),
    )
    add_topic(db, project.id, TopicCreate(topic="test-time scaling", kind="main", weight=1.0))
    add_topic(db, project.id, TopicCreate(topic="inference efficiency", kind="side", weight=1.0))

    paper = Paper(
        title="Inference Efficiency in Test-Time Scaling",
        abstract="This paper studies test-time scaling with efficiency constraints.",
        authors="Alice",
        year=2025,
        source="arxiv",
        source_id="2501.00001",
        doi=None,
        url="https://arxiv.org/abs/2501.00001",
        title_norm_hash=title_hash("Inference Efficiency in Test-Time Scaling"),
    )

    score, reason, tag = score_paper_for_project(get_project_or_404(db, project.id), paper)
    assert score >= 7.0
    assert "matched main topics" in reason
    assert tag == "both"


def test_upsert_and_recommendation_feedback_flow():
    db = build_test_session()
    project = create_project(
        db,
        ProjectCreate(name="TTS", main_goal="Improve test-time scaling for reasoning", notes=""),
    )
    paper = upsert_paper(
        db,
        PaperCandidate(
            title="A New Test-Time Scaling Paper",
            abstract="",
            authors=["Alice"],
            year=2025,
            publication_date="2025-01-15",
            source="arxiv",
            source_id="2501.00002",
            doi=None,
            url="https://arxiv.org/abs/2501.00002",
            venue_name="NeurIPS",
            venue_type="conference",
            publisher="NeurIPS Foundation",
            ccf_rank="A",
            ccf_category="AI",
            venue_metadata_source="openalex",
        ),
    )
    assert not already_recommended(db, project.id, paper.id)
    assert paper.publication_date == "2025-01-15"
    assert paper.venue_name == "NeurIPS"
    assert paper.ccf_rank == "A"

    recommendation = Recommendation(
        project_id=project.id,
        paper_id=paper.id,
        reason="matched main topic",
        score=5.0,
        status="new",
    )
    db.add(recommendation)
    db.commit()
    db.refresh(recommendation)

    assert already_recommended(db, project.id, paper.id)

    updated = update_recommendation_status(db, recommendation.id, "saved")
    assert updated.status == "saved"
