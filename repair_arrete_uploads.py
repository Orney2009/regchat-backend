from __future__ import annotations

import argparse
import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from db import get_client


load_dotenv()

console = Console()

DEFAULT_DOCS_DIR = Path(__file__).resolve().parent / "docs"
DEFAULT_BUCKET = os.getenv("STORAGE_BUCKET", "regulations")


@dataclass(frozen=True)
class DocumentCandidate:
    id: str
    reference_number: str
    title: str
    doc_type: str
    storage_path: Optional[str]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Reprendre l'upload Storage des PDFs Arrete-* déjà présents en base.",
    )
    parser.add_argument(
        "--docs-dir",
        default=str(DEFAULT_DOCS_DIR),
        help="Répertoire contenant les PDFs Arrete-* (défaut: docs/)",
    )
    parser.add_argument(
        "--bucket",
        default=DEFAULT_BUCKET,
        help="Bucket Supabase cible (défaut: regulations)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Prévisualiser les actions sans écrire dans Supabase.",
    )
    return parser.parse_args()


def normalize_identifier(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value or "")
    ascii_value = decomposed.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", ascii_value.lower())


def extract_digits(value: str) -> str:
    return "".join(re.findall(r"\d+", value or ""))


def strip_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value or "")
    return decomposed.encode("ascii", "ignore").decode("ascii")


def find_arrete_files(docs_dir: Path) -> list[Path]:
    candidates = []
    for pattern in ("Arrete-*.pdf", "Arrêté-*.pdf", "arrete-*.pdf", "arrêté-*.pdf"):
        candidates.extend(docs_dir.glob(pattern))
    unique = {path.resolve(): path for path in candidates if path.is_file()}
    return sorted(unique.values(), key=lambda path: path.name.lower())


def load_source_documents() -> list[DocumentCandidate]:
    sb = get_client()
    result = sb.table("source_documents").select("id,reference_number,title,doc_type,storage_path").execute()
    rows = result.data or []
    documents: list[DocumentCandidate] = []
    for row in rows:
        documents.append(
            DocumentCandidate(
                id=row["id"],
                reference_number=row.get("reference_number") or "",
                title=row.get("title") or "",
                doc_type=row.get("doc_type") or "",
                storage_path=row.get("storage_path"),
            )
        )
    return documents


def score_match(pdf_path: Path, document: DocumentCandidate) -> int:
    file_name = normalize_identifier(pdf_path.stem)
    reference_name = normalize_identifier(document.reference_number)
    title_name = normalize_identifier(document.title)
    file_digits = extract_digits(pdf_path.stem)
    reference_digits = extract_digits(document.reference_number)

    score = 0
    if file_name == reference_name:
        score += 100
    elif file_name in reference_name or reference_name in file_name:
        score += 60

    if file_digits and file_digits == reference_digits:
        score += 30
    elif file_digits and file_digits in reference_digits:
        score += 15

    if file_name in title_name or title_name in file_name:
        score += 5

    if normalize_identifier(document.doc_type) == "arrete":
        score += 1

    return score


def pick_document(pdf_path: Path, documents: Iterable[DocumentCandidate]) -> Optional[DocumentCandidate]:
    scored = sorted(
        ((score_match(pdf_path, document), document) for document in documents),
        key=lambda item: (item[0], item[1].reference_number),
        reverse=True,
    )
    if not scored or scored[0][0] < 30:
        return None
    if len(scored) > 1 and scored[0][0] == scored[1][0] and scored[0][1].id != scored[1][1].id:
        return None
    return scored[0][1]


def storage_object_exists(bucket: str, storage_path: str) -> bool:
    sb = get_client()
    try:
        sb.storage.from_(bucket).download(storage_path)
        return True
    except Exception:
        return False


def ensure_reference_number_ascii(document_id: str, reference_number: str, dry_run: bool) -> tuple[str, bool]:
    normalized_reference = strip_accents(reference_number)
    changed = normalized_reference != reference_number
    if not changed:
        return normalized_reference, False

    if dry_run:
        return normalized_reference, True

    sb = get_client()
    conflict = (
        sb.table("source_documents")
        .select("id")
        .eq("reference_number", normalized_reference)
        .neq("id", document_id)
        .limit(1)
        .execute()
    )
    if conflict.data:
        raise RuntimeError(
            "Conflit reference_number: la valeur normalisée existe déjà pour un autre document "
            f"({normalized_reference})."
        )

    sb.table("source_documents").update({"reference_number": normalized_reference}).eq("id", document_id).execute()
    return normalized_reference, True


