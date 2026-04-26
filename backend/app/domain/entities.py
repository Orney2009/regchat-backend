from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from datetime import datetime

@dataclass
class Chunk:
    id: str
    document_id: str
    content: str
    section_ref: Optional[str] = None
    section_title: Optional[str] = None
    similarity: float = 0.0
    reference_number: str = ""

@dataclass
class Message:
    id: str
    conversation_id: str
    role: str
    content: str
    created_at: datetime
    cited_chunks: List[Dict[str, Any]] = field(default_factory=list)
    confidence_score: Optional[float] = None
    model_used: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None

@dataclass
class Conversation:
    id: str
    country_id: str
    domain_id: Optional[str] = None
    session_language: str = "fr"
    is_anonymous: bool = True
    user_id: Optional[str] = None
    title: str = "New Conversation"
    messages: List[Message] = field(default_factory=list)

@dataclass
class Sheet:
    id: str
    title: str
    subject: str
    country_id: str
    content_md: str = ""
    domain_id: Optional[str] = None
    user_id: Optional[str] = None
    storage_path: Optional[str] = None
    sheet_type: str = "synthese"
    created_at: Optional[datetime] = None

