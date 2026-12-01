# 360 Requests — v1.2.0

## Native Outlook email handoff
The primary **Email request** action opens an unsent native Outlook draft on Jon's configured Windows PC. A separate **Copy recipient link** remains. Only the canonical request UUID goes through `360requests://compose/<uuid>`; no private capability, message text or credentials appear in that URI. A DPAPI-protected local connector retrieves minimal request purpose/instructions and its private link through a narrow read-only capability RPC, then uses shared voice/signature/draft helpers. It does not send. Browser external-app confirmation may appear. Other PCs need their own approved connector; do not promise a generic mailto will preserve the photo signature. Closed/submitted/expired tasks cannot start a new invitation. Normal requests and submitted answers remain cloud-backed when the connector is not running.

Explicit native-connector installation approval and template evidence are retained in the Requests Documents evidence folder. Actual runtime private links, local capability, candidate bodies and draft manifests belong under local AppData, never Git or OneDrive. Keep body wording short, include literal task purpose and fill/attach/submit steps, and preserve the existing Outlook photo signature. Never guess addresses from display names or silently overwrite an edited draft. No automated SEND.

Reusable private-link worksheets in the existing 360 Hub. Frontend: `https://jonj360.github.io/apps/requests/`. Live publishing is tracked by the parent release receipt; this README alone is not deployment proof.

## Access and data

- Owner dashboard reuses `../shared-session.js` and server-verifies the existing 360 identity. Only the configured exact owner UID can run `req_owner`.
- Respondents have no accounts. A private 64-hex capability in the URL fragment opens only that worksheet, not the Hub/dashboard. Legacy random links are stored only as SHA-256 hashes. Owner-retrievable links are HMAC-SHA256 derived from task UUID, current token hash and a separate private server key; no per-task raw token is stored. Possession grants access to that task; it does **not** verify the respondent's identity.
- Requests, source rows, answers, status and submitted snapshots live in the existing Supabase project under `req_tasks`, `req_attachments`, `req_events`. No business rows or real task links belong in this public repository.
- Private attachments use the `request-files` bucket. Database RLS policies validate the task capability from `x-request-token`; source fields cannot be edited through respondent RPCs. Public object URLs are disabled.
- Owner dashboard separates **Active** and **Closed** batches. Each main row shows the private recipient URL and **Copy recipient link**; request details provide the same link. Copy/reopen retrieves the same link and never rotates it. **Move to Closed** retains answers, private files and history and makes the worksheet read-only; **Move to Active** reopens it. Explicit rotation revokes both original and derived links. Optional expiration is chosen at creation. Never rotate a link merely to retrieve/copy it.
- No GP access, journal entries, automatic accounting decisions or email sending exists in this app.

## Recipient workflow

Open task link → fill response columns → autosave → attach evidence → submit. Attachments are PDF/JPEG/PNG/WEBP/TXT/CSV/XLSX/DOCX, at most 10 MiB each, 100 MiB total per request. Files are not virus-scanned by this application. Downloads are attachments, not inline HTML.

Concurrent edits use a version check and HTTP409; conflicts stop further saves rather than overwrite newer work. Copy unsaved responses before reloading after a conflict. Pending uploads must be confirmed or cancelled before submission. Empty abandoned reservations expire after15 minutes; stored but unconfirmed files remain recoverable. Upload recovery flushes draft answers before replacing a worksheet. Original uploads are immutable through respondent policies.

## Notifications

`operations/notifier.py` is a stdlib-only Windows dispatcher. Supabase `req_notifications` exposes only bounded submission summaries to a separate narrowly scoped capability; no answers, attachment paths or owner session are returned. It posts to the configured Telegram topic and records a verified message ID before acknowledging each event.

Local keys are Windows-user DPAPI encrypted under `%LOCALAPPDATA%/hermes/requests-notify/`, never in Git or OneDrive. Configuration points at the public API key, DPAPI file and durable SQLite receipt journal. A script-only Hermes schedule polls every two minutes; no model calls. The workstation and Hermes gateway must be running. Respondents can still save/submit while that machine is offline; queued notifications catch up later.

A timeout or ambiguous delivery deliberately stops automatic resending. Inspect the local journal and Telegram history before reconciliation; do not delete the journal to clear an error. Preserve receipt backups. Never mark an unverified send as successful or repeat an uncertain delivery blindly. Scheduler activation is a separate recorded release step, not implied by the presence of this code.

## Tests

```
npm ci --ignore-scripts
npm test
node --test ../tests/*.test.cjs
```

`npm test`: frontend save/upload tests, isolated PostgreSQL/PGlite authorization tests, and dispatcher unit tests (including real Windows DPAPI roundtrip). These are not substitutes for live Storage/browser checks. Runtime does not need Node, Python or these dev dependencies in the browser.

## Database rollout

Apply `supabase/requests.sql` once, then `supabase/notifications.sql`, then `supabase/share-links.sql`. The share-link migration checks exact known function preimages, preserves existing function ACLs and legacy links, and fully revokes the new internal `req_share_token` helper from public roles. The protected `req_notification_keys` row named `recipient_links` holds a random HMAC key (despite the historical `token_hash` column name); never expose/reset it. It is distinct from the dispatcher row, whose value remains a token hash. Inspect exact catalog ACL/RLS/policies afterward. Explicitly revoke **all** inherited privileges on the new tables, sequences and functions without changing global defaults or unrelated objects. In particular, Supabase public defaults may include TRUNCATE/REFERENCES/TRIGGER/MAINTAIN despite RLS.

The released Requests schema also has two scoped corrective migrations: CAS raises `PT409` rather than serialization error40001 (PostgREST can retry40001), and Storage admission accepts preflight `metadata.contentLength` as well as persisted `metadata.size`. Browser uploads use raw ArrayBuffer, not multipart FormData, so reservation size matches preflight length. Verify actual HTTP uploads and byte-for-byte private downloads, not only isolated SQL tests.
