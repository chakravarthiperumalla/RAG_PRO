"""Chat: grounding, citations, persistence, and isolation."""
import io

from fastapi.testclient import TestClient

CHAT = "/api/chat"
UPLOAD = "/api/documents/upload"

RESUME = b"""SKILLS
Java, Spring Boot, MySQL, AWS, REST APIs

EXPERIENCE
Built twelve REST endpoints in Spring Boot at Nimbus Systems.
"""


def _upload_resume(client: TestClient) -> int:
    response = client.post(
        UPLOAD,
        files={"file": ("resume.txt", io.BytesIO(RESUME), "text/plain")},
        data={"document_type": "resume"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_chat_requires_authentication(client: TestClient) -> None:
    assert client.post(CHAT, json={"question": "Hello"}).status_code == 401


def test_empty_question_is_rejected(auth_client: TestClient) -> None:
    assert auth_client.post(CHAT, json={"question": ""}).status_code == 422


def test_answer_comes_back_with_citations(auth_client: TestClient) -> None:
    _upload_resume(auth_client)
    response = auth_client.post(CHAT, json={"question": "What are my skills?"})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["grounded"] is True
    assert body["answer"]
    assert len(body["sources"]) >= 1

    source = body["sources"][0]
    assert source["filename"] == "resume.txt"
    assert source["index"] == 1
    assert source["chunk_id"]
    assert source["content"]


def test_user_with_no_documents_gets_the_honest_answer(auth_client: TestClient) -> None:
    body = auth_client.post(CHAT, json={"question": "What are my skills?"}).json()

    assert body["grounded"] is False
    assert body["sources"] == []
    assert "couldn't find enough evidence" in body["answer"]


def test_a_session_is_created_and_reused(auth_client: TestClient) -> None:
    _upload_resume(auth_client)
    first = auth_client.post(CHAT, json={"question": "What are my skills?"}).json()
    second = auth_client.post(
        CHAT, json={"question": "And my experience?", "session_id": first["session_id"]}
    ).json()

    assert second["session_id"] == first["session_id"]


def test_history_persists_both_turns(auth_client: TestClient) -> None:
    _upload_resume(auth_client)
    session_id = auth_client.post(CHAT, json={"question": "What are my skills?"}).json()["session_id"]

    body = auth_client.get(f"{CHAT}/{session_id}").json()
    roles = [message["role"] for message in body["messages"]]
    assert roles == ["user", "assistant"]
    assert body["messages"][1]["sources"]


def test_session_title_comes_from_the_first_question(auth_client: TestClient) -> None:
    _upload_resume(auth_client)
    auth_client.post(CHAT, json={"question": "What are my skills?"})

    body = auth_client.get(CHAT).json()
    assert body["total"] == 1
    assert body["items"][0]["title"] == "What are my skills?"


def test_document_type_scoping_is_accepted(auth_client: TestClient) -> None:
    _upload_resume(auth_client)
    response = auth_client.post(
        CHAT, json={"question": "What are my skills?", "document_types": ["resume"]}
    )
    assert response.status_code == 200


def test_another_user_cannot_read_the_session(auth_client: TestClient, client: TestClient) -> None:
    _upload_resume(auth_client)
    session_id = auth_client.post(CHAT, json={"question": "What are my skills?"}).json()["session_id"]

    other = client.post(
        "/api/auth/register",
        json={"email": "eve@example.com", "password": "Str0ngPass!", "full_name": "Eve"},
    ).json()["access_token"]

    response = client.get(f"{CHAT}/{session_id}", headers={"Authorization": f"Bearer {other}"})
    assert response.status_code == 404


def test_another_users_documents_never_appear_in_sources(
    auth_client: TestClient, client: TestClient
) -> None:
    _upload_resume(auth_client)

    other = client.post(
        "/api/auth/register",
        json={"email": "eve2@example.com", "password": "Str0ngPass!", "full_name": "Eve"},
    ).json()["access_token"]

    body = client.post(
        CHAT,
        json={"question": "What are my skills?"},
        headers={"Authorization": f"Bearer {other}"},
    ).json()

    assert body["sources"] == []
    assert body["grounded"] is False


def test_deleting_a_session_removes_it(auth_client: TestClient) -> None:
    _upload_resume(auth_client)
    session_id = auth_client.post(CHAT, json={"question": "Skills?"}).json()["session_id"]

    assert auth_client.delete(f"{CHAT}/{session_id}").status_code == 204
    assert auth_client.get(f"{CHAT}/{session_id}").status_code == 404


def test_unknown_session_is_404(auth_client: TestClient) -> None:
    assert auth_client.get(f"{CHAT}/9999").status_code == 404
