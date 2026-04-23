from pathlib import Path
import os
import logging
from app.repositories.document_repo import DocumentRepository
from app.clients.llm.base import LLMClient
from app.clients.supabase_client import get_supabase_client
from app.core.config import settings
from app.services.ingestion.extractor import extract_text_from_pdf
from app.services.ingestion.chunker import split_into_chunks

logger = logging.getLogger(__name__)

class IngestionService:
    def __init__(self, doc_repo: DocumentRepository, llm: LLMClient):
        self.doc_repo = doc_repo
        self.llm = llm

    def process_document(self, document_id: str) -> int:
        """
        Orchestration complète de l'ingestion d'un document.
        Retourne le nombre de chunks insérés.
        """
        doc_data = self.doc_repo.get_document_by_id(document_id)
        storage_path = doc_data.get("storage_path")
        needs_ocr = doc_data.get("needs_ocr", False)
        
        if not storage_path:
            raise ValueError("Le document n'a pas de chemin de stockage (storage_path) défini.")

        sb = get_supabase_client()
        
        # 1. Téléchargement depuis Supabase Storage
        local_path = Path(f"/tmp/{document_id}.pdf")
        logger.info(f"Downloading {storage_path} to {local_path}...")
        
        try:
            res = sb.storage.from_(settings.STORAGE_BUCKET).download(storage_path)
            with open(local_path, "wb") as f:
                f.write(res)
        except Exception as e:
            raise RuntimeError(f"Erreur lors du téléchargement depuis Supabase: {e}")

        try:
            # 2. Extraction
            logger.info("Extraction en cours...")
            pages = extract_text_from_pdf(local_path, force_ocr=needs_ocr)
            if not pages:
                raise ValueError("Aucun texte extrait du PDF.")

            # 3. Découpage en fragments (Chunker)
            logger.info("Découpage en chunks...")
            chunks = split_into_chunks(pages)
            if not chunks:
                raise ValueError("Aucun chunk produit (document trop court ?).")

            # 4. Génération des Embeddings
            logger.info("Génération des embeddings...")
            texts = [c["content"] for c in chunks]
            
            # Gère les limites de tokens / rate limiting à l'intérieur du client ou ici.
            embeddings = self.llm.embed_documents(texts)
            
            # Injection des embeddings
            for i, chunk in enumerate(chunks):
                chunk["embedding"] = embeddings[i]

            # 5. Persistance
            logger.info("Sauvegarde en base de données...")
            inserted_count = self.doc_repo.insert_chunks_batch(chunks, document_id)
            
            # Mettre à jour l'état final
            self.doc_repo.mark_document_indexed(document_id, inserted_count)
            logger.info(f"Ingestion terminée pour {document_id} avec {inserted_count} chunks.")
            
            return inserted_count
            
        finally:
            # Nettoyage
            if local_path.exists():
                os.remove(local_path)
