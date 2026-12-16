import pytest
from fastapi.testclient import TestClient

from app.api import auth_deps
from app.api.deps import get_chat_service
from app.core.config import settings
from app.main import create_app

UPLOAD_URL = "/api/v1/admin/documents/upload"
LIMIT = 1024


class _SupabaseThatMustNotBeCalled:
    class auth:
        @staticmethod
        def get_user(token):
            raise AssertionError("l'auth ne doit pas être consultée pour un corps refusé")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "MAX_ADMIN_REQUEST_BYTES", LIMIT)
    monkeypatch.setattr(auth_deps, "get_supabase_client", lambda: _SupabaseThatMustNotBeCalled())
    with TestClient(create_app()) as test_client:
        yield test_client


def _multipart(size):
    return {"file": ("loi.pdf", b"%" * size, "application/pdf")}


def test_oversized_upload_is_rejected_before_auth(client):
    response = client.post(
        UPLOAD_URL,
        headers={"Authorization": "Bearer any"},
        files=_multipart(LIMIT * 2),
        data={"reference_number": "Loi-1", "title": "Code", "doc_type": "Loi"},
    )

    assert response.status_code == 413


def test_oversized_chunked_upload_without_content_length_is_rejected(client):
    def chunks():
        yield (
            b"--b\r\n"
            b'Content-Disposition: form-data; name="file"; filename="loi.pdf"\r\n'
            b"Content-Type: application/pdf\r\n\r\n"
        )
        for _ in range(4):
            yield b"%" * LIMIT
        yield b"\r\n--b--\r\n"

    response = client.post(
        UPLOAD_URL,
        headers={"Content-Type": "multipart/form-data; boundary=b"},
        content=chunks(),
    )

    assert response.status_code == 413


def test_small_anonymous_upload_still_gets_401(client):
    response = client.post(
        UPLOAD_URL,
        files=_multipart(10),
        data={"reference_number": "Loi-1", "title": "Code", "doc_type": "Loi"},
    )

    assert response.status_code == 401


class _StubChatService:
    def handle_chat(self, request, user_id=None, token_rejected=False):
        return {
            "answer": "ok", "conversation_id": "c", "confidence": 1.0,
            "sources": [], "model_used": "fake",
        }


def test_limit_does_not_apply_outside_admin_routes(client):
    client.app.dependency_overrides[get_chat_service] = lambda: _StubChatService()

    response = client.post(
        "/api/v1/chat/",
        json={"question": "x" * (LIMIT * 2)},
    )

    assert response.status_code == 200
