import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from repair_arrete_uploads import DocumentCandidate, normalize_identifier, pick_document, strip_accents


def test_normalize_identifier_strips_accents_and_punctuation():
    assert normalize_identifier("Arrêté-2024-0174-BEN") == "arrete20240174ben"


def test_strip_accents_keeps_reference_format():
    assert strip_accents("Arrêté-2024-0174-BEN") == "Arrete-2024-0174-BEN"


def test_pick_document_matches_arrete_filename_to_reference_number():
    documents = [
        DocumentCandidate(
            id="doc-1",
            reference_number="Arrêté-2024-0174-BEN",
            title="ARRETE INTER N° 0174 PORTANT COMPOSITION DES DOSSIERS",
            doc_type="arrete",
            storage_path=None,
        ),
        DocumentCandidate(
            id="doc-2",
            reference_number="Arrêté-2024-0205-BEN",
            title="Autre arrêté",
            doc_type="arrete",
            storage_path=None,
        ),
    ]

    matched = pick_document(Path("Arrete-2024-0174.pdf"), documents)

    assert matched is not None
    assert matched.id == "doc-1"