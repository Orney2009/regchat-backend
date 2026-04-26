"""
sheet_renderer.py — Rendu Markdown → PDF avec reportlab.
Produit un PDF standardisé avec les sections de fiche réglementaire.
"""
import io
from typing import Optional
from dataclasses import dataclass

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, HRFlowable,
    Table, TableStyle
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER

from app.schemas.sheet import ProjectParams


# ── Palette de couleurs ──────────────────────────────────────────────────────
PRIMARY = colors.HexColor("#1A3C5E")       # Bleu marine — titres principaux
ACCENT  = colors.HexColor("#2E7D9F")       # Bleu acier — sous-titres
LIGHT   = colors.HexColor("#EFF6FB")       # Bleu très clair — fond encadré
MUTED   = colors.HexColor("#6B7280")       # Gris — note de bas de page
TEXT    = colors.HexColor("#1F2937")       # Quasi-noir — corps du texte


def _build_styles():
    """Construit et retourne le dictionnaire de styles reportlab."""
    base = getSampleStyleSheet()

    styles = {
        "doc_title": ParagraphStyle(
            "DocTitle", parent=base["Normal"],
            fontSize=20, textColor=PRIMARY,
            spaceAfter=4, spaceBefore=0,
            fontName="Helvetica-Bold", alignment=TA_LEFT,
        ),
        "subtitle": ParagraphStyle(
            "SubTitle", parent=base["Normal"],
            fontSize=10, textColor=MUTED,
            spaceAfter=12, alignment=TA_LEFT,
        ),
        "h2": ParagraphStyle(
            "H2", parent=base["Normal"],
            fontSize=13, textColor=ACCENT,
            spaceBefore=14, spaceAfter=4,
            fontName="Helvetica-Bold",
        ),
        "body": ParagraphStyle(
            "Body", parent=base["Normal"],
            fontSize=10, textColor=TEXT,
            leading=15, spaceAfter=4,
        ),
        "bullet": ParagraphStyle(
            "Bullet", parent=base["Normal"],
            fontSize=10, textColor=TEXT,
            leading=14, leftIndent=12,
            bulletIndent=0, spaceAfter=3,
        ),
        "numbered": ParagraphStyle(
            "Numbered", parent=base["Normal"],
            fontSize=10, textColor=TEXT,
            leading=14, leftIndent=16,
            spaceAfter=3,
        ),
        "label": ParagraphStyle(
            "Label", parent=base["Normal"],
            fontSize=9, textColor=PRIMARY,
            fontName="Helvetica-Bold",
        ),
        "footer": ParagraphStyle(
            "Footer", parent=base["Normal"],
            fontSize=8, textColor=MUTED,
            alignment=TA_CENTER,
        ),
    }
    return styles


def _parse_markdown_to_story(content_md: str, styles: dict) -> list:
    """
    Convertit le Markdown structuré en éléments ReportLab.
    Supporte : ## titres, - listes, 1. listes numérotées, texte normal.
    """
    story = []
    numbered_counter = 0

    for line in content_md.splitlines():
        stripped = line.strip()

        if not stripped:
            story.append(Spacer(1, 5))
            numbered_counter = 0
            continue

        if stripped.startswith("## "):
            heading = stripped[3:].strip()
            story.append(Spacer(1, 6))
            story.append(HRFlowable(width="100%", thickness=0.5, color=ACCENT, spaceAfter=4))
            story.append(Paragraph(heading, styles["h2"]))
            numbered_counter = 0
            continue

        if stripped.startswith("**") and stripped.endswith("**"):
            story.append(Paragraph(f"<b>{stripped[2:-2]}</b>", styles["body"]))
            continue

        if stripped.startswith("- ") or stripped.startswith("* "):
            text = stripped[2:].strip()
            # Gras inline `**texte**`
            text = text.replace("**", "<b>", 1).replace("**", "</b>", 1)
            story.append(Paragraph(f"• {text}", styles["bullet"]))
            continue

        # Listes numérotées : "1. ", "2. ", etc.
        if len(stripped) >= 3 and stripped[0].isdigit() and stripped[1] == "." and stripped[2] == " ":
            numbered_counter += 1
            text = stripped[3:].strip()
            text = text.replace("**", "<b>", 1).replace("**", "</b>", 1)
            story.append(Paragraph(f"{numbered_counter}. {text}", styles["numbered"]))
            continue

        # Texte normal (inline bold)
        text = stripped.replace("**", "<b>", 1).replace("**", "</b>", 1)
        story.append(Paragraph(text, styles["body"]))

    return story


def _build_project_table(params: ProjectParams, styles: dict) -> list:
    """Construit une section encadrée pour les paramètres projet de l'utilisateur."""
    items = []
    if params.project_name:
        items.append(("Nom du projet", params.project_name))
    if params.location:
        items.append(("Localisation", params.location))
    if params.construction_type:
        items.append(("Type de construction", params.construction_type))
    if params.surface_m2:
        items.append(("Surface", f"{params.surface_m2} m²"))
    if params.floors:
        items.append(("Nombre d'étages", str(params.floors)))
    if params.notes:
        items.append(("Notes", params.notes))

    if not items:
        return []

    story = [
        Spacer(1, 6),
        HRFlowable(width="100%", thickness=0.5, color=ACCENT, spaceAfter=4),
        Paragraph("Contexte du Projet", styles["h2"]),
    ]

    table_data = [[Paragraph(k, styles["label"]), Paragraph(v, styles["body"])] for k, v in items]
    tbl = Table(table_data, colWidths=[50 * mm, None])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [LIGHT, colors.white]),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D1E8F5")),
    ]))
    story.append(tbl)
    return story


class SheetRenderer:
    """Convertit un contenu Markdown structuré en PDF bytes via reportlab."""

    def render(
        self,
        title: str,
        subject: str,
        content_md: str,
        project_params: Optional[ProjectParams] = None,
    ) -> bytes:
        """
        Génère le PDF et retourne ses octets.

        Args:
            title: Titre principal de la fiche
            subject: Sujet de la recherche (sous-titre)
            content_md: Contenu structuré en Markdown généré par le LLM
            project_params: Paramètres optionnels du projet utilisateur

        Returns:
            bytes: Le PDF généré
        """
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=20 * mm,
            rightMargin=20 * mm,
            topMargin=20 * mm,
            bottomMargin=20 * mm,
        )

        styles = _build_styles()
        story = []

        # ── En-tête ──────────────────────────────────────────────────────────
        story.append(Paragraph(title, styles["doc_title"]))
        story.append(Paragraph(f"Fiche synthétique — {subject}", styles["subtitle"]))
        story.append(HRFlowable(width="100%", thickness=1.5, color=PRIMARY, spaceAfter=10))

        # ── Corps principal (Markdown → ReportLab) ───────────────────────────
        story.extend(_parse_markdown_to_story(content_md, styles))

        # ── Section projet personnalisé ───────────────────────────────────────
        if project_params:
            story.extend(_build_project_table(project_params, styles))

        # ── Pied de page ─────────────────────────────────────────────────────
        story.append(Spacer(1, 16))
        story.append(HRFlowable(width="100%", thickness=0.5, color=MUTED, spaceAfter=6))
        story.append(Paragraph(
            "© RegChat — Outil d'aide à la décision. Ces informations sont indicatives et ne "
            "remplacent pas le conseil d'un professionnel qualifié ou la consultation des textes officiels.",
            styles["footer"]
        ))

        doc.build(story)
        return buffer.getvalue()
