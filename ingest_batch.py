"""
ingest_batch.py — Ingestion de plusieurs documents depuis un fichier de configuration
Utile pour indexer tout le corpus réglementaire d'un coup.

Usage:
    python ingest_batch.py --config documents.json
    python ingest_batch.py --config documents.json --dry-run
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

load_dotenv()
console = Console()

# ──────────────────────────────────────────────────────────────────────────────
# Exemple de fichier documents.json :
# [
#   {
#     "file": "docs/loi_2017_15_urbanisme.pdf",
#     "ref": "LOI-2017-15-BEN",
#     "title": "Loi n°2017-15 portant Code de l'Urbanisme et de la Construction",
#     "type": "loi",
#     "domain": "permis-construire",
#     "enacted": "2017-06-19",
#     "authority": "Assemblée Nationale du Bénin",
#     "gazette": "JO N°28 du 2017-07-10"
#   },
#   ...
# ]
# ──────────────────────────────────────────────────────────────────────────────


def parse_args():
    parser = argparse.ArgumentParser(description="Ingestion par lot de documents réglementaires")
    parser.add_argument("--config", required=True, help="Chemin vers le fichier JSON de configuration")
    parser.add_argument("--dry-run", action="store_true", help="Simulation sans écriture en base")
    parser.add_argument("--start-from", type=int, default=0, help="Reprendre à partir du document N (0-indexé)")
    return parser.parse_args()


def validate_documents(documents: list[dict]) -> list[str]:
    """Vérifie les champs minimums et les doublons de références."""
    required_fields = {"file", "ref", "title", "type", "domain"}
    errors = []
    seen_refs = set()

    for idx, doc in enumerate(documents):
        missing = [field for field in required_fields if not doc.get(field)]
        if missing:
            errors.append(f"Document #{idx}: champs manquants {missing}")
            continue
        if doc["ref"] in seen_refs:
            errors.append(f"Document #{idx}: référence dupliquée '{doc['ref']}'")
        seen_refs.add(doc["ref"])

    return errors


def run_single_ingest(doc: dict, dry_run: bool) -> bool:
    """Lance l'ingestion d'un seul document via ingest.py. Retourne True si succès."""
    cmd = [
        sys.executable, "ingest.py",
        "--file",   doc["file"],
        "--ref",    doc["ref"],
        "--title",  doc["title"],
        "--type",   doc["type"],
        "--domain", doc["domain"],
    ]

    if doc.get("enacted"):
        cmd += ["--enacted", doc["enacted"]]
    if doc.get("effective"):
        cmd += ["--effective", doc["effective"]]
    if doc.get("authority"):
        cmd += ["--authority", doc["authority"]]
    if doc.get("source_url"):
        cmd += ["--source-url", doc["source_url"]]
    if doc.get("gazette"):
        cmd += ["--gazette", doc["gazette"]]
    if doc.get("force_ocr"):
        cmd += ["--force-ocr"]
    if dry_run:
        cmd += ["--dry-run"]

    result = subprocess.run(cmd, capture_output=False)
    return result.returncode == 0


def main():
    args = parse_args()

    config_path = Path(args.config)
    if not config_path.exists():
        console.print(f"[bold red]❌ Fichier de config introuvable : {config_path}[/]")
        sys.exit(1)

    with open(config_path) as f:
        documents = json.load(f)

    validation_errors = validate_documents(documents)
    if validation_errors:
        console.print("[bold red]❌ Configuration invalide:[/]")
        for err in validation_errors:
            console.print(f"  - {err}")
        sys.exit(1)

    console.print(f"\n[bold cyan]📚 Ingestion par lot — {len(documents)} document(s)[/]")
    if args.dry_run:
        console.print("[bold yellow]⚠️  Mode DRY RUN — aucune écriture en base[/]")
    if args.start_from > 0:
        console.print(f"[dim]Reprise à partir du document #{args.start_from}[/]")

    results = []
    documents_to_process = documents[args.start_from:]

    for i, doc in enumerate(documents_to_process, start=args.start_from):
        console.print(f"\n[bold]━━━ [{i+1}/{len(documents)}] {doc['ref']} ━━━[/]")

        # Vérifier que le fichier existe avant de lancer
        if not Path(doc["file"]).exists():
            console.print(f"[bold red]❌ Fichier introuvable : {doc['file']} — SAUTÉ[/]")
            results.append({"ref": doc["ref"], "status": "skipped", "reason": "file_not_found"})
            continue

        success = run_single_ingest(doc, dry_run=args.dry_run)
        results.append({
            "ref":    doc["ref"],
            "title":  doc["title"][:50],
            "status": "ok" if success else "error",
        })

    # Résumé final
    console.print("\n\n[bold]═══ RÉSUMÉ ═══[/]")
    table = Table(show_header=True, header_style="bold")
    table.add_column("Référence", style="cyan")
    table.add_column("Titre")
    table.add_column("Statut")

    ok_count      = sum(1 for r in results if r["status"] == "ok")
    error_count   = sum(1 for r in results if r["status"] == "error")
    skipped_count = sum(1 for r in results if r["status"] == "skipped")

    for r in results:
        color  = "green" if r["status"] == "ok" else "red" if r["status"] == "error" else "yellow"
        symbol = "✅" if r["status"] == "ok" else "❌" if r["status"] == "error" else "⏭️"
        table.add_row(r["ref"], r.get("title", ""), f"[{color}]{symbol} {r['status']}[/{color}]")

    console.print(table)
    console.print(
        f"\n[green]✅ {ok_count} succès[/]  "
        f"[red]❌ {error_count} erreur(s)[/]  "
        f"[yellow]⏭️  {skipped_count} sauté(s)[/]"
    )

    sys.exit(0 if error_count == 0 else 1)


if __name__ == "__main__":
    main()
