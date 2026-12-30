from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_conversation_repo, get_document_repo, get_llm
from app.main import create_app

CHAT_URL = "/api/v1/chat/"


class _FakeConversationRepo:
    def get_country_id(self, country_code):
        return "country-ben"

    def get_domain_id(self, country_id, domain_slug):
        return "domain-ben"

    def create_conversation(self, country_id, domain_id=None, user_id=None, **_):
        return str(uuid4())

    def find_conversation(self, conversation_id):
        return None

    def insert_message(self, conversation_id, role, content, **_):
        return "msg-id"


class _FakeDocumentRepo:
    def search_chunks(self, query_embedding, country_id, domain_id, threshold, top_k):
        return [
            {
                "chunk_id": "chunk-1",
                "reference_number": "Arrete-2024-0174-BEN",
                "section_ref": "Art. 3",
                "section_title": "Composition du dossier",
                "similarity": 0.9,
                "content": "Le dossier comprend un formulaire de demande.",
            }
        ]


class _RecordingLLM:
    chat_model = "fake-model"

    def __init__(self):
        self.prompts = []

    def embed_query(self, query, dimensions=1536):
        return [0.0] * 3

    def generate_content(self, prompt, temperature=0.1, **kwargs):
        self.prompts.append(prompt)
        return {"text": "Réponse sourcée.", "prompt_tokens": 10, "completion_tokens": 5}


@pytest.fixture
def llm():
    return _RecordingLLM()


@pytest.fixture
def client(llm):
    app = create_app()
    app.dependency_overrides[get_conversation_repo] = lambda: _FakeConversationRepo()
    app.dependency_overrides[get_document_repo] = lambda: _FakeDocumentRepo()
    app.dependency_overrides[get_llm] = lambda: llm
    with TestClient(app) as test_client:
        yield test_client


def test_assistant_introduces_itself_as_regchat(client, llm):
    response = client.post(CHAT_URL, json={"question": "Quelles pièces pour un permis de construire ?"})

    assert response.status_code == 200
    assert len(llm.prompts) == 1
    assert "Tu es RegChat" in llm.prompts[0]
    assert "RégloBot" not in llm.prompts[0]
