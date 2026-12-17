import logging
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from supabase_auth.errors import AuthApiError
from supabase_auth.types import User, UserResponse

from app.api import auth_deps
from app.api.deps import get_conversation_repo, get_document_repo
from app.api.v1 import admin
from app.main import create_app

UPLOAD_URL = "/api/v1/admin/documents/upload"
ADMIN_TOKEN = "admin-token"
MEMBER_TOKEN = "member-token"
SELF_PROCLAIMED_ADMIN_TOKEN = "self-proclaimed-admin-token"


def _user(user_id, app_metadata, user_metadata):
    return User(
        id=user_id,
        email=f"{user_id}@example.com",
        aud="authenticated",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        app_metadata=app_metadata,
        user_metadata=user_metadata,
    )


USERS_BY_TOKEN = {
    ADMIN_TOKEN: _user("admin", app_metadata={"role": "admin"}, user_metadata={}),
    MEMBER_TOKEN: _user("member", app_metadata={}, user_metadata={}),
    SELF_PROCLAIMED_ADMIN_TOKEN: _user("sneaky", app_metadata={}, user_metadata={"role": "admin"}),
}


class _FakeSupabaseAuth:
    def get_user(self, token):
        if token not in USERS_BY_TOKEN:
            raise AuthApiError("invalid JWT", 403, "bad_jwt")
        return UserResponse(user=USERS_BY_TOKEN[token])


class _FakeSupabase:
    auth = _FakeSupabaseAuth()


class _FakeConversationRepo:
    def get_country_id(self, country_code):
        return "country-ben-uuid"

    def get_domain_id(self, country_id, domain):
        return "domain-uuid"


class _RecordingDocumentRepo:
    def __init__(self):
        self.created = []
        self.uploaded = []

    def get_or_create_document(self, **kwargs):
        self.created.append(kwargs)
        return "doc-123"

    def upload_pdf_to_storage(self, file_content, document_id, reference_number):
        self.uploaded.append(document_id)
        return f"{document_id}/{reference_number}.pdf"


class _RecordingIngestionTask:
    def __init__(self):
        self.queued = []

    def delay(self, document_id):
        self.queued.append(document_id)


@pytest.fixture
def doc_repo():
    return _RecordingDocumentRepo()


@pytest.fixture
def ingestion_task(monkeypatch):
    task = _RecordingIngestionTask()
    monkeypatch.setattr(admin, "process_document_ingestion", task)
    return task


@pytest.fixture
def client(monkeypatch, doc_repo, ingestion_task):
    monkeypatch.setattr(auth_deps, "get_supabase_client", lambda: _FakeSupabase())
    app = create_app()
    app.dependency_overrides[get_conversation_repo] = lambda: _FakeConversationRepo()
    app.dependency_overrides[get_document_repo] = lambda: doc_repo
    with TestClient(app) as test_client:
        yield test_client


def _upload(client, token=None, doc_type="Loi"):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.post(
        UPLOAD_URL,
        headers=headers,
        files={"file": ("loi.pdf", b"%PDF-1.4 fake", "application/pdf")},
        data={"reference_number": "Loi-2023-01", "title": "Code", "doc_type": doc_type},
    )


def _assert_nothing_happened(doc_repo, ingestion_task):
    assert doc_repo.created == []
    assert doc_repo.uploaded == []
    assert ingestion_task.queued == []


def test_anonymous_upload_is_rejected_without_side_effects(client, doc_repo, ingestion_task):
    response = _upload(client)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    _assert_nothing_happened(doc_repo, ingestion_task)


def test_upload_with_invalid_token_is_rejected(client, doc_repo, ingestion_task):
    response = _upload(client, token="forged-token")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    _assert_nothing_happened(doc_repo, ingestion_task)


