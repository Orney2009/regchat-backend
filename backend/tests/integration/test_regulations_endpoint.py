from fastapi.testclient import TestClient

from app.api.deps import get_conversation_repo, get_document_repo
from app.main import create_app


class _FakeConversationRepo:
    def get_country_id(self, country_code: str) -> str:
        assert country_code == "BEN"
        return "country-ben-uuid"


class _FakeDocumentRepo:
    def list_recent_regulations_by_type(self, country_id: str, per_doc_type: int = 5):
        assert country_id == "country-ben-uuid"
        assert per_doc_type == 5
        return [
            {
                "id": "doc-123",
                "doc_type": "Loi",
                "domain": "urbanisme",
                "title": "Loi cadre urbanisme",
                "description": "Texte de reference",
                "enacted_date": "2024-01-10",
                "url": "https://example.com/doc.pdf",
            }
        ]


def test_get_regulations_returns_expected_contract():
    app = create_app()
    app.dependency_overrides[get_conversation_repo] = lambda: _FakeConversationRepo()
    app.dependency_overrides[get_document_repo] = lambda: _FakeDocumentRepo()

    with TestClient(app) as client:
        response = client.get("/api/v1/regulations", params={"country": "BEN"})

    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload, list)
    assert payload[0] == {
        "id": "doc-123",
        "doc_type": "Loi",
        "domain": "urbanisme",
        "title": "Loi cadre urbanisme",
        "description": "Texte de reference",
        "enacted_date": "2024-01-10",
        "url": "https://example.com/doc.pdf",
    }
