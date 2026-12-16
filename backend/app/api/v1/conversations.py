from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from app.schemas.conversation import ConversationSchema
from app.repositories.conversation_repo import ConversationRepository
from app.api.deps import get_conversation_repo
from app.api.auth_deps import get_current_user
from app.services.chat_service import CONVERSATION_NOT_FOUND

router = APIRouter()

@router.get("/", response_model=List[ConversationSchema], summary="Obtenir les conversations de l'utilisateur")
def get_conversations(
    user = Depends(get_current_user),
    conv_repo: ConversationRepository = Depends(get_conversation_repo)
):
    """Renvoie la liste des conversations de l'utilisateur."""
    convs = conv_repo.get_user_conversations(user.id)
    return convs

@router.get("/{conversation_id}", response_model=ConversationSchema, summary="Obtenir une conversation et ses messages")
def get_conversation(
    conversation_id: str,
    user = Depends(get_current_user),
    conv_repo: ConversationRepository = Depends(get_conversation_repo)
):
    """Renvoie les détails d'une conversation et ses messages."""
    # Only allow the owner of the conversation to see it
    conv = conv_repo.get_conversation_with_messages(conversation_id, user_id=user.id)
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail=CONVERSATION_NOT_FOUND
        )
    return conv
