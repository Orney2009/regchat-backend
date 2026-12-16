from typing import Optional

from fastapi import HTTPException

from app.clients.llm.base import LLMClient
from app.core.config import settings
from app.repositories.conversation_repo import ConversationRepository
from app.schemas.chat import ChatRequest, ChatResponse, CitedChunk
from app.services.rag_service import RAGService

CONVERSATION_NOT_FOUND = "Conversation introuvable ou vous n'y avez pas accès"
SESSION_EXPIRED = "Session expirée, reconnectez-vous."


class ChatService:
    DISCLAIMER = "Ces informations sont indicatives. Consultez un professionnel pour tout projet spécifique."

    def __init__(
        self,
        conv_repo: ConversationRepository,
        rag_service: RAGService,
        llm: LLMClient
    ):
        self.conv_repo = conv_repo
        self.rag_service = rag_service
        self.llm = llm

    def _ensure_can_continue(
        self, conversation_id: str, user_id: Optional[str], token_rejected: bool
    ) -> None:
        conversation = self.conv_repo.find_conversation(conversation_id)
        # Une conversation anonyme reste ouverte à qui détient son identifiant (le
        # frontend le renvoie à chaque message, y compris après une connexion en
        # cours de discussion) ; celle d'un utilisateur n'est ouverte qu'à lui.
        if conversation is not None and conversation["user_id"] in (None, user_id):
            return
        # Jeton refusé (souvent expiré) : on invite à se reconnecter plutôt que de
        # laisser croire la conversation perdue. Inexistante ou étrangère, la
        # réponse est la même dans chaque cas, pour ne pas révéler son existence.
        if token_rejected:
            raise HTTPException(
                status_code=401,
                detail=SESSION_EXPIRED,
                headers={"WWW-Authenticate": "Bearer"},
            )
        raise HTTPException(status_code=404, detail=CONVERSATION_NOT_FOUND)

    def handle_chat(
        self, req: ChatRequest, user_id: Optional[str] = None, token_rejected: bool = False
    ) -> ChatResponse:
        """
        Répond à la question en créant ou poursuivant une conversation.
        `token_rejected` : un jeton a été fourni mais refusé (l'appelant est traité en anonyme).
        Lève 404 (conversation inaccessible) ou 401 (jeton refusé sur une conversation protégée).
        """
        # 1. Resume or create conversation
        if req.conversation_id:
            conv_id = req.conversation_id
            self._ensure_can_continue(conv_id, user_id, token_rejected)
            try:
                country_id = self.conv_repo.get_country_id(req.country)
            except ValueError:
                 raise HTTPException(status_code=400, detail="Invalid country code")
        else:
            try:
                country_id = self.conv_repo.get_country_id(req.country)
                domain_id = self.conv_repo.get_domain_id(country_id, req.domain) if req.domain else None
                conv_id = self.conv_repo.create_conversation(country_id=country_id, domain_id=domain_id, user_id=user_id)
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))

            domain_id = None
            if req.domain:
                try:
                    domain_id = self.conv_repo.get_domain_id(country_id, req.domain)
                except ValueError as e:
                    raise HTTPException(status_code=400, detail=str(e))

        # 2. Insert User message
        self.conv_repo.insert_message(conversation_id=conv_id, role="user", content=req.question)

        # 3. RAG Retrieval
        chunks = self.rag_service.retrieve_context(
            query=req.question,
            country_id=country_id,
            domain_id=domain_id if "domain_id" in locals() else None,
            threshold=req.threshold,
            top_k=req.top_k
        )

        model_name = getattr(self.llm, "chat_model", "unknown-model")

        # 4. Handle No Context
        if not chunks:
            fallback = f"Je ne dispose pas de sources réglementaires suffisantes pour répondre de manière fiable.\n\n{self.DISCLAIMER}"
            self.conv_repo.insert_message(
                conversation_id=conv_id,
                role="assistant",
                content=fallback,
                confidence_score=0.0,
                model_used=model_name,
                isMarkdown=True
            )
            return ChatResponse(
                answer=fallback,
                conversation_id=conv_id,
                confidence=0.0,
                sources=[],
                model_used=model_name,
                isMarkdown=True
            )

        # 5. Generate Answer
        prompt, cited_chunks = self.rag_service.build_prompt(req.question, chunks)
        generation_result = self.llm.generate_content(prompt=prompt)
        answer = generation_result["text"]
        
        confidence = self.rag_service.compute_confidence(chunks)
        if confidence < 0.65:
            answer = f"{answer}\n\n{self.DISCLAIMER}"

        # 6. Insert Assistant message
        self.conv_repo.insert_message(
            conversation_id=conv_id,
            role="assistant",
            content=answer,
            cited_chunks=cited_chunks,
            confidence_score=confidence,
            model_used=model_name,
            prompt_tokens=generation_result.get("prompt_tokens"),
            completion_tokens=generation_result.get("completion_tokens")
        )

        # 7. Return Result
        return ChatResponse(
            answer=answer,
            conversation_id=conv_id,
            confidence=confidence,
            sources=[CitedChunk(**c) for c in cited_chunks],
            model_used=model_name,
            isMarkdown=True
        )
