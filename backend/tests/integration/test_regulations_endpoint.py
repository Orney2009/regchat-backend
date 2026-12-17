"""
Liste des textes réglementaires : les dépôts réels dialoguent avec un faux
PostgREST (transport HTTP simulé) et un faux Storage, seules frontières du
système pour cet endpoint.
"""

import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient
from postgrest import SyncPostgrestClient
from storage3 import SyncStorageClient

from app.core.config import settings

from app.main import create_app
from app.repositories import conversation_repo, document_repo

BENIN = "11111111-1111-4111-8111-111111111111"
TOGO = "22222222-2222-4222-8222-222222222222"
URBANISME = "33333333-3333-4333-8333-333333333333"
STORAGE_URL = "http://storage.test/storage/v1/"


class _FakePostgrest:
    """Sous-ensemble de PostgREST utilisé par les dépôts : filtres `eq` et `in`, `select`, `limit`."""

    def __init__(self, tables):
        self.tables = tables

    def handle(self, request: httpx.Request) -> httpx.Response:
        table = request.url.path.rsplit("/", 1)[-1]
        rows = self.tables.get(table, [])
        params = request.url.params

        for column, value in params.multi_items():
            if column not in ("select", "order", "limit") and not value.startswith(("eq.", "in.(")):
                raise AssertionError(f"Filtre PostgREST non simulé : {column}={value}")

        def matches(row):
            for column, value in params.multi_items():
                if value.startswith("eq.") and str(row.get(column)) != value.removeprefix("eq."):
                    return False
                if value.startswith("in.("):
                    allowed = value.removeprefix("in.(").removesuffix(")").split(",")
                    if str(row.get(column)) not in allowed:
                        return False
            return True

        selected = [row for row in rows if matches(row)]
        if "limit" in params:
            selected = selected[: int(params["limit"])]
        columns = params.get("select", "*")
        if columns != "*":
            names = [name.strip() for name in columns.split(",")]
            selected = [{name: row.get(name) for name in names} for row in selected]
        return httpx.Response(200, json=selected)


class _FakeStorageApi:
    """
    API HTTP de Storage, derrière le vrai client storage3 : sa validation des
    réponses fait partie du comportement testé. `missing` simule des fichiers
    absents, `down` une panne du service.
    """

    def __init__(self):
        self.calls = 0
        self.missing = set()
        self.down = False

    def _signed(self, bucket, path, expires_in):
        return f"/object/sign/{bucket}/{path}?token=expires-{expires_in}"

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        if self.down:
            return httpx.Response(
                503, json={"statusCode": "503", "error": "unavailable", "message": "Service Unavailable"}
            )
        body = json.loads(request.content)
        bucket_and_path = request.url.path.removeprefix("/storage/v1/object/sign/")
        if "paths" in body:
            return httpx.Response(
                200,
                json=[
                    {"path": path, "error": "Either the object does not exist or you do not have access to it", "signedURL": None}
                    if path in self.missing
                    else {"path": path, "error": None, "signedURL": self._signed(bucket_and_path, path, body["expiresIn"])}
                    for path in body["paths"]
                ],
            )
        bucket, path = bucket_and_path.split("/", 1)
        if path in self.missing:
            return httpx.Response(
                400, json={"statusCode": "404", "error": "not_found", "message": "Object not found"}
            )
        return httpx.Response(200, json={"signedURL": self._signed(bucket, path, body["expiresIn"])})


def _signed_url(path):
    return f"{STORAGE_URL}object/sign/{settings.STORAGE_BUCKET}/{path}?token=expires-3600"


class _FakeSupabaseClient:
    def __init__(self, postgrest, storage_api):
        self.storage = SyncStorageClient(
            STORAGE_URL,
            {},
            http_client=httpx.Client(transport=httpx.MockTransport(storage_api.handle)),
        )
        self._client = SyncPostgrestClient(
            "http://postgrest.test",
            http_client=httpx.Client(
                base_url="http://postgrest.test",
                transport=httpx.MockTransport(postgrest.handle),
            ),
        )

    def table(self, name):
        return self._client.from_(name)


