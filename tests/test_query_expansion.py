from app.models.schemas import ProjectCreate, TopicCreate
from app.services.projects import add_topic, create_project, get_project_or_404
from app.services.providers.arxiv import _build_arxiv_query
from app.services.query_expansion import fallback_expand_queries
from tests.conftest import build_test_session


def test_fallback_queries_for_robotics_project_do_not_include_full_chinese_goal():
    db = build_test_session()
    project = create_project(
        db,
        ProjectCreate(
            name="EgoGripper",
            main_goal="希望能够探索一下合成数据的上限。完整的pipeline的话，可能是首先有一个可以生成机器人的主视角的模型，结合depth和camera extrinsics，生成机器人夹爪视角的视频。",
            notes="",
        ),
    )
    add_topic(db, project.id, TopicCreate(topic="novel view generation", kind="main", weight=1.0))
    add_topic(db, project.id, TopicCreate(topic="long video inpainting", kind="main", weight=1.0))
    add_topic(
        db,
        project.id,
        TopicCreate(topic="robot head camera to gripper camera video generation", kind="main", weight=1.0),
    )

    queries = fallback_expand_queries(get_project_or_404(db, project.id))
    assert queries
    assert all("希望能够探索一下合成数据的上限" not in query for query in queries)
    assert any("robot" in query.lower() for query in queries)


def test_arxiv_query_for_robotics_includes_cv_and_ro_categories():
    query = _build_arxiv_query("robot gripper view generation")
    assert "cat:cs.CV" in query
    assert "cat:cs.RO" in query
