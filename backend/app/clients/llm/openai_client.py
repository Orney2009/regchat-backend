from typing import Any, Dict, List
import openai

from app.clients.llm.base import LLMClient
from app.core.config import settings

class OpenAILLMClient(LLMClient):
    def __init__(self):
        api_key = settings.OPENAI_API_KEY
        if not api_key:
            raise ValueError("OPENAI_API_KEY must be defined for OpenAI.")
        self.client = openai.Client(api_key=api_key)
        self.chat_model = "gpt-4o" # default placeholder
        self.embedding_model = "text-embedding-3-small"

    def generate_content(self, prompt: str, temperature: float = 0.1, **kwargs) -> Dict[str, Any]:
        response = self.client.chat.completions.create(
            model=kwargs.get("model", self.chat_model),
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
        )
        
        prompt_tokens = response.usage.prompt_tokens if response.usage else 0
        completion_tokens = response.usage.completion_tokens if response.usage else 0
        
        return {
            "text": response.choices[0].message.content or "",
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens
        }

    def embed_query(self, query: str, dimensions: int = 1536) -> List[float]:
        res = self.client.embeddings.create(
            model=self.embedding_model,
            input=query,
            dimensions=dimensions,
        )
        return res.data[0].embedding

    def embed_documents(self, documents: List[str], dimensions: int = 1536) -> List[List[float]]:
        res = self.client.embeddings.create(
            model=self.embedding_model,
            input=documents,
            dimensions=dimensions,
        )
        return [em.embedding for em in res.data]
