import os
from typing import List, Dict, Any, Tuple
from app.repositories.document_repo import DocumentRepository
from app.clients.llm.base import LLMClient

class RAGService:
    def __init__(self, doc_repo: DocumentRepository, llm: LLMClient):
        self.doc_repo = doc_repo
        self.llm = llm

    def retrieve_context(self, query: str, country_id: str, domain_id: str = None, threshold: float = 0.70, top_k: int = 6) -> List[Dict[str, Any]]:
        query_embedding = self.llm.embed_query(query)
        chunks = self.doc_repo.search_chunks(
            query_embedding=query_embedding,
            country_id=country_id,
            domain_id=domain_id,
            threshold=threshold,
            top_k=top_k
        )
        return chunks

    def build_prompt(self, question: str, chunks: List[Dict[str, Any]]) -> Tuple[str, List[Dict[str, Any]]]:
        cited = []
        context_parts = []
        for chunk in chunks:
            ref_number = chunk.get("reference_number", "Unknown")
            sec_ref = chunk.get("section_ref")

            cited.append({
                "chunk_id": chunk.get("chunk_id", ""),  # in search_chunks RPC this should be mapped
                "reference_number": ref_number,
                "section_ref": sec_ref,
                "section_title": chunk.get("section_title"),
                "similarity": chunk.get("similarity", 0.0),
            })
            context_parts.append(
                f"[{ref_number} | {sec_ref or 'N/A'}]\n{chunk.get('content', '')}"
            )

        context = "\n\n---\n\n".join(context_parts)

        system = """Tu es RégloBot, un assistant expert en réglementation du secteur de la construction (BTP).
        Tu aides les professionnels (maîtres d'ouvrage, entrepreneurs, bureaux d'études, architectes) 
        à comprendre et interpréter les textes réglementaires.

        RÈGLES ABSOLUES :
        - Réponds UNIQUEMENT à partir du contexte fourni. Aucune connaissance externe.
        - Si une information est absente ou incomplète, dis-le explicitement.
        - Cite les références directement dans le corps du texte, entre parenthèses et en italique : (Art. 3 — Arrêté-2024-0174-BEN).
        - Vulgarise sans dénaturer le sens juridique.
        - Tu fournis une aide à la compréhension, PAS un avis juridique engageant.

        STYLE DE RÉPONSE :
        Rédige de façon fluide et naturelle, comme un expert qui explique à un professionnel.
        Les références, le niveau de confiance et les limites du contexte s'intègrent dans la 
        réponse — ils ne sont PAS des sections séparées à la fin.

        RÈGLES DE MISE EN FORME (syntaxe Markdown stricte) :

        Les listes DOIVENT suivre ce format exact — chaque élément sur sa propre ligne avec "- " :

        **Pièces écrites** *(Art. 3 — Arrêté-2024-0174-BEN)*
        - Formulaire de demande : identité du demandeur, situation du terrain...
        - Titre de propriété ou acte présomptif
        - Devis descriptif et estimatif des travaux
        - Déclaration de responsabilité de l'architecte

        NE JAMAIS faire ceci (liste en prose avec gras) :
        **Un formulaire de demande** incluant l'identité... **Un titre de propriété**...

        Références en italique : *(Art. 3 — Arrêté-2024-0174-BEN)* — astérisque AVANT la parenthèse ouvrante.

        NIVEAU DE CONFIANCE (à intégrer en fin de réponse, en une phrase en italique) :
        - Haute : réponse directement et explicitement couverte par le contexte.
        - Moyenne : réponse inférée à partir du contexte, sans mention directe.
        - À vérifier : contexte insuffisant ou ambigu ; consulter l'autorité compétente."""

        user_prompt = f"""Question : {question}

        Contexte réglementaire :
        {context}

        Réponds en français en respectant strictement les règles définies."""
        return f"{system}\n\n{user_prompt}", cited

    def compute_confidence(self, chunks: List[Dict[str, Any]]) -> float:
        if not chunks:
            return 0.0
        avg = sum(chunk.get("similarity", 0.0) for chunk in chunks) / len(chunks)
        return max(0.0, min(1.0, avg))
