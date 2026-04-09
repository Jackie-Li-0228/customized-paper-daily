from fastapi.testclient import TestClient
from uuid import uuid4

from app.main import app


def test_root_page_is_available():
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "Customized Paper Daily" in response.text
    assert "Project Assistant" in response.text
    assert "Paper Library" in response.text
    assert "Sort by score" in response.text
    assert "Backfill citations" in response.text


def test_projects_list_endpoint_exists():
    client = TestClient(app)
    response = client.get("/projects")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_project_detail_includes_generated_tags():
    client = TestClient(app)
    create_response = client.post(
        "/projects",
        json={
            "name": "demo",
            "main_goal": "Track robot view synthesis papers",
            "notes": "",
        },
    )
    project_id = create_response.json()["id"]
    detail_response = client.get(f"/projects/{project_id}")
    assert detail_response.status_code == 200
    assert "generated_tags" in detail_response.json()


def test_agent_chat_accepts_history_payload():
    client = TestClient(app)
    create_response = client.post(
        "/projects",
        json={
            "name": "demo",
            "main_goal": "Track robot view synthesis papers",
            "notes": "",
        },
    )
    project_id = create_response.json()["id"]
    response = client.post(
        "/agent/chat",
        json={
            "project_id": project_id,
            "message": "What should I ask next?",
            "history": [{"role": "user", "content": "Summarize this project"}],
        },
    )
    assert response.status_code == 200
    assert "message" in response.json()


def test_paper_library_endpoint_returns_only_handled_items():
    client = TestClient(app)
    create_response = client.post(
        "/projects",
        json={
            "name": "demo",
            "main_goal": "Track robot view synthesis papers",
            "notes": "",
        },
    )
    project_id = create_response.json()["id"]

    from app.db.base import SessionLocal
    from app.db.models import Paper, Recommendation
    from app.services.dedupe import title_hash
    unique = uuid4().hex[:8]

    db = SessionLocal()
    paper_saved = Paper(
        title="Saved Paper",
        abstract="",
        authors="Alice",
        year=2025,
        publication_date="2025-01-01",
        source="arxiv",
        source_id=f"ui-library-saved-{unique}",
        doi=None,
        url="https://arxiv.org/abs/2501.00001",
        title_norm_hash=title_hash("Saved Paper"),
    )
    paper_new = Paper(
        title="New Paper",
        abstract="",
        authors="Bob",
        year=2025,
        publication_date="2025-01-02",
        source="openalex",
        source_id=f"ui-library-{unique}",
        doi=f"10.1000/ui-library-example-{unique}",
        url="https://openalex.org/W123",
        title_norm_hash=title_hash("New Paper"),
    )
    db.add(paper_saved)
    db.add(paper_new)
    db.commit()
    db.refresh(paper_saved)
    db.refresh(paper_new)
    db.add(Recommendation(project_id=project_id, paper_id=paper_saved.id, reason="saved", score=1.0, status="new", starred=True))
    db.add(Recommendation(project_id=project_id, paper_id=paper_new.id, reason="new", score=1.0, status="new"))
    db.commit()
    db.close()

    response = client.get(f"/recommendations/project/{project_id}/library?status=all")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 1
    assert payload[0]["starred"] is True


def test_recommendations_endpoint_accepts_sort_parameter():
    client = TestClient(app)
    create_response = client.post(
        "/projects",
        json={
            "name": "demo",
            "main_goal": "Track robot view synthesis papers",
            "notes": "",
        },
    )
    project_id = create_response.json()["id"]
    response = client.get(f"/recommendations/project/{project_id}?sort_by=date")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
