# 360 Requests — v1.0.0

Reusable private-link worksheets in the existing 360 Hub. Frontend: `https://jonj360.github.io/apps/requests/`. Live publishing is tracked by the parent release receipt; this README alone is not deployment proof.

## Access and data

- Owner dashboard reuses `../shared-session.js` and server-verifies the existing 360 identity. Only the configured exact owner UID can run `req_owner`.
- Respondents have no accounts. Links carry a 64-hex random capability in the URL fragment. The database stores only its SHA-256 hash. Possession grants access to that task; it does **not** verify the respondent's identity.
- Requests, source rows, answers, status and submitted snapshots live in the existing Supabase project under `req_tasks`, `req_attachments`, `req_events`. No business rows or real task links belong in this public repository.
- Private attachments use the `request-files` bucket. Database RLS policies validate the task capability from `x-request-token`; source fields cannot be edited through respondent RPCs. Public object URLs are disabled.
- Owner can rotate a link, close or reopen a task, and inspect submission history. Optional expiration is chosen when creating a task. Rotation invalidates the old link; a closed task remains readable but cannot be edited. Links are not recoverable from the database: copy a newly generated link or rotate it.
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

Apply `supabase/requests.sql` once, then `supabase/notifications.sql`; inspect exact catalog ACL/RLS/policies afterward. Explicitly revoke **all** inherited privileges on the new tables, sequences and functions without changing global defaults or unrelated objects. In particular, Supabase public defaults may include TRUNCATE/REFERENCES/TRIGGER/MAINTAIN despite RLS.

The released Requests schema also has two scoped corrective migrations: CAS raises `PT409` rather than serialization error40001 (PostgREST can retry40001), and Storage admission accepts preflight `metadata.contentLength` as well as persisted `metadata.size`. Browser uploads use raw ArrayBuffer, not multipart FormData, so reservation size matches preflight length. Verify actual HTTP uploads and byte-for-byte private downloads, not only isolated SQL tests.
