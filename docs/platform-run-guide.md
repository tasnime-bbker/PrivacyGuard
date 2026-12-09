# Platform run guide

## Local

Use Python 3.13 and Node 22. Copy `.env.example` to `.env` when setting up a fresh checkout. Keep `APP_ENV=local`, `AUTH_ENABLED=false`, `GUARDIAN_ENABLED=false`, `SCAN_ARCHIVE_MODE=mock`, `EMAIL_CHECK_MODE=mock`, and `PUBLIC_SEARCH_MODE=mock` for local smoke tests. The default `PUBLIC_SEARCH_MODE=auto` uses the explicit mock when the search key is absent.

Start the app with `docker compose up --build` and open <http://127.0.0.1:3000>. Local result files and application state use named volumes. Docker Compose publishes only the web port on localhost. In a source checkout the commands are also available separately.

```powershell
cd backend
python -m pip install -r requirements.txt pytest-cov
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

```powershell
cd frontend
npm ci
npm run dev
```

### Optional local HTTPS

Set `APP_HTTPS_ORIGIN=https://localhost:3000` in the root `.env` with `APP_ENV=local` and restart FastAPI. The `CORS_ORIGINS` list supports explicit HTTP and HTTPS origins, including both localhost schemes on port 3000 by default. If you already customize that list, add `https://localhost:3000` for direct browser requests to FastAPI. To use `http://localhost:3000` as the HTTP address, set `APP_ORIGIN` to that URL and use the same origin in `FACEBOOK_REDIRECT_URI`.

Run `npm run dev:https` from `frontend` and open <https://localhost:3000>. Next.js creates a local development certificate on first use and may prompt to trust it. Next.js proxies `/api` requests to the HTTP backend configured by `API_BASE_URL`, which defaults to `http://127.0.0.1:8000`. Both dev commands use port 3000 by default. Stop the frontend before switching commands. Run `npm run dev` and open <http://127.0.0.1:3000> for the default HTTP setup.

Add `https://localhost:3000/auth/facebook/callback` under **Valid OAuth Redirect URIs** in Meta. `FACEBOOK_REDIRECT_URI` remains the callback for `APP_ORIGIN`. The HTTPS callback uses the origin in `APP_HTTPS_ORIGIN` with the same path. For hosted Supabase sign-in on HTTPS, add `https://localhost:3000/api/auth/google/callback` and `https://localhost:3000/api/auth/email/callback` to **Authentication → URL Configuration → Redirect URLs** for the flows you use.

For routine use, build and serve the frontend in production mode. A separate build directory lets both modes keep their compiled files independently.

```powershell
cd frontend
$env:NEXT_DIST_DIR = '.next-production'
npm run build
npm start
```

The browser collection workflow uses the existing locally signed-in Chrome sessions and host tools. Run that workflow from the source checkout on the host. The container build keeps host browser profiles and cookie files out of the image. Set `INSPECT_TESSERACT` to the installed executable for host screenshot OCR.

## Supabase test deployment

1. Apply `migrations/a/001_scan_archive.sql` to a test project. Set `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and the backend-only `SUPABASE_SERVICE_ROLE_KEY`. The migration creates the private `scan-artifacts` bucket. Keep that name unless the migration policy is also updated.
2. Generate a URL-safe base64 key for `SCAN_ENCRYPTION_KEY` with `python -c "import secrets; print(secrets.token_urlsafe(32) + '=')"`. Keep the key stable and out of source control.
3. Enable `AUTH_ENABLED` and `GUARDIAN_ENABLED`. Configure the correct `APP_ORIGIN`. Set `APP_ENV=production` behind an HTTPS reverse proxy. Age-verification and administrator flags are app metadata set by the trusted Supabase administrator.
4. Set `SCAN_ARCHIVE_MODE=supabase`. Only new scans with cloud consent are mirrored. Check `/api/results/{session_id}/archive` for verification and exclusions. Set `SCAN_RETENTION_DAYS` to the retention period, with 30 days as the default.
5. For durable scheduled scans, set `JOBS_ENABLED=true` and mount `PRIVACYGUARD_STATE_DIR` on a durable disk. Use one backend worker. Running jobs check that their owner still controls the verified email. Available data and usage history can be viewed under **Account**.
6. Set `EMAIL_CHECK_MODE=live` only when ready to test verified-email lookups. XposedOrNot receives the verified email after consent. Gravatar receives its SHA-256 digest. The public breach catalogue includes Have I Been Pwned attribution.

## Email signup

Enable **Confirm email** in Supabase. In **Authentication → Email Templates → Confirm signup**, use the standard confirmation link with `{{ .ConfirmationURL }}`. [Supabase email templates](https://supabase.com/docs/guides/auth/auth-email-templates)

Add `http://127.0.0.1:3000/api/auth/email/callback` in **Authentication → URL Configuration → Redirect URLs**. For a deployed app, use its `APP_ORIGIN` followed by `/api/auth/email/callback`.

The **Reset password** email template uses `{{ .Token }}` for the password recovery code.

## Google sign-in

1. Create a **Web application** OAuth client in Google Auth Platform. Add the app origin, such as `http://127.0.0.1:3000`, under **Authorized JavaScript origins** and `https://<project-ref>.supabase.co/auth/v1/callback` under **Authorized redirect URIs**. [Google provider setup](https://supabase.com/docs/guides/auth/social-login/auth-google)
2. Enable **Google** in Supabase under **Authentication → Sign In / Providers**, then save the Google client ID and client secret there.
3. In Supabase, add `http://127.0.0.1:3000/api/auth/google/callback` under **Authentication → URL Configuration → Redirect URLs** for the local app. For a deployed app, use its `APP_ORIGIN` followed by `/api/auth/google/callback`.

With `AUTH_ENABLED=true`, the Account page shows **Sign in with Google** when the Google provider is enabled.

## Facebook ownership verification

Create a Meta test app with Facebook Login and assign roles to the test accounts. Register the exact callback in **Valid OAuth Redirect URIs**. For local testing, use a loopback origin accepted by your Meta app. Use HTTPS for a deployed app.

Set `FACEBOOK_APP_ID`, `FACEBOOK_APP_SECRET`, and `FACEBOOK_REDIRECT_URI` in the root `.env`. The callback URL is `APP_ORIGIN` followed by `/auth/facebook/callback`. Use that same origin when opening PrivacyGuard in the browser.

Add the independently confirmed profile URL and app-scoped account ID for each test profile. You can read the test account's app-scoped ID from `/me` in Facebook's Graph API Explorer with the same app selected.

```dotenv
FACEBOOK_PROFILE_BINDINGS={"https://www.facebook.com/your.test.profile":"YOUR_APP_SCOPED_NUMERIC_ID"}
```

Restart the backend after changing `.env` so it loads the new Facebook settings.

Sign in with a verified PrivacyGuard account before selecting a Facebook candidate. Verification requires the ID binding, a matching normalized name, and a matching non-default profile photo. The local preview offers separate checkboxes for skipping Facebook verification and testing a different email. The backend accepts those options only on localhost with `APP_ENV=local`. Scheduled scans require the account's verified email and any required Facebook verification.

## Integration

For Member B, use `GET /api/results/{session_id}/raw-captures` with the owner’s authenticated session. Each item conforms to `contracts/jsonschema/raw_capture.v2.json`. Use `fixtures/raw_capture_v2_example.json` for a synthetic example.

The JSON download continues to use the existing session format. The private bucket holds exact verified file copies in the same relative folders. Database indexes and job payloads have per-user AES-GCM encryption. Deletion and retention remove cloud data, and the local results remain on disk.
