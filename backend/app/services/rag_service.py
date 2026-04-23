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
        system = (
            "Tu es un assistant expert en réglementation. "
            "Réponds uniquement à partir du contexte fourni. "
            "Si l'information n'est pas dans le contexte, indique clairement les limites."
        )
        user_prompt = (
            f"Question: {question}\n\n"
            f"Contexte réglementaire:\n{context}\n\n"
            "Réponds en français avec:\n"
            "1) une réponse structurée;\n"
            "2) une section 'Sources' listant reference_number + section_ref;\n"
            "3) un niveau de confiance (Haute/Moyenne/A vérifier)."
        )
        return f"{system}\n\n{user_prompt}", cited

    def compute_confidence(self, chunks: List[Dict[str, Any]]) -> float:
        if not chunks:
            return 0.0
        avg = sum(chunk.get("similarity", 0.0) for chunk in chunks) / len(chunks)
        return max(0.0, min(1.0, avg))
