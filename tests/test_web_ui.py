from fastapi.testclient import TestClient

from app.main import app


def test_root_page_is_available():
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "Customized Paper Daily" in response.text
    assert "Project Assistant" in response.text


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
