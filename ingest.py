"""
============================================================
Pipeline d'ingestion — Chatbot Réglementation Construction Bénin
============================================================
Usage:
    python ingest.py --file chemin/vers/document.pdf \\
                     --ref "LOI-2017-15-BEN" \\
                     --title "Loi n°2017-15 portant Code de l'Urbanisme" \\
                     --type loi \\
                     --domain permis-construire

    python ingest.py --help   # Voir toutes les options
"""

import argparse
import os
import sys
import json
import uuid
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from extractor import extract_text_from_pdf
from chunker import split_into_chunks
from embedder import generate_embeddings
from db import (
    get_or_create_document,
    upload_pdf_to_storage,
    insert_chunks_batch,
    mark_document_indexed,
    mark_document_failed,
    get_country_id,
    get_domain_id,
)

load_dotenv()
console = Console()


def parse_args():
    parser = argparse.ArgumentParser(
        description="Pipeline d'ingestion de documents réglementaires",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemples:
  # Ingestion d'une loi
  python ingest.py --file docs/loi_2017_15.pdf \\
                   --ref "LOI-2017-15-BEN" \\
                   --title "Loi n°2017-15 Code de l'Urbanisme" \\
                   --type loi --domain permis-construire

  # Décret avec date de promulgation
  python ingest.py --file docs/decret_permis.pdf \\
                   --ref "DECRET-2019-234-BEN" \\
                   --title "Décret portant modalités d'application" \\
                   --type decret --domain permis-construire \\
                   --enacted 2019-08-15

  # Mode dry-run (test sans écriture en base)
  python ingest.py --file docs/test.pdf --ref "TEST-001" \\
                   --title "Test" --type guide --domain urbanisme \\
                   --dry-run
        """,
    )

    parser.add_argument("--file", required=True, help="Chemin vers le fichier PDF")
    parser.add_argument("--ref", required=True, help="Référence unique du document (ex: LOI-2017-15-BEN)")
    parser.add_argument("--title", required=True, help="Titre officiel du document")
    parser.add_argument(
        "--type",
        required=True,
        choices=["loi", "decret", "arrete", "circulaire", "norme", "guide", "autre"],
        help="Type de document réglementaire",
    )
    parser.add_argument(
        "--domain",
        required=True,
        choices=["permis-construire", "urbanisme", "securite-incendie", "agrements", "normes-techniques", "environnement", "vrd", "autre"],
        help="Domaine réglementaire",
    )
    parser.add_argument("--country", default="BEN", help="Code pays ISO (défaut: BEN)")
    parser.add_argument("--enacted", help="Date de promulgation (YYYY-MM-DD)")
    parser.add_argument("--effective", help="Date d'entrée en vigueur (YYYY-MM-DD)")
    parser.add_argument("--authority", help="Autorité émettrice (ex: DGURH, Ministère...)")
    parser.add_argument("--source-url", help="URL source officielle du document")
    parser.add_argument("--gazette", help="Référence Journal Officiel (ex: JO N°42 du 2017-08-15)")
    parser.add_argument("--force-ocr", action="store_true", help="Forcer l'OCR même si le texte est extractible")
    parser.add_argument("--dry-run", action="store_true", help="Simulation sans écriture en base de données")

    return parser.parse_args()


def validate_environment():
    """Vérifie que toutes les variables d'environnement requises sont présentes."""
    required = ["SUPABASE_URL", "SUPABASE_SERVICE_KEY", "GEMINI_API_KEY"]
    missing = [var for var in required if not os.getenv(var)]
    if missing:
        console.print(f"[bold red]❌ Variables d'environnement manquantes:[/] {', '.join(missing)}")
        console.print("[dim]Copiez .env.example vers .env et remplissez vos valeurs.[/]")
        sys.exit(1)


def run_pipeline(args):
    """Exécute le pipeline d'ingestion complet pour un document."""

    pdf_path = Path(args.file)
    if not pdf_path.exists():
        console.print(f"[bold red]❌ Fichier introuvable:[/] {pdf_path}")
        sys.exit(1)

    console.print(Panel(
        f"[bold cyan]Pipeline d'ingestion[/]\n"
        f"[white]Fichier:[/]  {pdf_path.name}\n"
        f"[white]Référence:[/] {args.ref}\n"
        f"[white]Domaine:[/]  {args.domain}\n"
        f"[white]Mode:[/]     {'[yellow]DRY RUN (aucune écriture)[/yellow]' if args.dry_run else '[green]PRODUCTION[/green]'}",
        title="🏗️  Chatbot Réglementation Bénin",
        border_style="cyan",
    ))

    document_id = None
    try:
        # ── Étape 1 : Extraction du texte ─────────────────────────────────
        console.print("\n[bold]Étape 1/4[/] — Extraction du texte PDF")
        pages = extract_text_from_pdf(pdf_path, force_ocr=args.force_ocr, console=console)

        if not pages:
            raise ValueError("Aucun texte extrait. Vérifiez le PDF.")

        total_chars = sum(len(p["text"]) for p in pages)
        console.print(f"  ✅ {len(pages)} page(s) extraite(s) — {total_chars:,} caractères au total")

        # ── Étape 2 : Découpage en chunks ─────────────────────────────────
        console.print("\n[bold]Étape 2/4[/] — Découpage en chunks")
        chunks = split_into_chunks(pages, console=console)
        console.print(f"  ✅ {len(chunks)} chunks générés")

        if not chunks:
            raise ValueError("Aucun chunk produit. Document trop court ou vide.")

        # ── Étape 3 : Génération des embeddings ───────────────────────────
        console.print("\n[bold]Étape 3/4[/] — Génération des embeddings")
        chunks_with_embeddings = generate_embeddings(chunks, console=console)
        console.print(f"  ✅ {len(chunks_with_embeddings)} embeddings générés")

        if args.dry_run:
            console.print("\n[bold yellow]⚠️  DRY RUN — Arrêt avant l'écriture en base.[/]")
            console.print(f"  Chunks prêts à insérer : {len(chunks_with_embeddings)}")
            console.print("  Exemple chunk #1 :")
            c = chunks_with_embeddings[0]
            console.print(f"    section_ref  : {c.get('section_ref', 'N/A')}")
            console.print(f"    token_count  : {c.get('token_count', 'N/A')}")
            console.print(f"    content[:200]: {c['content'][:200]}…")
            console.print(f"    embedding    : [{c['embedding'][0]:.6f}, {c['embedding'][1]:.6f}, …] (dim={len(c['embedding'])})")
            console.print("\n[green]✅ Dry run terminé avec succès.[/]")
            return

        # ── Étape 4 : Insertion en base de données ────────────────────────
        console.print("\n[bold]Étape 4/4[/] — Insertion dans Supabase")

        country_id = get_country_id(args.country)
        domain_id = get_domain_id(country_id, args.domain)

        raw_metadata = {}
        if args.authority:
            raw_metadata["issuing_authority"] = args.authority
        if args.source_url:
            raw_metadata["url_source"] = args.source_url
        if args.gazette:
            raw_metadata["official_gazette"] = args.gazette

        document_id = get_or_create_document(
            reference_number=args.ref,
            title=args.title,
            doc_type=args.type,
            country_id=country_id,
            domain_id=domain_id,
            enacted_date=args.enacted,
            effective_date=args.effective,
            original_filename=pdf_path.name,
            file_size_bytes=pdf_path.stat().st_size,
            needs_ocr=args.force_ocr,
            raw_metadata=raw_metadata,
        )
        console.print(f"  📄 Document enregistré : {document_id}")

        storage_path = upload_pdf_to_storage(pdf_path, document_id, args.ref)
        console.print(f"  ☁️  PDF uploadé : {storage_path}")

        inserted = insert_chunks_batch(chunks_with_embeddings, document_id, console=console)
        mark_document_indexed(document_id, chunk_count=inserted)

        console.print(Panel(
            f"[bold green]✅ Ingestion terminée avec succès ![/]\n\n"
            f"Document ID   : [cyan]{document_id}[/]\n"
            f"Chunks indexés: [cyan]{inserted}[/]\n"
            f"Storage path  : [cyan]{storage_path}[/]\n\n"
            f"[dim]Testez avec : python test_search.py --query \"votre question\"[/]",
            title="🎉 Succès",
            border_style="green",
        ))
    except Exception as exc:
        if document_id:
            mark_document_failed(document_id, str(exc))
        raise


def main():
    validate_environment()
    args = parse_args()
    try:
        run_pipeline(args)
    except KeyboardInterrupt:
        console.print("\n[yellow]⚠️  Interruption manuelle.[/]")
        sys.exit(0)
    except Exception as e:
        console.print(f"\n[bold red]❌ Erreur fatale:[/] {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
