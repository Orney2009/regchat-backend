from typing import Optional, List, Dict, Any
from app.clients.supabase_client import get_supabase_client

# Lectures d'une ligne par `.limit(1)` et non `.single()` : sur zéro ligne, PostgREST
# répond 406 à `.single()`, ce qui lève une APIError au lieu de renvoyer « rien ».
class ConversationRepository:
    def get_country_id(self, country_code: str) -> str:
        """Retourne l'UUID du pays depuis son code ISO (ex: 'BEN')."""
        sb = get_supabase_client()
        result = sb.table("countries").select("id").eq("code", country_code).limit(1).execute()
        if not result.data:
            raise ValueError(f"Pays '{country_code}' introuvable en base.")
        return result.data[0]["id"]

    def get_domain_id(self, country_id: str, domain_slug: str) -> str:
        """Retourne l'UUID du domaine depuis son slug et le pays."""
        sb = get_supabase_client()
        result = (
            sb.table("regulatory_domains")
            .select("id")
            .eq("country_id", country_id)
            .eq("slug", domain_slug)
            .limit(1)
            .execute()
        )
        if not result.data:
            raise ValueError(f"Domaine '{domain_slug}' introuvable pour ce pays.")
        return result.data[0]["id"]

    def create_conversation(
        self,
        country_id: str,
        domain_id: Optional[str] = None,
        language: str = "fr",
        is_anonymous: bool = True,
        user_id: Optional[str] = None,
        title: str = "Session MVP",
    ) -> str:
        sb = get_supabase_client()
        payload = {
            "country_id": country_id,
            "domain_id": domain_id,
            "session_language": language,
            "is_anonymous": is_anonymous if user_id is None else False,
            "user_id": user_id,
            "title": title,
        }
        result = sb.table("conversations").insert(payload).execute()
        return result.data[0]["id"]
        
    def find_conversation(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        """
        Retourne `{"id", "user_id", "country_id", "domain_id"}` de la conversation,
        ou None si elle n'existe pas.
        """
        sb = get_supabase_client()
        result = (
            sb.table("conversations")
            .select("id, user_id, country_id, domain_id")
            .eq("id", conversation_id)
            .limit(1)
            .execute()
        )
        return result.data[0] if result.data else None

    def get_user_conversations(self, user_id: str) -> List[Dict[str, Any]]:
        sb = get_supabase_client()
        result = (
            sb.table("conversations")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .execute()
        )
        return result.data or []

    def get_conversation_with_messages(self, conversation_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        sb = get_supabase_client()
        # Fetch conversation
        conv_query = sb.table("conversations").select("*").eq("id", conversation_id)
        if user_id:
            conv_query = conv_query.eq("user_id", user_id)
        conv_result = conv_query.limit(1).execute()
        if not conv_result.data:
            return None
        conv_data = conv_result.data[0]
        
        # Fetch messages
        msg_result = (
            sb.table("messages")
            .select("*")
            .eq("conversation_id", conversation_id)
            .order("created_at", desc=False)
            .execute()
        )
        conv_data["messages"] = msg_result.data or []
        return conv_data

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
