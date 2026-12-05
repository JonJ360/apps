# Insurance Center operations

Boundary: public code in insurance/; code-only migrations/tests here. Private intake, documents, logs and screenshots never belong in this repository. Insurance Center uses the existing shared-session client unchanged. Server authorization is the exact verified owner, not Hub card visibility.

## Build and test

From apps: node --test tools/insurance/tests/model.test.mjs tools/insurance/tests/api.test.mjs tools/insurance/tests/integration.test.mjs

INS_EVIDENCE='<PRIVATE_DIRECTORY>/security-tests.json' node tools/insurance/tests/security.mjs

Installed Edge only: use the existing Python/Playwright interpreter to run tools/insurance/tests/ui_acceptance.py --output <PRIVATE_DIRECTORY>/ui. This harness is intentionally synthetic, isolated and not proof of a live owner's session.

node tools/insurance/build.mjs produces the explicit five-file SHA-256 manifest. Publish only reviewed insurance assets/manifest, scoped tools and separately tested Hub/Corporate integration. Verify each deployed manifest asset's bytes against the exact released commit, not merely a successful HTTP response.

## Backend

Nine additive versioned business tables: ins_policies, ins_policy_entities, ins_documents, ins_document_links, ins_terms, ins_requests, ins_associations, ins_company_reviews and ins_entity_maps, plus append-only ins_activity and scoped RPCs. There is no generic ins_records table. insurance-private is private. Migrations are versioned SQL in this directory. Applying migrations requires explicit project binding, deadline/scope checks, preservation snapshots, and readback of the migration ledger and resulting catalog. Never replay an ambiguous operation before reconciling the exact target.

The separate NOLOGIN insurance_document_ingest role can read registered Insurance document metadata and insert/read only registered pending Insurance object paths. It has no business mutation, overwrite/delete or other-bucket privileges. Its machine identity is outside Git/OneDrive and DPAPI protected. Do not broaden it or reuse unrelated operators.

Originals use document UUID/content hash paths and non-upsert insert. Register pending, upload once, authenticated byte/hash readback, then ready. The server verifies actual object metadata before ready and rejects evidence links to pending originals. Failed writes use exact-ID/version/data reconciliation, never speculative retries. Relationship identities cannot be retargeted; archive the old relationship and register a new reviewed one. All business history remains append-only. No destructive deletion.

## Owner workflow and recovery

Enter through the Apps Hub owner-only Insurance Center card. Use fresh shared identity verification. Company dossier -> policy -> evidence opens a verified private PDF. Requests/renewals are internal tracking; no email or delivery is sent. Packet privacy preview selects exact permitted originals and generates a ZIP with manifest/hashes. Historical unknown/privacy-unreviewed, expired, superseded and quote evidence is excluded. Packet generation is not insurance issuance, certification or recipient delivery.

If access fails, use the existing shared sign-in flow; do not copy tokens, extract browser sessions, add a custom password screen or change shared auth. Distinguish synthetic test identity, live anonymous denial, authenticated storage hash readback, and actual owner's browser proof in every release receipt. Do not claim complete live acceptance unless all are independently established.

If a migration/import stops, read the private durable status/receipt and reconcile IDs/catalog before retry. Existing Corporate/Asset source records and storage remain authoritative and read-only. A changed source hash, invalid VIN, ambiguous legal entity, conflicting policy wording or missing form remains an explicit hold, never inferred uninsured/covered. No GP dependency, scheduled model job or public sharing portal exists.
