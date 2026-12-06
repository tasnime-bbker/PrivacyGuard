# PrivacyGuard

**Boîte à outils de protection des données personnelles** — projet universitaire, 3 étudiants, 16 semaines.

> L’application de revue personnelle utilise `backend/` et `frontend/`. Le dépôt contient aussi les modules de recherche et les services en cours de développement.

## But du projet

PrivacyGuard aide une personne à **découvrir, comprendre et réduire** son exposition de
données personnelles, puis à **se sensibiliser** aux bonnes pratiques, le tout dans le
respect du **RGPD** et avec un traitement **local** (LLM Ollama en local, pas d'envoi de
données personnelles à un service tiers).

Pile technique : **FastAPI** (Python 3.11), **Next.js**, **Supabase** (PostgreSQL + pgvector),
**Ollama** (LLM local), **Celery + Redis**, **Presidio + spaCy**.

## Qui possède quoi

| Membre | Rôle | Périmètre principal |
|--------|------|---------------------|
| **A** | Plateforme, confiance et collecte | `services/{api,collector,connectors,safe_inspect,remediation}`, `services/guardian` (avec B), `infra/`, `tools/trace`, `migrations/a`, `docs/security`, `docs/traceability`, `.github/` |
| **B** (moi) | IA, pipeline de confidentialité et évaluation | `services/analysis`, `backend/app/{er,persona,risk,simulation_engine}`, `eval/`, `fixtures/`, `migrations/b`, `docs/evaluation` |
| **C** | Produit, sensibilisation et conformité | `apps/`, `services/{letters,reports,form_analyzer,tutor,simulation_delivery}`, `packages/{ui,api-client}`, `migrations/c`, `docs/{ethics,dpia,legal,register}` |

**Chemins partagés (double revue A + B) :** `services/guardian/` (contrôleur de politique),
`backend/app/masking/`, `backend/app/llm_gateway/`. **Contrats (triple revue A + B + C) :** `contracts/`.
L'autorité par chemin est définie dans [`.github/CODEOWNERS`](.github/CODEOWNERS) et chaque
dossier porte un `README.md` d'une ligne précisant son but et son propriétaire.

## Platform application

See the [run guide](docs/platform-run-guide.md) for the existing self-check, new account controls, Supabase setup, and the RawCapture v2 integration. See [PROGRESS.md](PROGRESS.md) for verification status and the [platform threat model](docs/security/platform-threat-model.md) for deployment assumptions.

## Future work

Add OAuth account connections to verify ownership of social profiles. The current account flow verifies control of the submitted email address and relies on the user’s confirmation when selecting social profiles.

## Démarrage en une commande

Prérequis : Docker + Docker Compose.

```bash
cp .env.example .env   # puis renseignez les valeurs locales (ne jamais committer .env)
docker compose -f infra/docker-compose.yml up -d
```

Cette commande démarre l'infrastructure locale : **PostgreSQL + pgvector**, **Redis** et
**Ollama**. Les services applicatifs (`api`, `web`, …) restent commentés dans le
`docker-compose.yml` tant que leurs `Dockerfile` n'existent pas (étape ultérieure).

Vérifier/linter un service Python localement :

```bash
cd services/api
pip install -r requirements-dev.txt
ruff check .
pytest
```

## Conventions de branches et de commits

**Trunk-based** : `main` est **toujours publiable**. Branches **courtes** (< 3 jours),
**fusion en squash**. Les fonctionnalités incomplètes passent derrière un **drapeau de
fonctionnalité** (feature flag), **jamais** sur une branche longue.

**Noms de branches** `type/<ID>-<slug>` — l'**identifiant d'exigence est obligatoire pour
`feat` et `fix`** :

```
feat/FR-S13-collecteur-poli
fix/FR-S04-contournement
docs/ADR-007-choix-llm
chore/ci-semgrep
```

Types : `feat`, `fix`, `docs`, `chore`, `refactor`, `test`, `ci`.

**Commits : Conventional Commits** + un pied de page `Refs: FR-S13`.

