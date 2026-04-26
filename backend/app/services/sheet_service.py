"""
sheet_service.py — Orchestre la génération complète d'une fiche synthétique PDF.
Pipeline : RAG → LLM → Renderer → Upload Supabase → URL signée
"""
from pathlib import Path
from typing import Optional

from fastapi import HTTPException

from app.schemas.sheet import SheetRequest, SheetResponse, ProjectParams
from app.services.rag_service import RAGService
from app.services.sheet_renderer import SheetRenderer
from app.repositories.sheet_repo import SheetRepository
from app.repositories.conversation_repo import ConversationRepository
from app.clients.llm.base import LLMClient

# Chemin vers le prompt système de génération de fiche
_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "system" / "sheet_generation.txt"


def _load_prompt_template() -> str:
    """Charge le template de prompt depuis le fichier texte."""
    if _PROMPT_PATH.exists():
        return _PROMPT_PATH.read_text(encoding="utf-8")
    # Fallback minimal si le fichier est absent
    return (
        "Tu es un expert en réglementation. "
        "Génère une fiche synthétique structurée avec les sections : "
        "Résumé, Textes de référence, Démarches, Points de vigilance.\n\n"
        "CONTEXTE : {context}\n{project_section}"
    )


def _build_project_section(params: Optional[ProjectParams]) -> str:
    """Construit la section projet à injecter dans le prompt si des params sont fournis."""
    if not params:
        return ""

    lines = ["## 6. Contexte du Projet de l'Utilisateur"]
    lines.append(
        "En tenant compte des paramètres ci-dessous, précise quelles règles "
        "s'appliquent spécifiquement à ce projet :"
    )
    if params.project_name:
        lines.append(f"- Nom du projet : {params.project_name}")
    if params.location:
        lines.append(f"- Localisation : {params.location}")
    if params.construction_type:
        lines.append(f"- Type de construction : {params.construction_type}")
    if params.surface_m2:
        lines.append(f"- Surface : {params.surface_m2} m²")
    if params.floors:
        lines.append(f"- Nombre d'étages : {params.floors}")
    if params.notes:
        lines.append(f"- Notes : {params.notes}")

    return "\n".join(lines)


class SheetService:

    def __init__(
        self,
        rag_service: RAGService,
        llm: LLMClient,
        sheet_repo: SheetRepository,
        conv_repo: ConversationRepository,
    ):
        self.rag_service = rag_service
        self.llm = llm
        self.sheet_repo = sheet_repo
        self.conv_repo = conv_repo
        self.renderer = SheetRenderer()

    def generate_sheet(self, req: SheetRequest, user_id: Optional[str] = None) -> SheetResponse:
        """
        Génère une fiche synthétique PDF sur le sujet demandé.

        1. Résolution pays/domaine
        2. Retrieval RAG contextuel
        3. Génération du contenu Markdown par le LLM
        4. Rendu PDF par SheetRenderer
        5. Upload vers Supabase Storage
        6. Retour de l'URL signée de téléchargement
        """
        # 1. Résolution pays / domaine
        try:
            country_id = self.conv_repo.get_country_id(req.country)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

        domain_id = None
        if req.domain:
            try:
                domain_id = self.conv_repo.get_domain_id(country_id, req.domain)
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))

        # 2. RAG — Recherche des chunks réglementaires pertinents
        chunks = self.rag_service.retrieve_context(
            query=req.subject,
            country_id=country_id,
            domain_id=domain_id,
            threshold=req.threshold,
            top_k=req.top_k,
        )

        if not chunks:
            raise HTTPException(
                status_code=422,
                detail=f"Aucune source réglementaire trouvée pour le sujet '{req.subject}' "
                       f"avec les paramètres fournis. Essayez d'abaisser le seuil ou de reformuler le sujet."
            )

        # 3. Construction du prompt et génération LLM
        context_parts = []
        for chunk in chunks:
            ref = chunk.get("reference_number", "N/A")
            sec = chunk.get("section_ref", "N/A")
            content = chunk.get("content", "")
            context_parts.append(f"[{ref} | {sec}]\n{content}")
        context = "\n\n---\n\n".join(context_parts)

        project_section = _build_project_section(req.project_params)
        prompt_template = _load_prompt_template()
        prompt = prompt_template.format(context=context, project_section=project_section)

        generation_result = self.llm.generate_content(prompt=prompt)
        content_md = generation_result["text"]

        # Extraire le titre depuis le contenu généré ou utiliser le sujet
        title = req.subject
        for line in content_md.splitlines():
            if line.startswith("# ") and not line.startswith("## "):
                title = line[2:].strip()
                break

        # 4. Rendu PDF
        pdf_bytes = self.renderer.render(
            title=title,
            subject=req.subject,
            content_md=content_md,
            project_params=req.project_params,
        )

        # 5. Persistance en base et upload Storage
        sheet_id = self.sheet_repo.create_sheet(
            title=title,
            subject=req.subject,
            content_md=content_md,
            country_id=country_id,
            domain_id=domain_id,
            user_id=user_id,
            sheet_type="synthese",
        )

        storage_path = self.sheet_repo.upload_sheet_pdf(pdf_bytes, sheet_id)
        self.sheet_repo.update_sheet_storage(sheet_id, storage_path)

        # 6. URL signée (valide 1h)
        download_url = self.sheet_repo.get_download_url(storage_path)

        return SheetResponse(
            sheet_id=sheet_id,
            title=title,
            download_url=download_url,
            content_preview=content_md[:500],
        )
