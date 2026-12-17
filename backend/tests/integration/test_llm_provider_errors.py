import logging
from uuid import uuid4

import anthropic
import httpx
import openai
import pytest
from fastapi.testclient import TestClient
from google.genai import errors as genai_errors

from app.api.deps import get_conversation_repo, get_document_repo, get_llm
from app.main import create_app

CHAT_URL = "/api/v1/chat/"
PROVIDER_URL = "https://llm.example.test/v1/generate"


def _http_response(status_code):
    return httpx.Response(status_code, request=httpx.Request("POST", PROVIDER_URL))


def _gemini_error(cls, code, status, message):
    return cls(code, {"error": {"code": code, "status": status, "message": message}})


UNAVAILABLE_ERRORS = {
    "gemini-503": _gemini_error(
        genai_errors.ServerError, 503, "UNAVAILABLE", "The model is overloaded."
    ),
    "gemini-429": _gemini_error(
        genai_errors.ClientError, 429, "RESOURCE_EXHAUSTED", "Quota exceeded."
    ),
    "openai-500": openai.InternalServerError(
        "boom", response=_http_response(500), body=None
    ),
    "openai-429": openai.RateLimitError("quota", response=_http_response(429), body=None),
    "openai-timeout": openai.APITimeoutError(request=httpx.Request("POST", PROVIDER_URL)),
    "anthropic-529": anthropic.APIStatusError(
        "overloaded", response=_http_response(529), body=None
    ),
    "anthropic-connection": anthropic.APIConnectionError(
        request=httpx.Request("POST", PROVIDER_URL)
    ),
}


class _FakeConversationRepo:
    def get_country_id(self, country_code):
        return "country-ben"

    def get_domain_id(self, country_id, domain_slug):
        return "domain-urbanisme-ben"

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
                "reference_number": "Loi-2022-30",
                "section_ref": "Art. 1",
                "section_title": "Objet",
                "similarity": 0.9,
                "content": "Le permis de construire est obligatoire.",
            }
        ]


class _FailingLLM:
    chat_model = "fake-model"

    def __init__(self, error, failing_call="generate_content"):
        self.error = error
        self.failing_call = failing_call

    def embed_query(self, query, dimensions=1536):
        if self.failing_call == "embed_query":
            raise self.error
        return [0.0] * 3

    def generate_content(self, prompt, temperature=0.1, **kwargs):
        raise self.error


def _client_with(llm):
    app = create_app()
    app.dependency_overrides[get_conversation_repo] = lambda: _FakeConversationRepo()
    app.dependency_overrides[get_document_repo] = lambda: _FakeDocumentRepo()
    app.dependency_overrides[get_llm] = lambda: llm
    return TestClient(app)


def _ask_anonymously(client):
    return client.post(CHAT_URL, json={"question": "Faut-il un permis de construire ?"})


@pytest.mark.parametrize("error", UNAVAILABLE_ERRORS.values(), ids=UNAVAILABLE_ERRORS.keys())
def test_provider_outage_is_a_service_unavailable_without_internal_details(error, caplog):
    with caplog.at_level(logging.ERROR), _client_with(_FailingLLM(error)) as client:
        response = _ask_anonymously(client)

    assert response.status_code == 503
    assert response.headers["Retry-After"].isdigit()
    detail = response.json()["detail"]
    assert "réessayez" in detail
    for internal in ("UNAVAILABLE", "overloaded", "Quota", "boom", "llm.example.test"):
        assert internal not in detail
    assert any(record.exc_info for record in caplog.records)


def test_provider_outage_while_embedding_the_question_is_a_service_unavailable():
    llm = _FailingLLM(UNAVAILABLE_ERRORS["gemini-503"], failing_call="embed_query")
    with _client_with(llm) as client:
        response = _ask_anonymously(client)

    assert response.status_code == 503


def test_provider_rejecting_the_request_is_a_bad_gateway_without_internal_details(caplog):
    error = _gemini_error(
        genai_errors.ClientError, 400, "INVALID_ARGUMENT", "API key not valid."
    )
    with caplog.at_level(logging.ERROR), _client_with(_FailingLLM(error)) as client:
        response = _ask_anonymously(client)

    assert response.status_code == 502
    assert "Retry-After" not in response.headers
    assert "API key" not in response.json()["detail"]
    assert any(record.exc_info for record in caplog.records)
