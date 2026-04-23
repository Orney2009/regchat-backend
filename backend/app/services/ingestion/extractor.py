import io
import os
import re
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

def extract_text_from_pdf(
    pdf_path: Path,
    force_ocr: bool = False,
) -> list[dict]:
    """
    Extrait le texte d'un PDF page par page.
    """
    if force_ocr:
        logger.info("Mode OCR forcé activé.")
        return _extract_with_ocr(pdf_path)

    # Tentative d'extraction native
    pages = _extract_native(pdf_path)

    # Évaluation de la qualité du texte extrait
    total_chars = sum(len(p["text"]) for p in pages)
    meaningful_pages = sum(1 for p in pages if len(p["text"].strip()) > 50)

    if total_chars < 200 or meaningful_pages < len(pages) * 0.3:
        logger.warning(f"Texte natif insuffisant ({total_chars} chars, {meaningful_pages}/{len(pages)} pages utiles)")
        logger.info("Basculement automatique vers OCR...")
        return _extract_with_ocr(pdf_path)

    return pages


def _extract_native(pdf_path: Path) -> list[dict]:
    """Extraction native via pypdf."""
    import pypdf

    pages = []
    with open(pdf_path, "rb") as f:
        reader = pypdf.PdfReader(f)
        total = len(reader.pages)
        logger.info(f"PDF natif ouvert — {total} page(s)")

        for i, page in enumerate(reader.pages):
            raw_text = page.extract_text() or ""
            cleaned = _clean_text(raw_text)
            pages.append({
                "page": i + 1,
                "text": cleaned,
                "method": "native",
            })

    return pages


def _extract_with_ocr(pdf_path: Path) -> list[dict]:
    """Extraction par OCR via pytesseract."""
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

    logger.info("Conversion PDF → images pour OCR...")
    images = convert_from_path(str(pdf_path), dpi=300)
    logger.info(f"{len(images)} page(s) à traiter par OCR")

    pages = []
    for i, img in enumerate(images):
        img_processed = _preprocess_for_ocr(img)

        raw_text = pytesseract.image_to_string(
            img_processed,
            lang="fra",
            config="--oem 3 --psm 6",
        )
        cleaned = _clean_text(raw_text)
        pages.append({
            "page": i + 1,
            "text": cleaned,
            "method": "ocr",
        })
        if (i + 1) % 5 == 0:
            logger.info(f"OCR : {i+1}/{len(images)} pages traitées")

    return pages


def _preprocess_for_ocr(img):
    """Améliore la qualité de l'image avant OCR."""
    from PIL import Image, ImageFilter, ImageEnhance

    img = img.convert("L")
    img = img.filter(ImageFilter.SHARPEN)
    enhancer = ImageEnhance.Contrast(img)
    img = enhancer.enhance(2.0)

    return img


def _clean_text(text: str) -> str:
    """Nettoie le texte extrait."""
    if not text:
        return ""

    text = re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f]", "", text)
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"^\s*\d+\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-–]\s*\d+\s*[-–]\s*$", "", text, flags=re.MULTILINE)

    return text.strip()


def detect_section_references(text: str) -> str | None:
    """
    Détecte automatiquement la référence de section dans un bloc de texte.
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
            return match.group(0).strip()

    return None
