import unicodedata
from typing import Optional

# Mêmes valeurs que `ingest.py --type` : le site filtre ses onglets dessus.
DOC_TYPES = ("loi", "decret", "arrete", "circulaire", "norme", "guide", "autre")
DEFAULT_DOC_TYPE = "autre"


def normalize_doc_type(value: Optional[str]) -> Optional[str]:
    """Ramène « Arrêté », « LOI »… à la valeur canonique (« arrete », « loi ») ; None si le type est inconnu."""
    if not value:
        return None
    without_accents = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    candidate = without_accents.strip().lower()
    return candidate if candidate in DOC_TYPES else None
