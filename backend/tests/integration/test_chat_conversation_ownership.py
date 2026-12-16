from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from supabase_auth.errors import AuthApiError
from supabase_auth.types import User, UserResponse

from app.api import auth_deps
from app.api.deps import get_conversation_repo, get_document_repo, get_llm
from app.main import create_app

CHAT_URL = "/api/v1/chat/"
ALICE_TOKEN = "alice-token"
BOB_TOKEN = "bob-token"
ALICE_ID = "6b1f3c2e-8d4a-4f0e-9a7b-2c5d1e3f4a60"
BOB_ID = "0e9d8c7b-6a5f-4e3d-8c2b-1a0f9e8d7c6b"
ALICE_CONVERSATION = "a3c1e5f7-9b2d-4e6f-8a0c-1b3d5f7e9a2c"
ANONYMOUS_CONVERSATION = "f2e4d6c8-0a1b-4c3d-9e5f-7a6b8c0d2e4f"
BOB_CONVERSATION = "c7d9e1f3-5a6b-4c8d-a0e2-4f6a8b0c2d4e"
UNKNOWN_CONVERSATION = "9d8c7b6a-5f4e-4d3c-b2a1-0f9e8d7c6b5a"
NOT_FOUND = {"detail": "Conversation introuvable ou vous n'y avez pas accès"}


def _user(user_id):
    return User(
        id=user_id,
        email=f"{user_id}@example.com",
        aud="authenticated",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        app_metadata={},
        user_metadata={},
    )


USERS_BY_TOKEN = {ALICE_TOKEN: _user(ALICE_ID), BOB_TOKEN: _user(BOB_ID)}


class _FakeSupabaseAuth:
    def get_user(self, token):
        if token not in USERS_BY_TOKEN:
            raise AuthApiError("JWT invalide", 401, "bad_jwt")
        return UserResponse(user=USERS_BY_TOKEN[token])


class _FakeSupabase:
    auth = _FakeSupabaseAuth()


def _conversation(conversation_id, user_id, country_id="country-ben-uuid", domain_id=None):
    return {
        "id": conversation_id,
        "user_id": user_id,
        "country_id": country_id,
        "domain_id": domain_id,
    }


class _FakeConversationRepo:
    def __init__(self):
        self.conversations = {
            ALICE_CONVERSATION: _conversation(ALICE_CONVERSATION, ALICE_ID),
            ANONYMOUS_CONVERSATION: _conversation(ANONYMOUS_CONVERSATION, None),
            BOB_CONVERSATION: _conversation(BOB_CONVERSATION, BOB_ID),
        }
        self.messages = []

    def get_country_id(self, country_code):
        return "country-ben-uuid"

    def get_domain_id(self, country_id, domain_slug):
        return "domain-uuid"

    def create_conversation(self, country_id, domain_id=None, user_id=None, **_):
        conversation_id = str(uuid4())
        self.conversations[conversation_id] = _conversation(
            conversation_id, user_id, country_id, domain_id
        )
        return conversation_id

    def find_conversation(self, conversation_id):
        return self.conversations.get(conversation_id)

    def insert_message(
        self,
        conversation_id,
        role,
        content,
        cited_chunks=None,
        confidence_score=None,
        model_used=None,
        prompt_tokens=None,
        completion_tokens=None,
    ):
        self.messages.append((conversation_id, role))
        return f"msg-{len(self.messages)}"


class _FakeDocumentRepo:
    def search_chunks(self, query_embedding, country_id, domain_id, threshold, top_k):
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

    def __init__(self):
        self.calls = []

    def embed_query(self, query, dimensions=1536):
        self.calls.append("embed_query")
        return [0.0] * 3

    def generate_content(self, prompt, temperature=0.1, **kwargs):
        self.calls.append("generate_content")
        return {"text": "Réponse sourcée.", "prompt_tokens": 10, "completion_tokens": 5}


@pytest.fixture
def conv_repo():
    return _FakeConversationRepo()


@pytest.fixture
def llm():
    return _FakeLLM()


@pytest.fixture
def client(monkeypatch, conv_repo, llm):
    monkeypatch.setattr(auth_deps, "get_supabase_client", lambda: _FakeSupabase())
    app = create_app()
    app.dependency_overrides[get_conversation_repo] = lambda: conv_repo
    app.dependency_overrides[get_document_repo] = lambda: _FakeDocumentRepo()
    app.dependency_overrides[get_llm] = lambda: llm
    with TestClient(app) as test_client:
        yield test_client


