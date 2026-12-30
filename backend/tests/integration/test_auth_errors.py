import logging
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from supabase_auth.errors import AuthApiError, AuthRetryableError

from app.api import auth_deps
from app.api.deps import get_chat_service, get_conversation_repo, get_document_repo
from app.main import create_app

CHAT_URL = "/api/v1/chat/"
UPLOAD_URL = "/api/v1/admin/documents/upload"


class _FakeSupabaseAuth:
    def __init__(self):
        self.error = None

    def get_user(self, token):
        if self.error is not None:
            raise self.error
        return SimpleNamespace(
            user=SimpleNamespace(id="user-id", app_metadata={"role": "admin"})
        )


class _FakeSupabase:
    def __init__(self):
        self.auth = _FakeSupabaseAuth()


class _RecordingChatService:
    def __init__(self):
        self.calls = []

    def handle_chat(self, request, user_id=None, token_rejected=False):
        self.calls.append(user_id)
        return {
            "answer": "réponse",
            "conversation_id": "conv-1",
            "confidence": 0.9,
            "sources": [],
            "model_used": "fake",
        }


class _UnreachableRepo:
    def __getattr__(self, name):
        raise AssertionError("le dépôt ne doit pas être atteint sans authentification")


@pytest.fixture
def supabase(monkeypatch):
    fake = _FakeSupabase()
    monkeypatch.setattr(auth_deps, "get_supabase_client", lambda: fake)
    return fake


@pytest.fixture
def chat_service():
    return _RecordingChatService()


@pytest.fixture
def client(supabase, chat_service):
    app = create_app()
    app.dependency_overrides[get_chat_service] = lambda: chat_service
    app.dependency_overrides[get_conversation_repo] = lambda: _UnreachableRepo()
    app.dependency_overrides[get_document_repo] = lambda: _UnreachableRepo()
    with TestClient(app) as test_client:
        yield test_client


def _chat(client, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.post(CHAT_URL, headers=headers, json={"question": "Permis de construire ?"})


def _upload(client, token="some-token"):
    return client.post(
        UPLOAD_URL,
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("loi.pdf", b"%PDF-1.4 fake", "application/pdf")},
        data={"reference_number": "Loi-2023-01", "title": "Code", "doc_type": "Loi"},
    )


OUTAGES = [
    pytest.param(AuthRetryableError("Bad Gateway", 502), id="gotrue-5xx"),
    pytest.param(AuthApiError("Internal error", 500, None), id="gotrue-500"),
    pytest.param(httpx.ConnectError("connection refused"), id="network-down"),
]


def test_required_auth_rejects_invalid_token_with_401(client, supabase):
    supabase.auth.error = AuthApiError("invalid JWT", 403, "bad_jwt")

    response = _upload(client)

    assert response.status_code == 401


@pytest.mark.parametrize("outage", OUTAGES)
def test_required_auth_reports_auth_outage_as_503(client, supabase, caplog, outage):
    supabase.auth.error = outage

    with caplog.at_level(logging.ERROR, logger="app.api.auth_deps"):
        response = _upload(client)

    assert response.status_code == 503
    assert "Bad Gateway" not in response.text
    assert "connection refused" not in response.text
    assert any(r.name == "app.api.auth_deps" for r in caplog.records)


def test_optional_auth_treats_invalid_token_as_anonymous(client, supabase, chat_service):
    supabase.auth.error = AuthApiError("invalid JWT", 403, "bad_jwt")

    response = _chat(client, token="expired-token")

    assert response.status_code == 200
    assert chat_service.calls == [None]


@pytest.mark.parametrize("outage", OUTAGES)
def test_optional_auth_fails_with_503_on_auth_outage(
    client, supabase, chat_service, caplog, outage
):
    # Un utilisateur qui envoie un token veut que sa conversation soit rattachée
    # à son historique : la dégrader en anonyme la perdrait sans le prévenir.
    supabase.auth.error = outage

    with caplog.at_level(logging.ERROR, logger="app.api.auth_deps"):
        response = _chat(client, token="valid-token")

    assert response.status_code == 503
    assert chat_service.calls == []
    assert any(r.name == "app.api.auth_deps" for r in caplog.records)


def test_optional_auth_without_token_stays_anonymous(client, chat_service):
    response = _chat(client)

    assert response.status_code == 200
    assert chat_service.calls == [None]
