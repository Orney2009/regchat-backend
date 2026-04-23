"""
generate_sheet.py — Génération de fiche synthétique PDF.

Usage:
    python generate_sheet.py --title "Permis de construire" --content-file response.md
"""

import argparse
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from rich.console import Console

from db import create_generated_sheet, update_generated_sheet_storage, upload_sheet_pdf

load_dotenv()
console = Console()


def parse_args():
    parser = argparse.ArgumentParser(description="Générer une fiche synthétique PDF")
    parser.add_argument("--title", required=True, help="Titre de la fiche")
    parser.add_argument("--content-file", required=True, help="Fichier markdown source")
    parser.add_argument("--message-id", help="ID du message source (optionnel)")
    return parser.parse_args()


def markdown_to_story(title: str, markdown_content: str):
    styles = getSampleStyleSheet()
    story = [Paragraph(f"<b>{title}</b>", styles["Title"]), Spacer(1, 12)]
    for line in markdown_content.splitlines():
        line = line.strip()
        if not line:
            story.append(Spacer(1, 8))
            continue
        if line.startswith("## "):
            story.append(Paragraph(f"<b>{line[3:]}</b>", styles["Heading2"]))
            story.append(Spacer(1, 6))
            continue
        if line.startswith("- "):
            story.append(Paragraph(f"• {line[2:]}", styles["BodyText"]))
            continue
        story.append(Paragraph(line, styles["BodyText"]))
    return story


def build_pdf(pdf_path: Path, title: str, markdown_content: str) -> None:
    doc = SimpleDocTemplate(str(pdf_path), pagesize=A4)
    story = markdown_to_story(title, markdown_content)
    doc.build(story)


def main():
    args = parse_args()
    content_path = Path(args.content_file)
    if not content_path.exists():
        raise FileNotFoundError(f"Fichier introuvable: {content_path}")

    content_md = content_path.read_text(encoding="utf-8")
    sheet_id = create_generated_sheet(
        title=args.title,
        content_md=content_md,
        message_id=args.message_id,
        sheet_type="reponse",
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = Path(tmpdir) / f"{sheet_id}.pdf"
        build_pdf(pdf_path, args.title, content_md)
        storage_path = upload_sheet_pdf(pdf_path, sheet_id)

    update_generated_sheet_storage(sheet_id, storage_path)
    console.print(f"[green]✅ Fiche générée:[/] {storage_path}")


if __name__ == "__main__":
    main()
