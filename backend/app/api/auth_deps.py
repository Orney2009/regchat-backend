from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.clients.supabase_client import get_supabase_client

security = HTTPBearer(auto_error=False)

def get_optional_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """
    Extrait l'utilisateur de Supabase s'il fournit un token valide.
    Sinon, retourne None (pour les sessions anonymes).
    """
    if not credentials:
        return None
    token = credentials.credentials
    sb = get_supabase_client()
    try:
        user_response = sb.auth.get_user(token)
        return user_response.user
    except Exception:
        return None

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """
    Exige qu'un utilisateur valide soit connecté via le token JWT fourni.
    Jette une exception 401 si aucun token ou token invalide.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Non authentifié",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = credentials.credentials
    sb = get_supabase_client()
    try:
        user_response = sb.auth.get_user(token)
        if not user_response.user:
             raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token invalide ou expiré",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return user_response.user
    except Exception:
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
