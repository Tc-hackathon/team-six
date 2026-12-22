# Guide de Déploiement Production — Doxa Recrutement

Doxa Recrutement est conçu pour un déploiement production sur une plateforme Cloud managée (**Render**, **Railway**, **Fly.io**) avec PostgreSQL managé (`pgvector`), ou via Docker Compose (`docker-compose.prod.yml`).

> **Sécurité production** : aucun mode démo ni persona de test n'existe dans le code produit. Le premier compte administrateur est créé une seule fois via le CLI `bootstrap_admin`.

---

## 1. Prérequis

1. **PostgreSQL 17 avec extension `pgvector`** (Render Postgres, Railway Postgres + pgvector, Supabase, Neon ou Fly Postgres).
2. **Volume persistant** monté sur `/var/data/documents` pour le stockage privé des CV PDF (hors dossier public web).
3. **Serveur SMTP** de production (Brevo, Resend, Postmark, AWS SES ou SMTP d'entreprise) pour les emails candidats et la réinitialisation de mot de passe.
4. **Clé API LLM** compatible OpenAI (ex. AIGrid / OpenAI / OpenRouter).

---

## 2. Déploiement sur Render (1 clic via Blueprint)

1. Connectez ce dépôt GitHub dans **Render → Blueprints** (`render.yaml` est détecté automatiquement).
2. Renseignez les variables `sync: false` :
   - Sur `doxa-recrutement-api` : `CORS_ORIGINS`, `APP_PUBLIC_BASE_URL`, `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `LLM_API_KEY`, `LLM_BASE_URL`.
   - Sur `doxa-recrutement-web` : `API_UPSTREAM` = URL interne ou HTTPS du service `doxa-recrutement-api`.
3. Les migrations Alembic (`alembic upgrade head`) s'exécutent automatiquement au démarrage grâce à `RUN_MIGRATIONS_ON_START=true`.
4. Créez le premier administrateur via le Shell Render du service API :
   ```bash
   ADMIN_EMAIL=admin@votre-entreprise.com \
   ADMIN_PASSWORD="UnMotDePasseTresRobuste2026!" \
   ADMIN_NOM="Admin" \
   ADMIN_PRENOM="Doxa" \
   python -m recrutement_api.bootstrap_admin
   ```

---

## 3. Déploiement sur Fly.io + Supabase

- API : `apps/api/fly.toml` (Francfort, une machine, un volume de 1 Go), https://doxa-recrutement-api.fly.dev
- Front : `apps/web/fly.toml` (nginx, relaie `/api`), https://doxa-recrutement-web.fly.dev

> **Une seule machine, un seul worker.** Les confirmations en attente de l'assistant (LangGraph) et le rate limiting vivent en mémoire. N'augmentez ni `WEB_CONCURRENCY` ni le nombre de machines avant d'avoir externalisé ces états. Un redéploiement efface les confirmations en attente.

### 3.1 Base Supabase

1. Créez un projet sur https://supabase.com/dashboard, région **Central EU (Frankfurt)**, PostgreSQL 17.
2. **Désactivez la Data API** : https://supabase.com/dashboard/project/_/integrations/data_api/overview, option **Enable Data API** sur off. Sinon, les tables de `public` (candidats, comptes) peuvent être exposées par l'API REST de Supabase.
3. Dans **Connect**, copiez l'URL **Direct connection** (port 5432) et ajoutez `?sslmode=require`. N'utilisez pas le *transaction pooler* (port 6543), incompatible avec les requêtes préparées de psycopg.

Encodez les caractères spéciaux du mot de passe dans l'URL (`@` devient `%40`).

Le plan gratuit n'inclut **aucune sauvegarde automatique** et limite la base à 500 Mo.

### 3.2 Application Fly

```sh
cd apps/api
fly apps create doxa-recrutement-api
fly volumes create doxa_documents --region fra --size 1
fly secrets import --stage < chemin/vers/secrets-production.env
fly deploy --ha=false
```

Secrets attendus : `DATABASE_URL`, `JWT_SECRET`, `CORS_ORIGINS`, `APP_PUBLIC_BASE_URL`, `LLM_API_KEY`, `LLM_BASE_URL`, la configuration email (`RESEND_*` ou `SMTP_*`), puis `ADMIN_EMAIL` et `ADMIN_PASSWORD` pour le premier démarrage uniquement. Le fichier de secrets ne doit jamais être versionné.

Les migrations s'exécutent au démarrage. Une fois la connexion administrateur vérifiée, retirez son mot de passe des secrets :

```sh
fly secrets unset ADMIN_PASSWORD
```

### 3.3 Front et adresse IP du client

- Le front doit relayer `/api` sur son propre domaine : le cookie de session est `SameSite=strict`.
- `CORS_ORIGINS` et `APP_PUBLIC_BASE_URL` doivent contenir l'URL du front.
- `TRUSTED_PROXY_HOPS=5` correspond à la chaîne front Fly + nginx + API Fly. Ajustez-la si la chaîne change : trop basse, les utilisateurs partagent le même quota ; trop haute, l'IP devient falsifiable.
- **Risque connu :** l'API reste joignable directement, et cette voie permet de falsifier l'IP et de contourner le rate limiting. Correction possible : rendre l'API privée (Flycast).

```sh
cd apps/web
fly apps create doxa-recrutement-web
fly deploy --ha=false
```

Front sur Vercel : dossier racine `apps/web`. `apps/web/vercel.json` relaie `/api` vers l'API Fly et sert la SPA sur toutes les routes.

### 3.4 Retour arrière

```sh
fly releases --image
fly deploy --image <image-précédente>
```

Le retour d'image n'annule pas les migrations. Sauvegardez la base (`pg_dump`) avant tout déploiement contenant une migration.

### Railway

Même image (`apps/api/Dockerfile`), volume sur `/var/data/documents`, `RUN_MIGRATIONS_ON_START=true` et healthcheck `GET /api/health`. Vérifiez `TRUSTED_PROXY_HOPS` selon la chaîne de proxys de la plateforme (idem sur Render).

---

## 4. Validation locale de la stack de production

```bash
cp .env.example .env
# Renseigner JWT_SECRET (>= 32 caractères), POSTGRES_PASSWORD, SMTP_*, LLM_*, CORS_ORIGINS
docker compose -f docker-compose.prod.yml up --build -d
docker compose -f docker-compose.prod.yml exec api python -m recrutement_api.bootstrap_admin \
  --email admin@votre-entreprise.com --password "MotDePasseRobuste2026!"
```

---

## 5. Parcours production vérifiés

- **Connexion & Sécurité** : `/login`, `/forgot-password`, `/reset-password/:token`, changement de mot de passe dans le profil.
- **Administration** (rôles `admin` et `drh`) : panneau **Comptes & Organisation** (création comptes collaborateurs, départements, référentiel compétences, réinitialisation mot de passe, activation/désactivation).
- **Portail Carrières public** : `/carrieres` et `/carrieres/:offreId` (offres ouvertes + dépôt CV PDF auto-indexé dans le RAG + accusé de réception email).
- **Acquisition Recruteur** : ajout manuel de candidature + CV PDF (Cabinet, LinkedIn, Cooptation) avec auto-indexation RAG.
- **Chat IA & Historique** : conversations persistées dans PostgreSQL + rechargement complet depuis la barre latérale.
- **Pilotage & Exports** : panneau **Pilotage & KPI** + exports CSV sécurisés (candidatures & journal d'audit).
