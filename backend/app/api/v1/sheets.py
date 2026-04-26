from fastapi import APIRouter, Depends, HTTPException, status
from app.schemas.sheet import SheetRequest, SheetResponse
from app.services.sheet_service import SheetService
from app.api.deps import get_sheet_service
from app.api.auth_deps import get_optional_user, get_current_user

router = APIRouter()


@router.post(
    "/generate",
    response_model=SheetResponse,
    summary="Générer une fiche synthétique PDF",
)
def generate_sheet(
    request: SheetRequest,
    sheet_service: SheetService = Depends(get_sheet_service),
    user = Depends(get_optional_user),
):
    """
    Génère une fiche synthétique PDF sur un sujet réglementaire donné.

    - Récupère les sources pertinentes via RAG
    - Génère un contenu structuré (résumé, textes de référence, démarches, vigilance)
    - Produit un PDF téléchargeable depuis Supabase Storage
    - Si l'utilisateur est connecté, la fiche lui est associée dans son historique

    **Paramètres de personnalisation** : fournissez `project_params` pour adapter
    la fiche aux spécificités de votre projet (localisation, surface, type de construction…).
    """
    user_id = user.id if user else None
    return sheet_service.generate_sheet(request, user_id=user_id)


@router.get(
    "/{sheet_id}",
    response_model=SheetResponse,
    summary="Récupérer une fiche existante",
)
def get_sheet(
    sheet_id: str,
    sheet_service: SheetService = Depends(get_sheet_service),
    user = Depends(get_current_user),
):
    """
    Récupère les métadonnées et l'URL de téléchargement d'une fiche existante.
    L'accès est restreint au propriétaire de la fiche (authentification requise).
    """
    sheet = sheet_service.sheet_repo.get_sheet(sheet_id, user_id=user.id)
    if not sheet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fiche introuvable ou vous n'y avez pas accès.",
        )
    download_url = sheet_service.sheet_repo.get_download_url(sheet.get("storage_path", ""))
    return SheetResponse(
        sheet_id=sheet["id"],
        title=sheet["title"],
        download_url=download_url,
        content_preview=sheet.get("content_md", "")[:500],
    )
