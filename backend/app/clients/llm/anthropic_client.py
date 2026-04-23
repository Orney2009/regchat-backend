from typing import Any, Dict, List
import anthropic

from app.clients.llm.base import LLMClient
from app.core.config import settings

class AnthropicLLMClient(LLMClient):
    def __init__(self):
        api_key = settings.ANTHROPIC_API_KEY
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY must be defined for Anthropic.")
        self.client = anthropic.Anthropic(api_key=api_key)
        self.chat_model = "claude-3-5-sonnet-20240620" # default placeholder

    def generate_content(self, prompt: str, temperature: float = 0.1, **kwargs) -> Dict[str, Any]:
        response = self.client.messages.create(
            model=kwargs.get("model", self.chat_model),
            max_tokens=2048,
            temperature=temperature,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )
        
        # Anthropic provides input_tokens and output_tokens
        prompt_tokens = response.usage.input_tokens if hasattr(response, "usage") else 0
        completion_tokens = response.usage.output_tokens if hasattr(response, "usage") else 0
        
        return {
            "text": response.content[0].text if response.content else "",
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens
        }

    def embed_query(self, query: str, dimensions: int = 1536) -> List[float]:
        raise NotImplementedError("Anthropic API does not offer native embeddings directly.")

    def embed_documents(self, documents: List[str], dimensions: int = 1536) -> List[List[float]]:
        raise NotImplementedError("Anthropic API does not offer native embeddings directly.")
