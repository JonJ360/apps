# 360 Requests local Outlook connector (not installed)

## Parent integration contract

All runtime data lives below `%LOCALAPPDATA%/hermes/requests-compose`. Do not put configuration, evidence, reviews, bodies, manifests or DPAPI blobs in this source tree or OneDrive.

`config.json` requires:

```json
{
  "origin": "https://inhwadbibwkakacdvoxu.supabase.co",
  "public_key": "PUBLIC_PUBLISHABLE_KEY",
  "encrypted_key_path": "ABSOLUTE_LOCAL_ROOT/key.dpapi",
  "review_config": "ABSOLUTE_LOCAL_ROOT/review-config.json",
  "outlook_python": "ABSOLUTE_APPROVED_OUTLOOK_PYTHON_EXE",
  "helper_dir": "C:/Users/jonj/email-shadow-classifier/src"
}
```

`review-config.json` requires `template_accepted: true`, `body_template`, and `voice_evidence` (the actual details object accepted by `voice_review.py`: precise actual evidence handles, intent_comparison, voice_comparison, audience_validation, and explicit unavailable_evidence when Sent is absent). No comparison text is invented by the connector. Parent must review the actual literal task instructions; automatic template acceptance is not semantic verification of arbitrary future task instructions. Lint failures stop creation.

Optional fields: `subject_template` (default `{title}`), `verified_recipient_map` (exact display label -> verified SMTP), `verified_greeting_map` (exact label -> literal greeting), `purpose`, `steps` (list of generic steps). With no verified mapping and no literal SMTP, a native tkinter prompt asks for exact SMTP; cancel creates no candidate files/draft. Greeting defaults to empty; never infer a personal name from SMTP. Sender remains the shared helper's default `jonj@360-llc.com`.

Template placeholders are `{greeting}`, `{title}`, `{instructions}`, `{link}`, `{recipient}`, `{purpose}`, `{steps}`. Body must include title/instructions/link. Substitution is ONE PASS, so owner instructions containing braces are literal data, not a second template or instruction. The canonical link is `https://jonj360.github.io/apps/requests/#task=TOKEN`. Steps are numbered only when `{steps}` is used. Parent-approved exact template:

```text
{greeting}Can you complete the worksheet below?

{title}
{instructions}

{link}

Please fill in the chart, attach any supporting documents, and click Submit responses when finished.

Thanks!
```

Populate `verified_greeting_map` with an evidenced literal greeting (e.g. `Daisy,\n\n`) rather than deriving one. Comparison fields may use the same literal placeholders; actual evidence paths/locators are not templated. Exact filled values are included in the evidence details. Never label a fixture as actual evidence.

## Explicit provisioning/deployment (parent only)

1. Put reviewed config source and evidence under local root. Run approved Outlook Python `compose_install.py provision --config-source ABSOLUTE_LOCAL_CONFIG_SOURCE`. It creates a random 32-byte capability, user-scoped DPAPI key blob and config exclusively; only SHA256 is printed. No production SQL or registry mutation is performed by this action. Existing key/config are never replaced. Parent may instead provision compatible raw user-DPAPI blob/config itself.
2. Deploy `../supabase/compose.sql` after requests/notifications/share-links SQL. Provision printed hash separately in protected `req_notification_keys` under name `compose`; do not reuse dispatcher key. RPC reads only id/title/instructions/recipient/status/expires_at/stable share token and rejects expired/submitted/closed tasks. No other grants change.
3. Explicitly run `compose_install.py register` only after verifying the approved Python/config. It writes/readbacks HKCU `Software/Classes/requests360` URL Protocol with quoted Python/script/`%1`. Existing different command is preserved. Nothing auto-installs on import.
4. Parent alone performs actual native Outlook/signature/live-RPC tests. Invoke `compose.py "requests360://compose/CANONICAL-LOWERCASE-UUID"`. Exactly one URI argument; no query, fragment, encoded UUID, body, recipient, token, mailto, or alternative action accepted. No Desktop/browser/mailto fallback.

## Draft safety / recovery

A connector-local OS lock serializes clicks; helper commands acquire their existing shared mailbox lock. Review record/check, then `outlook_draft_action.py create` preserve/materialize the native photo signature and verify saved evidence through existing helper gates. No COM mutation exists in the connector. Only `create` and exact identity-only `display` are called; never send, recipient mutation, revision, or source filing.

Before helpers run, exclusive intent and candidate files reserve the request. Repeated unchanged clicks reopen the same manifest identity, even after user edits, without overwriting or asserting review/readiness. Changed candidate (including evidence/config) is refused. Failures preserve intent and shared `.create.json`; available journal is copied to `failure-journal.json`. Missing manifest after any failure blocks all automatic retries. An operator must reconcile the exact journal identity; never delete intent/locks/drafts to retry blindly. A pre-create voice failure also conservatively requires operator reconciliation. No scanning or adopting an unrelated old same-title draft.

Helper output is captured, never printed; private token travels only in HTTPS RPC body and local body/evidence files, never URI or process arguments. Subject is passed as required by existing helper; private link in subject is forbidden. Error messages are redacted. DPAPI protects capability, NOT plain local body/link files; local account/disk protections remain necessary.

## Offline verification

`python -m unittest discover -s requests/operations -p 'test_*.py'`

`python -m unittest discover -s C:/Users/jonj/email-shadow-classifier/tests -p 'test_draft*.py'`

Tests use fake helpers/mail objects only. They do not validate deployed PostgreSQL behavior, real registry dispatch, actual Outlook signature/photos, or evidence quality. Those are parent release gates.