def test_upload_by_regular_user_is_forbidden(client, doc_repo, ingestion_task):
    response = _upload(client, token=MEMBER_TOKEN)

    assert response.status_code == 403
    assert response.json() == {"detail": "Accès réservé aux administrateurs"}
    _assert_nothing_happened(doc_repo, ingestion_task)


def test_role_in_user_metadata_does_not_grant_admin(client, doc_repo, ingestion_task):
    response = _upload(client, token=SELF_PROCLAIMED_ADMIN_TOKEN)

    assert response.status_code == 403
    assert response.json() == {"detail": "Accès réservé aux administrateurs"}
    _assert_nothing_happened(doc_repo, ingestion_task)


def test_admin_upload_is_saved_and_queued(client, doc_repo, ingestion_task):
    response = _upload(client, token=ADMIN_TOKEN)

    assert response.status_code == 200
    assert response.json() == {
        "status": "queued",
        "message": "Le document a été sauvegardé. L'indexation est en file d'attente.",
        "document_id": "doc-123",
        "storage_path": "doc-123/Loi-2023-01.pdf",
    }
    assert len(doc_repo.created) == 1
    assert doc_repo.uploaded == ["doc-123"]
    assert ingestion_task.queued == ["doc-123"]


def test_document_type_is_stored_as_the_site_filters_it(client, doc_repo):
    response = _upload(client, token=ADMIN_TOKEN, doc_type="Arrêté")

    assert response.status_code == 200
    assert doc_repo.created[0]["doc_type"] == "arrete"


def test_unknown_document_type_is_rejected_without_side_effects(client, doc_repo, ingestion_task):
    response = _upload(client, token=ADMIN_TOKEN, doc_type="Ordonnance")

    assert response.status_code == 422
    assert "loi, decret, arrete" in response.json()["detail"]
    _assert_nothing_happened(doc_repo, ingestion_task)


# Lu dans le schéma OpenAPI plutôt que dans app.routes : FastAPI y garde les
# routeurs inclus sous forme non dépliée, la liste serait vide.
ADMIN_ROUTES = [
    (method.upper(), path)
    for path, operations in create_app().openapi()["paths"].items()
    if path.startswith("/api/v1/admin")
    for method in operations
]


def test_admin_routes_are_discovered():
    assert ("POST", UPLOAD_URL) in ADMIN_ROUTES


@pytest.mark.parametrize(("method", "path"), ADMIN_ROUTES)
def test_every_admin_route_rejects_anonymous_requests(client, method, path):
    response = client.request(method, path)

    assert response.status_code == 401


SECRET = "postgres://service_role:s3cr3t@db.internal:5432"


class _FailingStorageDocumentRepo(_RecordingDocumentRepo):
    def upload_pdf_to_storage(self, file_content, document_id, reference_number):
        raise RuntimeError(f"storage unreachable at {SECRET}")


class _BrokerDownTask:
    def delay(self, document_id):
        raise ConnectionError(f"redis refused at {SECRET}")


def test_internal_failure_is_logged_without_leaking_details(
    client, monkeypatch, caplog
):
    client.app.dependency_overrides[get_document_repo] = lambda: _FailingStorageDocumentRepo()

    with caplog.at_level(logging.ERROR, logger="app.api.v1.admin"):
        response = _upload(client, token=ADMIN_TOKEN)

    assert response.status_code == 500
    assert SECRET not in response.text
    assert "storage unreachable" not in response.text
    assert any(r.exc_info and SECRET in str(r.exc_info[1]) for r in caplog.records)


def test_queue_failure_is_logged_without_leaking_details(client, monkeypatch, caplog):
    monkeypatch.setattr(admin, "process_document_ingestion", _BrokerDownTask())

    with caplog.at_level(logging.ERROR, logger="app.api.v1.admin"):
        response = _upload(client, token=ADMIN_TOKEN)

    assert response.status_code == 500
    assert SECRET not in response.text
    assert "redis" not in response.text
    assert any(r.exc_info and SECRET in str(r.exc_info[1]) for r in caplog.records)
