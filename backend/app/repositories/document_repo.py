import logging
from collections import defaultdict
from typing import Optional, List, Dict, Any
from pydantic import ValidationError

from app.clients.supabase_client import get_supabase_client
from app.core.config import settings
from app.domain.doc_types import DEFAULT_DOC_TYPE, normalize_doc_type

logger = logging.getLogger(__name__)


class DocumentRepository:
    @staticmethod
    def _rank_recent_by_doc_type(documents: List[Dict[str, Any]], per_doc_type: int) -> List[Dict[str, Any]]:
        sorted_docs = sorted(
            documents,
            key=lambda item: (item.get("enacted_date") or "", item.get("created_at") or ""),
            reverse=True,
        )

        counters: Dict[str, int] = defaultdict(int)
        selected: List[Dict[str, Any]] = []

        for doc in sorted_docs:
            doc_type = doc["doc_type"]
            if counters[doc_type] >= per_doc_type:
                continue
            counters[doc_type] += 1
            selected.append(doc)

        return selected

    @staticmethod
    def _describe(metadata: Dict[str, Any]) -> Optional[str]:
        if metadata.get("description"):
            return metadata["description"]
        # Aucune ingestion n'écrit encore de description : l'autorité émettrice
        # et la référence au Journal officiel sont ce qui situe le mieux un texte.
        details = [metadata.get(key) for key in ("issuing_authority", "official_gazette")]
        return " · ".join(detail for detail in details if detail) or None

    def _sign_document_urls(self, storage_paths: List[str], expires_in: int = 3600) -> Dict[str, str]:
        paths = sorted({path for path in storage_paths if path})
        if not paths:
            return {}

        bucket = get_supabase_client().storage.from_(settings.STORAGE_BUCKET)
        # Les exceptions sont attrapées largement : un fichier ou un Storage
        # indisponible ne doit priver la page que des liens concernés.
        try:
            signed = bucket.create_signed_urls(paths, expires_in)
            return {item["path"]: item["signedURL"] for item in signed}
        except ValidationError:
            # storage3 (2.25) refuse toute la réponse groupée dès qu'un fichier
            # manque (signedURL nul) : on retombe sur une signature par fichier.
            logger.warning("Fichier manquant parmi %d documents, signature une par une", len(paths))
        except Exception:
            # Storage injoignable ou en erreur : réessayer fichier par fichier
            # ne ferait qu'ajouter un délai d'attente par document.
            logger.warning("Échec de la signature des URL de %d documents", len(paths), exc_info=True)
            return {}

        urls: Dict[str, str] = {}
        for path in paths:
            try:
                urls[path] = bucket.create_signed_url(path, expires_in)["signedURL"]
            except Exception:
                logger.warning("Échec de la signature de l'URL de %s", path, exc_info=True)
        return urls

    def list_recent_regulations_by_type(self, country_id: str, per_doc_type: int = 5) -> List[Dict[str, Any]]:
        sb = get_supabase_client()

        result = (
            sb.table("source_documents")
            .select("id,doc_type,title,enacted_date,storage_path,domain_id,raw_metadata,created_at")
            .eq("country_id", country_id)
            .order("enacted_date", desc=True)
            .execute()
        )
        documents = [
            {**doc, "doc_type": normalize_doc_type(doc.get("doc_type")) or DEFAULT_DOC_TYPE}
            for doc in result.data or []
        ]

        domain_ids = {doc.get("domain_id") for doc in documents if doc.get("domain_id")}
        domain_by_id: Dict[str, str] = {}
        if domain_ids:
            domain_result = (
                sb.table("regulatory_domains")
                .select("id,slug,name")
                .in_("id", list(domain_ids))
                .execute()
            )
            domain_by_id = {
                row["id"]: row.get("name") or row.get("slug")
                for row in (domain_result.data or [])
            }

        ranked = self._rank_recent_by_doc_type(documents=documents, per_doc_type=per_doc_type)
        urls = self._sign_document_urls([doc.get("storage_path") for doc in ranked])

        output: List[Dict[str, Any]] = []
        for doc in ranked:
            metadata = doc.get("raw_metadata") if isinstance(doc.get("raw_metadata"), dict) else {}
            output.append(
                {
                    "id": doc.get("id"),
                    "doc_type": doc["doc_type"],
                    "domain": domain_by_id.get(doc.get("domain_id")),
                    "title": doc.get("title") or "",
                    "description": self._describe(metadata),
                    "enacted_date": doc.get("enacted_date"),
                    "url": urls.get(doc.get("storage_path")),
                }
            )

        return output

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
