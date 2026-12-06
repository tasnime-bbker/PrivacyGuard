# Project Plan

**Status**: Integrated
**Created**: 2026-12-03
**Mode**: NEW

---

## 1. Project Overview

**Goal**: Build privacyGuard, a privacy-preserving Next.js and FastAPI application that verifies the signed-in user's identity with the minimum permissions needed for email ownership, discovers candidate accounts through IDCrawl, requires explicit confirmation of the matching profile, runs Google dork searches in parallel, and presents raw outputs for user-controlled download. Repeat searches in the active session are limited to the same social platforms previously confirmed for that user.

**App Type**: SPA + API

**API Login**: Yes

**Mode**: NEW

**Deployment Plan**: No deployment plan found

---

## 2. Backend - FastAPI

| Component | Technology |
|-----------|-----------|
| **Language** | Python |
| **Runtime** | CPython |
| **Framework** | FastAPI |
| **Package Manager** | pip |
| **Test Runner** | pytest |
| **Mocking Library** | unittest.mock |
| **Test Command** | python -m pytest |
| **Orchestration** | docker-compose |

The backend is a multi-agent workflow orchestrated with LangChain and LangGraph for Python: an intake agent validates identity and authorized scope, a discovery agent runs IDCrawl and normalizes candidates, a confirmation agent pauses before scraping, platform agents wrap the existing scraper logic, a parallel dork-search agent runs Google searches, and a results agent preserves raw source output. LangGraph is used for agent state, handoffs, confirmation gates, and parallel execution; LangChain is used for tool definitions and provider integrations. FastAPI remains the HTTP API layer.

The user must verify email ownership and confirm that each candidate belongs to them or is explicitly authorized before search execution. Sign-in uses only the minimum identity and email permissions needed for ownership verification. Session state is held only in memory and deleted when the session ends. For repeat searches within that active session, the platform selector is restricted to the social platforms already confirmed in the current search history; no new platform is available until an explicit new confirmation and scope review occurs. Prior choices are not available across sessions because the approved design uses no datastore.

Scraper API keys and provider credentials must be read only from environment variables. The implementation must add `.env*` entries and related credential artifacts to `.gitignore`, provide a `.env.example` with variable names only, and never store a key or secret in source. Existing scraper files may retain behavior but must have comments removed and be wrapped as platform agents without changing their core execution logic.

---

## 3. Frontend - Web App

| Component | Technology |
|-----------|-----------|
| **Language** | TypeScript |
| **Framework** | Next.js |
| **Package Manager** | npm |
| **Test Runner** | jest |
| **Mocking Library** | jest.mock |
| **Test Command** | npm test |

privacyGuard guides the user through verified identity, personal data entry, candidate confirmation, parallel source search, and raw-output review. The experience uses a distinctive editorial-technical visual system with high-contrast status cues, compact source intelligence, and deliberate confirmation moments. It is adaptive across desktop, tablet, and mobile web sizes, with reflowing panels, horizontally or vertically collapsible navigation, touch-sized actions, and tables that remain readable or switch to compact record layouts. Explicit confirmation remains a blocking step; no scraper runs until the user selects a candidate account. On repeat searches, the interface visibly states the locked platform set and prevents selecting social media sources outside it.

---

## 4. Services Required

| Azure Service | Role in App | Environment Variable | Default Value (Local) | Classification |
|---------------|------------|---------------------|----------------------|----------------|
| No Azure datastore or storage service required | Session-only processing and user-downloadable output | — | — | Essential |

Container-based local orchestration is needed for development, but no Azure persistence service is required by the confirmed requirements.

---

## 5. Prerequisites

Identify the required tools, then inventory them for the Node.js/Next.js frontend and Python/FastAPI backend.

### Run

| Tool | Service(s) | Installed | Version |
|------|------------|-----------|---------|
| Node.js | frontend | ✅ | v22.16.0 |
| npm | frontend | ✅ | 10.9.2 |
| Python | backend | ✅ | Python 3.13.3 |
| pip | backend | ✅ | pip 26.1.2 |

### Debug

| Tool | Service(s) | Installed | Version |
|------|------------|-----------|---------|
| Docker | backend, frontend | ✅ | Docker 29.4.0 |
| Docker Compose | backend, frontend | ✅ | Docker Compose v5.1.1 |
| Edge | frontend | ✅ | Microsoft Edge at C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe |
| ms-python.python | backend | ✅ | ms-python.python-2026.10.0-win32-x64 |
| ms-python.debugpy | backend | ✅ | ms-python.debugpy-2026.6.0-win32-x64 |

The Python service should use a Python 3.11 or newer compatible interpreter and a service-local virtual environment. The detected Python 3.13.3 is a compatible runtime, but project-specific environment creation remains a scaffold step.

---

## 6. Design System & UI

**Component Library**: Fluent UI v9
**Style Direction**: Creative evidence-console direction inspired by forensic archive interfaces: an ivory field-notes canvas with ink-black type, electric cobalt verification marks, vermilion attention states, and a punchy acid-lime verification accent. Use oversized condensed page titles, ruled source ledgers, offset evidence panels, stamped verification marks, strong black frames, mixed editorial and monospaced metadata, and one deliberate high-contrast moment per view. Avoid rounded dashboard cards, repeated KPI grids, default SaaS shells, and generic analytics styling. Adapt asymmetrically across desktop and switch to stacked, poster-like panels on tablet and mobile while keeping confirmation actions visible.
**Typography**: Arial Narrow with Segoe UI and Cascadia Mono

### Color Palette

