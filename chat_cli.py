"""
chat_cli.py — Boucle conversationnelle MVP avec citations.

Usage:
    python chat_cli.py --question "Quelles pièces pour un permis ?"
    python chat_cli.py --question "..." --domain permis-construire --threshold 0.72
"""

import argparse
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types
from rich.console import Console
from rich.panel import Panel

from db import (
    create_anonymous_conversation,
    get_client,
    get_country_id,
    get_domain_id,
    insert_message,
)

load_dotenv()
console = Console()


DISCLAIMER = (
    "Ces informations sont indicatives. Consultez un professionnel pour tout projet spécifique."
)


def parse_args():
    parser = argparse.ArgumentParser(description="Chatbot MVP RAG avec citations")
    parser.add_argument("--question", required=True, help="Question utilisateur")
    parser.add_argument("--domain", help="Filtrer la recherche sur un domaine")
    parser.add_argument("--country", default="BEN", help="Code pays ISO (défaut: BEN)")
    parser.add_argument("--threshold", type=float, default=0.70, help="Seuil de similarité")
    parser.add_argument("--top-k", type=int, default=6, help="Nombre max de chunks récupérés")
    return parser.parse_args()


def embed_query(client: genai.Client, query: str) -> list[float]:
    model = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
    dimensions = int(os.getenv("EMBEDDING_DIMENSIONS", "1536"))
    res = client.models.embed_content(
        model=model,
        contents=[query],
        config=types.EmbedContentConfig(output_dimensionality=dimensions),
    )
    return res.embeddings[0].values


def retrieve_chunks(
    query_embedding: list[float],
    country_id: str,
    domain_id: str | None,
    threshold: float,
    top_k: int,
) -> list[dict]:
    sb = get_client()
    params = {
        "query_embedding": query_embedding,
        "match_threshold": threshold,
        "match_count": top_k,
        "p_country_id": country_id,
        "p_domain_id": domain_id,
    }
    res = sb.rpc("search_chunks", params).execute()
    return res.data or []


def build_prompt(question: str, chunks: list[dict]) -> tuple[str, list[dict]]:
    cited = []
    context_parts = []
    for chunk in chunks:
        cited.append(
            {
                "chunk_id": chunk["chunk_id"],
                "reference_number": chunk["reference_number"],
                "section_ref": chunk.get("section_ref"),
                "section_title": chunk.get("section_title"),
                "similarity": chunk["similarity"],
            }
        )
        context_parts.append(
            f"[{chunk['reference_number']} | {chunk.get('section_ref') or 'N/A'}]\n{chunk['content']}"
        )

    context = "\n\n---\n\n".join(context_parts)
    system = (
        "Tu es un assistant expert en réglementation de la construction au Bénin. "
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


def compute_confidence(chunks: list[dict]) -> float:
    if not chunks:
        return 0.0
    avg = sum(chunk["similarity"] for chunk in chunks) / len(chunks)
    return max(0.0, min(1.0, avg))


def main():
    args = parse_args()

    llm_model = os.getenv("CHAT_MODEL", "gemini-1.5-pro")
    llm_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

    country_id = get_country_id(args.country)
    domain_id = get_domain_id(country_id, args.domain) if args.domain else None
    conversation_id = create_anonymous_conversation(country_id=country_id, domain_id=domain_id)
    insert_message(conversation_id=conversation_id, role="user", content=args.question)

    query_embedding = embed_query(llm_client, args.question)
    chunks = retrieve_chunks(query_embedding, country_id, domain_id, args.threshold, args.top_k)

    if not chunks:
        fallback = (
            "Je ne dispose pas de sources réglementaires suffisantes pour répondre de manière fiable.\n\n"
            f"{DISCLAIMER}"
        )
        insert_message(
            conversation_id=conversation_id,
            role="assistant",
            content=fallback,
            confidence_score=0.0,
            model_used=llm_model,
        )
        console.print(Panel(fallback, title="Réponse", border_style="yellow"))
        return

    prompt, cited_chunks = build_prompt(args.question, chunks)
    completion = llm_client.models.generate_content(
        model=llm_model,
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.1),
    )
    answer = completion.text or ""
    confidence = compute_confidence(chunks)
    if confidence < 0.65:
        answer = f"{answer}\n\n{DISCLAIMER}"

    insert_message(
        conversation_id=conversation_id,
        role="assistant",
        content=answer,
        cited_chunks=cited_chunks,
        confidence_score=confidence,
        model_used=llm_model,
        prompt_tokens=getattr(completion.usage_metadata, "prompt_token_count", None),
        completion_tokens=getattr(completion.usage_metadata, "candidates_token_count", None),
    )

    console.print(Panel(answer, title="Réponse", border_style="green"))
    console.print(f"[dim]Conversation ID: {conversation_id}[/]")


if __name__ == "__main__":
    main()
