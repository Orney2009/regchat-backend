import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.clients.llm.errors import PROVIDER_ERRORS, is_temporarily_unavailable

logger = logging.getLogger(__name__)

PROVIDER_OVERLOADED = (
    "Le service de réponse est momentanément surchargé, réessayez dans quelques instants."
)
PROVIDER_FAILED = "Le service de réponse a rencontré une erreur, réessayez plus tard."
RETRY_AFTER_SECONDS = 30


async def _provider_error_handler(request: Request, error: Exception) -> JSONResponse:
    logger.error(
        "Échec du fournisseur LLM sur %s %s", request.method, request.url.path, exc_info=error
    )
    if is_temporarily_unavailable(error):
        return JSONResponse(
            status_code=503,
            content={"detail": PROVIDER_OVERLOADED},
            headers={"Retry-After": str(RETRY_AFTER_SECONDS)},
        )
    # Clé invalide, requête refusée… : réessayer ne changera rien, d'où un 502
    # sans Retry-After ; le détail du fournisseur reste dans les journaux.
    return JSONResponse(status_code=502, content={"detail": PROVIDER_FAILED})


def register_llm_error_handlers(app: FastAPI) -> None:
    """Traduit en 503 (panne, surcharge, quota) ou 502 les erreurs des fournisseurs
    LLM levées pendant une requête, sur toutes les routes."""
    for error_type in PROVIDER_ERRORS:
        app.add_exception_handler(error_type, _provider_error_handler)
