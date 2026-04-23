# RegChat — Expert en Réglementation de la Construction au Bénin 🇧🇯

**RegChat** est un assistant conversationnel intelligent conçu pour centraliser et rendre accessible la connaissance réglementaire liée à l'urbanisme et à la construction en République du Bénin. Il utilise une architecture de pointe pour fournir des réponses fiables, sourcées et actionnables aux professionnels du secteur et aux particuliers.

## 📌 Présentation du projet
Le secteur de la construction au Bénin souffre d'une dispersion des textes réglementaires (lois, décrets, arrêtés), ce qui freine la conformité des projets.
**RegChat** résout ce problème en offrant une interface unique capable de comprendre le langage naturel et de naviguer dans la technicité juridique du domaine.

### Objectifs principaux :
* **Centralisation** des textes officiels (Code de l'Urbanisme, normes techniques, procédures).
* **Fiabilité** grâce à une génération de réponses strictement ancrée dans les sources officielles.
* **Traçabilité** par la citation systématique des articles et textes de référence.
* **Accompagnement** via des guides de démarches administratives étape par étape.

## 🚀 Fonctionnalités (MVP)
* **Chatbot Conversationnel :** Compréhension du français courant et technique avec maintien du contexte.
* **Moteur RAG (Retrieval-Augmented Generation) :** Recherche sémantique dans une base de connaissances indexée.
* **Génération de Fiches PDF :** Export de synthèses sur des sujets précis (ex: normes parasismiques).
* **Suivi des Procédures :** Détails des pièces requises, interlocuteurs et délais légaux pour les permis de construire.
* **Indicateur de Confiance :** Chaque réponse affiche son niveau de fiabilité pour éviter les erreurs d'interprétation.

## 🛠 Architecture Technique
Le projet repose sur une architecture modulaire et orientée microservices pour garantir la scalabilité.

| Composant | Technologie |
| :--- | :--- |
| **LLM** | Gemini |
| **Orchestration** | LangChain / LlamaIndex |
| **Base Vectorielle** | Pinecone ou Qdrant |
| **Backend** | FastAPI (Python) |
| **Frontend** | Next.js (React) |
| **Authentification** | Supabase Auth |

## 📚 Base de Connaissances
Elle est constituée des lois, arrêtés et decrets en vigueur en République du Bénin. Elle couvre les domaines suivants : 
1.  **Permis de construire**
2.  **Normes d'urbanisme**
3.  **Agréments & Licences** professionnels


---
*Note : Ce projet est un outil d'aide à la décision. Les informations fournies sont indicatives et ne remplacent pas le conseil d'un professionnel qualifié.*