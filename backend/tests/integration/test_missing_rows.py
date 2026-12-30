"""
Lignes absentes en base : le dépôt réel dialogue ici avec un faux PostgREST
(transport HTTP simulé), car c'est la réponse 406 de PostgREST à `.single()`
sur zéro ligne qui provoquait les erreurs 500.
"""

import json
from datetime import datetime, timezone
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from postgrest import SyncPostgrestClient
from supabase_auth.types import User, UserResponse

from app.api import auth_deps
from app.api.deps import get_document_repo, get_llm
from app.main import create_app
from app.repositories import conversation_repo, document_repo, sheet_repo
from app.repositories.document_repo import DocumentRepository

TOKEN = "alice-token"
ALICE_ID = "6b1f3c2e-8d4a-4f0e-9a7b-2c5d1e3f4a60"
BOB_ID = "0e9d8c7b-6a5f-4e3d-8c2b-1a0f9e8d7c6b"
ALICE_CONVERSATION = "a3c1e5f7-9b2d-4e6f-8a0c-1b3d5f7e9a2c"
BOB_CONVERSATION = "c7d9e1f3-5a6b-4c8d-a0e2-4f6a8b0c2d4e"
NOT_FOUND = {"detail": "Conversation introuvable ou vous n'y avez pas accès"}
ALICE_SHEET = "5e7a9c1b-3d5f-4a7b-9c1d-3e5f7a9b1c3d"
BOB_SHEET = "9b1d3f5a-7c9e-4b1d-8f3a-5c7e9a1b3d5f"
SHEET_NOT_FOUND = {"detail": "Fiche introuvable ou vous n'y avez pas accès."}


