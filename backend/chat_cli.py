import sys
import os
import argparse
from dotenv import load_dotenv

# Ajoute le chemin du backend pour l'import des modules "app"
sys.path.insert(0, os.path.dirname(__file__))

from rich.console import Console
from rich.panel import Panel

from app.api.deps import get_chat_service
from app.schemas.chat import ChatRequest

load_dotenv()
console = Console()

def parse_args():
    parser = argparse.ArgumentParser(description="Chatbot MVP RAG avec citations (via Clean Architecture)")
    parser.add_argument("--question", required=True, help="Question utilisateur")
    parser.add_argument("--domain", help="Filtrer la recherche sur un domaine")
    parser.add_argument("--country", default="BEN", help="Code pays ISO (défaut: BEN)")
    parser.add_argument("--threshold", type=float, default=0.70, help="Seuil de similarité")
    parser.add_argument("--top-k", type=int, default=6, help="Nombre max de chunks récupérés")
    return parser.parse_args()

def main():
    args = parse_args()
    
    chat_service = get_chat_service()
    
    req = ChatRequest(
        question=args.question,
        country=args.country,
        domain=args.domain,
        threshold=args.threshold,
        top_k=args.top_k
    )
    
    response = chat_service.handle_chat(req)
    
    console.print(Panel(response.answer, title="Réponse", border_style="green"))
    console.print(f"[dim]Conversation ID: {response.conversation_id}[/]")
    console.print(f"[dim]Confiance: {response.confidence:.2f} | Modèle: {response.model_used}[/]")

if __name__ == "__main__":
    main()
