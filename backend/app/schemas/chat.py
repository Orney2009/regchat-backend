from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

class ChatRequest(BaseModel):
    question: str = Field(..., description="La question posée par l'utilisateur.")
    country: str = Field(default="BEN", description="Code pays ISO.")
    domain: Optional[str] = Field(None, description="Slug du domaine réglementaire (optionnel).")
    threshold: float = Field(default=0.70, description="Seuil de similarité pour RAG.")
    top_k: int = Field(default=6, description="Nombre de chunks récupérés.")
    conversation_id: Optional[str] = Field(None, description="ID de la conversation si elle existe déjà.")

class CitedChunk(BaseModel):
    chunk_id: str
    reference_number: str
    section_ref: Optional[str]
    section_title: Optional[str]
    similarity: float

class ChatResponse(BaseModel):
    answer: str
    conversation_id: str
    confidence: float
    sources: List[CitedChunk]
    model_used: str
    isMarkdown: bool = Field(default=False, description="Indique si la réponse est formatée en Markdown.")
