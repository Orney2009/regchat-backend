"""
embedder.py — Génération des embeddings via Google Gemini API.
Gère le batching, le retry automatique et le rate limiting.
"""

import os
import time
from typing import Optional

from google import genai
from google.genai import types
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

EMBEDDING_BATCH_SIZE = 100


def get_gemini_client() -> genai.Client:
    """Retourne un client Gemini configuré."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY non définie dans l'environnement.")
    return genai.Client(api_key=api_key)


def generate_embeddings(
    chunks: list[dict],
    console: Optional[Console] = None,
) -> list[dict]:
    """
    Génère les embeddings pour une liste de chunks.

    Entrée : [{"chunk_index": 0, "content": "...", ...}, ...]
    Sortie  : même liste avec clé "embedding" ajoutée à chaque chunk.
    """
    log = console.print if console else print

    model      = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
    dimensions = int(os.getenv("EMBEDDING_DIMENSIONS", "1536"))

    client = get_gemini_client()
    texts  = [chunk["content"] for chunk in chunks]

    log(f"  🤖 Modèle : {model} ({dimensions} dimensions)")
    log(f"  📦 {len(texts)} textes → {(len(texts) - 1) // EMBEDDING_BATCH_SIZE + 1} batch(es)")

    all_embeddings = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("  Génération embeddings...", total=len(texts))

        for i in range(0, len(texts), EMBEDDING_BATCH_SIZE):
            batch = texts[i : i + EMBEDDING_BATCH_SIZE]
            embeddings = _embed_batch_with_retry(client, batch, model, dimensions)
            all_embeddings.extend(embeddings)
            progress.advance(task, len(batch))

            # Pause légère pour lisser le débit API
            if i + EMBEDDING_BATCH_SIZE < len(texts):
                time.sleep(0.1)

    # Injecter les embeddings dans les chunks
    result = []
    for chunk, embedding in zip(chunks, all_embeddings):
        result.append({**chunk, "embedding": embedding})

    # Validation rapide des dimensions
    if result:
        actual_dim = len(result[0]["embedding"])
        if actual_dim != dimensions:
            raise ValueError(
                f"Dimension inattendue : attendu {dimensions}, obtenu {actual_dim}. "
                "Vérifiez EMBEDDING_DIMENSIONS dans .env."
            )

    return result


@retry(
    stop=stop_after_attempt(int(os.getenv("MAX_RETRIES", "3"))),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    retry=retry_if_exception_type(Exception),
    reraise=True,
)
def _embed_batch_with_retry(
    client: genai.Client,
    texts: list[str],
    model: str,
    dimensions: int,
) -> list[list[float]]:
    """
    Appel API Gemini avec retry automatique sur erreur transitoire.
    Tenacity gère les backoffs exponentiels.
    """
    response = client.models.embed_content(
        model=model,
        contents=texts,
        config=types.EmbedContentConfig(output_dimensionality=dimensions),
    )

    if not response.embeddings:
        raise ValueError("Aucun embedding retourné par Gemini.")

    # L'API retourne une embedding par entrée dans l'ordre
    return [item.values for item in response.embeddings]


def compute_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Calcule la similarité cosinus entre deux vecteurs (pour tests locaux)."""
    import math

    dot_product = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return dot_product / (norm_a * norm_b)