def upload_to_storage(bucket: str, document_id: str, reference_number: str, pdf_path: Path) -> str:
    sb = get_client()
    storage_path = f"{document_id}/{reference_number}.pdf"
    with open(pdf_path, "rb") as file_handle:
        content = file_handle.read()

    sb.storage.from_(bucket).upload(
        path=storage_path,
        file=content,
        file_options={"content-type": "application/pdf", "upsert": "true"},
    )

    if not storage_object_exists(bucket, storage_path):
        raise RuntimeError(f"Upload effectué mais objet introuvable dans {bucket}:{storage_path}")

    sb.table("source_documents").update({"storage_path": storage_path}).eq("id", document_id).execute()
    return storage_path


def process_file(pdf_path: Path, bucket: str, dry_run: bool, documents: list[DocumentCandidate]) -> dict:
    matched_document = pick_document(pdf_path, documents)
    if not matched_document:
        return {
            "file": pdf_path.name,
            "status": "unmatched",
            "message": "Aucun document source_documents correspondant n'a été trouvé.",
        }

    normalized_reference, reference_changed = ensure_reference_number_ascii(
        document_id=matched_document.id,
        reference_number=matched_document.reference_number,
        dry_run=dry_run,
    )

    expected_storage_path = f"{matched_document.id}/{normalized_reference}.pdf"
    existing_path = matched_document.storage_path
    if existing_path and not reference_changed and existing_path == expected_storage_path and storage_object_exists(bucket, existing_path):
        return {
            "file": pdf_path.name,
            "status": "skipped",
            "message": "Déjà synchronisé dans Storage.",
            "document_id": matched_document.id,
            "reference_number": normalized_reference,
            "storage_path": existing_path,
        }

    storage_path = expected_storage_path

    if dry_run:
        dry_run_message = "Upload et mise à jour storage_path simulés."
        if reference_changed:
            dry_run_message = (
                "Normalisation simulée de reference_number (accents retirés), "
                "puis upload et mise à jour storage_path simulés."
            )
        return {
            "file": pdf_path.name,
            "status": "dry-run",
            "message": dry_run_message,
            "document_id": matched_document.id,
            "reference_number": normalized_reference,
            "storage_path": storage_path,
        }

    storage_path = upload_to_storage(bucket, matched_document.id, normalized_reference, pdf_path)
    upload_message = "Upload Storage réparé."
    if reference_changed:
        upload_message = "reference_number normalisé (sans accents), puis upload Storage réparé."
    return {
        "file": pdf_path.name,
        "status": "uploaded",
        "message": upload_message,
        "document_id": matched_document.id,
        "reference_number": normalized_reference,
        "storage_path": storage_path,
    }


def print_summary(rows: list[dict]) -> None:
    table = Table(show_header=True, header_style="bold")
    table.add_column("Fichier", style="cyan")
    table.add_column("Référence")
    table.add_column("Statut")
    table.add_column("Détail")

    for row in rows:
        status = row["status"]
        color = {
            "uploaded": "green",
            "skipped": "yellow",
            "dry-run": "blue",
            "unmatched": "red",
            "error": "red",
        }.get(status, "white")
        label = f"[{color}]{status}[/{color}]"
        table.add_row(
            row.get("file", ""),
            row.get("reference_number", ""),
            label,
            row.get("message", ""),
        )

    console.print(table)


def main() -> int:
    args = parse_args()
    docs_dir = Path(args.docs_dir)
    if not docs_dir.exists():
        console.print(f"[bold red]Répertoire introuvable:[/] {docs_dir}")
        return 1

    pdf_files = find_arrete_files(docs_dir)
    if not pdf_files:
        console.print(f"[bold red]Aucun fichier Arrete-* trouvé dans {docs_dir}[/]")
        return 1

    documents = load_source_documents()
    results: list[dict] = []

    console.print(
        f"[bold cyan]Reprise upload Storage[/] — {len(pdf_files)} fichier(s), bucket={args.bucket}, dry-run={args.dry_run}"
    )

    for pdf_path in pdf_files:
        try:
            result = process_file(pdf_path, args.bucket, args.dry_run, documents)
        except Exception as exc:
            result = {
                "file": pdf_path.name,
                "status": "error",
                "message": str(exc),
            }
        results.append(result)
        status_color = {
            "uploaded": "green",
            "skipped": "yellow",
            "dry-run": "blue",
            "unmatched": "red",
            "error": "red",
        }.get(result["status"], "white")
        console.print(f"[{status_color}]{pdf_path.name}[/] -> {result['status']}: {result.get('message', '')}")

    print_summary(results)
    errors = sum(1 for row in results if row["status"] == "error")
    unmatched = sum(1 for row in results if row["status"] == "unmatched")
    return 1 if errors or unmatched else 0


if __name__ == "__main__":
    sys.exit(main())