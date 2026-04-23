"""
mvp_acceptance.py — Checklist Go/No-Go du MVP Phase 1.

Usage:
    python mvp_acceptance.py --threshold 0.70 --top-k 5
"""

import argparse

from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from test_search import search

load_dotenv()
console = Console()

BENCHMARK_QUESTIONS = [
    "Quelles sont les pièces requises pour déposer une demande de permis de construire à Cotonou ?",
    "Quel est le délai légal d'instruction d'un permis de construire au Bénin ?",
    "Quelles sont les normes de hauteur maximale des constructions en zone résidentielle R1 ?",
    "Comment obtenir un agrément d'entreprise de construction de catégorie 2 ?",
    "Quelles sont les obligations réglementaires en matière de sécurité incendie pour un bâtiment à usage de bureau de 5 étages ?",
    "Quels documents sont exigés pour un dossier de permis en zone urbaine ?",
    "Quelle autorité délivre l'agrément des entreprises BTP ?",
    "Un bâtiment de 5 étages doit-il inclure des dispositifs incendie spécifiques ?",
    "Quelles règles d'alignement et d'emprise doivent être respectées ?",
    "Quels sont les textes de base à consulter pour urbanisme et construction ?",
]


def parse_args():
    parser = argparse.ArgumentParser(description="Validation MVP Go/No-Go")
    parser.add_argument("--threshold", type=float, default=0.70)
    parser.add_argument("--top-k", type=int, default=5)
    return parser.parse_args()


def main():
    args = parse_args()
    table = Table(title="Checklist technique MVP", show_header=True, header_style="bold cyan")
    table.add_column("Question")
    table.add_column("Résultats")
    table.add_column("Statut")

    success = 0
    for question in BENCHMARK_QUESTIONS:
        results = search(question, threshold=args.threshold, top_k=args.top_k)
        found = len(results)
        ok = found > 0
        if ok:
            success += 1
        status = "[green]GO[/]" if ok else "[red]NO[/]"
        table.add_row(question[:70] + ("…" if len(question) > 70 else ""), str(found), status)

    coverage = success / len(BENCHMARK_QUESTIONS)
    console.print(table)
    console.print(f"\n[bold]Couverture benchmark:[/] {success}/{len(BENCHMARK_QUESTIONS)} ({coverage*100:.1f}%)")

    if coverage >= 0.80:
        console.print("[bold green]✅ GO: seuil minimum atteint (>80% de questions avec résultats).[/]")
    else:
        console.print("[bold red]❌ NO-GO: couverture insuffisante, recalibrer threshold/chunking.[/]")


if __name__ == "__main__":
    main()
