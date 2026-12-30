# RegChat · Backend

> **EN** · AI assistant for building and urban-planning regulations in Bénin: answers questions in plain language, cites the exact legal articles, and generates PDF compliance sheets. RAG over official texts, FastAPI, pgvector.
> **FR** · Assistant IA de la réglementation de la construction et de l'urbanisme au Bénin : répond en langage naturel, cite les articles de loi exacts et génère des fiches PDF. RAG sur les textes officiels, FastAPI, pgvector.

![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white) ![pgvector](https://img.shields.io/badge/Supabase-pgvector-3ECF8E?logo=supabase&logoColor=white) ![Celery](https://img.shields.io/badge/Celery-Redis-37814A?logo=celery&logoColor=white) ![LLM](https://img.shields.io/badge/LLM-Gemini_|_OpenAI_|_Anthropic-6b7280)

Frontend: [regchat-frontend](https://github.com/Orney2009/regchat-frontend)

## Preview / Aperçu

![Chat screen: a guest asks which documents are needed for a building permit in Cotonou, and RegChat lists the required documents, citing articles of Beninese interministerial order 2024-0174](docs/screenshots/chat.jpg)

*A real answer from this API, shown in the [regchat-frontend](https://github.com/Orney2009/regchat-frontend) chat, with the cited legal articles. · Une vraie réponse de cette API, affichée dans le chat du frontend, avec les articles de loi cités.*

*Screens captured from a local instance. · Captures réalisées sur une instance locale.*

## English summary

**Problem.** Construction rules in Bénin are scattered across laws, decrees and orders. Architects, contractors and private owners struggle to know which text applies to their project.

**What RegChat does**
- Answers regulatory questions in natural language, **grounded only in official texts** and **citing the articles** it relies on
- Generates **PDF compliance sheets** (summary, reference texts, procedures, points of attention) tailored to the user's project
- Keeps a per-user conversation history (Supabase Auth, JWT)

**Engineering highlights**
- **Clean architecture**: API, services, repositories and LLM clients are separated; an `LLMFactory` makes the model provider swappable (Gemini, OpenAI, Anthropic)
- **Ingestion pipeline**: PDF upload → background Celery job → text extraction with **OCR fallback** (Tesseract) for scanned texts → structure-aware chunking (articles, titles) → embeddings → batch insert into **pgvector**
- **Retrieval** with similarity threshold and top-k, then answer generation with sources

---

*Documentation détaillée en français ci-dessous.*


**RegChat** est un assistant conversationnel intelligent conçu pour centraliser et rendre accessible la connaissance réglementaire liée à l'urbanisme et à la construction en République du Bénin. Il utilise une architecture de pointe pour fournir des réponses fiables, sourcées et actionnables aux professionnels du secteur et aux particuliers.

## 📌 Présentation du projet
Le secteur de la construction au Bénin souffre d'une dispersion des textes réglementaires (lois, décrets, arrêtés), ce qui freine la conformité des projets.
**RegChat** résout ce problème en offrant une interface unique capable de comprendre le langage naturel et de naviguer dans la technicité juridique du domaine.

### Objectifs principaux :
* **Centralisation** des textes officiels (Code de l'Urbanisme, normes techniques, procédures).
* **Fiabilité** grâce à une génération de réponses strictement ancrée dans les sources officielles.
* **Traçabilité** par la citation systématique des articles et textes de référence.
* **Accompagnement** via des guides de démarches administratives étape par étape.

## 🛠 Architecture Technique (Clean Architecture)
Le projet repose désormais sur une structure modulaire (Clean Architecture / Domain-Driven Design) isolée dans le dossier `backend/`.

| Composant | Technologie |
| :--- | :--- |
| **Backend API** | FastAPI (Python 3.11+) |
| **LLM Orchestrator** | Factory Pattern (Google Gemini, OpenAI, Anthropic supportés) |
| **Base Relationnelle & Vectorielle** | Supabase (PostgreSQL + pgvector) |
| **Authentification** | Supabase Auth (JWT / Bearer Token) |
| **Génération PDF** | ReportLab (fiches synthétiques structurées) |
| **Workers Asynchrones** | Celery + Redis |
| **Dépendances** | `uv` / `poetry` (`pyproject.toml`) |

---

## ⚙️ Processus de Setup du Projet

Pour exécuter le projet localement, accédez au dossier `backend/` et suivez ces étapes :

1. **Pré-requis :** 
   - Avoir Python 3.11 ou supérieur.
   - Avoir [uv](https://docs.astral.sh/uv/) (ou Poetry) pour gérer les paquets.
   - Un serveur **Redis** local (`redis-server`) fonctionnel pour Celery.

2. **Installation des dépendances :**
   ```bash
   cd backend
   uv pip install -e . # ou uv sync
   ```

3. **Variables d'Environnement :**
   Copiez ou mettez à jour votre fichier `backend/.env` avec vos informations (clés LLM, accès Supabase et URLs Celery). 
   *(Les variables sont validées automatiquement par `app/core/config.py` via Pydantic).*

4. **Démarrage des Services :**
   - **Serveur API** : 
     ```bash
     uvicorn app.main:app --reload
     ```
   - **Worker Celery** (Dans un autre terminal) : 
     ```bash
     celery -A app.workers.tasks worker --loglevel=info
     ```

### Dépendances des scripts d'ingestion de la racine

Les scripts en ligne de commande de la racine (`ingest.py`, `extractor.py`, `chunker.py`, `db.py`, `embedder.py`…) utilisent les mêmes versions que l'API : `backend/pyproject.toml` et `backend/uv.lock` sont la seule source. `requirements.txt` en est une copie générée, pour installer les scripts avec `pip install -r requirements.txt`. Il reprend toutes les dépendances de l'API : les scripts installent donc aussi FastAPI, Celery, les SDK OpenAI et Anthropic…, sans s'en servir.

- Pour changer une version (y compris après une alerte Dependabot sur `requirements.txt`), dans `backend/` :
  - dépendance directe (listée dans `pyproject.toml`) : relever sa borne dans `backend/pyproject.toml`, puis `uv lock` ;
  - dépendance indirecte (urllib3, certifi, cryptography…, absente de `pyproject.toml`) : `uv lock --upgrade-package <nom>`.

  Lancer ensuite `make requirements` à la racine et committer `backend/pyproject.toml` s'il a changé, `backend/uv.lock` et `requirements.txt`.
- Dependabot surveille `backend/uv.lock` (`.github/dependabot.yml`) : ses PR arrivent sur le lock. Une PR qu'il ouvrirait encore sur `requirements.txt` se ferme, et la montée de version se refait par le circuit ci-dessus.
- `make requirements-check` (et le test `backend/tests/test_requirements_export.py`) échoue si `requirements.txt` ne correspond plus au lock.

---

## 📥 Processus d'indexation d'un document

L'ingestion des nouveaux textes de lois a été complètement automatisée via des tâches en arrière-plan pour ne pas heurter les performances globales.

1. **Upload initial :** L'utilisateur soumet un document PDF. Ses métadonnées sont créées en base de données et le PDF est déposé dans le _Storage Supabase_.
2. **File d'attente (Celery) :** Un évènement est déclenché mettant l'UID du document dans la file d'attente Redis de `IngestionWorker`.
3. **Extraction :** Le service télécharge temporairement le PDF et l'analyse via PyPDF. Si le texte est illisible (ex: scan direct), un outil **OCR (Tesseract)** prend le relai atomatiquement.
4. **Chunking :** Le texte juridique est fragmenté intelligemment en préservant le sens grâce à une séparation des Articles, Titres et Paragraphes (`RecursiveCharacterTextSplitter`).
5. **Embedding & Datalake :** Le service produit un vecteur numérique pour chaque fragment via le client LLM (ex: Gemini Embeddings) et procède à une insertion "batchée" (par lots) de tous les vecteurs dans Supabase pgvector grâce au `DocumentRepository`.

---

## 🤖 Fonctionnement de l'API

L'application repose sur **FastAPI** et met en place des patterns d'Injection de Dépendances (`Depends`).

- **`POST /api/v1/chat/` : Chat RAG :**
  Accepte une requête JSON (validée via Pydantic dans `ChatRequest`) de l'utilisateur contenant sa question et contextes régionaux/règlementaires. Si un token JWT est fourni dans l'en-tête, la conversation est automatiquement liée à l'utilisateur connecté ; sinon elle reste anonyme.
  Pour poursuivre une conversation, renvoyer son `conversation_id`. Une conversation liée à un utilisateur ne peut être poursuivie que par lui ; une conversation anonyme reste ouverte à quiconque détient son identifiant (y compris après une connexion en cours de discussion). Une conversation inexistante ou appartenant à quelqu'un d'autre renvoie le même `404` (« Conversation introuvable ou vous n'y avez pas accès »), pour ne pas révéler son existence. Si un token est fourni mais refusé (souvent expiré) et que la conversation n'est pas anonyme, la réponse est `401` (« Session expirée, reconnectez-vous. ») : le client doit rafraîchir la session.

- **`POST /api/v1/admin/documents/upload` : Admin :** *(Rôle administrateur requis)*
  Permet l'upload direct d'un texte de loi PDF local vers Supabase, enregistre proprement ses metadata, et place automatiquement la lourde routine d'indexation (OCR, Embedding) en file d'attente (délégation vers Celery) sans bloquer l'usage de la plateforme web. `doc_type` doit être l'un de `loi`, `decret`, `arrete`, `circulaire`, `norme`, `guide`, `autre` (casse et accents ignorés) ; sinon `422`.

- **`GET /api/v1/regulations/` : Liste des réglementations :** *(Public, sans authentification)*
  Retourne la liste des documents stockés pour un pays (paramètre `country`, code à 3 lettres, par défaut `BEN`) en appliquant une limite de **5 documents les plus récents par `doc_type`**. Chaque élément inclut les champs : `id`, `doc_type` (forme canonique : `loi`, `decret`, `arrete`…), `domain` (nom du domaine), `title`, `description` (à défaut, autorité émettrice et référence au Journal officiel), `enacted_date`, `url`. Les textes réglementaires étant publics, l'endpoint signe sans authentification une URL d'une heure vers chaque PDF du bucket privé ; `url` vaut `null` si la signature échoue.

- **`GET /api/v1/conversations/` : Historique utilisateur :** *(Authentification requise)*
  Retourne la liste de toutes les conversations de l'utilisateur connecté, classées par date de création.

- **`GET /api/v1/conversations/{id}` : Détail d'une conversation :** *(Authentification requise)*
  Retourne les messages complets d'une conversation. L'accès est restreint au propriétaire de la conversation.

- **`POST /api/v1/sheets/generate` : Génération de fiche PDF :**
  Génère une fiche synthétique PDF sur un sujet réglementaire via RAG + LLM. La fiche est structurée en 5 sections imposées (Résumé, Textes de référence, Démarches, Points de vigilance) et peut être personnalisée avec les paramètres du projet de l'utilisateur (localisation, surface, type de construction…). Le PDF est stocké sur Supabase et une URL de téléchargement signée (1h) est retournée.

- **`GET /api/v1/sheets/{id}` : Récupérer une fiche existante :** *(Authentification requise)*
  Retourne les métadonnées et l'URL de téléchargement d'une fiche précédemment générée.

- **Orchestration (ChatService / SheetService) :**
  Dès que la route est appelée, le framework injecte le service concerné qui coordonne les requêtes :
  1. Le service interroge le `ConversationRepository` / résout le pays et le domaine.
  2. Il appelle le `RAGService` qui transforme la question en vecteurs, récupère les morceaux de règles pertinents (`search_chunks`).
  3. L'assembleur crée un prompt incluant ces sources et l'envoie au modèle de langage sélectionné via notre usine `LLMFactory` (agnostique du cloud).
  4. Pour les fiches : le `SheetRenderer` convertit le Markdown généré en PDF, qui est uploadé sur Supabase Storage.
  5. La réponse (ou l'URL de téléchargement) est transmise instantanément au client au format JSON.

---

## 🔐 Gestion des Utilisateurs et Authentification

L'application supporte à la fois des sessions pour les utilisateurs enregistrés et pour les invités anonymes :
- **Inscription & Connexion :** Le processus (login, création de compte, mot de passe oublié) est entièrement géré côté **Frontend** via le SDK **Supabase Auth**. Notre API FastAPI de Backend ne gère ni l'enregistrement ni les mots de passe.
- **Vérification Sécurisée (JWT) :** Une fois connecté sur l'UI, le Frontend obtient un "Access Token" (JWT). Il transmet ce token dans l'en-tête de chacune de ses requêtes (`Authorization: Bearer <token>`).
- **Cloisonnement des conversations :** Notre Backend FastAPI intercepte le token, le valide auprès de Supabase, extrait l'identifiant exact de l'utilisateur (`user_id`), et lui associe la conversation. Cela permet à chaque utilisateur de lister son propre historique de chat et de reprendre d'anciennes questions.

- **Rôle administrateur :** Toutes les routes `/api/v1/admin/*` exigent un utilisateur connecté dont `app_metadata.role` vaut `admin` (sinon `401` sans token valide, `403` pour un utilisateur ordinaire). Le rôle se lit dans `app_metadata` et non dans `user_metadata`, que l'utilisateur peut modifier lui-même. Pour l'attribuer, exécutez dans l'éditeur SQL Supabase :
  ```sql
  update auth.users
  set raw_app_meta_data = raw_app_meta_data || '{"role": "admin"}'
  where email = 'admin@exemple.com';
  ```
  Le backend relit l'utilisateur auprès de Supabase à chaque requête : le rôle est donc effectif immédiatement, sans reconnexion.

---

## 🔌 Exemples d'utilisation de l'API

Voici quelques exemples pratiques utilisant `curl` (ou tout outil comme Postman / Insomnia) pour interagir avec les endpoints de l'application démarrée localement.

### 1. Poser une question au Chatbot (RAG)
```bash
curl -X POST "http://localhost:8000/api/v1/chat/" \
     -H "Content-Type: application/json" \
     -d '{
       "question": "Quelles sont les conditions pour obtenir un permis de construire à Cotonou ?",
       "country": "BEN",
       "domain": "urbanisme",
       "threshold": 0.70,
       "top_k": 4
     }'
```

### 2. Uploader et Indexer un texte de loi (Admin)
```bash
curl -X POST "http://localhost:8000/api/v1/admin/documents/upload" \
     -H "Authorization: Bearer VOTRE_JWT_TOKEN_ADMIN" \
     -F "file=@/chemin/vers/votre_document.pdf" \
     -F "reference_number=Loi-2023-01" \
     -F "title=Code de Construction" \
     -F "doc_type=loi" \
     -F "country=BEN" \
     -F "domain=urbanisme" \
     -F "needs_ocr=false"
```

### 3. Poser une question en tant qu'utilisateur connecté
```bash
curl -X POST "http://localhost:8000/api/v1/chat/" \
     -H "Content-Type: application/json" \
     -H "Authorization: Bearer VOTRE_JWT_TOKEN_SUPABASE" \
     -d '{
       "question": "Quelles sont les conditions pour obtenir un permis de construire à Cotonou ?",
       "country": "BEN",
       "domain": "urbanisme"
     }'
```

### 4. Lister les réglementations récentes (5 par type de document)
```bash
curl -X GET "http://localhost:8000/api/v1/regulations/"
```

### 5. Lister ses conversations (Utilisateur connecté)
```bash
curl -X GET "http://localhost:8000/api/v1/conversations/" \
     -H "Authorization: Bearer VOTRE_JWT_TOKEN_SUPABASE"
```

### 6. Recharger une conversation et ses messages
```bash
curl -X GET "http://localhost:8000/api/v1/conversations/{conversation_id}" \
     -H "Authorization: Bearer VOTRE_JWT_TOKEN_SUPABASE"
```

### 7. Générer une fiche synthétique PDF (anonyme)
```bash
curl -X POST "http://localhost:8000/api/v1/sheets/generate" \
     -H "Content-Type: application/json" \
     -d '{
       "subject": "Normes parasismiques Bénin",
       "country": "BEN",
       "domain": "construction"
     }'
```

### 8. Générer une fiche personnalisée avec paramètres projet (connecté)
```bash
curl -X POST "http://localhost:8000/api/v1/sheets/generate" \
     -H "Content-Type: application/json" \
     -H "Authorization: Bearer VOTRE_JWT_TOKEN_SUPABASE" \
     -d '{
       "subject": "Permis de construire Cotonou",
       "country": "BEN",
       "project_params": {
         "project_name": "Villa Dupont",
         "location": "Cotonou, Akpakpa",
         "construction_type": "Résidentiel",
         "surface_m2": 250,
         "floors": 2
       }
     }'
```

---

## 📚 Base de Connaissances
Elle est constituée des lois, arrêtés et décrets en vigueur en République du Bénin. Elle couvre les domaines suivants : 
1.  **Permis de construire**
2.  **Normes d'urbanisme**
3.  **Agréments & Licences** professionnels


*Note : Ce projet est un outil d'aide à la décision. Les informations fournies sont indicatives et ne remplacent pas le conseil d'un professionnel qualifié.*