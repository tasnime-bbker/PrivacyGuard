# Azure Debug Plan

> This plan is the source of truth for generating the
> VS Code debug setup in this workspace.
>
> **Status:** Executing
> **Execution Mode:** Guided
> **Created:** 2026-12-03
> **Last Updated:** 2026-12-03
>
> <!-- Guided Mode (default) - hand-holds the user through review and approval before generating. -->

---

## Prerequisites

| Tool / Extension | Category | Service(s) | Installed | Version |
|------------------|----------|------------|-----------|---------|
| Node.js | Runtime | privacyguard-web | ✅ | v22.16.0 |
| npm | Package manager | privacyguard-web | ✅ | 10.9.2 |
| Python | Runtime | backend | ✅ | Python 3.13.3 |
| pip | Package manager | backend | ✅ | 25.0.1 (backend/.venv) |
| Docker | Container runtime | backend | ❓ | Docker CLI 29.4.0; engine unavailable |
| Docker Compose | Compose provider | backend | ✅ | v5.1.1 |
| Chrome | Browser | privacyguard-web | ✅ | 158.0.8127.88 |
| ms-python.python | VS Code extension | backend | ✅ | ms-python.python-2026.10.0-win32-x64 |
| ms-python.debugpy | VS Code extension | backend | ✅ | ms-python.debugpy-2026.6.0-win32-x64 |

> ⚠️ **Action required:** Start Docker Desktop and confirm `docker info` succeeds before using the existing Compose workflow. The Compose file also references `.env`; only `.env.example` is present, so create a local `.env` if you choose Compose and supply credentials only when external search integrations are needed. Neither file will be modified by this plan.

---

## Debug Configurations

| Generate | Debug Config Name | Service Label | Service Root | Project Type | Runtime | Version | Azure Dependencies |
|----------|--------------------|---------------|--------------|--------------|---------|---------|---------------------|
| [x] | PrivacyGuard API (debug) | PrivacyGuard API | ./backend | container-app | python | 3.13.3 | — |
| [x] | PrivacyGuard Web (debug) | PrivacyGuard Web | ./frontend | frontend-spa | node-ts | 22.16.0 | — |
| [x] | Debug All Services | Debug All Services |  | *Compound Config* |  |  |  |

<details>
<summary>ℹ️ Project Type Descriptions</summary>

| Project Type | Description |
|-------------|-------------|
| container-app | FastAPI application packaged with the backend Dockerfile. |
| frontend-spa | Next.js web application served by its development server. |

</details>

> ℹ️ **Proxy detected:** PrivacyGuard Web rewrites `/api/*` to `http://127.0.0.1:8000` in `frontend/next.config.ts`. Start the API before the web service in the compound configuration.

---

## Orchestrator

| Orchestrator | Container Runtime | Compose Command | Description |
|-------------|-------------------|-----------------|-------------|
| Docker Compose | Docker | `docker compose` | Existing Compose setup builds and runs the backend; the Docker CLI and Compose are installed, but the engine was not reachable during inventory. |

---

## Emulators

| Dependent Service | Emulator | Purpose |
|-------------------|----------|---------|
| — | None detected | No Azure SDK dependencies, Azure services, or database services requiring local emulation were found. External integrations use IDCrawl, Apify, and Google credentials rather than Azure resources. |

---

## Architecture Diagram

The Next.js frontend forwards API requests to the local FastAPI backend; the backend may call external search providers when credentials are configured.

```mermaid
graph LR
    WEB["Next.js frontend<br/>Node.js 22 :3000"] -->|"rewrites /api/*"| API["FastAPI backend<br/>Python 3.13 :8000"]
    API -->|"optional provider credentials"| EXT["IDCrawl / Apify / Google"]
```

---

## API Test Collections

| Generate | Service | Description |
|----------|---------|-------------|
| [x] | PrivacyGuard API | <details><summary>HTTP Endpoints (8)</summary><br>GET /api/health<br>POST /api/identity/verify<br>POST /api/discovery/idcrawl<br>POST /api/candidates/confirm<br>POST /api/search/platforms<br>POST /api/search/dorks<br>GET /api/results/{session_id}<br>DELETE /api/session/{session_id}<br></details> |

---

## Convenience Scripts

No additional convenience scripts are required for this setup. Existing frontend commands (`npm run dev`, `npm run build`, and `npm test`) and backend command (`python -m pytest`) remain unchanged; no backend test directory or database migration strategy was detected.