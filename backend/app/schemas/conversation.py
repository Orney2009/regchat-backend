from pydantic import BaseModel
from typing import List, Optional, Any, Dict
from datetime import datetime

class MessageSchema(BaseModel):
    id: str
    role: str
    content: str
    created_at: datetime
    cited_chunks: List[Dict[str, Any]] = []
    confidence_score: Optional[float] = None

class ConversationSchema(BaseModel):
    id: str
    title: str
    country_id: str
    domain_id: Optional[str] = None
    user_id: Optional[str] = None
    messages: List[MessageSchema] = []