def _ask(client, conversation_id=None, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    payload = {"question": "Faut-il un permis de construire ?"}
    if conversation_id:
        payload["conversation_id"] = conversation_id
    return client.post(CHAT_URL, headers=headers, json=payload)


def _assert_refused_without_side_effects(response, conv_repo, llm):
    assert response.status_code == 404
    assert response.json() == NOT_FOUND
    assert conv_repo.messages == []
    assert llm.calls == []


def test_user_cannot_write_into_another_users_conversation(client, conv_repo, llm):
    response = _ask(client, ALICE_CONVERSATION, token=BOB_TOKEN)

    _assert_refused_without_side_effects(response, conv_repo, llm)


def test_anonymous_caller_cannot_write_into_a_users_conversation(client, conv_repo, llm):
    response = _ask(client, ALICE_CONVERSATION)

    _assert_refused_without_side_effects(response, conv_repo, llm)


def test_unknown_conversation_is_reported_like_a_foreign_one(client, conv_repo, llm):
    response = _ask(client, str(uuid4()), token=ALICE_TOKEN)

    _assert_refused_without_side_effects(response, conv_repo, llm)


def test_owner_can_continue_their_conversation(client, conv_repo):
    response = _ask(client, ALICE_CONVERSATION, token=ALICE_TOKEN)

    assert response.status_code == 200
    assert response.json()["conversation_id"] == ALICE_CONVERSATION
    assert conv_repo.messages == [(ALICE_CONVERSATION, "user"), (ALICE_CONVERSATION, "assistant")]


def test_anonymous_caller_can_continue_an_anonymous_conversation(client, conv_repo):
    response = _ask(client, ANONYMOUS_CONVERSATION)

    assert response.status_code == 200
    assert conv_repo.messages == [
        (ANONYMOUS_CONVERSATION, "user"),
        (ANONYMOUS_CONVERSATION, "assistant"),
    ]


def test_user_who_logs_in_mid_chat_keeps_their_anonymous_conversation(client, conv_repo):
    response = _ask(client, ANONYMOUS_CONVERSATION, token=ALICE_TOKEN)

    assert response.status_code == 200
    assert response.json()["conversation_id"] == ANONYMOUS_CONVERSATION
    assert conv_repo.messages == [
        (ANONYMOUS_CONVERSATION, "user"),
        (ANONYMOUS_CONVERSATION, "assistant"),
    ]


def test_new_conversation_is_attached_to_the_caller(client, conv_repo):
    response = _ask(client, token=ALICE_TOKEN)

    assert response.status_code == 200
    new_id = response.json()["conversation_id"]
    assert conv_repo.conversations[new_id]["user_id"] == ALICE_ID


def test_new_conversation_without_token_stays_anonymous(client, conv_repo):
    response = _ask(client)

    assert response.status_code == 200
    new_id = response.json()["conversation_id"]
    assert conv_repo.conversations[new_id]["user_id"] is None


SESSION_EXPIRED = {"detail": "Session expirée, reconnectez-vous."}
EXPIRED_TOKEN = "expired-token"


@pytest.mark.parametrize(
    "conversation_id",
    [ALICE_CONVERSATION, BOB_CONVERSATION, UNKNOWN_CONVERSATION],
    ids=["own-conversation", "foreign-conversation", "unknown-conversation"],
)
def test_rejected_token_on_a_protected_conversation_asks_to_log_in_again(
    client, conv_repo, llm, conversation_id
):
    # Même réponse que la conversation existe ou non : un jeton invalide ne doit
    # pas permettre de sonder l'existence d'une conversation.
    response = _ask(client, conversation_id, token=EXPIRED_TOKEN)

    assert response.status_code == 401
    assert response.json() == SESSION_EXPIRED
    assert response.headers["www-authenticate"] == "Bearer"
    assert conv_repo.messages == []
    assert llm.calls == []


def test_rejected_token_still_continues_an_anonymous_conversation(client, conv_repo):
    response = _ask(client, ANONYMOUS_CONVERSATION, token=EXPIRED_TOKEN)

    assert response.status_code == 200
    assert response.json()["conversation_id"] == ANONYMOUS_CONVERSATION


def test_rejected_token_still_starts_an_anonymous_conversation(client, conv_repo):
    response = _ask(client, token=EXPIRED_TOKEN)

    assert response.status_code == 200
    assert conv_repo.conversations[response.json()["conversation_id"]]["user_id"] is None
