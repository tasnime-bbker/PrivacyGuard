# Member A progress

## Baseline

- The active stack is `backend/app` and `frontend`. The repository also has service scaffolds and a version 1 RawCapture contract. The existing scanner writes local files under `fb_output/sessions`.
- The tracked-path check found `.env.example`, a secrets reference document, and existing evaluation-result reports. The path-history check found no tracked `fb_output`, login-cookie files, root `.env`, or `.pem`/`.key` files. This was a path check. Secret-content scanning runs in CI.
- Facebook and Instagram use locally authenticated Chrome profiles and cookie files. The archive adapter excludes these artifacts and never walks their directories.

## Implemented

| Area | Implementation |
| --- | --- |
| Storage | The current scan directory stays local. An opted-in authenticated run can also mirror its artifact files to a private Supabase bucket. The adapter validates every uploaded object with SHA-256 and reports exclusions and failures. New runs only. The SQL migration adds RLS, remote retention, and cascading indexes. |
| Member B | `contracts/jsonschema/raw_capture.v2.json`, a synthetic fixture, and `GET /api/results/{session_id}/raw-captures`. Version 1 remains available. |
| Auth and consent | Supabase email-code confirmation, account sign-in, logout, TOTP, password recovery, account roles and age-verification metadata. Owner-scoped session access, rate limits, Guardian and a hash-chained audit log. |
| Account data | Account export ZIP and cloud account deletion. The scan-level button removes the cloud copy and clears the active session. Local result files remain on disk. |
| Scans | Encrypted durable job templates, leasing, retries with exponential backoff, schedules, run history and change detection. Jobs use the existing scraper wrappers. |
| Email and tools | Verified-email checks, breach catalogue with attribution, name variants, removal instructions, a browser password range check and typed offline message inspection. |
| Operations | Docker Compose, platform CI with dependency scanning and coverage, and a threat model. Existing secret scanning remains part of CI. |

## Mocked or pending live verification

- `SCAN_ARCHIVE_MODE=mock` uses an in-memory archive with the same verification and retention paths. `EMAIL_CHECK_MODE=mock` makes no external provider requests. Local auth-off mode preserves the existing workflow for testing. The authentication tests substitute a synthetic verified account.
- Live SQL migrations, private-bucket permissions, email delivery, TOTP, real provider quotas, and a complete scheduled cloud scan need valid Supabase configuration and a test account. Enable them only after completing the setup in the run guide.
- Message inspection reports supplied SPF, DKIM, and DMARC claims and checks local domain reputation and lookalike indicators. Independent reputation feeds and mail-server verification require an external service or trustworthy receiving-mail metadata. Local screenshot OCR requires Tesseract. `.msg` and OCR have not been tested against sample files on this host.
- The existing scraper logs and browser configuration were kept intact. Artifact exclusions are available from `GET /api/results/{session_id}/archive`. Durable jobs and the audit chain use SQLite on a persistent state disk. Supabase password recovery uses verified email codes. A lost authenticator requires administrator-assisted recovery.
- Docker Compose configuration was checked. Docker Desktop’s Linux engine was stopped, so the containers still need a live smoke test. No real scraping, uploads, or account deletion were performed to test these changes.

## How to test

1. Run `python -m pytest -q tests --cov=app.services.scan_archive --cov=app.services.scan_jobs --cov=app.services.email_checks --cov-fail-under=70` from `backend` after installing `requirements.txt` and `pytest-cov`.
2. Run `npx tsc --noEmit` from `frontend`.
3. Start both apps using the run guide. Open `/check`, `/account`, and `/tools`. Use synthetic text and keep live provider flags disabled for smoke tests.

## Verified locally

- 101 backend and contract tests passed. Combined coverage for the archive, job queue, and email checks was 79.28%.
- Frontend TypeScript, Ruff, and `docker compose config` passed. The frontend lockfile audit found zero vulnerabilities after the PostCSS override. Next.js remains on the existing 15.x release.
- The running Next.js and FastAPI apps served `/check`, `/account`, and `/tools` on loopback. A synthetic message went through the proxy and isolated inspector successfully.