class _FakePostgrest:
    """Sous-ensemble de PostgREST utilisé par les dépôts : filtres `eq`, `limit`, `select`, insert."""

    def __init__(self, tables):
        self.tables = tables

    def handle(self, request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        rows = self.tables.setdefault(table, [])
        if request.method == "POST":
            row = {"id": str(uuid4()), **json.loads(request.content)}
            rows.append(row)
            return httpx.Response(201, json=[row])

        params = request.url.params
        selected = [
            row
            for row in rows
            if all(
                str(row.get(column)) == value.removeprefix("eq.")
                for column, value in params.multi_items()
                if value.startswith("eq.")
            )
        ]
        if "limit" in params:
            selected = selected[: int(params["limit"])]
        columns = params.get("select", "*")
        if columns != "*":
            names = [name.strip() for name in columns.split(",")]
            selected = [{name: row.get(name) for name in names} for row in selected]

        if request.headers["accept"] == "application/vnd.pgrst.object+json":
            if len(selected) != 1:
                return httpx.Response(
                    406,
                    json={
                        "code": "PGRST116",
                        "details": f"The result contains {len(selected)} rows",
                        "hint": None,
                        "message": "JSON object requested, multiple (or no) rows returned",
                    },
                )
            return httpx.Response(200, json=selected[0])
        return httpx.Response(200, json=selected)


class _FakeBucket:
    def create_signed_url(self, path, expires_in):
        return {"signedURL": f"http://storage.test/{path}"}


class _FakeStorage:
    def from_(self, bucket):
        return _FakeBucket()


class _FakeSupabaseClient:
    storage = _FakeStorage()

    def __init__(self, postgrest):
        self._client = SyncPostgrestClient(
            "http://postgrest.test",
            http_client=httpx.Client(
                base_url="http://postgrest.test",
                transport=httpx.MockTransport(postgrest.handle),
            ),
        )

    def table(self, name):
        return self._client.from_(name)


class _FakeSupabaseAuth:
    def get_user(self, token):
        return UserResponse(
            user=User(
                id=ALICE_ID,
                email="alice@example.com",
                aud="authenticated",
                created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                app_metadata={},
                user_metadata={},
            )
        )


class _FakeSupabaseAuthClient:
    auth = _FakeSupabaseAuth()


class _FakeDocumentRepo:
    def __init__(self):
        self.searches = []
        self.found = True

    def search_chunks(self, query_embedding, country_id, domain_id, threshold, top_k):
        self.searches.append({"country_id": country_id, "domain_id": domain_id})
        if not self.found:
            return []
        return [
            {
                "chunk_id": "chunk-1",
                "reference_number": "Loi-2022-30",
                "section_ref": "Art. 1",
                "section_title": "Objet",
                "similarity": 0.9,
                "content": "Le permis de construire est obligatoire.",
            }
        ]


class _FakeLLM:
    chat_model = "fake-model"

    def embed_query(self, query, dimensions=1536):
        return [0.0] * 3

    def generate_content(self, prompt, temperature=0.1, **kwargs):
        return {"text": "Réponse sourcée.", "prompt_tokens": 10, "completion_tokens": 5}


def _conversation(conversation_id, user_id, domain_id=None):
    return {
        "id": conversation_id,
        "user_id": user_id,
        "country_id": "country-ben",
        "domain_id": domain_id,
        "title": "Permis de construire",
        "session_language": "fr",
        "is_anonymous": False,
        "created_at": "2026-12-01T10:00:00+00:00",
        "updated_at": "2026-12-01T10:00:00+00:00",
    }


def _sheet(sheet_id, user_id):
    return {
        "id": sheet_id,
        "user_id": user_id,
        "title": "Permis de construire",
        "content_md": "# Permis de construire",
        "storage_path": f"{sheet_id}.pdf",
    }


@pytest.fixture
def postgrest():
    return _FakePostgrest(
        {
            "countries": [{"id": "country-ben", "code": "BEN"}],
            "regulatory_domains": [
                {"id": "domain-urbanisme", "country_id": "country-ben", "slug": "urbanisme"}
            ],
            "conversations": [
                _conversation(ALICE_CONVERSATION, ALICE_ID, domain_id="domain-urbanisme"),
                _conversation(BOB_CONVERSATION, BOB_ID),
            ],
            "messages": [],
            "generated_sheets": [_sheet(ALICE_SHEET, ALICE_ID), _sheet(BOB_SHEET, BOB_ID)],
            "source_documents": [],
        }
    )


@pytest.fixture
def doc_repo():
    return _FakeDocumentRepo()


@pytest.fixture
def client(monkeypatch, postgrest, doc_repo):
    monkeypatch.setattr(auth_deps, "get_supabase_client", lambda: _FakeSupabaseAuthClient())
    for repo_module in (conversation_repo, sheet_repo, document_repo):
        monkeypatch.setattr(
            repo_module, "get_supabase_client", lambda: _FakeSupabaseClient(postgrest)
        )
    app = create_app()
    app.dependency_overrides[get_document_repo] = lambda: doc_repo
    app.dependency_overrides[get_llm] = lambda: _FakeLLM()
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def _auth():
    return {"Authorization": f"Bearer {TOKEN}"}


def _ask(client, **payload):
    return client.post(
        "/api/v1/chat/",
        headers=_auth(),
        json={"question": "Faut-il un permis de construire ?", **payload},
    )


def test_owner_reads_their_conversation(client):
    response = client.get(f"/api/v1/conversations/{ALICE_CONVERSATION}", headers=_auth())

    assert response.status_code == 200
    assert response.json()["id"] == ALICE_CONVERSATION


@pytest.mark.parametrize(
    "conversation_id", [BOB_CONVERSATION, str(uuid4())], ids=["foreign", "unknown"]
)
def test_unreadable_conversation_is_not_found(client, conversation_id):
    response = client.get(f"/api/v1/conversations/{conversation_id}", headers=_auth())

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


@pytest.mark.parametrize(
    "payload", [{"country": "XXX"}, {"domain": "inconnu"}], ids=["country", "domain"]
)
def test_new_conversation_with_unknown_reference_is_a_bad_request(client, postgrest, payload):
    response = _ask(client, **payload)

    assert response.status_code == 400
    assert len(postgrest.tables["conversations"]) == 2


def test_new_conversation_is_stored_with_its_country_and_domain(client, postgrest):
    response = _ask(client, domain="urbanisme")

    assert response.status_code == 200
    stored = next(
        row
        for row in postgrest.tables["conversations"]
        if row["id"] == response.json()["conversation_id"]
    )
    assert (stored["country_id"], stored["domain_id"]) == ("country-ben", "domain-urbanisme")


def test_resumed_conversation_searches_its_stored_country_and_domain(client, doc_repo):
    response = _ask(client, conversation_id=ALICE_CONVERSATION, country="XXX")

    assert response.status_code == 200
    assert doc_repo.searches == [{"country_id": "country-ben", "domain_id": "domain-urbanisme"}]


def test_question_without_relevant_source_gets_the_fallback_answer(client, doc_repo, postgrest):
    doc_repo.found = False

    response = _ask(client)

    assert response.status_code == 200
    assert response.json()["sources"] == []
    assert response.json()["answer"].startswith("Je ne dispose pas de sources")
    assert [m["role"] for m in postgrest.tables["messages"]] == ["user", "assistant"]


def test_owner_reads_their_sheet(client):
    response = client.get(f"/api/v1/sheets/{ALICE_SHEET}", headers=_auth())

    assert response.status_code == 200
    assert response.json()["sheet_id"] == ALICE_SHEET


@pytest.mark.parametrize("sheet_id", [BOB_SHEET, str(uuid4())], ids=["foreign", "unknown"])
def test_unreadable_sheet_is_not_found(client, sheet_id):
    response = client.get(f"/api/v1/sheets/{sheet_id}", headers=_auth())

    assert response.status_code == 404
    assert response.json() == SHEET_NOT_FOUND


def test_unknown_document_raises_value_error(monkeypatch, postgrest):
    monkeypatch.setattr(
        document_repo, "get_supabase_client", lambda: _FakeSupabaseClient(postgrest)
    )

    with pytest.raises(ValueError, match="introuvable"):
        DocumentRepository().get_document_by_id(str(uuid4()))
