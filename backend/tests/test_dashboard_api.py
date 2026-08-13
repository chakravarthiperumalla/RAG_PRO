"""Dashboard counts, scoped strictly to the signed-in user."""
import io

from fastapi.testclient import TestClient

DASHBOARD = "/api/dashboard"


def _upload(client: TestClient, name: str, document_type: str) -> None:
    response = client.post(
        "/api/documents/upload",
        files={"file": (name, io.BytesIO(b"SKILLS\nJava and Spring Boot"), "text/plain")},
        data={"document_type": document_type},
    )
    assert response.status_code == 201, response.text


def test_dashboard_requires_authentication(client: TestClient) -> None:
    assert client.get(DASHBOARD).status_code == 401


def test_empty_dashboard_is_all_zeros(auth_client: TestClient) -> None:
    body = auth_client.get(DASHBOARD).json()
    assert body["total_documents"] == 0
    assert body["total_chunks"] == 0
    assert body["recent_documents"] == []


def test_counts_reflect_uploads(auth_client: TestClient) -> None:
    _upload(auth_client, "resume.txt", "resume")
    _upload(auth_client, "jd.txt", "job_description")

    body = auth_client.get(DASHBOARD).json()
    assert body["total_documents"] == 2
    assert body["resumes"] == 1
    assert body["job_descriptions"] == 1
    assert body["total_chunks"] > 0
    assert len(body["recent_documents"]) == 2


def test_chat_sessions_are_counted(auth_client: TestClient) -> None:
    _upload(auth_client, "resume.txt", "resume")
    auth_client.post("/api/chat", json={"question": "What are my skills?"})

    body = auth_client.get(DASHBOARD).json()
    assert body["chat_sessions"] == 1
    assert len(body["recent_sessions"]) == 1


def test_another_users_documents_are_not_counted(auth_client: TestClient, client: TestClient) -> None:
    _upload(auth_client, "resume.txt", "resume")

    other = client.post(
        "/api/auth/register",
        json={"email": "zoe@example.com", "password": "Str0ngPass!", "full_name": "Zoe"},
    ).json()["access_token"]

    body = client.get(DASHBOARD, headers={"Authorization": f"Bearer {other}"}).json()
    assert body["total_documents"] == 0
    assert body["total_chunks"] == 0
