# PrivacyGuard AI

Plateforme de protection de la vie privée, d'hygiène numérique et de lutte contre l'ingénierie sociale, développée avec **Next.js** (frontend), **FastAPI** (backend & pipeline IA), **Supabase** (Auth, PostgreSQL, pgvector, RLS, Storage) et une **extension navigateur Manifest V3**.

---

## Architecture technologique

```
privacyguard-ai/
├── apps/
│   ├── web/                  # Frontend Next.js 15 (App Router, TS, Tailwind, i18n FR/EN/AR RTL, Supabase SSR)
│   └── extension/            # Extension navigateur Manifest V3 (TypeScript, structure-only DOM analysis)
├── services/
│   └── api/                  # Backend FastAPI (Auth/Supabase, Guardian, Audit, M1-M5 routers, SSE/jobs)
├── packages/
│   ├── masking/              # Moteur de masquage réversible PII (FR/EN/AR, formats tunisiens +216/CIN)
│   ├── llm_gateway/          # Passerelle LLM unique (Ollama local par défaut, cloud opt-in masqué, anti-injection)
│   ├── er/                   # Entity Resolution probabiliste (vecteur de features, seuils 0.85/0.50, sans reco faciale)
│   ├── persona/              # Graphe Persona & attributs exposés (filtrage catégories spéciales)
│   ├── risk/                 # Calculateur de score de risque 0-100 explicable + plan d'action priorisé
│   ├── safe_inspect/         # Analyse déterministe sûre (URLs, redirections isolées, SPF/DKIM/DMARC, homoglyphes)
│   └── simulation_engine/    # Moteur de scénarios de phishing fictifs (marques fictives, marqueur de simulation)
├── supabase/
│   ├── config.toml           # Configuration locale Supabase CLI
│   ├── migrations/           # Migrations SQL (tables, pgvector, index, fonctions, RLS)
│   └── seed.sql              # Données de démonstration & catalogue tuteur/procédures
├── contracts/
│   └── jsonschema/           # Contrats JSON Schema figés (RawCapture, Finding, FraudVerdict, SimulationScenario)
├── fixtures/                 # Générateur de personas synthétiques et échantillons .eml/HTML
├── eval/                     # Suite d'évaluation (masquage, ER, injection de prompt, phishing)
├── docs/                     # ADR, DPIA, registre de traitements, protocoles éthiques & traçabilité
└── docker-compose.yml        # Stack locale complète (Next.js, FastAPI, Postgres/pgvector, MailHog, Ollama)
```

---

## Prérequis

- **Node.js** >= 20 & **npm** >= 10
- **Python** >= 3.11
- **Supabase** (projet cloud Supabase ou `supabase start` en local) — *un mode local SQLite + JWT dev intégré permet aussi de lancer et tester toute la plateforme immédiatement sans configuration externe.*
- **Docker** (optionnel, pour la stack complète via `docker compose up`)

---

## Démarrage rapide (développement local)

### 1. Variables d'environnement

```bash
cp .env.example .env
```

Renseignez vos clés Supabase dans `.env` (`SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`) si vous utilisez un projet Supabase distant/local. Sans `DATABASE_URL`, FastAPI démarre automatiquement sur une base locale SQLite avec données synthétiques de démonstration.

### 2. Backend FastAPI

```bash
cd services/api
python -m venv .venv
# Windows: .venv\Scripts\activate | Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Documentation OpenAPI disponible sur `http://localhost:8000/docs`.

### 3. Frontend Next.js

```bash
cd apps/web
npm install
npm run dev
```

Application accessible sur `http://localhost:3000`.

### 4. Base de données Supabase

Appliquez les migrations dans l'ordre via Supabase CLI (`supabase db push`) ou le SQL Editor de votre dashboard Supabase :
1. `supabase/migrations/202611290001_core_trust.sql`
2. `supabase/migrations/202611290002_modules_schema.sql`
3. `supabase/migrations/202611290003_rls_policies.sql`
4. `supabase/seed.sql`

### 5. Tests et évaluation

```bash
# Tests backend (pytest + marqueurs d'exigences FR-*/NFR-*)
cd services/api
pytest -v

# Évaluation IA (masquage, ER, anti-injection, fraude)
python -m eval.run_eval
```

---

## Garanties de confidentialité & sécurité (Principes P1–P8)

- **Self-Search Only (P1)** : le `Guardian` bloque 100% des recherches sur tout identifiant non vérifié (OTP/bio-code/OAuth).
- **Confidentialité LLM** : aucun texte brut non masqué n'est envoyé à un LLM ; passage obligatoire par `llm_gateway` (Ollama local par défaut, cloud uniquement sur consentement explicite).
- **Form Analyzer & Extension** : aucune valeur saisie dans un formulaire n'est collectée, transmise ou journalisée (`FR-F10`).
- **Simulation éthique** : consentement dédié, majorité vérifiée (`FR-P16`), marques strictement fictives, page d'atterrissage à collecte nulle, suppression instantanée (`FR-P14`).
- **Audit infalsifiable** : journal chaîné par empreintes SHA-256 sans aucune donnée personnelle (`NFR-05`).
