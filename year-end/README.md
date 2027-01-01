# Year-End Close v1.2.0

## Private digital financial review

**Review financials** opens authenticated, server-retained annual income statements and balance sheets for the 2026 roster. This new confidential feature accepts only the existing JONJ account; ordinary checklist self-registration does not grant financial access. Existing checklist authorization is unchanged. Company/segment scope, source capture date, annual cutoff and preliminary disclosures appear above each source version. Source documents never enter the public bundle or browser storage.

Balance-sheet account rows can be explicitly reviewed or reopened. The **entire row** is green only when every validated backing account is reviewed. Paid-in-capital requires explicit linkage to completed task G plus reviewed-value owner-allocation evidence; an old green task alone never seeds review. Current linked reviews invalidate when that task reopens or its version changes. Income statements are read-only. Derived lines without a complete validated backing-account scope cannot be marked reviewed.

Each operator-published source is immutable. Only exact company/year/full account scope and account identity with the same balance may carry review to the next version. Changed, new, split, removed/re-added accounts require rereview; historical source/review provenance stays available. Imports and exact retries are idempotent. A company-scope CAS revision prevents stale-session writes. Task-linked evidence also carries the task version observed before review; a done→reopen→done cycle rejects stale evidence instead of relabeling it with the newer task version. Financial authorization denial purges financial memory/DOM and invalidates in-flight generations. Owner-feature denial preserves ordinary checklist access; expired-session denial additionally purges the expired app session. Audit events and receipts are private and immutable. Review/export never changes **Financials Complete**, task statuses, CPA delivery or GP/BC data.

Apply `supabase/yearend-financial-review.sql` as an additive migration. Only `yec_financial_api(text,text,jsonb)` is browser-executable; its opaque-session owner check is server-side. Five new tables have RLS and no direct public/anon/authenticated/service-role privileges. The operator-only publisher is not browser callable. Existing functions, policies and grants are not replaced.

`financial_source.py --manifest <private manifest> --output <private output>` reads the delivered source-map handoff, validates exact manifest/source fingerprints and company/segment identity, and writes only outside this public repository. Publishing/import/readback evidence stays private. No automatic source editing, workbook editing, task completion or generic historical-green conversion occurs.

Tests: `python tests/test_financial_source.py`, `node tests/test_financial_backend.cjs` (isolated PostgreSQL/PGlite; optional native harness via `YEC_PG_NATIVE=1`), `python tests/test_financial_ui.py` (explicitly synthetic intercepted browser transport; optional hosted `YEC_TEST_URL`). Native isolated PostgreSQL exercises actual independent-session lock waits for review/CAS, source-publication/review and task-reopen races. Existing regression suites remain mandatory.


## Completion indicators

A compact percentage and progress bar sit above every dynamic task heading, with overall completion centered at the top. All indicators use **all companies in 2026**, unaffected by search or Unfinished only. Completion is confirmed `done / applicable task cells`; `na` is excluded, and orange/in-progress and blank each earn zero credit. Overall is weighted by applicable cells, not an average of column percentages. Hover/accessibility text provides exact counts. Whole percentages round down, so 100% requires every applicable cell to be done; native bars retain the exact count ratio. All-N/A or empty scopes display N/A with no bar.

Indicators recompute through the existing render on confirmed saves, recovery, refresh, remote focus/poll snapshots and reload; pending saves retain confirmed values. No auth, transport, backend, persistence, year eligibility or data-writing behavior changes. The existing app supports 2026 only; no year switch is introduced. Maintained sources: `render.js.part`, `completion.css`, and shell builder. Tests: `node tests/test_completion.cjs` plus `python tests/test_completion_ui.py` (24 companies, 12 columns, desktop/390/320, intercepted synthetic RPC; optional `YEC_TEST_URL` for hosted assets). Evidence is outside the public repository in `OneDrive/Hermes/Documents/Year End Close Design/Progress Indicators Release/`.


Activity and notes are closed by default, leaving the checklist full-width. Use **Show activity & notes** or click a company to open the existing panel. Close with × or Escape; keyboard focus returns to the toggle. Closing preserves saved notes, history and unsaved drafts. Reload starts closed; no additional browser storage or backend changes. Run `tests/test_collapsed_details.py` for synthetic desktop/phone keyboard, ARIA, data-preservation and 12-column coverage.

## Status legend

- `open`: blank box — not worked on.
- `in_progress`: orange box with a white check — in process, including prepared but unapproved schedules.
- `done`: green box with a white check — done.
- `na`: immutable N/A from the source.

Click or press Space to cycle blank → orange → green → blank. Only green contributes to Done counts; orange remains in Unfinished only. State changes use the existing authenticated CAS/receipt API and shared history. Apply `supabase/yearend-three-state.sql` before publishing this frontend; it narrowly extends the existing function validation/audit labels without changing grants or existing business state.

