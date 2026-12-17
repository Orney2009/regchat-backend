from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_conversation_repo, get_document_repo
from app.repositories.conversation_repo import ConversationRepository
from app.repositories.document_repo import DocumentRepository
from app.schemas.regulation import RegulationItem

router = APIRouter()


@router.get("/", response_model=List[RegulationItem], summary="Liste des réglementations récentes")
def list_regulations(
    country: str = Query("BEN", pattern="^[A-Za-z]{3}$", description="Code ISO 3166-1 alpha-3 du pays."),
    doc_repo: DocumentRepository = Depends(get_document_repo),
    conv_repo: ConversationRepository = Depends(get_conversation_repo),
) -> List[RegulationItem]:
    try:
        country_id = conv_repo.get_country_id(country.upper())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return doc_repo.list_recent_regulations_by_type(country_id=country_id, per_doc_type=5)
