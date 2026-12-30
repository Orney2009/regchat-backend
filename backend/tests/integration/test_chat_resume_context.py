from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from supabase_auth.types import User, UserResponse

from app.api import auth_deps
from app.api.deps import get_conversation_repo, get_document_repo, get_llm
from app.main import create_app

CHAT_URL = "/api/v1/chat/"
TOKEN = "alice-token"
ALICE_ID = "6b1f3c2e-8d4a-4f0e-9a7b-2c5d1e3f4a60"
COUNTRY_IDS = {"BEN": "country-ben", "TGO": "country-tgo"}
DOMAIN_IDS = {("country-ben", "urbanisme"): "domain-urbanisme-ben"}
URBANISM_CONVERSATION = "a3c1e5f7-9b2d-4e6f-8a0c-1b3d5f7e9a2c"
GENERAL_CONVERSATION = "f2e4d6c8-0a1b-4c3d-9e5f-7a6b8c0d2e4f"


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


class _FakeSupabase:
    auth = _FakeSupabaseAuth()


class _FakeConversationRepo:
    def __init__(self):
        self.conversations = {
            URBANISM_CONVERSATION: {
                "id": URBANISM_CONVERSATION,
                "user_id": ALICE_ID,
                "country_id": "country-ben",
                "domain_id": "domain-urbanisme-ben",
            },
            GENERAL_CONVERSATION: {
                "id": GENERAL_CONVERSATION,
                "user_id": ALICE_ID,
                "country_id": "country-ben",
                "domain_id": None,
            },
        }

    def get_country_id(self, country_code):
        if country_code not in COUNTRY_IDS:
            raise ValueError(f"Pays '{country_code}' introuvable en base.")
        return COUNTRY_IDS[country_code]

    def get_domain_id(self, country_id, domain_slug):
        if (country_id, domain_slug) not in DOMAIN_IDS:
            raise ValueError(f"Domaine '{domain_slug}' introuvable pour ce pays.")
        return DOMAIN_IDS[(country_id, domain_slug)]

    def create_conversation(self, country_id, domain_id=None, user_id=None, **_):
        conversation_id = str(uuid4())
        self.conversations[conversation_id] = {
            "id": conversation_id,
            "user_id": user_id,
            "country_id": country_id,
            "domain_id": domain_id,
        }
        return conversation_id

    def find_conversation(self, conversation_id):
        return self.conversations.get(conversation_id)

    def insert_message(self, conversation_id, role, content, **_):
        return "msg-id"


class _RecordingDocumentRepo:
    def __init__(self):
        self.searches = []

    def search_chunks(self, query_embedding, country_id, domain_id, threshold, top_k):
        self.searches.append({"country_id": country_id, "domain_id": domain_id})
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


@pytest.fixture
def doc_repo():
    return _RecordingDocumentRepo()


@pytest.fixture
def client(monkeypatch, doc_repo):
    monkeypatch.setattr(auth_deps, "get_supabase_client", lambda: _FakeSupabase())
    app = create_app()
    conv_repo = _FakeConversationRepo()
    app.dependency_overrides[get_conversation_repo] = lambda: conv_repo
    app.dependency_overrides[get_document_repo] = lambda: doc_repo
    app.dependency_overrides[get_llm] = lambda: _FakeLLM()
    with TestClient(app) as test_client:
        yield test_client


def _ask(client, **payload):
    return client.post(
        CHAT_URL,
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={"question": "Faut-il un permis de construire ?", **payload},
    )


def test_resumed_conversation_keeps_searching_its_domain(client, doc_repo):
    response = _ask(client, conversation_id=URBANISM_CONVERSATION)

    assert response.status_code == 200
    assert doc_repo.searches == [
        {"country_id": "country-ben", "domain_id": "domain-urbanisme-ben"}
    ]


def test_resumed_conversation_ignores_a_different_country_in_the_request(client, doc_repo):
    response = _ask(client, conversation_id=URBANISM_CONVERSATION, country="TGO")

    assert response.status_code == 200
    assert doc_repo.searches == [
        {"country_id": "country-ben", "domain_id": "domain-urbanisme-ben"}
    ]


def test_resumed_conversation_ignores_an_unknown_country_in_the_request(client, doc_repo):
    response = _ask(client, conversation_id=GENERAL_CONVERSATION, country="XXX")

    assert response.status_code == 200
    assert doc_repo.searches == [{"country_id": "country-ben", "domain_id": None}]


def test_new_conversation_searches_the_requested_country_and_domain(client, doc_repo):
    response = _ask(client, domain="urbanisme")

    assert response.status_code == 200
    assert doc_repo.searches == [
        {"country_id": "country-ben", "domain_id": "domain-urbanisme-ben"}
    ]


@pytest.mark.parametrize(
    "payload", [{"country": "XXX"}, {"domain": "inconnu"}], ids=["country", "domain"]
)
def test_new_conversation_with_unknown_reference_is_a_bad_request(client, doc_repo, payload):
    response = _ask(client, **payload)

    assert response.status_code == 400
    assert doc_repo.searches == []