Shared, authenticated year-end checkbox grid. Public entry is `index.html`; dependency-free runtime is `app.js`. The approved original layout and styles are retained. No company list, workbook marks, private snapshot, password or privileged API key is bundled. The configured Supabase key is the existing Requests public publishable key.

## Backend contract / release gate

All calls use POST `/rest/v1/rpc/yec_api` with `{p_action,p_token,p_data}`. Login/register return `{token,user,expires_at}`. Snapshot/set/set_note return `{source,state}`. `source.years['2026']` contains `columns` and `companies` (top-level `source.companies` is also accepted). State contains `user`, `overrides`, `versions`, `notes`, and newest-first `events`. Row IDs are strings. Set includes row/col/value, expected_version and UUID request_id; note writes use row/value and version key `row:note`. Server must enforce credentials, session expiry, actor identity, allowed cells, immutable N/A cells, request idempotency and atomic compare-and-set; browser code is not authorization. Version conflicts are reported as HTTP 409 or PostgreSQL SQLSTATE `40001` (normalized to conflict handling by the client); 401/403 indicate invalid sessions. Return safe error messages, not SQL internals.

Sign-in is remembered in app-specific localStorage across tabs and browser restarts, subject to the unchanged seven-day server expiry. Existing tab-only tokens migrate automatically; blocked durable storage falls back to sessionStorage. Only the opaque token is stored: records, notes, audit events, password and username are not persisted. Browser password managers are independent features. Use only a trusted browser/profile; anyone using that profile can reuse its remembered sign-in. Logout revokes the server session before clearing both app token stores and in-memory data, and clears other open Year-End tabs via storage events; failed logout remains visibly retryable. No cross-app session clearing occurs. Expired/rejected sessions are purged; transient restore/network failures retain the token for retry, while checklist content stays locked until a valid snapshot arrives. Clearing browser site data or using a private window requires signing in again.

Checkboxes remain at confirmed values and disabled while saving. Errors reconcile using snapshot without automatic write retry. Note drafts survive conflicts and refreshes; explicit Save submits a new versioned request. Unconfirmed request IDs remain in memory while outcome is unresolved. Refresh must reconcile before another retry. Polling runs every 30 seconds and on focus, excluding note focus, dirty drafts and pending saves. Times use server event timestamps displayed in America/Chicago. Imported marks explicitly have no historical editor attribution.

## Build and tests

`python year-end/build_from_approved.py` rebuilds shell/rendering from Jon's local approved `Year-End Close Grid.html` read intact with Python; it deliberately discards the embedded SOURCE and all preview persistence/identity code. Runtime source is `runtime.js.part`. Maintained render source is `render.js.part`; release runtime is `app.js`. The builder preserves the maintained renderer and includes `status.css` (explicit white-check SVG artwork). The private approved file is an optional local build input, never a deployed file.

From any working directory:

```
uv run --with playwright python "C:/Users/jonj/OneDrive/360/360 Solutions/Clients/360 Solutions LLC/A.I/GitHub/apps/year-end/tests/test_frontend.py"
```

Also run `python year-end/tests/test_three_state.py` for the three-state cycle, explicit orange/green colors and white-check artwork, keyboard activation, reload, filtering and mobile checks. `tests/backend-three-state.sql` exercises the real RPC inside a transaction that always rolls back; the release verified 12 assertions without leaving test state.

Run `python year-end/tests/test_persistent_login.py` for actual installed Edge close/relaunch using an isolated synthetic profile, no additional login on reopening, token-only storage, legacy migration, cross-tab logout, failed logout/retry, server rejection, network restore and blocked-localStorage fallback. RPCs are intercepted; this is not Jon's live signed-in account test. This release requires no SQL/schema or server-expiry changes.

Tests use headless installed Microsoft Edge, localhost HTTP, synthetic company fixtures and intercepted RPC only. They verify initial auth gating/no snapshot before login, invalid login, login/register, confirmed-only pending checkbox UI, search, unfinished/compact controls, CAS conflicts, note draft preservation and save, aborted save reconciliation, focus refresh suppression during note editing, token-only storage, logout purge, expired restored session, mobile bounds and absence of JS errors. `tests/synthetic-mobile.png` is explicitly synthetic evidence, not a live signed-in capture.

No deployment, SQL, Supabase mutation, real account creation, import or live authenticated verification is performed by these scripts. Release owner must separately verify backend enforcement, imported data, real sign-in/save/readback, and hosted assets. Publish only this app's reviewed files; never add the private design folder or snapshot. Strong unique passwords are recommended even though simple credentials are supported by the requested sign-in workflow.
