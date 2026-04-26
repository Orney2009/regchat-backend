from pydantic import BaseModel, Field
from typing import Optional


class ProjectParams(BaseModel):
    """Paramètres optionnels du projet utilisateur pour personnaliser la fiche."""
    project_name: Optional[str] = Field(None, description="Nom du projet (ex: Villa Dupont)")
    location: Optional[str] = Field(None, description="Lieu du projet (ex: Cotonou, Akpakpa)")
    construction_type: Optional[str] = Field(None, description="Type de construction (ex: Résidentiel, Commercial)")
    surface_m2: Optional[float] = Field(None, description="Surface du projet en m²")
    floors: Optional[int] = Field(None, description="Nombre d'étages")
    notes: Optional[str] = Field(None, description="Notes libres ou contraintes spécifiques")


class SheetRequest(BaseModel):
    subject: str = Field(..., description="Sujet de la fiche (ex: 'Normes parasismiques Bénin')")
    country: str = Field(default="BEN", description="Code pays ISO")
    domain: Optional[str] = Field(None, description="Slug du domaine réglementaire (optionnel)")
    top_k: int = Field(default=8, description="Nombre de chunks RAG à inclure (contexte)")
    threshold: float = Field(default=0.65, description="Seuil de similarité pour RAG")
    project_params: Optional[ProjectParams] = Field(None, description="Paramètres du projet de l'utilisateur pour personnalisation")


class SheetResponse(BaseModel):
    sheet_id: str
    title: str
    download_url: str = Field(..., description="URL signée pour télécharger le PDF (valide 1h)")
    content_preview: str = Field(..., description="Aperçu des 500 premiers caractères du contenu Markdown")
