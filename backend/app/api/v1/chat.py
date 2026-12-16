from typing import Optional

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials

from app.api.auth_deps import get_optional_user, security
from app.api.deps import get_chat_service
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chat_service import ChatService

router = APIRouter()

@router.post("/", response_model=ChatResponse, summary="Pose une question au Chatbot RAG")
def handle_chat_request(
    request: ChatRequest,
    chat_service: ChatService = Depends(get_chat_service),
    user = Depends(get_optional_user),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
):
    """
    Accepte une question utilisateur et un contexte (pays, domaine)
    pour générer une réponse sourcée via RAG + LLM.
    """
    user_id = user.id if user else None
    token_rejected = credentials is not None and user is None
    return chat_service.handle_chat(request, user_id=user_id, token_rejected=token_rejected)
