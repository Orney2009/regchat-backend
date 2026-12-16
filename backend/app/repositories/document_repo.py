from typing import Optional, List, Dict, Any
import os
from app.clients.supabase_client import get_supabase_client
from app.core.config import settings

class DocumentRepository:
    def get_or_create_document(
        self,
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
        sb = get_supabase_client()
        existing = sb.table("source_documents").select("id").eq("reference_number", reference_number).execute()

        payload = {
            "country_id": country_id,
            "domain_id": domain_id,
            "reference_number": reference_number,
            "title": title,
            "doc_type": doc_type,
            "status": "en_vigueur",
            "processing_status": "processing",
            "original_filename": original_filename,
            "file_size_bytes": file_size_bytes,
            "needs_ocr": needs_ocr,
            "raw_metadata": raw_metadata or {},
            "indexed_chunks_count": 0,
        }
        if enacted_date: payload["enacted_date"] = enacted_date
        if effective_date: payload["effective_date"] = effective_date

        if existing.data:
            doc_id = existing.data[0]["id"]
            sb.table("document_chunks").delete().eq("document_id", doc_id).execute()
            sb.table("source_documents").update(payload).eq("id", doc_id).execute()
            return doc_id
        else:
            result = sb.table("source_documents").insert(payload).execute()
            return result.data[0]["id"]

    def upload_pdf_to_storage(self, file_content: bytes, document_id: str, reference_number: str) -> str:
        """
        Upload le fichier depuis la mémoire dans le bucket Supabase Storage 'regulations'.
        Retourne le chemin de stockage Cloud.
        """
        sb = get_supabase_client()
        bucket = settings.STORAGE_BUCKET
        storage_path = f"{document_id}/{reference_number}.pdf"

        try:
            sb.storage.from_(bucket).upload(
                path=storage_path,
                file=file_content,
                file_options={"content-type": "application/pdf", "upsert": "true"},
            )
        except Exception as e:
            raise RuntimeError(f"Erreur lors de l'upload Storage: {e}")

        # Mettre à jour le chemin dans source_documents
        sb.table("source_documents").update({"storage_path": storage_path}).eq("id", document_id).execute()
        return storage_path

    def get_document_by_id(self, document_id: str) -> Dict[str, Any]:
        sb = get_supabase_client()
        result = sb.table("source_documents").select("*").eq("id", document_id).limit(1).execute()
        if not result.data:
            raise ValueError(f"Document {document_id} introuvable en base.")
        return result.data[0]

    def mark_document_indexed(self, document_id: str, chunk_count: int) -> None:
        sb = get_supabase_client()
        sb.table("source_documents").update({
            "processing_status": "indexed",
            "indexed_chunks_count": chunk_count,
            "processing_error": None,
        }).eq("id", document_id).execute()

    def mark_document_failed(self, document_id: str, error: str) -> None:
        sb = get_supabase_client()
        sb.table("source_documents").update({
            "processing_status": "failed",
            "processing_error": error[:500],
        }).eq("id", document_id).execute()

    def insert_chunks_batch(self, chunks: List[Dict[str, Any]], document_id: str) -> int:
        sb = get_supabase_client()
        batch_size = settings.BATCH_SIZE
        inserted_total = 0
        batches = [chunks[i:i + batch_size] for i in range(0, len(chunks), batch_size)]

        for batch in batches:
            rows = [self._chunk_to_row(c, document_id) for c in batch]
            sb.table("document_chunks").insert(rows).execute()
            inserted_total += len(rows)

        return inserted_total

    def _chunk_to_row(self, chunk: Dict[str, Any], document_id: str) -> Dict[str, Any]:
        return {
            "document_id": document_id,
            "chunk_index": chunk.get("chunk_index", 0),
            "section_ref": chunk.get("section_ref"),
            "section_title": chunk.get("section_title"),
            "content": chunk.get("content", ""),
            "token_count": chunk.get("token_count"),
            "embedding": chunk.get("embedding"),
            "confidence_score": 1.0,
        }

    def search_chunks(
        self,
        query_embedding: List[float],
        country_id: str,
        domain_id: Optional[str],
        threshold: float,
        top_k: int
    ) -> List[Dict[str, Any]]:
        sb = get_supabase_client()
        params = {
            "query_embedding": query_embedding,
            "match_threshold": threshold,
            "match_count": top_k,
            "p_country_id": country_id,
            "p_domain_id": domain_id,
        }
        res = sb.rpc("search_chunks", params).execute()
        return res.data or []
