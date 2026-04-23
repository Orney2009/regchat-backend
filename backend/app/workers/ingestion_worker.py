import logging
from app.workers.tasks import celery_app
from app.services.ingestion_service import IngestionService
from app.repositories.document_repo import DocumentRepository
from app.clients.llm.factory import get_llm_client

logger = logging.getLogger(__name__)

@celery_app.task(bind=True, max_retries=3)
def process_document_ingestion(self, document_id: str):
    logger.info(f"Démarrage Ingestion Celery pour document_id: {document_id}")
    
    doc_repo = DocumentRepository()
    llm = get_llm_client()
    ingestion_service = IngestionService(doc_repo=doc_repo, llm=llm)
    
    try:
        inserted_count = ingestion_service.process_document(document_id)
        return {"status": "success", "document_id": document_id, "chunks": inserted_count}
    except Exception as exc:
        logger.error(f"Erreur d'ingestion pour {document_id}: {exc}")
        # En cas d'erreur totale on peut marquer le doc en failed
        doc_repo.mark_document_failed(document_id, str(exc))
        # self.retry(exc=exc, countdown=60)
        raise exc