def _document(index, **fields):
    return {
        "id": f"doc-{index}",
        "country_id": BENIN,
        "doc_type": "loi",
        "title": f"Texte {index}",
        "enacted_date": None,
        "created_at": "2026-01-01T00:00:00",
        "storage_path": f"textes/{index}.pdf",
        "domain_id": None,
        "raw_metadata": {},
        **fields,
    }


@pytest.fixture
def tables():
    return {
        "countries": [{"id": BENIN, "code": "BEN"}, {"id": TOGO, "code": "TGO"}],
        "regulatory_domains": [
            {"id": URBANISME, "slug": "urbanisme", "name": "Urbanisme"},
        ],
        "source_documents": [],
    }


@pytest.fixture
def storage():
    return _FakeStorageApi()


@pytest.fixture
def client(monkeypatch, tables, storage):
    supabase = _FakeSupabaseClient(_FakePostgrest(tables), storage)
    for module in (conversation_repo, document_repo):
        monkeypatch.setattr(module, "get_supabase_client", lambda: supabase)
    with TestClient(create_app()) as test_client:
        yield test_client


def test_returns_each_document_with_its_signed_url(client, tables):
    tables["source_documents"].append(
        _document(
            1,
            title="Loi portant code de l'urbanisme",
            enacted_date="2022-08-10",
            domain_id=URBANISME,
            storage_path="lois/loi-2022-30.pdf",
        )
    )

    response = client.get("/api/v1/regulations/")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": "doc-1",
            "doc_type": "loi",
            "domain": "Urbanisme",
            "title": "Loi portant code de l'urbanisme",
            "description": None,
            "enacted_date": "2022-08-10",
            "url": _signed_url("lois/loi-2022-30.pdf"),
        }
    ]


def test_lists_only_the_requested_country_benin_by_default(client, tables):
    tables["source_documents"] += [_document(1), _document(2, country_id=TOGO)]

    assert [doc["id"] for doc in client.get("/api/v1/regulations/").json()] == ["doc-1"]
    assert [doc["id"] for doc in client.get("/api/v1/regulations/?country=TGO").json()] == ["doc-2"]


def test_unknown_country_is_rejected(client):
    response = client.get("/api/v1/regulations/?country=XYZ")

    assert response.status_code == 400


def test_keeps_the_five_most_recent_documents_of_each_type(client, tables):
    tables["source_documents"] += [
        _document(f"loi-{day}", enacted_date=f"2024-01-{day:02d}") for day in range(1, 8)
    ]
    tables["source_documents"] += [
        _document("loi-sans-date", enacted_date=None),
        _document("decret-1", doc_type="decret", enacted_date="2020-05-01"),
    ]

    ids = [doc["id"] for doc in client.get("/api/v1/regulations/").json()]

    assert ids == ["doc-loi-7", "doc-loi-6", "doc-loi-5", "doc-loi-4", "doc-loi-3", "doc-decret-1"]


def test_texts_without_date_come_last_and_ties_follow_creation(client, tables):
    tables["source_documents"] += [
        _document("ancien", enacted_date=None, created_at="2025-01-01T00:00:00"),
        _document("recent", enacted_date=None, created_at="2026-03-01T00:00:00"),
        _document("date", enacted_date="2010-01-01"),
    ]

    ids = [doc["id"] for doc in client.get("/api/v1/regulations/").json()]

    assert ids == ["doc-date", "doc-recent", "doc-ancien"]


def test_document_without_file_has_no_url(client, tables):
    tables["source_documents"].append(_document(1, storage_path=None))

    assert client.get("/api/v1/regulations/").json()[0]["url"] is None


