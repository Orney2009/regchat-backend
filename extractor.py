"""
extractor.py — Extraction de texte depuis des PDFs
Stratégie : pypdf en premier (rapide), OCR via pytesseract en fallback (scans).
"""

import io
import os
import re
from pathlib import Path
from typing import Optional

from rich.console import Console


def extract_text_from_pdf(
    pdf_path: Path,
    force_ocr: bool = False,
    console: Optional[Console] = None,
) -> list[dict]:
    """
    Extrait le texte d'un PDF page par page.

    Retourne une liste de dicts :
        [{"page": 1, "text": "...", "method": "native"|"ocr"}, ...]
    """
    log = console.print if console else print

    if force_ocr:
        log("  ⚙️  Mode OCR forcé")
        return _extract_with_ocr(pdf_path, log)

    # Tentative d'extraction native
    pages = _extract_native(pdf_path, log)

    # Évaluation de la qualité du texte extrait
    total_chars = sum(len(p["text"]) for p in pages)
    meaningful_pages = sum(1 for p in pages if len(p["text"].strip()) > 50)

    if total_chars < 200 or meaningful_pages < len(pages) * 0.3:
        log(f"  ⚠️  Texte natif insuffisant ({total_chars} chars, {meaningful_pages}/{len(pages)} pages utiles)")
        log("  ⚙️  Basculement vers OCR...")
        return _extract_with_ocr(pdf_path, log)

    return pages


def _extract_native(pdf_path: Path, log) -> list[dict]:
    """Extraction native via pypdf (PDFs avec texte intégré)."""
    import pypdf

    pages = []
    with open(pdf_path, "rb") as f:
        reader = pypdf.PdfReader(f)
        total = len(reader.pages)
        log(f"  📄 PDF natif — {total} page(s)")

        for i, page in enumerate(reader.pages):
            raw_text = page.extract_text() or ""
            cleaned = _clean_text(raw_text)
            pages.append({
                "page": i + 1,
                "text": cleaned,
                "method": "native",
            })

    return pages


def _extract_with_ocr(pdf_path: Path, log) -> list[dict]:
    """
    Extraction par OCR via pytesseract.
    Nécessite : tesseract installé (apt install tesseract-ocr tesseract-ocr-fra)
    """
    try:
        import pytesseract
        from pdf2image import convert_from_path
        from PIL import Image
    except ImportError as e:
        raise ImportError(
            f"Dépendances OCR manquantes : {e}\n"
            "Installez avec : pip install pytesseract pdf2image Pillow\n"
            "Et : sudo apt install tesseract-ocr tesseract-ocr-fra poppler-utils"
        ) from e

    log("  🔍 Conversion PDF → images pour OCR...")
    # 300 DPI pour une bonne qualité OCR
    images = convert_from_path(str(pdf_path), dpi=300)
    log(f"  📄 {len(images)} page(s) à traiter par OCR")

    pages = []
    for i, img in enumerate(images):
        # Pré-traitement pour améliorer l'OCR
        img_processed = _preprocess_for_ocr(img)

        # OCR en français (langue principale des docs béninois)
        raw_text = pytesseract.image_to_string(
            img_processed,
            lang="fra",
            config="--oem 3 --psm 6",  # LSTM + bloc de texte uniforme
        )
        cleaned = _clean_text(raw_text)
        pages.append({
            "page": i + 1,
            "text": cleaned,
            "method": "ocr",
        })
        if (i + 1) % 5 == 0:
            log(f"  ⏳ OCR : {i+1}/{len(images)} pages traitées")

    return pages


def _preprocess_for_ocr(img):
    """Améliore la qualité de l'image avant OCR."""
    from PIL import Image, ImageFilter, ImageEnhance

    # Convertir en niveaux de gris
    img = img.convert("L")

    # Augmenter la netteté
    img = img.filter(ImageFilter.SHARPEN)

    # Augmenter le contraste
    enhancer = ImageEnhance.Contrast(img)
    img = enhancer.enhance(2.0)

    return img


def _clean_text(text: str) -> str:
    """Nettoie le texte extrait : supprime artefacts, normalise les espaces."""
    if not text:
        return ""

    # Supprimer les caractères de contrôle sauf \n
    text = re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f]", "", text)

    # Normaliser les tirets de coupure de mot (fi­nal → final)
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)

    # Normaliser les espaces multiples et tabulations
    text = re.sub(r"[ \t]+", " ", text)

    # Supprimer les lignes vides multiples (max 2)
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Supprimer les en-têtes/pieds de page typiques (numéros seuls sur une ligne)
    text = re.sub(r"^\s*\d+\s*$", "", text, flags=re.MULTILINE)

    # Supprimer les lignes "- X -" (numéros de page stylisés)
    text = re.sub(r"^\s*[-–]\s*\d+\s*[-–]\s*$", "", text, flags=re.MULTILINE)

    return text.strip()


def detect_section_references(text: str) -> str | None:
    """
    Détecte automatiquement la référence de section dans un bloc de texte.
    Exemples reconnus : Art. 12, Article 5, Chapitre III, Section 2.4, Titre I
    Retourne la première référence trouvée, ou None.
    """
    patterns = [
        r"(?:Article|Art\.?)\s+(\d+(?:\s*bis|\s*ter)?)",
        r"Chapitre\s+([IVXLCDM]+|\d+)",
        r"Section\s+(\d+(?:\.\d+)*)",
        r"Titre\s+([IVXLCDM]+|\d+)",
        r"Paragraphe\s+(\d+(?:\.\d+)*)",
        r"Alinéa\s+(\d+)",
    ]

    for pattern in patterns:
        match = re.search(pattern, text[:300], re.IGNORECASE)
        if match:
            # Reconstituer la référence complète
            full_match = match.group(0)
            return full_match.strip()

    return None
