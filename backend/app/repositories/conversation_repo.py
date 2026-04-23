from typing import Optional, List, Dict, Any
from app.clients.supabase_client import get_supabase_client

class ConversationRepository:
    def get_country_id(self, country_code: str) -> str:
        """Retourne l'UUID du pays depuis son code ISO (ex: 'BEN')."""
        sb = get_supabase_client()
        result = sb.table("countries").select("id").eq("code", country_code).single().execute()
        if not result.data:
            raise ValueError(f"Pays '{country_code}' introuvable en base.")
        return result.data["id"]

    def get_domain_id(self, country_id: str, domain_slug: str) -> str:
        """Retourne l'UUID du domaine depuis son slug et le pays."""
        sb = get_supabase_client()
        result = (
            sb.table("regulatory_domains")
            .select("id")
            .eq("country_id", country_id)
            .eq("slug", domain_slug)
            .single()
            .execute()
        )
        if not result.data:
            raise ValueError(f"Domaine '{domain_slug}' introuvable pour ce pays.")
        return result.data["id"]

    def create_conversation(
        self,
        country_id: str,
        domain_id: Optional[str] = None,
        language: str = "fr",
        is_anonymous: bool = True,
        title: str = "Session MVP",
    ) -> str:
        sb = get_supabase_client()
        payload = {
            "country_id": country_id,
            "domain_id": domain_id,
            "session_language": language,
            "is_anonymous": is_anonymous,
            "title": title,
        }
        result = sb.table("conversations").insert(payload).execute()
        return result.data[0]["id"]

    def insert_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        cited_chunks: Optional[List[Dict[str, Any]]] = None,
        confidence_score: Optional[float] = None,
        model_used: Optional[str] = None,
        prompt_tokens: Optional[int] = None,
        completion_tokens: Optional[int] = None,
    ) -> str:
        sb = get_supabase_client()
        payload = {
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "cited_chunks": cited_chunks or [],
            "confidence_score": confidence_score,
            "model_used": model_used,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
        }
        result = sb.table("messages").insert(payload).execute()
        return result.data[0]["id"]
