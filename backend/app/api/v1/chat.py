from fastapi import APIRouter, Depends
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chat_service import ChatService
from app.api.deps import get_chat_service

router = APIRouter()

@router.post("/", response_model=ChatResponse, summary="Pose une question au Chatbot RAG")
def handle_chat_request(request: ChatRequest, chat_service: ChatService = Depends(get_chat_service)):
    """
    Accepte une question utilisateur et un contexte (pays, domaine) 
    pour générer une réponse sourcée via RAG + LLM.
    """
    return chat_service.handle_chat(request)
