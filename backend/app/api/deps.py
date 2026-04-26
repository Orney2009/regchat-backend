from fastapi import Depends
from app.repositories.conversation_repo import ConversationRepository
from app.repositories.document_repo import DocumentRepository
from app.repositories.sheet_repo import SheetRepository
from app.services.rag_service import RAGService
from app.services.chat_service import ChatService
from app.services.sheet_service import SheetService
from app.clients.llm.factory import get_llm_client
from app.clients.llm.base import LLMClient

# Dependency Injection Builders
def get_conversation_repo() -> ConversationRepository:
    return ConversationRepository()

def get_document_repo() -> DocumentRepository:
    return DocumentRepository()

def get_sheet_repo() -> SheetRepository:
    return SheetRepository()

def get_llm() -> LLMClient:
    return get_llm_client()

def get_rag_service(doc_repo: DocumentRepository = Depends(get_document_repo), llm: LLMClient = Depends(get_llm)) -> RAGService:
    return RAGService(doc_repo, llm)

def get_chat_service(
    conv_repo: ConversationRepository = Depends(get_conversation_repo),
    rag_service: RAGService = Depends(get_rag_service),
    llm: LLMClient = Depends(get_llm)
) -> ChatService:
    return ChatService(conv_repo, rag_service, llm)

def get_sheet_service(
    rag_service: RAGService = Depends(get_rag_service),
    llm: LLMClient = Depends(get_llm),
    sheet_repo: SheetRepository = Depends(get_sheet_repo),
    conv_repo: ConversationRepository = Depends(get_conversation_repo),
) -> SheetService:
    return SheetService(rag_service, llm, sheet_repo, conv_repo)
