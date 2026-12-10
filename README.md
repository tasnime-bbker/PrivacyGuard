# PrivacyGuard

**Boîte à outils unifiée de protection des données personnelles, d'audit d'exposition numérique et de sensibilisation anti-fraude** — application bilingue (**FR / EN**, thème clair/sombre) conçue dans le respect du **RGPD** et de la **loi tunisienne n° 2004-63** sur la protection des données personnelles, avec priorité au traitement local.

> **Point d'entrée de l'application :** l'application web active repose sur [`frontend/`](frontend/) (**Next.js 15**) et [`backend/`](backend/) (**FastAPI**). Les autres répertoires (`services/`, `contracts/`, `apps/extension/`, `eval/`, `fixtures/`, `infra/`, `supabase/`, `docs/`) regroupent les contrats de données, l'extension navigateur, les suites d'évaluation, les migrations, les scripts CI et la documentation d'architecture.

---

## Fonctionnalités principales

### 1. Self-Search, Audit d'Exposition & Scoring (`/check`, `/candidates`, `/results`)
- **Découverte multi-sources encadrée** : recherche d'empreinte publique (requêtes Google / Serper + détection de profils via IDCrawl), collecte ciblée sur plateformes sociales après confirmation explicite de l'utilisateur (Facebook, Instagram, LinkedIn via Playwright / Apify), et vérification d'exposition d'e-mail / fuites de mots de passe.
- **Évaluation du risque & Fiche Persona** (dans `/results`) : intégration du pipeline d'analyse (`backend/app/integration` -> `er` -> `persona` -> `risk`, exposé via `backend/app/api_analyse` et `session_risk_pipeline.py`) produisant un score d'exposition (0–99), le graphe de relations et la fiche *« Ce qu'un attaquant peut déduire »* strictement limitée aux constats confirmés par l'utilisateur (*« C'est moi »*).

### 2. Conformité RGPD / Loi 2004-63 & Signalements (`/letters`, `/reports`)
- **Lettres juridiques déterministes (Jinja2)** : génération locale de requêtes (accès art. 15, rectification art. 16, effacement art. 17, opposition art. 21, déréférencement et loi tunisienne n° 2004-63) à partir de modèles figés et de champs bornés (aucune IA générative dans le texte juridique).
- **Suivi des délais (30 jours) & revérification** : gestion des états (`draft`, `ready`, `sent`, `replied`, `resolved`, `escalated`), détection automatique d'échéance dépassée (`overdue`), revérification de l'URL cible (`/recheck`), export `.txt`, ouverture `mailto:` / Gmail Web et envoi SMTP serveur restreint à une liste blanche avec confirmation explicite journalisée.
- **Preuves numériques & Escalade** : calcul d'empreinte **SHA-256** sur chaque constat, validation humaine obligatoire avant soumission (`human_validated`), annuaire d'organismes vérifiés et datés (INPDP, CNIL, ANSI/TunCERT, plateformes), export `.txt` / `mailto:` et chronologie d'escalade.

### 3. Inspecteur de Fraude Multi-Surfaces (`/fraud`, `/tools`)
- **Analyse multi-canaux** : e-mails (texte brut, `.eml`, `.msg` ou captures d'écran lues par OCR), SMS / messages, liens et formulaires web (HTML, URL, capture ou extension Chrome MV3 dans [`apps/extension/`](apps/extension/)).
- **Contrôles techniques & hybrides** : analyse des en-têtes MIME (`From`, `Reply-To`, `SPF`/`DKIM`/`DMARC`), vérification **DNS en direct** (`MX` / `SPF` / `DMARC` via `dnspython`), inspection *zero-click* avec neutralisation automatique des liens (`hxxp://` / `hxxps://`), et scoring hybride combinant heuristiques et LLM local (Ollama) sur texte préalablement masqué (PII). Fonctionne par défaut en mode éphémère (*Do not keep*).
- **Audit de formulaires (RGPD art. 5)** : analyse uniquement la structure HTML, les libellés, les champs cachés suspects et les *dark patterns* — **jamais les valeurs saisies par l'utilisateur**.

### 4. Tuteur Vie Privée, Assistant RAG & Simulateur Phishing (`/tutor`, `/simulation`)
- **Parcours pédagogiques & quiz bilingues (FR / EN)** : leçons structurées autour du Self-Search, des droits RGPD / INPDP, de l'analyse de fraude/formulaires et de la sécurité des systèmes & réseaux.
- **Assistant Q&A ancré (RAG)** : répond uniquement à partir des contenus de cours vérifiés de la plateforme et signale explicitement les questions hors périmètre.
- **Simulateur de phishing (12 scénarios)** : mise en pratique mêlant e-mails/SMS frauduleux et communications légitimes.

### 5. Authentification & Espace Compte (`/account`, `/auth`)
- Connexion via **Supabase Auth** (e-mail / mot de passe, confirmation par lien, réinitialisation, **Google OAuth**) et gestion du profil, des consentements et de l'export de compte, avec mode local de développement configurable (`AUTH_ENABLED=false`).

---

## Pile technique

| Couche | Technologies |
|---|---|
| **Frontend** | Next.js 15, React 19, TypeScript, Tailwind CSS, Lucide Icons, Fluent UI, Supabase SSR |
| **Backend API** | FastAPI (Python 3.11 / 3.13), Pydantic v2, SQLAlchemy Async (`aiosqlite` / `asyncpg`), Jinja2, `dnspython`, BeautifulSoup4 |
| **Collecte & OCR** | Playwright (collecte sociale contrôlée), Tesseract OCR (`INSPECT_TESSERACT`), `extract-msg`, `openpyxl` |
| **IA & Masquage** | Ollama en local (`qwen2.5`, etc.) ; passerelle externe optionnelle compatible OpenAI sur texte masqué (`ADR-0014`) |
| **Auth, Stockage & Infra** | Supabase (Auth + PostgreSQL / Storage), Docker Compose, GitHub Actions (`ruff`, `pytest`, `tsc`, `Semgrep`, `gitleaks`) |

---

## Organisation du dépôt

```text
PrivacyGuard/
├── frontend/             # Application web Next.js 15 (interface utilisateur principale)
├── backend/              # API FastAPI unifiée (c_modules, api_analyse, er/persona/risk, agents, services, tests)
├── docker-compose.yml    # Orchestration locale conteneurisée (frontend + backend)
├── .env.example          # Modèle complet des variables d'environnement (ne jamais committer .env)
│
├── contracts/            # Schémas JSON / OpenAPI / protocoles partagés (ex. raw_capture.v1/v2, finding.v1)
├── services/             # Micro-services modulaires & modules Python vérifiés par la CI (dont safe_inspect)
├── apps/                 # Extension navigateur MV3 (apps/extension/) & espace web historique
├── packages/             # Paquets partagés (ui, api-client)
├── eval/                 # Jeux d'évaluation et métriques IA (fraude, injection, classification)
├── fixtures/             # Données exclusivement synthétiques pour les tests (contrôlées en CI)
├── supabase/             # Schémas SQL, politiques RLS et seed Supabase
├── migrations/           # Scripts de migration SQL / Alembic (a, b, c)
├── infra/                # Scripts CI (check_fixtures_pii.py), Dockerfiles et configuration infra
├── tools/                # Utilitaires de traçabilité (build_traceability.py)
├── docs/                 # Guide d'exécution (platform-run-guide.md), ADR, sécurité, conformité
└── .github/              # Workflows CI (ci.yml, platform.yml), CODEOWNERS et gabarits PR/Issues
```

---

## Démarrage rapide

### 1. Configuration de l'environnement

Copiez `.env.example` vers `.env` à la racine du dépôt et adaptez les valeurs locales (ne jamais committer `.env`) :

```bash
cp .env.example .env
```

Variables utiles en développement local :
- `APP_ENV=local`, `AUTH_ENABLED=false` (ou `true` avec `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`).
- `SCAN_ARCHIVE_MODE=mock`, `EMAIL_CHECK_MODE=mock`, `PUBLIC_SEARCH_MODE=auto` (bascule automatiquement en mock si `SEARCH_API_KEY` est absent).
- `OLLAMA_BASE_URL=http://localhost:11434` et `OLLAMA_MODEL=qwen2.5:7b` pour l'enrichissement IA local.
- `ANALYSE_ENCRYPTION_KEY` et `PERSONA_HMAC_KEY` : clés base64 URL-safe de 32 octets requises pour le chiffrement de la fiche Persona et du scoring (voir `.env.example`).

Pour les configurations avancées (HTTPS local, Supabase Auth / Google OAuth, Facebook Ownership Verification, OCR Tesseract, LLM externe), consultez [`docs/platform-run-guide.md`](docs/platform-run-guide.md).

### 2. Lancement en local (Backend + Frontend)

**Backend (FastAPI — port `8000`) :**
```bash
cd backend
python -m venv .venv
# Windows PowerShell : .venv\Scripts\Activate.ps1
# Linux / macOS      : source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

**Frontend (Next.js — port `3000`) :**
```bash
cd frontend
npm ci
npm run dev
```

Ouvrez ensuite <http://127.0.0.1:3000>.

### 3. Lancement via Docker Compose

```bash
docker compose up --build
```

Docker Compose expose l'application sur <http://127.0.0.1:3000> et isole les volumes locaux (`local-results`, `application-state`).

---

## Vérification, Tests & CI

### Vérifications locales
```bash
# Vérification TypeScript frontend
cd frontend
npx tsc --noEmit

# Tests backend (modules C, analyse, passerelle LLM et plateforme)
cd ../backend
pytest tests/test_member_c_c0_to_c8.py app/api_analyse/tests app/llm_gateway/tests
```

### Intégration continue (GitHub Actions)
- [`.github/workflows/platform.yml`](.github/workflows/platform.yml) : vérifie `backend` (`ruff`, `pytest --cov`, `pip-audit`) et `frontend` (`tsc --noEmit`, `npm audit`).
- [`.github/workflows/ci.yml`](.github/workflows/ci.yml) : exécute `ruff` + `pytest` sur les modules modifiés, analyse statique **Semgrep**, détection de secrets **gitleaks** et validation PII sur `fixtures/` (`infra/ci/check_fixtures_pii.py`).

---

## Règles de confidentialité & sécurité du dépôt

1. **Aucun secret ni artefact personnel versionné** : les fichiers `.env`, clés (`*.key`, `*.pem`), bases SQLite locales (`*.db`), cookies et profils Chrome (`fb_cookies.json`, `ig_cookies.json`, `fb_chrome_profile/`, `ig_chrome_profile/`), ainsi que les résultats de scans (`fb_output/`, `.privacyguard/`) sont exclus via [`.gitignore`](.gitignore).
2. **Données synthétiques uniquement dans `fixtures/`** : contrôlé automatiquement par la CI (`check_fixtures_pii.py`).
3. **Masquage PII avant tout appel LLM** : les textes envoyés vers Ollama ou une API externe optionnelle sont préalablement pseudonymisés.
