"""Upload, processing, listing, isolation, and deletion."""
import io

from fastapi.testclient import TestClient

UPLOAD = "/api/documents/upload"
LIST = "/api/documents"

RESUME = b"""SKILLS
Java, Spring Boot, MySQL, AWS

EXPERIENCE
Software Engineer at Nimbus. Built REST endpoints in Spring Boot.

EDUCATION
B.Tech Computer Science, 2021
"""


def _upload(client: TestClient, name: str = "resume.txt", data: bytes = RESUME,
            document_type: str = "resume"):
    return client.post(
        UPLOAD,
        files={"file": (name, io.BytesIO(data), "text/plain")},
        data={"document_type": document_type},
    )


def test_upload_requires_authentication(client: TestClient) -> None:
    assert _upload(client).status_code == 401


def test_upload_processes_and_reports_chunks(auth_client: TestClient) -> None:
    response = _upload(auth_client)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["processing_status"] == "completed"
    assert body["chunk_count"] >= 3
    assert body["document_type"] == "resume"
    assert body["filename"] == "resume.txt"


def test_unsupported_file_type_is_rejected(auth_client: TestClient) -> None:
    response = _upload(auth_client, name="virus.exe", data=b"MZ\x90\x00")
    assert response.status_code == 422
    assert response.json()["error"]["code"] in {"document_parse_error", "validation_error"}


def test_empty_file_is_rejected(auth_client: TestClient) -> None:
    response = _upload(auth_client, name="empty.txt", data=b"   \n  ")
    assert response.status_code == 422


def test_oversized_file_is_rejected(auth_client: TestClient) -> None:
    response = _upload(auth_client, name="huge.txt", data=b"x" * (11 * 1024 * 1024))
    assert response.status_code == 400
    assert "size" in response.json()["error"]["message"].lower()


def test_invalid_document_type_is_rejected(auth_client: TestClient) -> None:
    response = _upload(auth_client, document_type="not_a_type")
    assert response.status_code == 422


def test_list_returns_uploaded_documents(auth_client: TestClient) -> None:
    _upload(auth_client)
    _upload(auth_client, name="jd.txt", data=b"REQUIRED SKILLS\nKubernetes",
            document_type="job_description")

    body = auth_client.get(LIST).json()
    assert body["total"] == 2


def test_list_filters_by_type(auth_client: TestClient) -> None:
    _upload(auth_client)
    _upload(auth_client, name="jd.txt", data=b"REQUIRED SKILLS\nKubernetes",
            document_type="job_description")

    body = auth_client.get(f"{LIST}?document_type=job_description").json()
    assert body["total"] == 1
    assert body["items"][0]["document_type"] == "job_description"


def test_list_searches_by_filename(auth_client: TestClient) -> None:
    _upload(auth_client)
    _upload(auth_client, name="jd.txt", data=b"REQUIRED SKILLS\nKubernetes",
            document_type="job_description")

    body = auth_client.get(f"{LIST}?search=jd").json()
    assert body["total"] == 1


def test_detail_includes_chunk_previews(auth_client: TestClient) -> None:
    document_id = _upload(auth_client).json()["id"]
    body = auth_client.get(f"{LIST}/{document_id}").json()
    assert body["id"] == document_id
    assert len(body["chunks"]) >= 3
    assert any(chunk["section"] == "Skills" for chunk in body["chunks"])


def test_another_user_cannot_read_the_document(auth_client: TestClient, client: TestClient) -> None:
    document_id = _upload(auth_client).json()["id"]

    other = client.post(
        "/api/auth/register",
        json={"email": "mallory@example.com", "password": "Str0ngPass!", "full_name": "M"},
    ).json()["access_token"]

    response = client.get(f"{LIST}/{document_id}", headers={"Authorization": f"Bearer {other}"})
    assert response.status_code == 404


def test_another_user_cannot_delete_the_document(auth_client: TestClient, client: TestClient) -> None:
    document_id = _upload(auth_client).json()["id"]

    other = client.post(
        "/api/auth/register",
        json={"email": "mallory2@example.com", "password": "Str0ngPass!", "full_name": "M"},
    ).json()["access_token"]

    response = client.delete(f"{LIST}/{document_id}", headers={"Authorization": f"Bearer {other}"})
    assert response.status_code == 404
    assert auth_client.get(f"{LIST}/{document_id}").status_code == 200


def test_delete_removes_document_and_chunks(auth_client: TestClient) -> None:
    document_id = _upload(auth_client).json()["id"]
    assert auth_client.delete(f"{LIST}/{document_id}").status_code == 204
    assert auth_client.get(f"{LIST}/{document_id}").status_code == 404
    assert auth_client.get(LIST).json()["total"] == 0


def test_missing_document_is_404(auth_client: TestClient) -> None:
    assert auth_client.get(f"{LIST}/9999").status_code == 404