| Token | Hex | Usage |
|-------|-----|-------|
| `primary` | `#2457FF` | Identity verification, search, and principal confirmation actions |
| `accent`  | `#FF4D2E` | Risk, attention, source-conflict, and retry signals |
| `surface` | `#F1ECDD` | Ivory field-notes canvas and archive evidence panels |
| `text`    | `#17181C` | Decisive headings, account records, and source ledgers |
| `muted`   | `#62645F` | Metadata, timestamps, provenance, and inactive navigation |
| `border`  | `#17181C` | Heavy record rules, frame dividers, and evidence boundaries |

### Pages

| Page | Route | Purpose | Layout |
|------|-------|---------|--------|
| Identity | `/` | Verify email ownership and collect authorized personal identifiers | `responsive(header+nav), main, two-column(profile+summary)→stacked-on-mobile, form, actions, footer` |
| Candidate Review | `/candidates` | Review IDCrawl candidates and explicitly approve only the user's account | `responsive(header+nav), main, list, table→compact-records-on-mobile, actions, footer` |
| Search Results | `/results` | Run parallel searches, control confirmed social media scrapers, and inspect raw output from each source | `responsive(header+nav), main, tabs, card-list, split(scraper-controls|raw-source-summary)→stacked-on-mobile, table→compact-records-on-mobile, action-bar, footer` |

### Sample Content

```
Identity — profile:
| Field | Realistic value | State |
| Name | Jordan Lee | Completed |
| Email | jordan.lee@example.com | Awaiting ownership verification |
| Phone | +1 206 555 0142 | Optional |

Candidate Review — candidate:
| Platform | Profile | Match confidence | Status |
| LinkedIn | linkedin.com/in/jordan-lee-seattle | 92% | Needs confirmation |
| GitHub | github.com/jordanlee-dev | 87% | Needs confirmation |
| Twitter / X | x.com/jordanlee_sea | 81% | Needs confirmation |

Search Results — source:
| Source | Query summary | State | Raw records |
| IDCrawl | jordan.lee@example.com | Complete | 3 candidate accounts |
| LinkedIn scraper | linkedin.com/in/jordan-lee-seattle | Running | Awaiting raw records |
| GitHub scraper | github.com/jordanlee-dev | Complete | 12 public records |
| Twitter / X scraper | x.com/jordanlee_sea | Locked for confirmation | 0 raw records |
| Google Dork | "Jordan Lee" "Seattle" | Complete | 18 raw matches |
| Google Dork | "jordan.lee@example.com" | Complete | 7 raw matches |
```

---

## 7. Project Structure

```
.
├── .azure/
│   ├── project-plan.md
│   └── .preview-temp/
├── .gitignore
├── .env.example
├── frontend/
│   ├── app/
│   │   ├── page.tsx
│   │   ├── candidates/page.tsx
│   │   └── results/page.tsx
│   ├── components/
│   └── package.json
└── backend/
    ├── app/
    │   ├── main.py
    │   ├── agents/
    │   │   ├── intake_agent.py
    │   │   ├── discovery_agent.py
    │   │   ├── confirmation_agent.py
    │   │   ├── idcrawl_agent.py
    │   │   ├── linkedin_agent.py
    │   │   ├── github_agent.py
    │   │   ├── twitter_agent.py
    │   │   ├── google_dork_agent.py
    │   │   └── results_agent.py
    │   └── services/
    ├── tests/
    └── requirements.txt
```

---

## 8. Route Definitions

| # | Method | Path | Description | Request Body | Response Body | Status Codes |
|---|--------|------|-------------|-------------|--------------|-------------|
| 1 | GET | `/api/health` | Health check | — | `{ status, services }` | 200, 503 |
| 2 | POST | `/api/identity/verify` | Begin or complete minimum-permission sign-in and email ownership verification | `{ name, email, phone }` | `{ verification_status, session_id }` | 200, 400, 401 |
| 3 | POST | `/api/discovery/idcrawl` | Discover candidate accounts after identity verification | `{ authorized_scope, repeat_search, allowed_platform_ids }` | `{ candidates, raw_output, locked_platform_ids }` | 200, 400, 401, 403 |
| 4 | POST | `/api/candidates/confirm` | Record explicit candidate selections and re-confirm repeat-search scope | `{ candidate_ids, authorized_scope_confirmed, repeat_search }` | `{ confirmed_urls, confirmed_handles, allowed_platform_ids }` | 200, 400, 403 |
| 5 | POST | `/api/search/platforms` | Run existing platform scrapers only for confirmed candidates and allowed repeat platforms | `{ confirmed_urls, confirmed_handles, allowed_platform_ids }` | `{ source, raw_output }` | 200, 400, 401, 403 |
| 6 | POST | `/api/search/dorks` | Run Google dork searches in parallel | `{ identifiers, query_set }` | `{ results }` | 200, 400, 401, 429 |
| 7 | GET | `/api/results/{session_id}` | Read transient raw session results | — | `{ results, sources }` | 200, 401, 404 |
| 8 | DELETE | `/api/session/{session_id}` | Clear the session and all transient values | — | `{ cleared }` | 200, 401, 404 |

---

## 9. Next Steps

1. Run **azure-project-scaffold** to execute this plan
2. Run **azure-project-integrate** to wire the frontend to live data, smoke-test the backend, and create the migrations
3. Run **azure-debug-plan** → **azure-debug-generate** for Docker emulators and VS Code debugging
4. Run the **azure-deploy** agent when ready; it uses **azure-app-onboard** for architecture, cost estimation, IaC generation, provisioning, and health verification
