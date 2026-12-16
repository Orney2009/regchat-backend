import logging

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase_auth.errors import AuthApiError

from app.clients.supabase_client import get_supabase_client

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)


class _InvalidToken(Exception):
    pass


def _fetch_user(token: str):
    """
    Interroge Supabase Auth. Lève `_InvalidToken` si le token est refusé,
    `HTTPException(503)` si le service d'authentification est indisponible.
    """
    try:
        user = get_supabase_client().auth.get_user(token).user
    except AuthApiError as e:
        # GoTrue répond 4xx pour un token expiré, mal signé ou révoqué ; un 5xx
        # (ou AuthRetryableError, httpx.*) signale une panne, pas un client fautif.
        if 400 <= e.status < 500:
            raise _InvalidToken() from e
        logger.exception("Supabase Auth en erreur (HTTP %s)", e.status)
        raise _auth_unavailable() from e
    except Exception as e:
        logger.exception("Supabase Auth injoignable")
        raise _auth_unavailable() from e
    if not user:
        raise _InvalidToken()
    return user


def _auth_unavailable() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Service d'authentification indisponible, réessayez plus tard.",
    )

def get_optional_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """
    Extrait l'utilisateur de Supabase s'il fournit un token valide.
    Retourne None sans token ou avec un token refusé (session anonyme).
    503 si Supabase Auth est indisponible : un utilisateur connecté ne doit pas
    voir sa conversation basculer silencieusement hors de son historique.
    """
    if not credentials:
        return None
    try:
        return _fetch_user(credentials.credentials)
    except _InvalidToken:
        return None

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """
    Exige qu'un utilisateur valide soit connecté via le token JWT fourni.
    401 si aucun token ou token invalide, 503 si Supabase Auth est indisponible.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Non authentifié",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return _fetch_user(credentials.credentials)
    except _InvalidToken:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalide ou expiré",
            headers={"WWW-Authenticate": "Bearer"},
        )


ADMIN_ROLE = "admin"


def require_admin(user=Depends(get_current_user)):
    """
    Exige un utilisateur connecté portant le rôle admin dans `app_metadata`.
    401 sans token valide, 403 si l'utilisateur n'est pas administrateur.
    """
    # Seul app_metadata est fiable : user_metadata est modifiable par
    # l'utilisateur lui-même depuis le SDK client Supabase.
    app_metadata = getattr(user, "app_metadata", None) or {}
    if app_metadata.get("role") != ADMIN_ROLE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès réservé aux administrateurs",
        )
    return user
