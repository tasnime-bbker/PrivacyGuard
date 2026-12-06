# Integration Hand-off

## Backend
- Folder: `backend/`
- Run: `backend/.venv/Scripts/python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000`
- Build: `backend/.venv/Scripts/python.exe -m compileall -q app`
- Health: `GET /api/health`
- Session: in-memory only; delete on session end
- No seed data and no database migration

## Frontend
- Folder: `frontend/`
- Build: `npm run build`
- Dev: `npm run dev`
- API seam: `frontend/src/api/index.ts`
- Swap mockClient to the live client in that file only
- Mock files to delete after wiring: `frontend/src/api/mockClient.ts`, `frontend/src/api/previewState.ts`, `frontend/src/mocks/data.ts`; remove the dev-only preview switcher import/controls
- Preserve `frontend/src/api/types.ts` and `frontend/src/api/index.ts`

## API routes
- `GET /api/health`
- `POST /api/identity/verify`
- `POST /api/discovery/idcrawl`
- `POST /api/candidates/confirm`
- `POST /api/search/platforms`
- `POST /api/search/dorks`
- `GET /api/results/{session_id}`
- `DELETE /api/session/{session_id}`

## Database
- None. Session-only state only.
- Explicitly create no seed data and no migrations.

## Shared types
- Frontend types: `frontend/src/api/types.ts`
- Backend Pydantic models: `backend/app/main.py`

## Services
- Essential: FastAPI, in-memory session store, IDCrawl agent, platform agents, Google dork agent.
- Enhancement: no external Azure persistence or storage service.

## Credentials
- Read provider credentials only from environment variables.
- Keep `fb_cookies.json`, browser profiles, `.env`, and raw output directories ignored.

## Integration results (2026-12-03)

- Database: not applicable. The approved architecture uses only the in-memory session store; no SQL/PostgreSQL database, migrations, or seed data were added.
- Backend: `backend/.venv/Scripts/python.exe -m compileall -q app` passed and the documented Uvicorn command started successfully. All eight routes were probed; expected `200`, `403`, and `404` responses were returned without `500` errors.
- Frontend: `frontend/src/api/index.ts` now selects the typed live client. The Next.js `/api/*` rewrite targets `http://127.0.0.1:8000`; mock client/data and preview-state controls were removed. `npm --prefix frontend run build` passed, with no mock/preview references or `any` in `frontend/src`.
- End-to-end: the browser submitted `POST /api/identity/verify` through `http://localhost:3000/api/identity/verify`; it returned `200` and rendered the backend's `ownership_required` status. The browser also submitted consented discovery and rendered its live empty result.
- Scaffold limitations: identity ownership verification is not implemented (`ownership_required` is the current response). IDCrawl discovery, platform searches, and dork searches are still empty/stub backend implementations; no external scraping or search was run.
