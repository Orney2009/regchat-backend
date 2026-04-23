from app.clients.llm.base import LLMClient
from app.core.config import settings

def get_llm_client(provider: str = None) -> LLMClient:
    """
    Factory function to get the appropriate LLMClient based on the provider.
    Defaults to settings.DEFAULT_LLM_PROVIDER if none specified.
    """
    prov = provider or settings.DEFAULT_LLM_PROVIDER
    prov = prov.lower()
    
    if prov == "google" or prov == "gemini":
        from app.clients.llm.google_client import GoogleLLMClient
        return GoogleLLMClient()
    elif prov == "openai":
        from app.clients.llm.openai_client import OpenAILLMClient
        return OpenAILLMClient()
    elif prov == "anthropic":
        from app.clients.llm.anthropic_client import AnthropicLLMClient
        return AnthropicLLMClient()
    else:
        raise ValueError(f"Unknown LLM provider: {prov}")
