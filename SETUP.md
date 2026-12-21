# Installation locale

Guide pas à pas pour lancer le projet sur un poste de développement (Windows, macOS ou Linux).

## 1. Prérequis

| Outil | Version | Vérifier |
|---|---|---|
| Git | 2.40 ou plus | `git --version` |
| Docker Desktop (ou Docker Engine + Compose) | Compose v2 | `docker compose version` |
| Python | 3.12 | `python --version` (uv peut l'installer pour vous) |
| uv | 0.10 ou plus | `uv --version` ([installation](https://docs.astral.sh/uv/getting-started/installation/)) |
| Node.js | 24 (voir `.nvmrc`) | `node --version` |
| npm | 11 | `npm --version` |

## 2. Récupérer le code

```sh
git clone https://github.com/Tc-hackathon/team-six.git
cd team-six
```

## 3. Variables d'environnement

Un seul fichier `.env` à la racine, partagé par Docker Compose et l'API. Il n'est jamais versionné.

```sh
cp .env.example .env
```

Remplacez ensuite `change-me` par un mot de passe de votre choix, **aux deux endroits** (`POSTGRES_PASSWORD` et dans `DATABASE_URL`). Pour en générer un :

```sh
python -c "import secrets; print(secrets.token_urlsafe(24))"
```

| Variable | Rôle | Valeur locale |
|---|---|---|
| `APP_ENV` | `development`, `test` ou `production` (la documentation interactive est coupée en production) | `development` |
| `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING` ou `ERROR` | `INFO` |
| `POSTGRES_USER` | Utilisateur PostgreSQL créé par Docker | `doxa` |
| `POSTGRES_PASSWORD` | Son mot de passe | à générer |
| `POSTGRES_DB` | Nom de la base | `doxa_recrutement` |
| `POSTGRES_PORT` | Port exposé sur votre machine | `5432` (changez-le s'il est déjà pris, et dans `DATABASE_URL`) |
| `DATABASE_URL` | URL utilisée par l'API et Alembic | reprend les quatre valeurs ci-dessus |
| `JWT_SECRET` | Clé secrète de signature des jetons JWT (32+ caractères) | à générer |
| `JWT_ALGORITHM` | Algorithme de signature JWT | `HS256` |
| `LLM_PROVIDER` | Mode client LLM (`openai` ou `openai_compatible`) | `openai_compatible` |
| `LLM_API_KEY` | Clé API du fournisseur LLM retenu (non requise en CI/tests mockés) | clé personnelle dans `.env` |
| `LLM_BASE_URL` | URL de base pour fournisseur compatible OpenAI (OpenRouter, Groq, Gemini, Ollama) ; vide pour OpenAI direct | vide ou URL du fournisseur |
| `LLM_FAST_MODEL` | Modèle rapide (routeur A0, extraction) | `gpt-4o-mini` |
| `LLM_SMART_MODEL` | Modèle avancé (agents A3/A7, synthèse A8) | `gpt-4o` |
| `LLM_EMBEDDING_MODEL` | Modèle d'embeddings pour `pgvector` | `text-embedding-3-small` |
| `LLM_TEMPERATURE` | Température par défaut (déterminisme) | `0.0` |
| `LLM_TIMEOUT_SECONDS` | Délai maximal d'un appel LLM (secondes) | `30.0` |
| `LLM_MAX_RETRIES` | Nombre de relances réseau du client LLM | `1` |
| `ASSISTANT_CHECKPOINTER` | Backend du checkpointer LangGraph (`memory`) | `memory` |

> **Confidentialité IA (zéro LangSmith)** : aucune trace n'est envoyée vers un service externe. Toutes les étapes d'exécution sont enregistrées localement dans la table PostgreSQL `ai_run_logs`.

## 4. Démarrer l'infrastructure

```sh
docker compose up -d --wait
```

- PostgreSQL 17 + pgvector écoute sur `localhost:5432`.
- Mailpit capture tous les emails : interface sur http://localhost:8025.

## 5. API

```sh
cd apps/api
uv sync                      # crée .venv et installe les dépendances verrouillées
uv run alembic upgrade head  # applique les migrations
uv run uvicorn recrutement_api.main:app --reload
```

- API : http://localhost:8000/api/health doit répondre `{"status":"ok","database":"ok"}`.
- Documentation interactive : http://localhost:8000/api/docs

## 6. Front

Dans un second terminal :

```sh
cd apps/web
npm ci
npm run dev
```

Ouvrez http://localhost:5173 : la page affiche « API et base de données opérationnelles. ». Le serveur Vite relaie `/api` vers l'API sur le port 8000.

## 7. Tests et qualité

Les mêmes commandes tournent en CI sur chaque pull request.

```sh
# API (base démarrée)
cd apps/api
uv run ruff format --check . && uv run ruff check . && uv run mypy && uv run pytest

# Front
cd apps/web
npm run format:check && npm run lint && npm run typecheck && npm test && npm run build
```

Pour corriger le formatage : `uv run ruff format .` et `npm run format`.

## 8. Migrations

```sh
cd apps/api
uv run alembic revision --autogenerate -m "ajoute la table demande"   # après avoir modifié un models.py
uv run alembic upgrade head
uv run alembic downgrade -1   # vérifier que le retour arrière fonctionne
```

Relisez toujours le fichier généré. Si la CI signale plusieurs têtes de migration après un rebase, faites pointer `down_revision` de votre migration sur la nouvelle tête de `main`.

## 9. Images de production (facultatif)

```sh
docker build -t recrutement-api apps/api
docker build -t recrutement-web apps/web
```

- L'API lit `DATABASE_URL` ; les migrations se lancent avec `docker run --rm -e DATABASE_URL=... recrutement-api alembic upgrade head`.
- Le front (nginx, port 8080) relaie `/api` vers `API_UPSTREAM` (par défaut `http://api:8000`).

## Problèmes fréquents

| Symptôme | Cause probable | Correction |
|---|---|---|
| `/api/health` répond 503 | PostgreSQL arrêté ou mauvais mot de passe | `docker compose ps`, vérifier `DATABASE_URL` |
| `port is already allocated` au démarrage de Compose | Un autre PostgreSQL utilise 5432 | Changer `POSTGRES_PORT` et le port de `DATABASE_URL` |
| `Field required: database_url` | `.env` absent | Étape 3 |
| Le front affiche « API injoignable. » | L'API n'est pas lancée sur le port 8000 | Étape 5 |
