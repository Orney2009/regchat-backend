"""
chunker.py — Découpage sémantique des pages en chunks
Utilise LangChain RecursiveCharacterTextSplitter avec comptage de tokens tiktoken.
"""

import os
import re
from typing import Optional

import tiktoken
from langchain_text_splitters import RecursiveCharacterTextSplitter
from rich.console import Console

from extractor import detect_section_references

# Séparateurs adaptés aux documents juridiques français
LEGAL_SEPARATORS = [
    "\n\n",          # Paragraphes
    "\nArticle ",    # Articles de loi
    "\nArt. ",
    "\nChapitre ",
    "\nSection ",
    "\nTitre ",
    "\nParagraphe ",
    "\n",            # Retours à la ligne simples
    ". ",            # Phrases
    " ",             # Mots (dernier recours)
    "",
]


def count_tokens(text: str, model: str = "gemini-embedding-001") -> int:
    """Compte les tokens d'un texte avec tiktoken."""
    try:
        enc = tiktoken.encoding_for_model(model)
    except KeyError:
        enc = tiktoken.get_encoding("cl100k_base")  # Fallback universel
    return len(enc.encode(text))


def split_into_chunks(
    pages: list[dict],
    console: Optional[Console] = None,
) -> list[dict]:
    """
    Découpe les pages en chunks, avec détection des références de sections.

    Entrée : [{"page": 1, "text": "...", "method": "native"}, ...]
    Sortie  : [{"chunk_index": 0, "content": "...", "section_ref": "Art. 12",
                "section_title": "...", "token_count": 342, "page_start": 1}, ...]
    """
    log = console.print if console else print

    chunk_size    = int(os.getenv("CHUNK_SIZE", "500"))
    chunk_overlap = int(os.getenv("CHUNK_OVERLAP", "50"))
    min_length    = int(os.getenv("CHUNK_MIN_LENGTH", "100"))

    log(f"  ⚙️  chunk_size={chunk_size} tokens, overlap={chunk_overlap} tokens, min={min_length} chars")

    # Assembler le texte complet en conservant la numérotation des pages
    full_text, page_boundaries = _merge_pages(pages)

    # Splitter principal
    splitter = RecursiveCharacterTextSplitter(
        separators=LEGAL_SEPARATORS,
        chunk_size=chunk_size * 4,      # En caractères (~4 chars/token pour le français)
        chunk_overlap=chunk_overlap * 4,
        length_function=len,
        is_separator_regex=False,
    )

    raw_chunks = splitter.split_text(full_text)

    chunks = []
    chunk_index = 0

    for raw in raw_chunks:
        content = raw.strip()

        # Filtrer les chunks trop courts (en-têtes, numéros de page isolés, etc.)
        if len(content) < min_length:
            continue

        # Comptage précis des tokens
        token_count = count_tokens(content)

        # Détection de la référence de section
        section_ref   = detect_section_references(content)
        section_title = _extract_section_title(content, section_ref)

        # Numéro de page approximatif (début du chunk dans le document)
        char_offset = full_text.find(content[:50]) if len(content) >= 50 else 0
        page_num = _find_page_for_offset(char_offset, page_boundaries)

        chunks.append({
            "chunk_index":   chunk_index,
            "content":       content,
            "section_ref":   section_ref,
            "section_title": section_title,
            "token_count":   token_count,
            "page_start":    page_num,
        })
        chunk_index += 1

    log(f"  📊 {len(raw_chunks)} chunks bruts → {len(chunks)} chunks utiles après filtrage")
    return chunks


def _merge_pages(pages: list[dict]) -> tuple[str, list[tuple[int, int]]]:
    """
    Assemble les pages en un seul texte et retourne les positions de début de chaque page.
    Retourne : (full_text, [(page_num, char_start), ...])
    """
    parts = []
    boundaries = []
    current_pos = 0

    for page_data in pages:
        boundaries.append((page_data["page"], current_pos))
        text = page_data["text"]
        parts.append(text)
        current_pos += len(text) + 2  # +2 pour le \n\n de séparation

    return "\n\n".join(parts), boundaries


def _find_page_for_offset(char_offset: int, boundaries: list[tuple[int, int]]) -> int:
    """Retourne le numéro de page correspondant à un offset de caractère."""
    page_num = 1
    for pg, start in boundaries:
        if start <= char_offset:
            page_num = pg
        else:
            break
    return page_num


def _extract_section_title(content: str, section_ref: str | None) -> str | None:
    """
    Tente d'extraire le titre d'une section à partir du contenu.
    Ex : "Article 12 - Conditions d'obtention du permis" → "Conditions d'obtention du permis"
    """
    if not section_ref:
        return None

    # Chercher le pattern "RÉFÉRENCE — Titre" ou "RÉFÉRENCE : Titre" ou "RÉFÉRENCE\nTitre"
    escaped = re.escape(section_ref)
    patterns = [
        rf"{escaped}\s*[-–:]\s*(.+?)(?:\n|$)",
        rf"{escaped}\s*\n(.+?)(?:\n|$)",
    ]

    for pattern in patterns:
        match = re.search(pattern, content[:400], re.IGNORECASE)
        if match:
            title = match.group(1).strip()
            # Ignorer les titres trop longs (probablement du contenu, pas un titre)
            if len(title) < 150:
                return title

    return None
