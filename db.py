"""
db.py — Interactions avec Supabase (PostgreSQL + Storage)
Toutes les opérations de lecture/écriture en base sont centralisées ici.
"""

import os
import uuid
from pathlib import Path
from typing import Optional

from supabase import create_client, Client
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn


_client: Optional[Client] = None


def get_client() -> Client:
    """Retourne le client Supabase (singleton)."""
    global _client
    if _client is None:
        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_SERVICE_KEY")  # Service role key — full access
        if not url or not key:
            raise ValueError("SUPABASE_URL et SUPABASE_SERVICE_KEY doivent être définis.")
        _client = create_client(url, key)
    return _client


# ── Résolution des IDs de référence ──────────────────────────────────────────

def get_country_id(country_code: str) -> str:
    """Retourne l'UUID du pays depuis son code ISO (ex: 'BEN')."""
    sb = get_client()
    result = sb.table("countries").select("id").eq("code", country_code).single().execute()
    if not result.data:
        raise ValueError(f"Pays '{country_code}' introuvable en base. Vérifiez la table 'countries'.")
    return result.data["id"]


def get_domain_id(country_id: str, domain_slug: str) -> str:
    """Retourne l'UUID du domaine depuis son slug et le pays."""
    sb = get_client()
    result = (
        sb.table("regulatory_domains")
        .select("id")
        .eq("country_id", country_id)
        .eq("slug", domain_slug)
        .single()
        .execute()
    )
    if not result.data:
        raise ValueError(
            f"Domaine '{domain_slug}' introuvable pour ce pays. "
            "Vérifiez la table 'regulatory_domains'."
        )
    return result.data["id"]


# ── Gestion des documents sources ────────────────────────────────────────────

def get_or_create_document(
    reference_number: str,
    title: str,
    doc_type: str,
    country_id: str,
    domain_id: str,
    enacted_date: Optional[str] = None,
    effective_date: Optional[str] = None,
    original_filename: Optional[str] = None,
    file_size_bytes: Optional[int] = None,
    needs_ocr: bool = False,
    raw_metadata: dict = None,
) -> str:
    """
    Crée ou récupère un document source.
    Si le document existe déjà (même reference_number), réinitialise son pipeline
    pour permettre la ré-ingestion.
    Retourne l'UUID du document.
    """
    sb = get_client()

    # Chercher si le document existe déjà
    existing = (
        sb.table("source_documents")
        .select("id")
        .eq("reference_number", reference_number)
        .execute()
    )

    payload = {
        "country_id":        country_id,
        "domain_id":         domain_id,
        "reference_number":  reference_number,
        "title":             title,
        "doc_type":          doc_type,
        "status":            "en_vigueur",
        "processing_status": "processing",
        "original_filename": original_filename,
        "file_size_bytes":   file_size_bytes,
        "needs_ocr":         needs_ocr,
        "raw_metadata":      raw_metadata or {},
        "indexed_chunks_count": 0,
    }
    if enacted_date:
        payload["enacted_date"] = enacted_date
    if effective_date:
        payload["effective_date"] = effective_date

    if existing.data:
        doc_id = existing.data[0]["id"]
        # Supprimer les anciens chunks avant ré-ingestion
        sb.table("document_chunks").delete().eq("document_id", doc_id).execute()
        # Mettre à jour le document
        sb.table("source_documents").update(payload).eq("id", doc_id).execute()
        return doc_id
    else:
        result = sb.table("source_documents").insert(payload).execute()
        return result.data[0]["id"]


def mark_document_indexed(document_id: str, chunk_count: int) -> None:
    """Marque le document comme indexé avec le nombre de chunks final."""
    sb = get_client()
    sb.table("source_documents").update({
        "processing_status":    "indexed",
        "indexed_chunks_count": chunk_count,
        "processing_error":     None,
    }).eq("id", document_id).execute()


def mark_document_failed(document_id: str, error: str) -> None:
    """Marque le document en échec avec le message d'erreur."""
    sb = get_client()
    sb.table("source_documents").update({
        "processing_status": "failed",
        "processing_error":  error[:500],  # Limiter la longueur
    }).eq("id", document_id).execute()


# ── Upload Storage ────────────────────────────────────────────────────────────

def upload_pdf_to_storage(pdf_path: Path, document_id: str, reference_number: str) -> str:
    """
    Upload le PDF dans le bucket Supabase Storage 'regulations'.
    Retourne le chemin de stockage.
    Format : regulations/{document_id}/{reference_number}.pdf
    """
    sb = get_client()
    bucket = os.getenv("STORAGE_BUCKET", "regulations")

    storage_path = f"{document_id}/{reference_number}.pdf"

    with open(pdf_path, "rb") as f:
        content = f.read()

    try:
        # Tenter l'upload (écrase si déjà présent)
        sb.storage.from_(bucket).upload(
            path=storage_path,
            file=content,
            file_options={"content-type": "application/pdf", "upsert": "true"},
        )
    except Exception as e:
        # L'upload Storage n'est pas bloquant pour l'indexation
        print(f"  ⚠️  Avertissement upload Storage : {e}")
        storage_path = f"upload_failed/{storage_path}"

    # Mettre à jour le chemin dans source_documents
    sb = get_client()
    sb.table("source_documents").update({"storage_path": storage_path}).eq(
        "id", document_id
    ).execute()

    return storage_path


