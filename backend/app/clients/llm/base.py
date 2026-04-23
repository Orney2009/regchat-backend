from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

class LLMClient(ABC):
    """
    Abstract base class for LLM Providers.
    Any concrete implementation must override these methods.
    """

    @abstractmethod
    def generate_content(
        self,
        prompt: str,
        temperature: float = 0.1,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Generate a text response given a prompt.
        Must return a dict containing at least:
        - "text": The response text
        - "prompt_tokens": Token count of the prompt
        - "completion_tokens": Token count of the generated text
        """
        pass

    @abstractmethod
    def embed_query(self, query: str, dimensions: int = 1536) -> List[float]:
        """
        Embed a single search query string.
        """
        pass

    @abstractmethod
    def embed_documents(self, documents: List[str], dimensions: int = 1536) -> List[List[float]]:
        """
        Embed multiple documents.
        """
        pass
