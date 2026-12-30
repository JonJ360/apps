# Year End D-Day v1.0.3

Kelsey is selectable in addition to the original source roster; existing assignments and source provenance are unchanged.

Each responsible-person cell is a dropdown using the source roster plus Unassigned. Reassignments are shared, version-checked, receipt-protected and audited from/to; sorting/search use the confirmed current owner. Source workbook ownership remains read-only provenance. No task status or note changes follow from reassignment.

Larger centered table typography: desktop tasks16px, responsible-person15px; phone tasks14px, responsible-person13px. All column headings, cells and sort/task labels are centered. Responsible-person sorting and shared data behavior are unchanged.

SMI · 2026 checklist, adapted from the existing Year End maintained shell/runtime/styles. The original app is untouched.

## Build and tests

From the apps repository root:

```text
python year-end-d-day/build_from_approved.py
node --check year-end-d-day/app.js
python year-end-d-day/tests/test_frontend.py
python year-end-d-day/tests/test_d_day.py
```

Tests run headless Microsoft Edge with ephemeral contexts, local HTTP and intercepted synthetic RPC. No real browser profile, credentials, workbook contents or production writes. QA screenshots and the D-Day receipt go to `C:/Users/jonj/OneDrive/Hermes/Documents/Year End D-Day/`, outside Git. `*.png` and Python caches are ignored in this directory.

## Maintained source

- `shell.html.part`: public shell, original embedded Year End styling, D-Day labels.
- `runtime.js.part`: session, refresh, guarded writes and event handlers.
- `render.js.part`: grid, confirmed completion, history and source detail.
- `status.css`, `completion.css`: copied original maintained styles.
- `d-day.css`: single-status responsive layout overrides.
- `build_from_approved.py`: combines maintained source into `index.html` and `app.js`; no external/private workbook dependency.

## Backend contract

Same Supabase origin/public key as Year End. `yec_api` receives login/register/logout only. `dday_api` receives snapshot/set/set_note only. Shared token storage key remains `360-year-end-token-v1`, including existing sessionStorage migration and cross-tab logout/session updates.

Snapshots: `{source:{years:{'2026':{columns:[{key,label}],companies:[{id,name,section?,detail?,source_ref?,cells:{columnKey:status}}]}}},state:{user,overrides,versions,notes,events}}`. Despite the legacy `companies` field, each row is a task. Prefer one column `{key:'status',label:'Status'}`. Multiple supplied columns remain supported. Missing columns default to Status and missing cells default open. Row IDs are converted to strings. Detail and provenance are read-only and rendered as text; editable task notes remain separate state.

Guarded mutations retain the original `{row,col?,value,expected_version,request_id}` payload and require a full snapshot response. Versions are keyed `row:col` or `row:note`. Three-state cycle is open → in_progress → done → open. Percentages use confirmed done/applicable cells, excluding N/A; no optimistic completion credit. Snapshot failures after successful authentication preserve the shared session instead of discarding a valid Year End login.

No private source data is embedded in public assets. The additive migration is retained in `supabase/d-day.sql`; private import data and source-content verification remain outside Git. Real backend transaction/access checks and exact import reconciliation were executed separately; browser tests are synthetic and are not a live authenticated login/save test. The app and its Hub card are published. Release evidence is retained privately.
