# Platform threat model

## Data and trust boundaries

The FastAPI backend associates each authenticated scan with the verified Supabase account. It compares the supplied email against the verified email before a scan begins. Guardian checks action consent and reserves a rate-limit slot before collection. Social accounts are selected by the user. A verified email only establishes control of the submitted email address.

Supabase Auth, credential-free email providers, the existing collection agents, and the browser each have separate trust boundaries. Only the backend uses the service-role key. The database has RLS enabled for the archive tables and access is granted to the backend service role. The archive bucket is private. API routes check owner IDs before serving archives. Administrative summaries require the Supabase admin role and an AAL2 session.

## Abuse cases and controls

| Case | Control |
| --- | --- |
| Read, export, or delete another account’s scan | Compare authenticated owner IDs for session lookup and remote archive operations. Return an ownership-neutral error. Validate downloaded archive hashes. |
| Abuse identity, recovery, verification, or breach lookups | Use verified email, action consent, process-local limits, upstream quota windows, 429 cooldowns, and synthetic tests. For production deployments with multiple processes, enforce a shared rate limit at the ingress. |
| Upload a credential or mutable artifact | Use the current run’s directory, exclude sensitive paths and detectable credential strings, record exclusions, verify bytes against the manifest before and after upload. |
| Read indexed identifiers or job payloads | Encrypt JSON and URLs with AES-GCM keys derived per user. Exact Storage mirrors use private access and provider encryption at rest. |
| Run a previously queued job after ownership changes | Recheck the account and verified email before each attempt. Use an expiring job lease and allow cancellation. |
| Inspect a hostile message or link | Launch a bounded process with a restricted environment. Extract URLs and header claims as data. The inspector never browses URLs or evaluates attachments. |
| Tamper with an audit event | Link audit event hashes. The chain detects edits when the head is known. Administrators who control the whole SQLite file can rewrite the chain, so anchor its head externally when tamper resistance is required. |

## Deployment conditions

- The private bucket stores original bytes to support SHA-256 verification. Per-user application encryption covers database indexes and scheduled job payloads. Supabase Storage server-side encryption protects the exact copies at rest.
- Credentials and their supporting files stay outside archive inputs. Existing scraper progress files can still contain identities. The new audit and operational messages use event names, counts, and error classes.
- Schedule the backend as a single worker with a persistent state disk. The SQLite job recovery and rate limits are local to that deployment.
- Keep the backend on loopback in local mode and use a TLS reverse proxy in production. Configure the correct public `APP_ORIGIN`, Supabase email templates, and HTTPS connection details.
