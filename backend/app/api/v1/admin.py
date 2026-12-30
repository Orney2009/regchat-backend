import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.api.auth_deps import require_admin
from app.api.deps import get_conversation_repo, get_document_repo
from app.domain.doc_types import DOC_TYPES, normalize_doc_type
from app.repositories.conversation_repo import ConversationRepository
from app.repositories.document_repo import DocumentRepository
from app.workers.ingestion_worker import process_document_ingestion

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_admin)])

@router.post("/documents/upload", summary="Uploader un document pour indexation")
async def upload_document(
    file: UploadFile = File(...),
    reference_number: str = Form(...),
    title: str = Form(...),
    doc_type: str = Form(...),
    country: str = Form("BEN"),
    domain: str = Form(None),
    enacted_date: str = Form(None),
    effective_date: str = Form(None),
    needs_ocr: bool = Form(False),
    doc_repo: DocumentRepository = Depends(get_document_repo),
    conv_repo: ConversationRepository = Depends(get_conversation_repo)
):
    """
    Reçoit un PDF en direct, renseigne la base de données, 
    l'envoie vers le Storage Cloud et lance l'analyse automatisée Celery en arrière-plan.
    """
    if file.content_type != "application/pdf":
        raise HTTPException(status_code=400, detail="Seuls les fichiers PDF sont acceptés.")

    canonical_doc_type = normalize_doc_type(doc_type)
    if canonical_doc_type is None:
        raise HTTPException(
            status_code=422,
            detail=f"Type de document inconnu. Valeurs acceptées : {', '.join(DOC_TYPES)}.",
        )
        
    try:
        # Résolution du pays
        try:
            country_id = conv_repo.get_country_id(country)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
            
        domain_id = None
        if domain:
            try:
                domain_id = conv_repo.get_domain_id(country_id, domain)
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))

        file_content = await file.read()
        
        # Enregistrement initial en BD (Génère l'ID du document)
        document_id = doc_repo.get_or_create_document(
            reference_number=reference_number,
            title=title,
            doc_type=canonical_doc_type,
            country_id=country_id,
            domain_id=domain_id,
            enacted_date=enacted_date,
            effective_date=effective_date,
            original_filename=file.filename,
            file_size_bytes=len(file_content),
            needs_ocr=needs_ocr
        )

        # Envoi sécurisé vers le stockage distant Supabase
        storage_path = doc_repo.upload_pdf_to_storage(
            file_content=file_content, 
            document_id=document_id, 
            reference_number=reference_number
        )

        # Déclenchement transparent du Worker Celery
        try:
            process_document_ingestion.delay(document_id)
        except Exception as e:
            logger.exception("Mise en file Celery impossible pour le document %s", document_id)
            raise HTTPException(
                status_code=500,
                detail="Le document a été enregistré mais son indexation n'a pas pu être lancée.",
            ) from e

        return {
            "status": "queued",
            "message": "Le document a été sauvegardé. L'indexation est en file d'attente.",
            "document_id": document_id,
            "storage_path": storage_path
        }

    except HTTPException:
        # Relayer les erreurs HTTP standard
        raise
    except Exception as e:
        logger.exception("Échec de l'upload du document %s", reference_number)
        raise HTTPException(status_code=500, detail="Erreur système interne.") from e