# ── Insertion des chunks ──────────────────────────────────────────────────────

def insert_chunks_batch(
    chunks: list[dict],
    document_id: str,
    console: Optional[Console] = None,
) -> int:
    """
    Insère les chunks en base de données par batches.
    Retourne le nombre total de chunks insérés.
    """
    log = console.print if console else print
    sb = get_client()

    batch_size = int(os.getenv("BATCH_SIZE", "50"))
    inserted_total = 0
    batches = [chunks[i : i + batch_size] for i in range(0, len(chunks), batch_size)]

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task(
            f"  Insertion {len(chunks)} chunks...", total=len(batches)
        )

        for batch in batches:
            rows = [_chunk_to_row(chunk, document_id) for chunk in batch]
            sb.table("document_chunks").insert(rows).execute()
            inserted_total += len(rows)
            progress.advance(task, 1)

    log(f"  ✅ {inserted_total} chunks insérés en {len(batches)} batch(es)")
    return inserted_total


def _chunk_to_row(chunk: dict, document_id: str) -> dict:
    """Convertit un chunk enrichi en ligne prête pour Supabase."""
    return {
        "document_id":      document_id,
        "chunk_index":      chunk["chunk_index"],
        "section_ref":      chunk.get("section_ref"),
        "section_title":    chunk.get("section_title"),
        "content":          chunk["content"],
        "token_count":      chunk.get("token_count"),
        "embedding":        chunk["embedding"],   # pgvector accepte une liste Python
        "confidence_score": 1.0,                  # Valeur par défaut ; affiner via feedback
    }


# ── Utilitaires de vérification ───────────────────────────────────────────────

def list_documents(country_code: str = "BEN") -> list[dict]:
    """Retourne la liste des documents indexés (pour diagnostic)."""
    sb = get_client()
    result = (
        sb.table("v_documents_with_stats")
        .select("reference_number, title, doc_type, processing_status, chunk_count, domain_name")
        .execute()
    )
    return result.data or []


def get_document_stats(document_id: str) -> dict:
    """Retourne les stats d'indexation d'un document."""
    sb = get_client()
    result = (
        sb.table("v_documents_with_stats")
        .select("*")
        .eq("id", document_id)
        .single()
        .execute()
    )
    return result.data or {}


def get_default_country_id(country_code: str = "BEN") -> str:
    """Alias lisible pour récupérer le pays par défaut."""
    return get_country_id(country_code)


def create_conversation(
    country_id: str,
    domain_id: Optional[str] = None,
    language: str = "fr",
    user_id: Optional[str] = None,
) -> str:
    """Crée une conversation et retourne son ID."""
    sb = get_client()
    payload = {
        "country_id": country_id,
        "domain_id": domain_id,
        "session_language": language,
        "is_anonymous": user_id is None,
        "user_id": user_id,
        "title": "Session MVP",
    }
    result = sb.table("conversations").insert(payload).execute()
    return result.data[0]["id"]


def insert_message(
    conversation_id: str,
    role: str,
    content: str,
    cited_chunks: Optional[list[dict]] = None,
    confidence_score: Optional[float] = None,
    model_used: Optional[str] = None,
    prompt_tokens: Optional[int] = None,
    completion_tokens: Optional[int] = None,
) -> str:
    """Insère un message et retourne son ID."""
    sb = get_client()
    payload = {
        "conversation_id": conversation_id,
        "role": role,
        "content": content,
        "cited_chunks": cited_chunks or [],
        "confidence_score": confidence_score,
        "model_used": model_used,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
    }
    result = sb.table("messages").insert(payload).execute()
    return result.data[0]["id"]


def upload_sheet_pdf(pdf_path: Path, sheet_id: str) -> str:
    """Upload un PDF de fiche dans le bucket sheets."""
    sb = get_client()
    bucket = os.getenv("SHEETS_BUCKET", "sheets")
    storage_path = f"{sheet_id}.pdf"

    with open(pdf_path, "rb") as f:
        content = f.read()

    sb.storage.from_(bucket).upload(
        path=storage_path,
        file=content,
        file_options={"content-type": "application/pdf", "upsert": "true"},
    )
    return storage_path


def create_generated_sheet(
    title: str,
    content_md: str,
    message_id: Optional[str] = None,
    sheet_type: str = "reponse",
    storage_path: Optional[str] = None,
) -> str:
    """Crée une fiche synthétique en base."""
    sb = get_client()
    payload = {
        "title": title,
        "sheet_type": sheet_type,
        "content_md": content_md,
        "message_id": message_id,
        "storage_path": storage_path,
    }
    result = sb.table("generated_sheets").insert(payload).execute()
    return result.data[0]["id"]


def update_generated_sheet_storage(sheet_id: str, storage_path: str) -> None:
    """Met à jour le chemin de stockage d'une fiche."""
    sb = get_client()
    sb.table("generated_sheets").update({"storage_path": storage_path}).eq("id", sheet_id).execute()
