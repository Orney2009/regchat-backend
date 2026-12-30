from fastapi import APIRouter
from app.api.v1 import chat, admin, conversations, regulations, sheets

api_router = APIRouter()
api_router.include_router(chat.router, prefix="/chat", tags=["Chat"])
api_router.include_router(admin.router, prefix="/admin", tags=["Admin"])
api_router.include_router(conversations.router, prefix="/conversations", tags=["Conversations"])
api_router.include_router(regulations.router, prefix="/regulations", tags=["Regulations"])
api_router.include_router(sheets.router, prefix="/sheets", tags=["Fiches PDF"])

