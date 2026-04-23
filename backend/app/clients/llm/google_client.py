from typing import Any, Dict, List
from google import genai
from google.genai import types

from app.clients.llm.base import LLMClient
from app.core.config import settings

class GoogleLLMClient(LLMClient):
    def __init__(self):
        # We assume the settings exist and are populated
        api_key = settings.GEMINI_API_KEY
        if not api_key:
            raise ValueError("GEMINI_API_KEY must be defined for Google GenAI.")
        self.client = genai.Client(api_key=api_key)
        self.chat_model = settings.DEFAULT_CHAT_MODEL
        self.embedding_model = settings.DEFAULT_EMBEDDING_MODEL

    def generate_content(self, prompt: str, temperature: float = 0.1, **kwargs) -> Dict[str, Any]:
        completion = self.client.models.generate_content(
            model=self.chat_model,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=temperature),
        )
        
        prompt_tokens = getattr(completion.usage_metadata, "prompt_token_count", 0)
        completion_tokens = getattr(completion.usage_metadata, "candidates_token_count", 0)
        
        return {
            "text": completion.text or "",
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens
        }

    def embed_query(self, query: str, dimensions: int = 1536) -> List[float]:
        res = self.client.models.embed_content(
            model=self.embedding_model,
            contents=[query],
            config=types.EmbedContentConfig(output_dimensionality=dimensions),
        )
        return res.embeddings[0].values

    def embed_documents(self, documents: List[str], dimensions: int = 1536) -> List[List[float]]:
        res = self.client.models.embed_content(
            model=self.embedding_model,
            contents=documents,
            config=types.EmbedContentConfig(output_dimensionality=dimensions),
        )
        return [em.values for em in res.embeddings]
