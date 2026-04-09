from fastapi.testclient import TestClient

from app.main import app


def test_refresh_job_status_endpoint_not_found_for_missing_task():
    client = TestClient(app)
    create_response = client.post(
        "/projects",
        json={
            "name": "demo",
            "main_goal": "track test-time scaling",
            "notes": "",
        },
    )
    project_id = create_response.json()["id"]
    status_response = client.get(f"/projects/{project_id}/refresh/status/missing-task")
    assert status_response.status_code == 404


def test_citation_backfill_status_endpoint_not_found_for_missing_task():
    client = TestClient(app)
    create_response = client.post(
        "/projects",
        json={
            "name": "demo",
            "main_goal": "track test-time scaling",
            "notes": "",
        },
    )
    project_id = create_response.json()["id"]
    status_response = client.get(f"/projects/{project_id}/backfill-citations/status/missing-task")
    assert status_response.status_code == 404