```
feat(guardian): collecteur poli respectant robots.txt

Ajoute la signature du collecteur et son garde-fou de rate-limit.

Refs: FR-S13
```

## Flux de travail

1. Une **issue** par unité de travail (voir les modèles : Requirement, Bug, Spike, ADR,
   Risk, Contract change, Eval task, Doc task). Chaque issue porte : **propriétaire**,
   **priorité M/S/C** (MoSCoW), **module**, **estimation** et **critères d'acceptation**.
2. Branche courte → PR en **squash** → revue par le·s propriétaire·s du chemin
   (`CODEOWNERS`). Les chemins sensibles exigent **deux approbations**.
3. La CI doit être **verte** (ruff, pytest + seuil de couverture, Semgrep, gitleaks,
   dependency review) avant fusion.
4. Décisions d'architecture → un **ADR** dans [`docs/adr/`](docs/adr/) (gabarit
   [`0001-template.md`](docs/adr/0001-template.md)).
5. **Journal** : une entrée courte par semaine et par membre dans
   [`docs/journal/`](docs/journal/).

## Règles de sécurité **non négociables**

1. **Aucun secret dans le dépôt.** Activez dans les réglages GitHub le *Secret scanning* et
   la *Push protection* (voir [`docs/security/`](docs/security/)). La CI exécute **gitleaks**
   et **Semgrep** à chaque push/PR.
2. **La table de correspondance du masquage et les captures brutes ne sont jamais stockées
   en clair ni versionnées.** Elles vivent en mémoire / dans un stockage chiffré hors dépôt
   (patterns ignorés dans [`.gitignore`](.gitignore)).
3. **`fixtures/` ne contient que des données synthétiques.** Une vérification CI
   ([`infra/ci/check_fixtures_pii.py`](infra/ci/check_fixtures_pii.py)) **échoue** si un
   fichier de fixtures contient un e-mail ou un téléphone **réel** hors domaines d'exemple.
4. **Les journaux (logs) ne contiennent jamais de données personnelles.** Masquer/pseudonymiser
   avant journalisation ; en cas de doute, ne pas journaliser la valeur.

## Arborescence

```
privacyguard-ai/
├─ .github/        workflows, modèles d'issues/PR, CODEOWNERS, dependabot
├─ contracts/      openapi, jsonschema, protocols  (partagé — 2 approbations)
├─ apps/           web (Next.js), extension (MV3)                         (C)
├─ services/       12 services à plat :
│                  api·collector·connectors·safe_inspect·remediation (A), guardian (A·B),
│                  analysis (B), letters·reports·form_analyzer·tutor·simulation_delivery (C)
├─ backend/app/    contracts_models·masking·llm_gateway·er·persona·risk·simulation_engine (B ; masking·llm_gateway A·B)
├─ packages/       ui·api-client (C)
├─ migrations/     a (A), b (B), c (C)  — Alembic
├─ eval/           datasets, metrics, reports                            (B)
├─ fixtures/       personas/pages/.eml synthétiques                      (B)
├─ infra/          docker-compose, vault, ci                             (A)
├─ tools/trace/    scripts de traçabilité                                (A)
└─ docs/           spec, adr, architecture, journal (tous) ; ethics, dpia,
                   legal, register (C) ; evaluation (B) ; security (A) ;
                   evidence/FR-xxx, traceability
```

## Intégration continue

Workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) — déclenché sur `push`
vers `main` et sur chaque `pull_request` :

- **ruff** (lint) + **pytest** avec seuil de couverture — uniquement sur les **projets Python
  dont les fichiers changent** (matrice dynamique via `dorny/paths-filter`, pour économiser
  le quota gratuit de minutes) ;
- **Semgrep** (SAST) ;
- **gitleaks** (secrets) ;
- **fixtures-pii** (garde-fou données réelles dans `fixtures/`).

> Pas de `dependency-review` : il exige GitHub Advanced Security (payant sur dépôt privé).

Conçu pour **passer au vert sur un dépôt vide** (le seuil de couverture est provisoirement
à 0 % — à relever dès que du code réel existe).
