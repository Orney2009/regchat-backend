from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.clients.supabase_client import get_supabase_client

security = HTTPBearer(auto_error=False)


def _ensure_custom_user(sb, auth_user):
    """
    Ensure a corresponding row exists in the custom `users` table.
    If absent, insert a minimal record using the auth user's id and email.
    """
    try:
        # Check existence
        check = sb.table("users").select("id").eq("id", auth_user.id).single().execute()
        if not check.data:
            payload = {"id": auth_user.id, "email": getattr(auth_user, "email", None)}
            sb.table("users").insert(payload).execute()
    except Exception:
        # Do not raise here: failing to sync custom table should not block auth
        pass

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
        if user_response and getattr(user_response, "user", None):
            try:
                _ensure_custom_user(sb, user_response.user)
            except Exception:
                pass
            return user_response.user
        return None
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
        # Ensure the auth user exists in the custom `users` table to avoid FK errors
        try:
            _ensure_custom_user(sb, user_response.user)
        except Exception:
            # If syncing fails, still allow authentication to succeed; handle DB errors later
            pass
        return user_response.user
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalide ou expiré",
            headers={"WWW-Authenticate": "Bearer"},
        )
