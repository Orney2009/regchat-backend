"""
test_search.py — Tester la recherche sémantique après ingestion
Permet de valider que les chunks indexés sont bien retrouvés.

Usage:
    python test_search.py --query "Quelles pièces pour un permis de construire ?"
    python test_search.py --query "délai instruction permis" --domain permis-construire
    python test_search.py --list-docs
"""

import argparse
import os
import sys

from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

load_dotenv()
console = Console()


def parse_args():
    parser = argparse.ArgumentParser(description="Test de recherche sémantique RAG")
    parser.add_argument("--query", help="Question à tester")
    parser.add_argument("--domain", help="Filtrer par domaine (slug)")
    parser.add_argument("--threshold", type=float, default=0.70, help="Seuil de similarité (défaut: 0.70)")
    parser.add_argument("--top-k", type=int, default=5, help="Nombre de résultats (défaut: 5)")
    parser.add_argument("--list-docs", action="store_true", help="Lister les documents indexés")
    parser.add_argument("--benchmark", action="store_true", help="Lancer les questions benchmark CDC")
    parser.add_argument("--calibrate", action="store_true", help="Tester plusieurs seuils de similarité")
    return parser.parse_args()


def embed_query(query: str) -> list[float]:
    """Génère l'embedding de la requête utilisateur."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    model  = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
    dims   = int(os.getenv("EMBEDDING_DIMENSIONS", "1536"))

    response = client.models.embed_content(
        model=model,
        contents=[query],
        config=types.EmbedContentConfig(output_dimensionality=dims),
    )
    return response.embeddings[0].values


def search(query: str, domain_slug: str = None, threshold: float = 0.70, top_k: int = 5):
    """Effectue la recherche sémantique via la fonction search_chunks() de Supabase."""
    from supabase import create_client

    sb = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_SERVICE_KEY"))

    console.print(f"\n[bold cyan]🔍 Requête :[/] {query}")
    console.print("[dim]Génération de l'embedding...[/]")

    query_embedding = embed_query(query)

    # Résolution optionnelle du domaine
    domain_id = None
    if domain_slug:
        result = sb.table("regulatory_domains").select("id").eq("slug", domain_slug).execute()
        if result.data:
            domain_id = result.data[0]["id"]

    # Appel de la fonction PostgreSQL search_chunks
    params = {
        "query_embedding": query_embedding,
        "match_threshold": threshold,
        "match_count":     top_k,
        "p_country_id":    None,
        "p_domain_id":     domain_id,
    }

    console.print("[dim]Recherche en cours...[/]\n")
    result = sb.rpc("search_chunks", params).execute()
    return result.data or []


def display_results(results: list[dict], query: str):
    """Affiche les résultats de recherche de façon lisible."""
    if not results:
        console.print("[bold yellow]⚠️  Aucun résultat trouvé.[/]")
        console.print("[dim]Conseils : baisser le threshold (--threshold 0.60), vérifier que des documents sont indexés.[/]")
        return

    console.print(f"[bold green]✅ {len(results)} chunk(s) trouvé(s)[/]\n")

    for i, r in enumerate(results, 1):
        similarity_pct = f"{r['similarity'] * 100:.1f}%"
        color = "green" if r["similarity"] > 0.80 else "yellow" if r["similarity"] > 0.70 else "red"

        console.print(Panel(
            f"[bold]{r['doc_title']}[/]\n"
            f"[dim]Ref:[/] {r['reference_number']}  |  "
            f"[dim]Type:[/] {r['doc_type']}  |  "
            f"[dim]Section:[/] {r.get('section_ref') or 'N/A'}  |  "
            f"[dim]Similarité:[/] [{color}]{similarity_pct}[/{color}]\n\n"
            f"{r['content'][:400]}{'…' if len(r['content']) > 400 else ''}",
            title=f"#{i}",
            border_style=color,
        ))


def list_indexed_documents():
    """Affiche tous les documents indexés."""
    from db import list_documents

    docs = list_documents()
    if not docs:
        console.print("[yellow]Aucun document indexé.[/]")
        return

    table = Table(title="Documents indexés", show_header=True, header_style="bold cyan")
    table.add_column("Référence", style="cyan")
    table.add_column("Titre")
    table.add_column("Type")
    table.add_column("Domaine")
    table.add_column("Statut")
    table.add_column("Chunks", justify="right")

    for doc in docs:
        status_color = "green" if doc["processing_status"] == "indexed" else "yellow"
        table.add_row(
            doc["reference_number"],
            doc["title"][:50] + ("…" if len(doc["title"]) > 50 else ""),
            doc["doc_type"],
            doc.get("domain_name", "N/A"),
            f"[{status_color}]{doc['processing_status']}[/{status_color}]",
            str(doc.get("chunk_count", 0)),
        )

    console.print(table)


def main():
    args = parse_args()
    benchmark_questions = [
        "Quelles sont les pièces requises pour déposer une demande de permis de construire à Cotonou ?",
        "Quel est le délai légal d'instruction d'un permis de construire au Bénin ?",
        "Quelles sont les normes de hauteur maximale des constructions en zone résidentielle R1 ?",
        "Comment obtenir un agrément d'entreprise de construction de catégorie 2 ?",
        "Quelles sont les obligations réglementaires en matière de sécurité incendie pour un bâtiment à usage de bureau de 5 étages ?",
    ]

    if args.list_docs:
        list_indexed_documents()
        return

    if args.calibrate:
        thresholds = [0.60, 0.65, 0.70, 0.75, 0.80]
        console.print("\n[bold cyan]═══ CALIBRATION DES SEUILS ═══[/]")
        for threshold in thresholds:
            success_count = 0
            for question in benchmark_questions:
                res = search(question, domain_slug=args.domain, threshold=threshold, top_k=3)
                if res:
                    success_count += 1
            console.print(
                f"  threshold={threshold:.2f} -> "
                f"[green]{success_count}/5[/] questions avec >=1 résultat"
            )
        return

    if args.benchmark:
        console.print("\n[bold cyan]═══ BENCHMARK CDC ═══[/]")
        for q in benchmark_questions:
            res = search(q, domain_slug=args.domain, threshold=args.threshold, top_k=3)
            status = f"[green]✅ {len(res)} résultats[/]" if res else "[red]❌ 0 résultat[/]"
            console.print(f"  {status}  {q[:80]}…")
        return

    if not args.query:
        console.print("[bold red]❌ Fournissez --query, --benchmark, --calibrate ou --list-docs[/]")
        sys.exit(1)

    results = search(
        query=args.query,
        domain_slug=args.domain,
        threshold=args.threshold,
        top_k=args.top_k,
    )
    display_results(results, args.query)


if __name__ == "__main__":
    main()
