# Year-End Close v1.0.0

Shared, authenticated year-end checkbox grid. Public entry is `index.html`; dependency-free runtime is `app.js`. The approved original layout and styles are retained. No company list, workbook marks, private snapshot, password or privileged API key is bundled. The configured Supabase key is the existing Requests public publishable key.

## Backend contract / release gate

All calls use POST `/rest/v1/rpc/yec_api` with `{p_action,p_token,p_data}`. Login/register return `{token,user,expires_at}`. Snapshot/set/set_note return `{source,state}`. `source.years['2026']` contains `columns` and `companies` (top-level `source.companies` is also accepted). State contains `user`, `overrides`, `versions`, `notes`, and newest-first `events`. Row IDs are strings. Set includes row/col/value, expected_version and UUID request_id; note writes use row/value and version key `row:note`. Server must enforce credentials, session expiry, actor identity, allowed cells, immutable N/A cells, request idempotency and atomic compare-and-set; browser code is not authorization. Version conflicts are reported as HTTP 409 or PostgreSQL SQLSTATE `40001` (normalized to conflict handling by the client); 401/403 indicate invalid sessions. Return safe error messages, not SQL internals.

Only the token is stored in app-specific sessionStorage. Records, notes, audit events, password and username are never persisted by this app. Browser password managers are independent browser features. Logout calls the server before clearing the app session and in-memory data; failed logout is visibly retryable, not represented as server revocation. No cross-app session clearing occurs.

Checkboxes remain at confirmed values and disabled while saving. Errors reconcile using snapshot without automatic write retry. Note drafts survive conflicts and refreshes; explicit Save submits a new versioned request. Unconfirmed request IDs remain in memory while outcome is unresolved. Refresh must reconcile before another retry. Polling runs every 30 seconds and on focus, excluding note focus, dirty drafts and pending saves. Times use server event timestamps displayed in America/Chicago. Imported marks explicitly have no historical editor attribution.

## Build and tests

`python year-end/build_from_approved.py` rebuilds shell/rendering from Jon's local approved `Year-End Close Grid.html` read intact with Python; it deliberately discards the embedded SOURCE and all preview persistence/identity code. Runtime source is `runtime.js.part`. Generated render fragment is `render.js.part`; release runtime is `app.js`. The private approved file is an optional local build input, never a deployed file.

From any working directory:

```
uv run --with playwright python "C:/Users/jonj/OneDrive/360/360 Solutions/Clients/360 Solutions LLC/A.I/GitHub/apps/year-end/tests/test_frontend.py"
```

Tests use headless installed Microsoft Edge, localhost HTTP, synthetic company fixtures and intercepted RPC only. They verify initial auth gating/no snapshot before login, invalid login, login/register, confirmed-only pending checkbox UI, search, unfinished/compact controls, CAS conflicts, note draft preservation and save, aborted save reconciliation, focus refresh suppression during note editing, token-only storage, logout purge, expired restored session, mobile bounds and absence of JS errors. `tests/synthetic-mobile.png` is explicitly synthetic evidence, not a live signed-in capture.

No deployment, SQL, Supabase mutation, real account creation, import or live authenticated verification is performed by these scripts. Release owner must separately verify backend enforcement, imported data, real sign-in/save/readback, and hosted assets. Publish only this app's reviewed files; never add the private design folder or snapshot. Strong unique passwords are recommended even though simple credentials are supported by the requested sign-in workflow.
