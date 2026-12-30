import anthropic
import openai
from google.genai import errors as genai_errors

# Les clients LLM laissent remonter les exceptions de leur SDK : l'API les
# reconnaît ici, quel que soit le fournisseur configuré.
PROVIDER_ERRORS = (genai_errors.APIError, openai.APIError, anthropic.APIError)

# 529 : code « overloaded » propre à Anthropic.
_RETRYABLE_STATUS_CODES = {408, 429, 529}


def is_temporarily_unavailable(error: Exception) -> bool:
    """Vrai si l'erreur du fournisseur tient à une panne, une surcharge ou un quota,
    donc si la même requête a des chances d'aboutir plus tard."""
    if isinstance(error, (openai.APIConnectionError, anthropic.APIConnectionError)):
        return True
    if isinstance(error, genai_errors.APIError):
        status_code = error.code
    else:
        status_code = getattr(error, "status_code", None)
    if status_code is None:
        return False
    return status_code >= 500 or status_code in _RETRYABLE_STATUS_CODES