def test_document_types_use_the_values_the_site_filters_on(client, tables):
    tables["source_documents"] += [
        _document(1, doc_type="Arrêté"),
        _document(2, doc_type=" Décret "),
        _document(3, doc_type="Ordonnance"),
        _document(4, doc_type=None),
    ]

    types = {doc["id"]: doc["doc_type"] for doc in client.get("/api/v1/regulations/").json()}

    assert types == {"doc-1": "arrete", "doc-2": "decret", "doc-3": "autre", "doc-4": "autre"}


def test_differently_written_types_share_one_limit_of_five(client, tables):
    tables["source_documents"] += [
        _document(f"maj-{day}", doc_type="Loi", enacted_date=f"2024-02-{day:02d}") for day in range(1, 4)
    ]
    tables["source_documents"] += [
        _document(f"min-{day}", doc_type="loi", enacted_date=f"2024-01-{day:02d}") for day in range(1, 4)
    ]

    ids = [doc["id"] for doc in client.get("/api/v1/regulations/").json()]

    assert ids == ["doc-maj-3", "doc-maj-2", "doc-maj-1", "doc-min-3", "doc-min-2"]


def test_signs_every_url_in_a_single_storage_call(client, tables, storage):
    tables["source_documents"] += [_document(index) for index in range(1, 6)]

    documents = client.get("/api/v1/regulations/").json()

    assert all(doc["url"] for doc in documents)
    assert storage.calls == 1


def test_missing_file_is_logged_and_others_keep_their_url(client, tables, storage, caplog):
    tables["source_documents"] += [_document(1), _document(2, storage_path="textes/absent.pdf")]
    storage.missing.add("textes/absent.pdf")

    with caplog.at_level(logging.WARNING):
        urls = {doc["id"]: doc["url"] for doc in client.get("/api/v1/regulations/").json()}

    assert urls == {"doc-1": _signed_url("textes/1.pdf"), "doc-2": None}
    assert "textes/absent.pdf" in caplog.text
    # Un appel groupé refusé, puis un par fichier.
    assert storage.calls == 3


def test_storage_outage_is_logged_and_the_list_still_answers(client, tables, storage, caplog):
    tables["source_documents"].append(_document(1))
    tables["source_documents"] += [_document(2), _document(3)]
    storage.down = True

    with caplog.at_level(logging.WARNING):
        response = client.get("/api/v1/regulations/")

    assert response.status_code == 200
    assert [doc["url"] for doc in response.json()] == [None, None, None]
    assert "signature" in caplog.text.lower()
    # En panne, réessayer fichier par fichier ne ferait qu'attendre N délais de plus.
    assert storage.calls == 1


def test_domain_is_shown_by_its_name(client, tables):
    tables["source_documents"].append(_document(1, domain_id=URBANISME))

    assert client.get("/api/v1/regulations/").json()[0]["domain"] == "Urbanisme"


def test_description_falls_back_on_the_publication_details(client, tables):
    tables["source_documents"] += [
        _document(1, enacted_date="2024-03-01", raw_metadata={"description": "Résumé du texte"}),
        _document(
            2,
            enacted_date="2024-02-01",
            raw_metadata={"issuing_authority": "Ministère du Cadre de Vie", "official_gazette": "JO n° 12 de 2024"},
        ),
        _document(3, enacted_date="2024-01-01", raw_metadata={"official_gazette": "JO n° 3 de 2023"}),
        _document(4, enacted_date="2023-12-01", raw_metadata={}),
    ]

    descriptions = {doc["id"]: doc["description"] for doc in client.get("/api/v1/regulations/").json()}

    assert descriptions == {
        "doc-1": "Résumé du texte",
        "doc-2": "Ministère du Cadre de Vie · JO n° 12 de 2024",
        "doc-3": "JO n° 3 de 2023",
        "doc-4": None,
    }


@pytest.mark.parametrize("country", ["", "BENIN", "B3N", "BEN'--"])
def test_malformed_country_code_is_rejected(client, country):
    response = client.get("/api/v1/regulations/", params={"country": country})

    assert response.status_code == 422
