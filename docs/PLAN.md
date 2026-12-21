# Plan

One entry per task; the identifier is reserved before work starts, as its own commit
(`FrameworkDoc.md`, section 9 — identifiers are a shared resource). A task is checked off only at
gate 3, by a human, with a link to the test or artifact that proves it. Entry format:
`process/registers/plan.md`.

Identifiers: `EKO-<block>-<nn>`, e.g. `EKO-1-01`.

## EKO-1 — Foundations

- [x] **EKO-1-01** — Record the stack and persistence decisions (ADR-0001 stack, ADR-0002
  database and migration tool).
  *Done when:* both decisions are in `docs/architecture/decisions/` with status "Accepted
  <date>", and `docs/architecture/layer-dependencies.md` and
  `docs/architecture/architecture-sensitive-paths.md` cite them instead of "pending".
  **Out of scope (explicit):** any product code — the decisions come first.
  **Done 2026-10-23:**
  [`ADR-0001-application-stack.md`](architecture/decisions/ADR-0001-application-stack.md) and
  [`ADR-0002-database-and-migrations.md`](architecture/decisions/ADR-0002-database-and-migrations.md)
  (status "Accepted 2026-10-23"), both registers citing them, merged in
  [PR #30](https://github.com/TanerCRB/Eko_CRM/pull/30) — QA's document checks verified at
  `90af4f9`, every named mutation killed; seven recorded exceptions for the evidence chain
  (`docs/architecture/exception-register.md`, follow-up #29).

- [x] **EKO-1-02** — Record the identity decision (ADR-0003).
  *Done when:* ADR-0003 is in `docs/architecture/decisions/` with status "Accepted <date>" and
  fixes the identity server (Keycloak preferred), how the roles rep / manager / administrator
  reach the backend, account deactivation, password reset over the company SMTP mailbox, and that
  accounts never depend on Google.
  **Out of scope (explicit):** any implementation; Google account linking — EKO-1-05.
  **Done 2026-10-23:**
  [`ADR-0003-identity-and-access.md`](architecture/decisions/ADR-0003-identity-and-access.md)
  (status "Accepted 2026-10-23", after two fix rounds), the ADR-0001 addendum on the `auth` layer and
  both registers citing ADR-0003, merged in [PR #34](https://github.com/TanerCRB/Eko_CRM/pull/34) —
  QA's document checks (`tests/doc-checks/EKO-1-02.sh`) verified at `50e6e6d`, every named
  mutation killed; no recorded exceptions. Forwarded: who reviews admin events and ADR-0003-C22
  (ADR-0004, #16); the Keycloak behaviours behind ADR-0003-C1, C7, C10 and C14..C20 (EKO-1-06, #19; reassigned
  to EKO-1-12, #53, at EKO-1-06's gate 1).

- [x] **EKO-1-03** — Record the deployment and backup decision (ADR-0004).
  *Done when:* ADR-0004 is "Accepted <date>" and fixes the container runtime and composition, the
  cloud-agnostic constraints, HTTPS exposure under a company domain, secret handling, a daily
  off-server database backup and the restore procedure, with the company IT department as
  operator.
  **Out of scope (explicit):** provisioning the real server; the domain — the human provides it
  later.
  **Done 2026-10-25:**
  [`ADR-0004-deployment-and-recovery.md`](architecture/decisions/ADR-0004-deployment-and-recovery.md)
  (status "Accepted 2026-10-24", revised in place in two fix rounds), the dated ADR-0003 addendum
  on the backup role's connection budget and the sensitive-paths register citing ADR-0004, merged
  in [PR #39](https://github.com/TanerCRB/Eko_CRM/pull/39) — QA's document checks
  (`tests/doc-checks/EKO-1-03.sh`) verified at `2642526`, all 157 named mutations killed; eleven
  recorded exceptions (`architecture/exception-register.md`), their fixes entry conditions of
  EKO-1-08 (#36) and EKO-1-06 (#19). Forwarded: the first tested restore, the network topology
  and the backup and restore controls (EKO-1-08, #36); the composition and the controls behind
  migrations, bootstrap and the backup role (EKO-1-06, #19); shipping Keycloak events off the
  server and erasure in backups (EKO-1-04, #17); self-service resets in the off-server record (#38).

- [x] **EKO-1-04** — Record the personal-data handling decision (ADR-0005).
  *Done when:* ADR-0005 is "Accepted <date>" and names the modules holding customer personal
  data, what is logged and what never is, archiving vs. erasure, and that only synthetic data is
  used until the GDPR impact assessment; `docs/architecture/architecture-sensitive-paths.md`
  lists those paths.
  **Out of scope (explicit):** the GDPR impact assessment — after the MVP; erasure — later.
  **Done 2026-10-27:**
  [`ADR-0005-personal-data.md`](architecture/decisions/ADR-0005-personal-data.md) (status
  "Accepted 2026-10-25", revised in place in four fix rounds under the human's decisions
  D-1..D-12) and the sensitive-paths register citing ADR-0005 with the `personal-data` class,
  merged in [PR #44](https://github.com/TanerCRB/Eko_CRM/pull/44) — QA's document checks
  (`tests/doc-checks/EKO-1-04.sh`, 93 checks) verified at `60add45`, all 262 named mutations
  killed; six recorded exceptions (`architecture/exception-register.md`), fixed by an ADR-0005
  addendum in #43. Forwarded: the fields sent to Google, token storage and erasure's effect on
  calendar events (EKO-1-05, #18); the re-apply at the first tested restore and restore-host
  cleanup (EKO-1-08, #36); shipping Keycloak events off the server (EKO-1-09, #41); the Keycloak
  log and event settings (EKO-1-06, #19); recording an erased identifier with a time taken after
  the commit (the task that builds the permanent-erasure feature, carried in #43 until planned).

- [x] **EKO-1-05** — Record the Google Calendar integration decision (ADR-0006).
  *Done when:* ADR-0006 is "Accepted <date>" and fixes the OAuth flow and scope, token storage
  and encryption, how app-created events are recognised, change detection able to meet VIS-6
  (`docs/product/project-brief.md`), the conflict rule VIS-5, retry of unsynchronised visits, and
  the testing-mode limits with the path to Google verification. Within ADR-0005's rule that only
  the VIS-3 customer name, address and phone, the visit times and sync identifiers go to Google,
  ADR-0006 also lists each field sent to Google, decides how Google tokens are stored, what a
  customer's erasure and the re-apply of erasures at a restore do to app-created calendar events,
  past ones included, and what happens to those events when the owner's Google access is lost
  (entry conditions from EKO-1-04, #17). It also decides the background-work mechanism and any
  worker service, the Google OAuth client secret and token encryption key and the Google callback
  path (forwarded by ADR-0004), and Google account linking outside Keycloak (forwarded by
  ADR-0003).
  **Out of scope (explicit):** implementation (EKO-5); the Google verification itself, until the
  task for brief §3 item 10 is planned before go-live; runtime proof of Google behaviour (EKO-5).
  **Done 2026-10-28:**
  [`ADR-0006-google-calendar.md`](architecture/decisions/ADR-0006-google-calendar.md) (status
  "Accepted 2026-10-27", revised in place in two fix rounds), the ADR-0004 addendum adding the
  `worker` service, and both registers citing ADR-0006, merged in
  [PR #49](https://github.com/TanerCRB/Eko_CRM/pull/49) — QA's document checks
  (`tests/doc-checks/EKO-1-05.sh`, 84 checks) verified at `3cab315`, all 159 named kill
  mutations killed; seven recorded exceptions (`architecture/exception-register.md`), fixed by an
  ADR-0006 addendum in #46 before the EKO-5 synchronisation code. Forwarded: the layer check for
  `backend/app/worker.py` (#47); the sensitive-paths preamble (#48); the IT rule admitting one
  Gmail account per rep as a Google test user (gate-2 decision on B-02, for the EKO-5 linking
  task and the pilot); manual control ADR-0006-C23 before the pilot; the "removals not carried
  out" display for the owner and the manager (EKO-5).

- [x] **EKO-1-06** — Build a walking skeleton that runs in containers.
  *Done when:* one compose command starts backend, frontend, database and identity server
  locally; a test proves the backend health endpoint answers and the first migration applies on
  an empty database; CI runs the backend and frontend tests on every PR; the capability register
  lists these capabilities as proven, with links to the tests.
  **Out of scope (explicit):** any product feature; production server setup.
  **Done 2026-10-28:** narrowed at gate 1 (the rest went to EKO-1-10..1-15, #51–#56) and merged in
  [PR #57](https://github.com/TanerCRB/Eko_CRM/pull/57), verified at `833c3c1` after two fix
  rounds — one composition (development profile of nine services, shared profile of eight), the
  backend with a readiness health route and the first Alembic revision, the P2 SPA shell, the
  PostgreSQL initialisation of the ADR-0004 2026-10-28 addendum and CI, proven by
  `backend/tests/runtime/`, `backend/tests/static/`, `backend/tests/unit/` and `frontend/tests/`
  (rows in `architecture/capabilities.md`), the CI runs linked there and a manual run on Windows on
  2026-10-28; three recorded exceptions (`architecture/exception-register.md`). Forwarded: the
  admin listener's source-address check and the fixed shared project name (EKO-1-08, #36);
  assertions for checklist rules 4, 7 and 9 (EKO-1-10, #51); digests for the `proxy` base,
  `postgres` and `keycloak` (EKO-1-15, #56); sensitive-path rows for `backup/**` and
  `backend/app/serve.py` (#61).

- [x] **EKO-1-07** — Build the frontend shell and shared UI components from the chosen prototype.
  *Done when:* the app shell (navigation, header, responsive collapse) and the shared components
  Button, IconButton, StatusBadge, Field, ConfirmDialog, EmptyState and Toast exist in
  `frontend/` with the prototype's design tokens; component tests prove StatusBadge always renders
  text or an icon, never colour alone, and ConfirmDialog shows the exact consequence text; UI copy
  is Polish.
  **Out of scope (explicit):** feature screens; the prototypes' global state, innerHTML rendering
  and persona switch.
  **Done 2026-11-02:** P2 shell and seven primitives, Polish built-in copy, non-colour status
  communication, exact dialog consequences, and one-deployment lazy-chunk recovery merged in
  [PR #75](https://github.com/TanerCRB/Eko_CRM/pull/75), verified at `418a378`. All 18 executed
  mutations were killed; 1145 backend and 73 frontend tests passed, and composition CI passed all
  202 runtime tests on Linux. Gate-2 assumptions A-01–A-07 were accepted and recorded as K-01/K-06
  amendments, with scope re-locked at `d959a406`. Feature screens, old/new API compatibility,
  concurrent deployments, formal accessibility audits and native-dialog/screen-reader proof remain
  outside this claim.

- [ ] **EKO-1-08** — Provision the production server and prove a restore before go-live.
  *Done when:* the company IT department has provisioned the production server as ADR-0004
  decides, recorded in a dated provisioning record that accounts for every `ADR-0004-Cn` control;
  and a restore from an off-server backup of both the application and the Keycloak database onto
  a host like production, following ADR-0004's restore procedure with nothing taken from the
  source server, is carried out and recorded in a dated restore record — both before go-live.
  From ADR-0005 (entry conditions from EKO-1-04, #17): the restore includes ADR-0005's re-apply
  duty — every entry of the IT department's off-server erasure record not marked failed or
  cancelled is carried out again on the restored application database after `migrate` (restore
  step 12) and before `backend` and any worker start (step 13), with no backup set written from
  the restored database before the re-apply has run; the re-apply itself is proven once erasure
  exists (ADR-0005-C15). The restore record names re-applied erasures by count and entry
  reference only. The decrypted set on a restore host is deleted once the restore is recorded or
  abandoned, and a restore host that does not become the server, the test restore's host
  included, keeps no restored database or volume (ADR-0005-C18). The Keycloak event settings,
  the 14-day log bound and the off-server event copy are proven on production.
  **Out of scope (explicit):** anything ADR-0004 does not decide — a restore-time target (none set
  by the business; a new task when one is); retention and personal data in backups — EKO-1-04;
  the Google secrets — EKO-1-05; zero-downtime deployment (G-3 A); later restore tests.

- [ ] **EKO-1-09** — Ship Keycloak events off the application server before go-live.
  *Done when:* tests in the EKO-1-06 composition prove that admin events of both realms,
  master-realm login events and the stored application-realm login types are shipped with no
  token, credential or session identifier, at least every 5 minutes with a heartbeat, within
  ADR-0004's seven services and the official Keycloak image; and, before go-live and no later
  than 2027-03-31, a dated record confirmed by the IT department shows ADR-0005-C10 met on
  production against an append-only IT host off the server, with the destination's housekeeping
  set to 365 days (admin events, master-realm login events) and 90 days (application-realm login
  events); the capability register lists event shipping as proven.
  **Out of scope (explicit):** lifting exception EKO-1-03/B-02 — the human's own edit; the
  recurring review of the copy — an ADR-0004 operator duty; a reading interface; shipping logs or
  application events; other alerts; self-service resets in the off-server record — #38; server
  and destination provisioning — EKO-1-08. A new service or image stops the task as an ADR-0004
  addendum (G-9 A).

- [x] **EKO-1-10** — Build the code-level architecture controls in CI (#51).
  *Done when:* ADR-0001-C6, C8..C11, C13, C14 (greps), ADR-0002-C4, C13, ADR-0003-C9, C12 and the
  ADR-0005-C12 grep run on every PR, each shown failing on a fixture, with the holes of R-09,
  R-11, R-12 and R-13 closed (word-bounded C10, `starlette.config`, C13 on `datetime.time(` and the
  PostgreSQL time functions and `backend/migrations/`, a ruff config other than the expected ones
  fails, `toISOString` serialisation not flagged); the layer check covers `backend/app/worker.py`
  (#47).
  **Out of scope (explicit):** the Warsaw-time helpers themselves (first task with dates). After
  EKO-1-06; before EKO-1-07 and EKO-2-01.
  **Done 2026-10-29:** widened at gate 1 by checklist rules 4, 7, 9 and 19 (PR #57 S-03) and an
  OpenAPI comparison with the previous release (#19 G-1 A); every gate-1 recommendation G-1..G-14
  accepted, with the restated controls written as accepted 2026-10-29 addenda to ADR-0001..ADR-0004
  (ADR-0001-C6, C8, C10, C13, C14 and the scope of C11; ADR-0002-C13 and C4; ADR-0003-C9; the
  ADR-0004 forwards). Merged in [PR #65](https://github.com/TanerCRB/Eko_CRM/pull/65), verified at
  `2cec564` after one fix round: the CI job `layers` against the PR base (red on a planted import in
  throwaway [PR #66](https://github.com/TanerCRB/Eko_CRM/pull/66)), six nested
  `backend/app/*/ruff.toml` holding only the layer bans, the frontend `pnpm lint` step and the
  backend API-compatibility step, proven by `backend/tests/static/test_eko110_k01..k07_*.py`,
  `test_eko110_qa_contrasts.py` and `frontend/tests/eslint-config.test.ts` (rows in
  `architecture/capabilities.md`), 175 mutations killed; two recorded exceptions for test-data
  suppressions (`architecture/exception-register.md`). Forwarded: the low findings S-01, F-01,
  R-07, R-08 and R-09 (#67); which release is previous and how CI obtains its OpenAPI document
  (EKO-1-15, #56); the Warsaw-time helpers and R-12's Sunday-late case (the first task with dates).

- [x] **EKO-1-11** — Make migrations safe against concurrent runs, older and newer schemas and
  stalls (#52).
  *Done when:* ADR-0004-C12, C13, C14 and C26's migrate half pass; the lock and statement timeout
  values are set; the revision descent check of `backend`, `migrate` and `worker` passes;
  ADR-0006-C13's runtime half (the worker refuses an older revision) passes.
  **Out of scope (explicit):** expand → contract of a real product migration (first product task
  that alters a table). After EKO-1-06; before EKO-3-01.
  **Done 2026-10-30:** the values and the descent mechanism were recorded in the ADR-0004 addendum
  of 2026-10-29, accepted at gate 1 (lock key in `compose.yaml`'s `x-migration-advisory-lock`,
  5 s / 30 s, the real expand revision `0002` creating `schema_revision_lineage`). Merged in
  [PR #70](https://github.com/TanerCRB/Eko_CRM/pull/70), verified at `2a88d4b` after one fix
  round (`migrate` refuses every migration-running command except `alembic upgrade head`), proven
  by `backend/tests/runtime/test_adr0004_c12_concurrent_migrate.py`,
  `test_adr0004_c26_advisory_lock_shared.py`, `test_adr0004_c13_backend_revision_check.py`,
  `test_adr0004_c13_migrate_revision_check.py`, `test_adr0004_c13_migrate_command_refusal.py`,
  `test_adr0006_c13_worker_revision_check.py`, `test_adr0004_c14_failing_revision.py`,
  `test_adr0004_c26_lock_timeout.py`, `test_adr0004_c26_statement_timeout.py`,
  `test_adr0003_c19_migrate_one_connection.py`, `test_adr0002_c2_shipped_revision_tree.py` and
  `backend/tests/static/test_adr0004_c26_lock_key_recorded_once.py` (rows in
  `architecture/capabilities.md`), 48 mutations killed. Forwarded: the backup half of C26
  (EKO-1-14, #55); a published previous release (EKO-1-15, #56); C26's read through a product
  endpoint and the first expand → contract (EKO-3-01); the reviewer's low finding R-02 (a
  branched tree is reported as "unknown destination revision").

- [x] **EKO-1-12** — Configure Keycloak in the composition as ADR-0003..ADR-0005 require (#53).
  *Done when:* the realm export meets ADR-0003-C1, C14, C15, C17 and ADR-0005-C7; bootstrap opens
  the public listener only after the realm import and the C8 check (exception EKO-1-03/R-22
  lifted); ADR-0003-C10, C16, ADR-0004-C23, C24 and ADR-0005-C5 pass against the running
  composition; the reset-timing measurement is recorded. The console-role and typed-username stop
  rules apply.
  **Out of scope (explicit):** login to the application (EKO-2-01); event shipping (EKO-1-09).
  After EKO-1-06; before EKO-2-01.
  **Done 2026-11-11:** merged in [PR #117](https://github.com/TanerCRB/Eko_CRM/pull/117) with the
  self-test fix [PR #122](https://github.com/TanerCRB/Eko_CRM/pull/122) and the boot-identity
  correction [PR #135](https://github.com/TanerCRB/Eko_CRM/pull/135) (#126): a versioned realm
  export for both realms; the custom image `localhost/eko-crm/keycloak:26.8.1-eko112`
  (`sha256:387f615a11a75e6ee2289206f2e9098113933d83f3a9084bbd8c3882cbc631f8`,
  `docs/evidence/EKO-1-12/custom-image-build-fix1.md`) baking the ADR-0007 option-A provider —
  same-ID order-100 `jpa` override filtering `details.code_id`, `sessionId` and unknown-account
  `details.username`; the ordered bootstrap (`scripts/keycloak-bootstrap.sh`) verifying provider
  selection AND filtering before either listener opens with per-gate brute-force preconditions;
  gate markers bound to a per-boot UUID token rotated by the compose wrapper as its first act
  (ADR-0004 addendum 2026-11-10, C33; the numbering correction C29→C34 cited by verification).
  Exception EKO-1-03/R-22 lifted — its register line is removed by this check-off. Reset timing
  measured 2026-11-09 cold (`docs/evidence/EKO-1-12/reset-timing.md`); K-05's mail-window case
  accepted as exception EKO-1-12/qa2-7. Gate 2 accepted G-02 (ADR-0005 *Retention* reachable-set
  amendment recorded in this PR), K-07, U-02 moot-by-config and assumptions A-01..A-04; six
  exceptions recorded (this PR). Verification: QA four rounds (16 mutations of the qa4 set,
  `docs/evidence/EKO-1-12/`), guardian/reviewer/auditor final re-verifications green at the
  correction head; CI run [43078488149](https://github.com/TanerCRB/Eko_CRM/actions/runs/43078488149)
  green on both runtime jobs at `70647ee`, the first ubuntu proof of the token primitive and of
  release-mode K-04 with the keycloak pre-build step (option A1; digest integration stays #118 —
  exception EKO-1-12/R-02; #126 correction ratified by the human 2026-11-10). Follow-ups #118..#121
  (#121 closed by #122); deviations D-01..D-05 of inv-33 (freeze-list job-gate, comment byte-pin)
  and the human's merge-before-CI-completion at gate 2 are ratified by this check-off.

- [x] **EKO-1-13** — Set the log settings and log bounds of every service (#54).
  *Done when:* ADR-0005-C3 (with a marker statement), C4 and C6's composition half pass; backend
  log lines and error responses carry one backend-generated correlation identifier; responses carry
  `Cache-Control: no-store`; ADR-0005-C2 is built and shown failing on a fixture endpoint.
  **Out of scope (explicit):** Keycloak's log (EKO-1-12); C6 on a shared host (EKO-1-08). After
  EKO-1-06; before EKO-2-01.
  **Done 2026-11-04:** built as the ADR-0005 addenda of 2026-11-02 decide. Gate 1 accepted them
  with the deviation Q-7 H (`adr-deviation`); they were amended at implementation (S-2, S-3) and
  at verification (R-01/B-01, S-5). What was built:
  - 23 literal PostgreSQL `-c` settings;
  - one filtered Caddy access line per request;
  - `app.core.logs`, which writes JSON lines whose exceptions and warnings carry only type and
    location;
  - a backend-generated `Eko-Correlation-Id` on every response, and `no-store` on `/api/`;
  - no `logging` key in the composition.

  The form is documented in `docs/operations/log-format.md`. Merged in [PR #81](https://github.com/TanerCRB/Eko_CRM/pull/81), verified at
  `49d9459` after one fix round. Proven by:
  - `backend/tests/runtime/`: `test_adr0005_c3_postgres_error_log.py`,
    `test_adr0005_c4_proxy_access_log.py`, `test_adr0005_frontend_request_log.py`,
    `test_adr0005_backend_request_log_line.py`, `test_adr0005_correlation_identifier.py`,
    `test_adr0005_backend_error_handling_runtime.py`, `test_adr0005_uncaught_driver_error.py`,
    `test_adr0005_serving_process_hooks.py`, `test_adr0005_qa_migrate_command_error.py`,
    `test_adr0005_c12_no_store_through_proxy.py`, `test_adr0005_no_secret_in_logs.py`;
  - `backend/tests/static/`: `test_adr0005_c3_postgres_settings_in_release.py`,
    `test_adr0005_c3_qa_no_log_setting_outside_the_table.py`, `test_adr0005_c6_no_logging_key.py`,
    `test_adr0005_eko113_changeset.py`;
  - `backend/tests/unit/test_adr0005_*.py`.

  The rows are in `architecture/capabilities.md`. Every mutation of a criterion's mechanism was
  killed; M16 was killed after QA added a `CommandError` case. Four exceptions are recorded
  (EKO-1-13/weakening-1..4). Deleting container logs by time on each shared host is EKO-1-08's
  (#36), under Q-7 H.

- [x] **EKO-1-14** — Build the backup service against a destination test double (#55).
  *Done when:* a nightly run under the backup role's connection limit completes (ADR-0004-C19);
  backup and migrate exclude each other (C26's backup half); C15 and C16 pass against a local
  append-only destination double.
  **Out of scope (explicit):** the real destination and the C17 off-server alert (EKO-1-08). After
  EKO-1-11; before EKO-1-08.
  **Done 2026-11-02:** built as the ADR-0004 addendum of 2026-10-30 decides (accepted at gate 1;
  amended at gate 1 in its destination-double bullet and in fix round 1 in its read-privileges
  bullet): one control session holding the advisory lock shared with `migrate` and an exported
  snapshot, the dumps streamed through `age` to an append-only SFTP destination, a manifest and a
  plaintext completion record, a UTC scheduler, one documented failure line, and explicit read
  grants instead of `pg_read_all_data`. Merged in [PR #77](https://github.com/TanerCRB/Eko_CRM/pull/77),
  verified at `ce9ddfc` after one fix round, proven by `backend/tests/runtime/test_adr0004_c19_backup_run_within_limit.py`,
  `test_adr0004_c26_backup_excludes_migrate.py`, `test_adr0004_c15_backup_set_contents.py`,
  `test_adr0004_c15_backup_sets_coexist.py`, `test_adr0004_c16_backup_cannot_delete_or_overwrite.py`,
  `test_adr0004_backup_schedule_utc.py`, `test_adr0004_backup_on_demand.py`,
  `test_adr0004_backup_failure_line.py`, `test_adr0004_backup_no_dump_at_rest.py`,
  `test_adr0004_backup_cleanup.py`, `test_adr0004_c28_backup_read_only.py`,
  `test_adr0005_backup_log_content.py` and `backend/tests/static/test_adr0004_c26_backup_lock_by_reference.py`,
  `test_adr0004_backup_script_rules.py` (rows in `architecture/capabilities.md`); every mutation of a
  criterion's mechanism killed except M12 (recorded exception); four recorded exceptions
  (`architecture/exception-register.md`). Forwarded: the real destination, C15's 7 days, C16 and
  C17 there, and the IT department's acceptance of SFTP and age (EKO-1-08, #36, noted there);
  manifest digests (EKO-1-15, #56); product-table counts (EKO-3-01); the control session's unbounded
  table-lock wait (#76).

- [x] **EKO-1-15** — Build the release pipeline that publishes images by digest (#56).
  *Done when:* a release tag makes CI build the backend, frontend and backup images and push them
  to the registry by digest as ADR-0004 *Images* decides; the composition used for a deployment
  references those digests and, by the 2026-10-28 ADR-0004 addendum, also the `proxy` base,
  `postgres` and `keycloak` by digest (EKO-1-06 B-01); the capability register lists the release
  pipeline as proven.
  **Out of scope (explicit):** the deployment itself and production setup (EKO-1-08). After
  EKO-1-06; before EKO-1-08's first deployment.
  **Done 2026-11-08:** merged in [PR #85](https://github.com/TanerCRB/Eko_CRM/pull/85), verified at `852b0b5`; the first release
  attempt `v0.1.0` failed in its runtime tests and published nothing (fixed by EKO-1-19, #95);
  release [run 42363349085](https://github.com/TanerCRB/Eko_CRM/actions/runs/42363349085) published `v0.1.1` on `794c04a` (record
  `sha256:52f8dcb0…`), its composition naming the four project images, `keycloak` and `postgres` by
  digest, with `proxy` on a digest-pinned `caddy` base; the first `main` run after it
  ([run 42380237367](https://github.com/TanerCRB/Eko_CRM/actions/runs/42380237367)) compared the API with `v0.1.1` and ran C13's previous-release half.
  Mutations M01–M47, Q01–Q60 and R1–R5, every one killed counting QA's added tests; exception
  EKO-1-06/B-01 closed; follow-ups #84, #98, #99.
- [x] **EKO-1-16** — Amend ADR-0006 to close the EKO-1-05 exceptions (#46).
  *Done when:* a dated ADR-0006 addendum resolves EKO-1-05/R-11, R-15, R-16, R-17, R-18, B-06 and
  Q-01; `tests/doc-checks/EKO-1-16.sh` proves the stated contrasts; the corresponding exception
  entries leave the exception register through this task's gate-3 documentation PR; and the
  completed EKO-1-05 plan entry remains unchanged.
  **Out of scope (explicit):** EKO-5 implementation and runtime Google proof; real customer-data
  processing until the DPIA's approval conditions are evidenced; and new Google data, scopes,
  calendars or product behavior.
  **Done 2026-10-30:** merged in [PR #73](https://github.com/TanerCRB/Eko_CRM/pull/73), verified by `tests/doc-checks/EKO-1-16.sh` (nine passing contrasts). The accepted DPIA remains synthetic-data-only; Google runtime behavior is explicitly unproven pending EKO-5 and pre-go-live evidence.
- [x] **EKO-1-18** — Add agent-session permission rules for release-tag, release and re-run
  actions outside git push (#83).
  *Done when:* `.claude/settings.json` stops, in an agent session, `gh release create`, `gh api`
  calls that create a ref, a tag or a release, `gh run rerun` in every form and `gh api` calls to
  the three actions re-run endpoints; a repository check against the real file shows each rule
  stopping its named command and not stopping the named ordinary reads, and fails when a rule is
  removed, narrowed or over-widened; the existing deny/ask rules and hooks are unchanged; the
  capability register states what the rules do not prove; exception EKO-1-15/security-2 is
  closed.
  **Out of scope (explicit):** a separate agent identity or paid-plan ruleset (G-6 B, new Story);
  the release workflow (EKO-1-15, #56); wrapped or scripted invocations, local and user-level
  settings, bypassed permission checks (stated limits); `workflow_dispatch` (until the release
  workflow gains it); release-record deletion (#84). Before the first release tag and by
  2026-12-05 (EKO-1-15/security-2).
  **Done 2026-11-06:** merged in [PR #88](https://github.com/TanerCRB/Eko_CRM/pull/88), verified at
  `0aa781e` by `tests/doc-checks/EKO-1-18.sh` (74 checks; self-test 89) and 61 mutations; 21 new scoped
  `Bash(...)` deny rules (incl. the `gh release new` alias); live attempts in agent sessions on
  2026-11-06 (Claude Code 2.1.319) recorded on #83. Limits are in the capability register;
  follow-ups #86 (other agent tools) and #87 (hook and rule-file edits).
- [x] **EKO-1-19** — Make the runtime tests pass on the checked images and run that mode on every pull request (#95).
  *Done when:* on one commit the runtime tests pass with and without `EKO_CHECKED_IMAGES`, with the
  same tests collected and skipped in both; each failure of release run 42276738866 has a named
  cause; CI runs release mode on every pull request that runs the runtime tests and on `main`, and
  fails on a planted Compose-name image lookup; `ci.yml` pushes nothing; [per G-1] a `v0.1.1`
  release run on `main` publishes a release.
  **Out of scope (explicit):** what the release pipeline checks or publishes (EKO-1-15); the runtime
  trigger (K-05); tag `v0.1.0`; EKO-1-15's gate-3 documentation (#56); new runtime tests; ADR changes
  (Architect). After EKO-1-15's code; before EKO-1-15's gate 3 and EKO-1-08's first deployment.
  **Done 2026-11-07:** merged in [PR #96](https://github.com/TanerCRB/Eko_CRM/pull/96), verified at `bb150c1`: on PR #96 build and
  release mode each 374 passed, 1 skipped, `mode_parity` exit 0 ([run 42320667987](https://github.com/TanerCRB/Eko_CRM/actions/runs/42320667987)); the planted
  Compose-name lookup on [PR #97](https://github.com/TanerCRB/Eko_CRM/pull/97) failed release mode with exactly rows 1–9 while build
  mode passed ([run 42353040687](https://github.com/TanerCRB/Eko_CRM/actions/runs/42353040687)); the first `main` run passed on its first attempt
  ([run 42362952882](https://github.com/TanerCRB/Eko_CRM/actions/runs/42362952882)); release [run 42363349085](https://github.com/TanerCRB/Eko_CRM/actions/runs/42363349085) passed its tests on the first attempt and
  published `v0.1.1` on attempt 4, after GHCR package access was set by hand (#99). 21 mutations;
  follow-ups #98 and #99.
- [x] **EKO-1-20** — Bound the backup control session's lock wait after the advisory lock is granted (#76).
  *Done when:* with an application table held `ACCESS EXCLUSIVE`, a backup run fails with
  `reason=dump-application`, SQLSTATE 55P03, within the stated bound, leaves no set object and
  releases the advisory lock; the same run without the lock succeeds; the advisory-lock wait stays
  unbounded; the ADR-0004 text states the bound.
  **Out of scope (explicit):** the advisory-lock wait itself (accepted cost); retry after a failure;
  the off-server alert (EKO-1-08). After EKO-1-14.
  **Done 2026-11-09:** merged in [PR #113](https://github.com/TanerCRB/Eko_CRM/pull/113), verified at `83e85a9`: the control session sets `SET LOCAL lock_timeout = '180s'` right after the export statement and before the revision read (`bound_control_lock_waits()` in `backup/eko-backup`, ADR-0004 addendum of 2026-11-08, ADR-0004-C32); a run held past it by an `ACCESS EXCLUSIVE` table lock or a held `alembic_version` fails with `reason=dump-application sqlstate=55P03`, leaves no set object and releases the advisory lock, and the advisory-lock wait stays unbounded — `backend/tests/runtime/test_eko120_control_lock_wait.py`, `test_eko120_qa_control_lock_wait.py` and two static checks; both runtime jobs of [run 42633372226](https://github.com/TanerCRB/Eko_CRM/actions/runs/42633372226) green. The CI runtime jobs' `timeout-minutes` raised to 75 under exception EKO-1-20/weakening-1. K-06 confirmed by the human at gate 2. 18 mutations, 17 killed; M3 survived as a redundant mechanism (exception EKO-1-20/M3). Follow-ups #108, #110.
- [x] **EKO-1-21** — Check EKO-1-15's "no change under `backup/`" claim against EKO-1-15's own change set (#109).
  *Done when:* the manifest-digest runtime test no longer asserts the claim against the live branch; the claim is checked on EKO-1-15's fixed base/head pair, a branch that changes `backup/` passes, and a planted `backup/` change inside EKO-1-15's pair fails; the rest of `test_eko115_k02_manifest_names_the_release_digests` is unchanged.
  **Out of scope (explicit):** any change to `backup/` (EKO-1-20); other live-base change-set tests (follow-up Issue). Before EKO-1-20's merge.
  **Done 2026-11-09:** merged in [PR #111](https://github.com/TanerCRB/Eko_CRM/pull/111), verified at `65e245c`: `test_eko115_k02_manifest_names_the_release_digests` now asserts `eko_1_15_backup_changes() == []` on EKO-1-15's pair `14e9576`..`0d22122`, proven by `backend/tests/runtime/test_eko115_k02_claim_on_own_pair.py` (22 cases); both runtime jobs of [run 42522741112](https://github.com/TanerCRB/Eko_CRM/actions/runs/42522741112) listed every case PASSED, none skipped. K-05 and K-06 judged by the human on one-time evidence (amended at gate 2). 11 mutations, all killed; follow-up #110.
- [x] **EKO-1-22** — Correct the sensitive-paths register's stale "pending ADR-0006" preamble (#48).
  *Done when:* the preamble of `docs/architecture/architecture-sensitive-paths.md` names no decision as pending and every pending claim the file makes matches a decision whose status in `docs/architecture/decisions/` is not "Accepted" (none, ADR-0001..ADR-0006 all accepted); the table, class list and `scripts/risk-check.sh` are unchanged and the static tests that read the file pass unedited.
  **Out of scope (explicit):** other files with the same stale claim (the CLAUDE.md sentence — gate-1 call); re-pinning past doc-checks to the live register (follow-up #110); any change to the register's rows, classes or `scripts/risk-check.sh`.
  **Done 2026-11-10:** merged in [PR #132](https://github.com/TanerCRB/Eko_CRM/pull/132), verified at `27fe842`: preamble l.11-12 replaced by the gate-1 F2 conditional citation rule (C-2), proven by the committed carrier `tests/doc-checks/EKO-1-22.sh` (named checks K-01a…K-05; 8/8 green on the merged tree, exit 0, incl. the 236-case static-test leg); 20 mutation labels over three QA rounds — all killed except M-05-narrow (survived; the retained Accepted-comparison covers both arms — exception EKO-1-22/M-05-narrow, follow-up #131); M-10 (claim wrapped across two lines) and M-11c (live-loop call removed) survived their first version and were killed in-round by the fold-pair contrast and the BC_CALLS count guard. The human accepted A-01..A-10 at gate 2 and the K-03 instance substitution to ADR-9999 (scope re-locked `3185224b`); the CLAUDE.md l.65 fold stays the human's own edit (C-1=A). Follow-ups #114, #130, #131.
- [x] **EKO-1-24** — Make migrate refuse a branched revision tree with a message that names the heads (#71).
  *Done when:* a test running `env.py` on a two-head tree shows a "migrate refused:" line naming both
  heads, the contrast shows an unresolvable identifier still reading "unknown destination revision",
  the run still applies nothing and exits non-zero before connecting, and EKO-1-11's refusal tests
  pass unchanged.
  **Out of scope (explicit):** which commands `migrate` accepts (proven by EKO-1-11; change needs an
  ADR-0004 addendum); the fix mechanism (Analyst's); `backend`/`worker` texts (already name the
  heads); branched-image prevention (exists, CI one-head check); alerting on refusal (EKO-1-08).
  After EKO-1-11.
  **Done 2026-11-10:** merged in [PR #125](https://github.com/TanerCRB/Eko_CRM/pull/125), verified at `8993816`: the refusal observed as `migrate refused: the code's tree has 2 heads: ['t_sibling_a', 't_sibling_b']` — unit carriers green inside the 1746-passing local suite at the merged checkpoint, and K-01's four runtime carriers PASSED in both modes of [run 43043176502](https://github.com/TanerCRB/Eko_CRM/actions/runs/43043176502) (their jobs on the PR itself were cancelled at the then-75-minute CI ceiling, the defect EKO-1-25 fixed); EKO-1-11's 18 refusal files byte-unchanged, zero diff overlap, all green (K-04); 6 mutations M1–M6, 5 killed (4/4/13/1/9 tests each), M5 (widened `MultipleHeads` gate) survived as an equivalent mutant on every pinned surface — accepted by the human at gate 2 as exception EKO-1-24/M5; exception EKO-1-24/B-01 (no charset rule binds identifiers reaching the plain-text refusal sink, follow-up #128); scope re-locked at gate 2 (`5c15ff43`); the migration-safety capability row carries the branched-tree refusal. Follow-ups #127, #128.

- [x] **EKO-1-23** — Recheck past tasks' change-set claims on their own base/head pair, not on the live branch (#110).
  *Done when:* every test in the verified candidate list is classified live invariant (left, one-line docstring reason) or past claim (rechecked on that task's fixed pair); for each rechecked test a later branch touching the same paths passes and a planted change inside the original pair fails.
  **Out of scope (explicit):** `changed_paths()`/`merge_base()`; `.github/workflows/ci.yml`; past `tests/doc-checks/*.sh` (G-1, follow-up); any new or tightened rule.
  **Done 2026-11-10:** merged in [PR #129](https://github.com/TanerCRB/Eko_CRM/pull/129), verified at `7d7c39b`: the PR body classifies every candidate — five live invariants left with a one-line docstring reason (`test_k07_changeset.py`, `test_eko119_k01_mode_parity.py`, `test_adr0005_eko113_changeset_adr_files_only_gain_addenda`); the EKO-1-13, EKO-1-15, EKO-1-19 and EKO-1-20 claims rechecked on their own PR merge-commit pairs (#81, #85, #96, #113) through `backend/tests/support/fixed_pair.py`, where a later-branch change passes and a one-change plant inside the pair or a missing pair commit fails; the guards of candidates 8, 9 and 12 confirmed already inert — `backend/tests/static/test_eko123_*.py`; the `backend` job of [run 42812654518](https://github.com/TanerCRB/Eko_CRM/actions/runs/42812654518) listed all 390 new and rechecked node IDs PASSED, none skipped (K-06, observed at gate 2). 23 mutation runs, 22 killed; M20c survived as an equivalent mutation of the permanently vacuous `test_k07_register_check_fails_on_any_other_edit` (exception EKO-1-23/M20c). Exception EKO-1-23/weakening-1. Follow-ups #116, #133.

- [x] **EKO-1-25** — Restore the CI runtime jobs: name why they hit their 75-minute timeout since PR #117 and make them complete (#133).
  *Done when:* both runtime jobs of `ci.yml` conclude success or failure, not cancelled, under `timeout-minutes: 360` (C-5): on this task's own PR run (URL in the PR) and on the first `main` run at the merge commit (URL in the gate-3 documentation PR); the cause is named from the per-file timings of a completed run, and the completed durations are stated against 360; a new EKO-1-25 exception entry lands in the gate-3 documentation PR, which also flags EKO-1-20/weakening-1 for revisit (C-6); the collected runtime tests, and everything in the runtime jobs except the bound, are unchanged; every failed runtime test and the `release.yml` runtime bound are listed, each with its own follow-up Issue.
  **Out of scope (explicit):** splitting the runtime suite beyond what the cause requires; reopening EKO-1-23; re-judging PRs merged while the jobs were cancelled; raising the bound without a named cause; splitting or parallelising the suite (C-3); fixing the hidden runtime failures and the `release.yml` runtime bound — follow-up Issues (C-4).
  **Done 2026-11-11:** merged in [PR #139](https://github.com/TanerCRB/Eko_CRM/pull/139) as a merge commit `ce1f5b0` — R-01's instruction, keeping the pinned pair `bf55c4d`..`4d1380e` reachable; verified at `3c86efa`. Cause (b) named from per-file timings (K-02, human at gate 2): EKO-1-12's runtime files add ~3630 s to the suite; no test hung or ran past its own bound. PR run [43043176502](https://github.com/TanerCRB/Eko_CRM/actions/runs/43043176502): both runtime jobs concluded `failure`, not `cancelled`, in 126.4 / 122.6 min under the 360-min bound. First `main` run at the merge: [43074142146](https://github.com/TanerCRB/Eko_CRM/actions/runs/43074142146) — both runtime jobs completed: composition 125.3 min (2 failures), release mode 115.3 min (6 failures) — K-01 gate-3 half observed, not assumed. Five of the six release-mode failures are the listed table's (#140–#144); the sixth — `test_k06_open_spa_recovers_unloaded_lazy_chunk_after_frontend_replacement`, `playwright: net::ERR_NETWORK_CHANGED` — passed on the same tree in the PR run and is flagged flaky, raised as an Issue if it repeats on the next `main` run. Bound guards `test_eko125_k04/k05_*` on the pinned pair, mutations M0–M14 all killed (M0 by CI observation). Exceptions EKO-1-25/weakening-1, EKO-1-25/boundary-1, EKO-1-25/B-01; EKO-1-20/weakening-1 flagged for the human's revisit (C-6). `main`'s runtime stays red until #140–#144 land (C-4); `release.yml` bound #138.

- [x] **EKO-1-26** — Integrate the custom Keycloak image into the release flow (EKO-1-12/R-02 successor) (#118).
  *Done when:* the release-mode CI runtime job reaches its K-04 image guard green on a CI run — the checked-images family covers `localhost/eko-crm/keycloak:26.8.1-eko112` so no runtime test builds it in session; the release pipeline names the custom Keycloak image the route ADR-0004 requires; PR #135 rebased on this merge goes green.
  **Out of scope (explicit):** the boot-identity mechanism of PR #135; the remaining release-mode red tests #140-#144; `backup/` content; the ADR-0004 image-table row moves only through this task's gate 3.
  **Done 2026-11-14:** merged in [PR #157](https://github.com/TanerCRB/Eko_CRM/pull/157) as merge commit `3ca9195`, verified at `e70986a`: route A (fifth project image, accepted at gate 1 from the draft `EKO-1-26-keycloak-release-location-draft-2026-11-11.md`, recorded as the ADR-0004 addendum of 2026-11-14) — `ci.yml` and `release.yml` build/check/save/load/identity five images with `KEYCLOAK_ID` at every site, the harness override freezes `keycloak` (`image:`, `build: !reset null`, `pull_policy: never`) and mirrors `BACKUP_MANIFEST_KEYCLOAK_IMAGE`, `scripts/keycloak-bootstrap.sh` renders the same placement under `EKO_CHECKED_IMAGES` with cleanup armed on every trap, named exit and tail, `release-images.sh` pushes `ghcr.io/tanercrb/eko-crm/keycloak` (first GHCR push needs the human #99 access step) and the release composition names it by the run's own digest; `pulled-digests` is postgres-only. Guard observation delivered: step `No image built by the tests (K-04)` SUCCESS at `e70986a` ([run 43501516163](https://github.com/TanerCRB/Eko_CRM/actions/runs/43501516163) release-mode job) and the whole head green (ci + process-ci at `942d69b`). #135's rebase clause was overtaken by events — #135 merged first (2026-11-11); this task's branch carried its merged state through two `origin/main` merges with all gates re-run (PLAN-row resolution mechanical; the transitional prebuild subsystem removed under Exception EKO-1-26/weakening-1, human-named 2026-11-12). QA PROOF HOLDS: 19 mutations across two rounds, 18 killed, 1 EQUIVALENT (empty-operand guard inert on GNU rm — Exception EKO-1-26/M-R2e pending the human's acceptance at this gate); Guardian PASS×3, Reviewer PASS (Low R-01 refusal-path assertion gap → follow-up #172; Low R-02 build-bound ownership — disproof met: five builds completed with margin), Auditor PASS (U-01 package-access scope at the first push — human action). The composition carries the custom image by digest for deployment/rollback/restore as ADR-0004 (2026-11-06) requires; the first executed release naming it rides on the next human-pushed tag (#138 lineage). `main`'s runtime signal: the release-mode job is the task's own green; the composition job showed one transient bootstrap-deadline flake at `e70986a` attempt 1, green on rerun and at `942d69b` — raise an Issue only on recurrence. Exception EKO-1-12/R-02 discharged; its register entry removed in this commit.

- [x] **EKO-1-27** — Set the release.yml runtime job bound from the recorded suite durations so the next release tag's runtime job completes instead of cancelling (#138).
  *Done when:* the `runtime` job of `release.yml` carries `timeout-minutes` equal to the value decided at gate 1 (G-1, recommended 360 to match `ci.yml`'s C-5 jobs) and ≥ the longest completed duration of the same suite on this task's tree (EKO-1-25 recorded 126.4 / 122.6 min); a static bound guard (Analyst-named, house style `test_eko125_k04/k05_*`) passes and a planted wrong value fails it; the PR body states the value against the recorded durations observed on this task's CI runs (URL in the PR, first `main` run in the gate-3 PR); a duration reaching the bound returns the value to gate 1; no release tag is pushed by the task; everything in `release.yml` except the one bound is unchanged. Confirmation at the next human-pushed release tag: the runtime job completes, not cancelled (G-2).
  **Out of scope (explicit):** fixing runtime failures (#140–#144, closed); other release.yml job bounds; shortening/splitting the suite (EKO-1-25 C-3); pushing a tag or making a release (human-only); hang-detection beyond the bound value; EKO-1-20/weakening-1 (EKO-1-25 C-6).
  After EKO-1-25 (its C-4 deferred this Issue).
  **Done 2026-11-13:** merged in [PR #154](https://github.com/TanerCRB/Eko_CRM/pull/154) as a merge commit `105450a` (merge-commit, not squash — the pinned pair `044e957`..`bb5f855` verified reachable from `main`); verified at `728f204` (surface byte-identical from `ea4e3ab` through the EKO-1-28 merge-in; Guardian round 1 PASS on the merge diff). The bound 60→360 (C-1) with the one provenance comment (C-3); guards `backend/tests/static/test_eko127_k01/k02/k03_*.py` — 53 nodes, k01 a live invariant, k02/k03 pair-frozen — green locally and in CI; QA round 0: mutations M-1a/b/c, M-2b, M-3b and guard-gutting M-4..M-8 all killed (Base `bb5f855`, patches in the PR). K-04 (human, accepted at gate 2): PR run [43406013490](https://github.com/TanerCRB/Eko_CRM/actions/runs/43406013490) — `runtime-checked` 148.5 min, composition 154.1 min, completed not-cancelled under 360 on the merged suite; first `main` run at the merge [43416999762](https://github.com/TanerCRB/Eko_CRM/actions/runs/43416999762) — 147.7 / 155.7 min, both success (observed, not assumed). K-05 (human, accepted): origin tags still only `v0.1.0`/`v0.1.1`, no release run in the window, no tag pushed by the task. The release variant of the job stays untimed as a whole (C-2): the next human-pushed tag confirms, a follow-up Issue is due if its runtime job cancels. Guardian and Auditor PASS; Reviewer PASS with 3 Low → follow-ups #152, #153; exception EKO-1-27/boundary-1 entered in the exception register; role write-set gap #137 stands.

- [x] **EKO-1-28** — Committed regression guard for the bootstrap re-close failure branch (#119).
  *Done when:* a committed runtime test drives `open_gate`'s re-close-failure path (the
  `proxy re-close failed; listeners not confirmed closed` record and `exit 1`) through a
  forced-fail mode or stub hook, contrasted with the success path on the same mechanism; deleting
  the record call or the `return 1` turns that committed test red (qa3-3's ad-hoc stub result is
  reproduced in-tree); the shipped failure semantics of `scripts/keycloak-bootstrap.sh` are
  unchanged for every caller that does not set the hook; exception EKO-1-12/R-32 is removed at
  this task's gate 3.
  **Out of scope (explicit):** any other bootstrap branch's coverage; the secret-scan raw-format
  teeth (#120, EKO-1-29); behavior changes to the real restart path; CI bound changes.
  After EKO-1-12.
  **Done 2026-11-13:** merged in [PR #151](https://github.com/TanerCRB/Eko_CRM/pull/151) as `28196a1`:
  test-only hook `EKO128_FORCE_RECLOSE_FAIL` consulted only at the re-close point (pure addition
  `133/0`, shipped `if/else/return 1` byte-identical, reviewer-traced leak-bounded by `set -e`),
  `backend/tests/runtime/test_eko128_reclose_failed_branch.py` four cases (clause-content
  discrimination, unset/empty shipped path, healthy-composition reach boundary), `--self-test`
  9→13 reclose cases. Verification: guardian/reviewer/auditor PASS (reviewer Lows: budget carried
  at ~42.2 min per runtime job, sed-verify diagnosability); QA PROOF HOLDS — Q-1/Q-2/Q-3/Q-6
  independently killed with sha-witnessed reverts; Q-4/Q-5/Q-7 not run under host memory
  exhaustion (pre-hook control on the dev trail; the order and stub-fallthrough contrasts keep
  only the offline restart-count teeth) — accepted by the human at gate 2 with the merge; K-04
  closed by the PR-head run [43318789453](https://github.com/TanerCRB/Eko_CRM/actions/runs/43318789453):
  both runtime jobs pass, the four `test_eko128_*` IDs PASSED un-skipped in the listings.
  Exception EKO-1-12/R-32 removed by this check-off. Dev assumptions A-01/A-02 ratified at gate 2.

- [x] **EKO-1-29** — Give the tracked-additions secret scan raw-format teeth (#120).
  *Done when:* `SECRET_ENV_ASSIGNMENT` in `backend/tests/static/test_eko112_k06_synthetic_and_secret_free.py`
  flags raw `NAME=value` assignment shapes in scanned files (not only diff-form `+`-prefixed lines),
  proven by a committed plaintext plant turning the scan red and its removal turning it green, in a
  scanned path beyond `proxy/` if the plant design demands; the widened prefix set from EKO-1-12 stays
  intact; exception EKO-1-12/Q3-1 is removed at this task's gate 3; the Q3-2 formatter-drift half is
  re-checked against current main and recorded as already fixed or given its own carrier.
  **Out of scope (explicit):** changing what counts as a secret value beyond assignment shape; CI
  wiring; the runtime-side log scans.
  After EKO-1-12.
  **Done 2026-11-13:** merged in [PR #159](https://github.com/TanerCRB/Eko_CRM/pull/159) as `412fc81`
  (CI green at the head: static 2m33s, process-ci; runtime jobs skipping — paths outside their
  triggers). The predicate now enumerates every assignment candidate (zero-width wrapper; the
  leftmost-hold swallow that round 1 left — and that base's greedy match hid — is killed and
  pinned): raw `NAME=literal` shapes fire under each of the four EKO-1-12 prefixes across
  line-start, `;|&`, Unicode-separator, `env`/`-e`/`--env` (incl. attached) and quoted/comma-slot
  contexts; diff-form teeth kept (guardian's full-tree base-vs-head floor scan: 0 lost fires);
  self-reference hold narrowed to the statement-comma kwarg shape; linear prefilter and bounded
  quantifiers (worst adversarial probe 589 ms/320k, tree scan ~7 ms). 242 committed guard items
  (11 pre-existing + 116 + 65 + 50); QA M1..M7 killed one-mechanism-each, M8 behaviour-inert
  confirmed with timing; live plant `proxy/qa129-plant.sh` red naming lines [2,3] then green.
  Gate-2 human decisions: the `++`/`+++` glued-artifact family named as accepted-pass
  (`cc62826`, census 0, QA M5 proves the guard is its cause); the pre-existing realm-value CI
  traceback echo raised as follow-up #162. Ledger B-01..B-12 and the three supersessions
  (census 14→17, slot-exclusion rationale, order-insensitivity comment) ratified with the merge.
  Q3-2 recorded as already swept by PR #122. Exception EKO-1-12/Q3-1 removed by this check-off.

- [x] **EKO-1-30** — Separate live from record bound constants in the EKO-1-27 guards so a future retune moves named nodes only, not history (#152).
  *Done when:* a named retune-simulation test drives the imported violation functions with a bound ≠ 360 and every pair-frozen eko127 node stays green with no bare `AssertionError`, only docstring-classified must-move nodes redden; the guard docstring classifies every eko127 node must-move/must-stay-pinned and the simulation agrees node for node; the RAISE annotation no longer claims enforcement k02's claim node lacks (align: a new named plant rejects a rewritten provenance comment; drop: the sentence is gone); `BASE`/`HEAD`/recorded-360 and `release.yml` bytes unchanged, all existing plant names keep their verdicts.
  **Out of scope (explicit):** an actual retune (no duration has reached 360; closing condition: first reaching run); the pair-frozen ci.yml k05 family (retune-inert by construction); comment-content rules beyond C-3 (needs a new gate decision); a repo-wide live-guard sweep (finding none today, verified).
  After EKO-1-27 (its Reviewer findings R-01/R-02).
  **Done 2026-11-14:** merged in [PR #165](https://github.com/TanerCRB/Eko_CRM/pull/165) as merge commit `2125962` (not squashed; the pinned pair `044e957`..`bb5f855` verified ancestors of `main` by the Guardian — reachability no longer branch-dependent); verified at `ef80aa8` (all four evaluating roles read the QA checkpoint `e91de3f`; `ef80aa8` carries only a `ruff format` fix — the Guardian re-ran on the fix diff: whole-file AST-identity with a positive control, the ten QA-cited mutation refs re-verified at both SHAs, corrected list 261, 272, 289, 323, 340, 355, 383, 399, 417, 438). Gate 1: C-1..C-5 — G-1 A (live `BOUND`/`BOUND_LINE` + `RECORDED_*` in k01, k02/k03 import the record pair), G-2 A (drop — the RAISE overclaim sentence removed, mechanism stays exactly as #138 C-3 recorded), Q-A A (parameterized violation functions, no monkeypatch — import-time from-import binding made patching unsound, Analyst fact 7), Q-B A (machine-readable classification in k01's docstring: 55 lines, 1 `move` / 54 `pinned`, agreement test-enforced); scope lock `0ea38245d4168ade1ce05463d63f6748215535c3` accepted unchanged. Mechanism: `backend/tests/static/test_eko130_retune_simulation_separates_live_from_record.py` (9 nodes; `SIMULATED_BOUND = 300` applied through bound-defaulted signatures only — Guardian verified pytest's `getfuncargnames` exclusion) + `test_eko130_qa_contrasts.py` (5 nodes; one-element-changed reversals through the real callables) + `tests/doc-checks/EKO-1-30.sh` (real 5/5, `--self-test` 6/6 incl. M-6a/b/c). Static family 2086→2102 collected (eko127 53→55: the mixed value node split into live/record siblings + a derivation-equality node; all 53 pre-existing names and rejection fragments byte-preserved), QA surface 64→69 passed, ruff/mypy/format clean at the merged head; `.github/workflows/release.yml` untouched by every branch commit. QA: EKO-1-30/M-1a (1/64), M-1b (1/9; first attempt invalidated by a parallel restore, redone sequentially — disclosed), M-2 (5/9 + 16/58, R-01's exact 13 bare plant deaths reproduced in-tree), M-3 (2/2), M-4' (1/1 + paraphrase grammar), M-5 (21/46), M-7a (1/2), M-7b (1/28) — **all killed, none survived**; patches Base `5c9690d` in the PR description. Verdicts: QA PROOF HOLDS, Guardian PASS 0/0/0/0 (×2 incl. fix re-run), Reviewer PASS 7 Low, Security Auditor PASS 0/0/0/0 (conditional: new CI-gate script; premise correction: doc-checks are task-discipline-run, not workflow-wired). The M-1 criterion-text tension (K-01's symptom sentence assumes the Q-A B/C mechanics gate 1 rejected; the criterion's own Edges clause governs — wiring-only observability) was adjudicated concordantly by developer, QA, reviewer and Guardian and confirmed by the human at gate 2 with the merge; assumptions A-01..A-06 ratified with the merge. The 7 Reviewer Lows became follow-up Issues #166 (driver-loop coverage + k01 default direction + 9th unrun mutation), #167 (`SIMULATED_BOUND ≠ live` invariant), #168 (seam polish R-04..R-07); the CI format failure exposed a local-gate gap — recorded as #169. CI note: PR checks green at the merged head (`backend unit tests and static checks` 2m44s; `changes`/`layer check` red there are branch-deletion artifacts — `Invalid symmetric difference expression bf776ef...0cffe20`, same content passed both on `ef80aa8` run 43638010649); the first `main` push run (43638645194) was cancelled 2 s after start with empty jobs (same as 3ca9195's) — infrastructure pattern, main's green rests on the PR-head runs. This gate-3 PR carries the two cost rows the merge window missed (`code_developer-backend_2`, `verification_invariant-guardian_2`).

- [x] **EKO-1-31** — Stop CI tracebacks echoing realm secret values when the k06 realm scan fails (#162).
  *Done when:* a committed guard test drives the real k06 realm-scan machinery to a failing report over
  an in-memory realm carrying one synthetic planted secret and asserts the report names the field path
  and nowhere contains the value (reverting the reporting fix reddens the guard), proven together with a
  QA plant-and-remove cycle whose captured CI log shows the same on the static job; the scan still fails
  the planted realm, every existing k06 node keeps name and verdict, failure reports outside this family
  are unchanged, the new test's own synthetic values pass the k06 scans, the suite is green at the
  merged tip.
  **Out of scope (explicit):** the detection predicate and the raw-format scan (closed EKO-1-12/EKO-1-29
  decisions); a repo-wide traceback policy; runtime-side log scans (carried from EKO-1-29); the
  users-dict personal-data echo (ADR-0005 lens, own task); Actions log retention; pytest-version changes
  to failure-report rendering beyond the pinned 9.2.0 (analyst-proposed line approved at gate 1).
  After EKO-1-29.
  **Done 2026-11-15:** merged in [PR #175](https://github.com/TanerCRB/Eko_CRM/pull/175) as `842138d`
  (CI green at the head `84d845a`: backend static 2m49s, frontend/layer/process-ci pass, runtime jobs
  skipping — paths outside their triggers). Mechanism: `assert_no_forbidden_secret_fields` reports via
  `__tracebackhide__ = True` + explicit `raise AssertionError(path)` — QA's M1/M2 prove the two echo
  channels (frame-argument block ⇔ frame hide; rewritten breakdown ⇔ explicit raise) are orthogonal and
  each mechanism load-bearing; detection trio byte-unchanged. Committed guard
  `backend/tests/static/test_eko131_reporting.py` (18 nodes: subprocess failure-report capture — a new
  use of the proven house harness, converted from planned to executed by QA's mutation run — plus
  fire/hold, 242-id collection snapshot at `bf776ef`, family-scope parse of addopts+ci.yml, C9 fire/hold)
  + QA positive control `test_eko131_qa_contrast.py` (closes the vacuity vector QA found: under blanket
  `--tb=no` the absence claim passes while nothing renders; the control reddens). QA M1..M6 all killed
  with right-reason evidence (patches Base `e9c6453` in the PR description); K-05 CI plant-and-remove
  cycle: plant `88ddce4` → run [43736848440](https://github.com/TanerCRB/Eko_CRM/actions/runs/43736848440)
  static job red on `test_k06_every_export_secret_is_absent_or_an_environment_placeholder`, complete
  2,689-line log names `clients[0].secret` and contains the plant string 0 times (collateral:
  `test_eko112_k01` direct-access node also reddened by the plant client — recorded); removal `f083902`;
  green `84d845a`; record `docs/evidence/EKO-1-31/ci-plant-cycle-2026-11-15.md` (carried by this gate-3
  PR; `f083902` itself received no Actions run — anomaly disclosed there). Full suite 2296 passed at
  `1611c7b`, static 2121 incl. the control. Gate-1 decisions A/A/A + identifier ratified; scope lock
  `3e59204d4629e1b11eeb80f064bbcd8f53eafced` accepted unchanged and held through the PR. Gate 2 taken by
  the human through the merge itself (2026-11-15): dev assumptions A-01..A-05 accepted with the merge;
  K-05 accepted with the CI cycle record (provenance = the human's call per criterion text).
  Verdicts: QA PROOF HOLDS (F-1 criteria-text coupling, F-2 channel orthogonality), Guardian PASS
  0/0/0/0 ×2 (round 0 @ `1611c7b`; fix+merge re-run @ `6d74d42`, incoming eko127/130/132 verified
  orthogonal), Reviewer PASS 2 Low, Security Auditor PASS 1 Low — the two evaluators' converged residual
  (K-04 parse misses `env: PYTEST_ADDOPTS`, `--override=` equals form, `--showlocals` class — the locals
  channel wider than S-1) became follow-up #183; CI-side pre-fix contrast left optional per the evidence
  record. CI fix round 1: the QA checkpoint shipped an annotation defect (`tmp_path: pytest.TempPathFactory`)
  caught only by CI's mypy — fixed at `13b802e` (annotation-only, nothing else rode in, Guardian
  verified); process lesson: step 11a must re-run the type/lint gates on QA's files, not only
  weakening/leftovers. Mutation row: `docs/architecture/capabilities.md` (EKO-1-31); capability row for
  the report-shape silence raised here for the first time (QA's condition — K-05 artifacts now land).

- [x] **EKO-1-32** — Pin the retune simulation's driven-node coverage and bind every k01 `bound_violations` call site to its declared constant pair (EKO-1-30 R-01/R-02 + the 9th mutation, #166).
  *Done when:* `_drive` returns the driven id set and baseline/simulated nodes assert `driven == collected` — a truncated loop or silent `continue` fails a named test (QA mutation killed, recorded); new-`test_eko127_*`-module escape resolved per gate-1 variant (glob test fails, or documented deliberate freeze); QA mutations "record call site drops the `bound` argument" and "record call site names `BOUND`" each fail a named test; the `RECORDED_RAISE = raise_for(BOUND)` rewiring is run as a mutation and killed by the wiring AST node; `RECORDED_BOUND`/`BASE`/`HEAD`, plant names and verdicts, `release.yml` bytes and the Q-A A signature-parameterization mechanics unchanged.
  **Out of scope (explicit):** #167 and #168 items (own Issues; closing: scheduled); an actual retune (closing: first reaching run); the live node's own `bound` default (driver contract, Q-A A); repo-wide live-default sweep (Reviewer verified single site; closing: a future finding); pair-frozen ci.yml k05 family; comment rules beyond C-3.
  After EKO-1-30 (its Reviewer findings R-01/R-02).
  **Done 2026-11-15:** merged in [PR #177](https://github.com/TanerCRB/Eko_CRM/pull/177) as merge commit `9eaf75e`; verified at `3b10d0f` (QA checkpoint; mutation Base `59cd2ed` developer checkpoint — Guardian proved the two differ only by the QA contrast file + cost rows, every patch applies to both). Gate 1: K-01..K-07 all test-judged, G-1 A (`bound` required) + G-2 A (glob==MODULES) chosen by the human, fast lane approved (risk classes empty, no API surface, no unproven foundation — Architect skipped, record on #166); scope lock `bc3bdbef09941dc2cd98d317a85ee14d0489da2a` accepted unchanged, amended at gate 2 for A-01..A-04. Mechanism: `test_eko127_k01_*` (required `bound` + docstring), `test_eko130_retune_simulation_*` (`_drive` returns the driven set; both driving nodes assert `driven == collected`), new `test_eko132_coverage_bound_pair.py` (glob / requiredness / call-site scan) + `test_eko132_qa_contrasts.py` (5 mirrors). Static family 2102→2110 (2105 dev, 2110 QA), full static green in CI 2m31s; `release.yml` 0-line diff, `RECORDED_BOUND`/`BASE`/`HEAD` and all plant names/verdicts byte-preserved. QA: EKO-1-32/M-1 (2), M-1c (2 — mechanism removal; added after the Reviewer's hand-off so no named mutation stayed paper), M-2 (2), M-3 (1), M-4 (7), M-4b (2), M-5 (scan + mirror; the 9/9-green sim leg demonstrated R-02's value-blindness), M-6 (**the ninth mutation retired**, 3), M-7 (9 + doc-check anchor rc=1), M-8 (5), M-7a-repro (1/2, exact EKO-1-30 signature) — **all killed, none survived**; the eight EKO-1-30 labels reproducible on the post-task tree (2 re-run on disk, 6 cited through in-tree teeth). Verdicts: QA PROOF HOLDS, Guardian PASS 0/0/0/0, Reviewer PASS 5 Low, Security Auditor skipped (no trigger — skip row in the register). Gate 2: A-01..A-04 accepted with the merge by the human (amendments inside the criteria markers; A-03's red-side test owed — recorded as #181, merged without it by the human's decision). The 5 Reviewer Lows became follow-up Issues #178 (R-02/R-04/R-05 driven-surface fidelity), #179 (R-03 callee-alias scan), #180 (R-01 mirror literal vs retune day), #181 (A-03 contrast test); #167/#168 remain scheduled siblings. Mutation patches: [PR #177](https://github.com/TanerCRB/Eko_CRM/pull/177) description (inline hunks, Base `59cd2ed`). No recorded exceptions; no capability claim beyond the row below.
- [x] **EKO-1-33** — Stop EKO-2-01 runtime login tests failing intermittently on main CI (#186).
  *Done when:* cause named with evidence; a deterministic test fails before / passes after the fix; the three named K-04/K-05 tests pass in a loop and both runtime jobs are green on `main` in consecutive runs.
  **Out of scope (explicit):** weakening the product's strict token-expiry rule; loosening K-04/K-05 assertions; #183, #178, EKO-2-02; retry/re-run masking.
  After EKO-2-01; before EKO-2-02 gate 2.
  **Done 2026-11-17:** merged in [PR #190](https://github.com/TanerCRB/Eko_CRM/pull/190) as `06f8075` by the human on 2026-11-17; verified at `9708fce` (QA checkpoint of fix round 1; the PR head `eadc276` differs from it only by cost-register rows). Cause: the EKO-2-01 K-04/K-05 runtime carriers logged in with a 1-second access token; the OIDC stub truncates `iat` to the whole second, so a token had 0-1 s of life at minting, and the callback's strict no-leeway check (`exp <= now`, ADR-0003, unchanged under G-1 A) refused it on a slow runner. Fix, test code only (no change under `backend/app/`): `expired_logins` in `backend/tests/runtime/eko201/processes.py` logs in with a 6-second token, restores the 240-second lifespan, waits on the wall clock until the real `exp` has passed and asserts one access token per login; the three carrier files use it (G-2 A). Evidence: K-01 `test_eko133_k01_short_lived_login_is_refused_by_expiry_at_the_pre_fix_harness` with its 6-second contrast; K-02 `test_eko133_k02_short_lived_login_survives_a_slow_callback`, red at the pre-fix harness; K-03 `test_eko133_k03_callback_refuses_a_token_at_its_expiry_instant` pins the strict rule; QA's `test_eko133_qa_contrasts.py` (K-04 premise, K-05 refused once); `tests/doc-checks/EKO-1-33.sh` (no re-run step). Verdicts: QA PROOF HOLDS at `94d740c` and `9708fce`; Invariant Guardian PASS at `7c115af` and `9708fce`; Reviewer STOP at `7c115af` (R-01, thin timing margins in the new tests), fixed in round 1, PASS at `9708fce`; Security Auditor skipped (no trigger); Architect skipped (fast lane approved at gate 1). Gate 2: A-01..A-07 accepted (amendments inside the criteria markers, scope lock `76755b84`), K-06 judged met by the human, M-11 let through as a recorded exception. CI on `main`: [run 44049048871](https://github.com/TanerCRB/Eko_CRM/actions/runs/44049048871) at `06f8075` fully green, both runtime jobs included; [run 44056698733](https://github.com/TanerCRB/Eko_CRM/actions/runs/44056698733) at `949a97e` (the merge of #191) red in both runtime jobs with one test each, `test_k06_open_spa_recovers_unloaded_lazy_chunk_after_frontend_replacement` with `net::ERR_NETWORK_CHANGED` (#192, a separate flake), with no `__Host-eko_session` failure and all 90 runs of the EKO-2-01/EKO-1-33 login-carrier tests passed; the human accepted the "consecutive green runs" condition as met on that evidence on 2026-11-17. The local 20-iteration loop failed only on the pre-existing pool-exhausted 503 (#188, Exception EKO-1-33/K-06a). Mutation patches: [PR #190](https://github.com/TanerCRB/Eko_CRM/pull/190) description.

- [x] **EKO-1-34** — Stop the frontend-replacement runtime browser tests failing intermittently with `net::ERR_NETWORK_CHANGED` (#192).
  *Done when:* cause named with evidence; a deterministic test fails before / passes after the fix; the two named K-06 tests pass in a loop and both runtime jobs are green on the PR head and on `main` in consecutive runs; what the tests prove is not reduced.
  **Out of scope (explicit):** `__Host-eko_session` (EKO-1-33); changing frontend-replacement behavior; retry/re-run masking; loosening or skipping the K-06 assertions; #188 and runner load.
  After EKO-1-33.
  **Done 2026-11-19:** merged in [PR #197](https://github.com/TanerCRB/Eko_CRM/pull/197) as `de155ba` by the human on 2026-11-19; verified at `64a37b3` (QA checkpoint of fix round 1; the PR head `52e8c78` differs from it only by cost-register rows and evidence documents). Cause (K-01, judged by the human): the `fresh` fixture's `--force-recreate` gives the proxy a new veth, and its IPv6 link-local address leaving duplicate address detection landed inside `browser_login`'s first redirect, which Chromium aborts with `net::ERR_NETWORK_CHANGED` (pre-fix instrumented run 44169988387, `docs/evidence/EKO-1-34/pre-fix-probe-2026-11-17.md`). Fix, test harness only (no change under `backend/app/`, `frontend/`, `scripts/` or any workflow; K-07 `tests/doc-checks/EKO-1-34.sh`): `settle_host_network` in `backend/tests/runtime/eko134_host_network.py`, called right before `browser_login` in both K-06 tests, waits until every interface on the composition's bridges has left address detection, bounded at 10 s with a named `HostNetworkNotSettled`. Evidence: K-02 `test_eko134_k02_network_change_during_login.py` (red with `ERR_NETWORK_CHANGED` at the pre-fix harness, green at the fixed one, 5 of 5 on the Linux probe; Linux-only, skips on Docker Desktop, Exception EKO-1-34/weakening-1); K-03 `test_eko134_k03_one_time_login_fault.py`, QA's `test_qa_eko134_k03_redirect_fault.py` and the static `test_eko134_login_site.py`; K-04 fixed-tree loop 40 of 40 and 20 of 20 with 0 `ERR_NETWORK_CHANGED` against 5 in 40 pre-fix on the same image (`docs/evidence/EKO-1-34/fixed-tree-probe-2026-11-18.md`). Verdicts: QA PROOF HOLDS at `c075cf3` and `64a37b3`; Invariant Guardian PASS at `c1b311b` and `64a37b3`; Reviewer STOP at `c1b311b` (R-01, the K-02 tests raced address detection), fixed in round 1 (privileged DAD hold, Q-5 A), PASS at `64a37b3` (R-02 is #205); Security Auditor PASS at `c1b311b` and `64a37b3` (S-01, a probe redaction gap: the full-job artifact of run 44387692426 and the artifact of run 44169988387 were deleted, the round-0 artifact expires on 2026-12-18). Gate 2: K-01, K-02, K-04 and the PR-head part of K-05 accepted; A-01..A-10 and the infrastructure A-01/A-02 accepted (amendments inside the criteria markers, scope lock `7089b17c`); follow-ups #199–#206; the probe commits are kept as tag `EKO-1-34-probe-r2`. CI on `main`: [run 44523115642](https://github.com/TanerCRB/Eko_CRM/actions/runs/44523115642) at `de155ba` fully green, both runtime jobs included; [run 44532033531](https://github.com/TanerCRB/Eko_CRM/actions/runs/44532033531) at `416fa46` (the merge of #198, the next push to `main`) fully green, both runtime jobs included. Mutation patches: [PR #197](https://github.com/TanerCRB/Eko_CRM/pull/197) description and tag `EKO-1-34-probe-r2`.

- [x] **EKO-1-35** — Check the frontend API types (auth, customers, country list) against the backend OpenAPI document (#161).
  *Done when:* a CI check (or generation) fails when `SessionInfo`, a customer type, or the `country` code list disagrees with the OpenAPI document; renaming `SessionInfo.name` in the backend alone fails it; swapping one country code for a non-ISO pair fails it.
  **Out of scope (explicit):** choosing generation vs comparison; backend schema changes; runtime response validation; types for endpoints not yet built (they must join the check in their own Story).
  After EKO-3-01.
  **Done 2026-11-20:** merged in [PR #211](https://github.com/TanerCRB/Eko_CRM/pull/211) as `be0c5f7` by the human on 2026-11-20; verified at `92235e3` (QA's checkpoint; the PR head `2c05d89` differs from it only by cost-register rows). Mechanism (gate-1 G-1 A comparison, G-A..G-D A): a backend pytest contract check, `backend/tests/support/frontend_contract.py` (architecture-sensitive path, class pipeline, ADR-0001; G-ARCH-1 A), generates the OpenAPI document in-process from the app at the tested commit with every `APP_*` unset and reads `frontend/src/api/**/*.ts` as text through a fail-closed TypeScript-subset reader, so nothing crosses between `backend/` and `frontend/` (rule 7, ADR-0001 Constraint 3). It compares `SessionInfo` and the customer types field by field (K-01; new response fields the frontend does not declare pass, every other drift fails), the country list as a set with its 249 count and its default against `CustomerCreate.country` (K-02), and requires every exported type under `frontend/src/api/` to be checked or on the closed frontend-only list keyed by file (K-03); it runs in the unconditional `backend` CI job (K-04). The one allowed change of shape (K-05 *Domain*): the check found `ValidationProblem.detail` required in the frontend but optional in `HTTPValidationError`, fixed on the frontend side (`detail?:`), runtime behaviour held by the new `frontend/tests/customers.rejection.test.ts`; no file under `backend/app/` or `backend/migrations/` changed and no runtime dependency was added (K-05, K-07). Evidence: `backend/tests/static/test_eko135_k01_frontend_types.py` (D-2 via `::test_eko135_k01_backend_only_rename_fails_on_the_generated_document`), `test_eko135_k02_country_list.py`, `test_eko135_k03_export_coverage.py`, `test_eko135_k04_ci_unconditional.py`, the K-05..K-07 modules and QA's `test_eko135_qa_contrasts.py`; in CI at `2c05d89` the `backend` job ran 151 `test_eko135_*` tests, all passed, none skipped; the throwaway PR #212 with only the backend rename of `SessionInfo.name` was red in that job at `2c4247d` with 29 failures, all `test_eko135_*` (closed unmerged). Verdicts: QA PROOF HOLDS at `f08936b` (M-13..M-15 survived the developer's suite and are killed by QA's contrasts, checkpoint `92235e3`); Invariant Guardian, Reviewer and Security Auditor PASS at `92235e3`, the Reviewer's two Low findings are #209 (R-01) and #210 (R-02). Gate 2: every developer assumption accepted by the human on 2026-11-20 (backend A-01..A-07, frontend A-01), recorded as amendment lines under the criteria of #161 (scope re-locked, fingerprint `43f2b177`); no UNDECIDABLE; A-05 (an unknown schema keyword fails) and A-06 (the live base comparisons are inert once the check is in the base) were accepted with a test to be added before merge, and the PR was merged before those tests existed, so both are carried by #214. One recorded exception, EKO-1-35/weakening-1 (the six skip/xfail strings in the K-04 test; blocks again 2027-05-20), is entered in `docs/architecture/exception-register.md`. CI on `main`: [run 44720037337](https://github.com/TanerCRB/Eko_CRM/actions/runs/44720037337) at `be0c5f7` fully green, both runtime jobs included. Mutation patches: [PR #211](https://github.com/TanerCRB/Eko_CRM/pull/211) description.

- [x] **EKO-1-36** — Prove the two gate-2 behaviors of the frontend contract check with tests (#214).
  *Done when:* a test shows an unknown schema keyword on a checked component failing the contract check naming the type (contrast: each ignored keyword passes; removing the fail-closed branch fails it); the K-05, K-06 and K-07 live base comparisons are shown inert against a base that already contains `backend/tests/support/frontend_contract.py` and live against one without it, neither reading the moving `origin/main`.
  **Out of scope (explicit):** changing the ignored keywords or relaxing the fail-closed reader (A-07); changes to `frontend_contract.py` or to the existing EKO-1-35 tests; types for endpoints not yet built.
  After EKO-1-35.
  **Done 2026-11-21:** merged in [PR #223](https://github.com/TanerCRB/Eko_CRM/pull/223) as `bb1b8b8` by the human on 2026-11-21; verified at `5bf70f3` (QA's checkpoint; the PR head `e9357e0` differs from it only by cost-register rows). Tests only, no file under `backend/app/`, `backend/migrations/` or `frontend/` and no existing test changed (gate-1 G-1 A, G-2 A, G-3 A; fast lane). A-05 of EKO-1-35: an unknown OpenAPI schema keyword planted on `SessionInfo` at the component, a property and an `anyOf` member fails the contract check naming the type, each of the 21 ignored keywords in its place passes, and the ignored list equals that literal list (`backend/tests/static/test_eko136_k01_unknown_schema_keyword.py`, `test_eko136_k02_ignored_schema_keywords.py`; K-01, K-02). A-06 of EKO-1-35: each of the five gated live comparisons (K-05 paths, document and exports, K-06 guard, K-07 dependencies) is inert against the pinned base `be0c5f7`, which holds the checker, and live against its first parent `9ea5d7e`, on a head that is the pin plus one plant in a throwaway repository, with the same outcome whatever `CHANGESET_BASE` holds and the real repository untouched (`test_eko136_k03_gated_comparisons_on_pinned_bases.py`; K-03, K-04, K-06). The scope rule is a command with a planted-pair self-test (`backend/tests/support/eko136_scope.py`, `test_eko136_k05_scope_check.py`, QA's `test_eko136_qa_contrasts.py`; K-05, amended during implementation by the human as option A so that `docs/PLAN.md` may change by added lines only; scope re-locked, fingerprint `2ff4fd77`); on the PR pair it exits 0. In CI at `e9357e0` the `backend` job ran 170 `test_eko136_*` tests, all passed, none skipped (K-04, QA's UNDECIDABLE decided by that log). Verdicts: QA PROOF HOLDS at `2349f31` (two mutations of the K-05 amendment survived the developer's suite and are killed by QA's contrasts); Invariant Guardian and Reviewer PASS at `5bf70f3`; Security Auditor not triggered (no risk class). Low findings carried as follow-ups: #220 (Reviewer R-01, the `k05-document` case runs the pinned app under the live dependency set), #221 (QA Q-01, the scope check judges paths only), #222 (the environmental `test_eko131_*` temp-directory flake). No recorded exception. CI on `main`: [run 44903825533](https://github.com/TanerCRB/Eko_CRM/actions/runs/44903825533) at `bb1b8b8` fully green, both runtime jobs included. Mutation patches: [PR #223](https://github.com/TanerCRB/Eko_CRM/pull/223) description.
- [x] **EKO-1-38** — Stop the pool-exhausted runtime test answering 503 under load by establishing its precondition by observation (#188).
  *Done when:* the cause is reproduced by a named test with a controlled one-request delay (or ruled out with evidence, and a new Issue raised); the test waits until all requests are on the pool by observation instead of `time.sleep(0.2)` and passes with that delay; assertions, bounds and the 0.5-s pool timeout unchanged, no retry; both runtime CI jobs green at the PR head with the local loop recorded as evidence (K-06 as amended during implementation; the residual cause is #228); no change under `backend/app/`.
  **Out of scope (explicit):** changes under `backend/app/` (a new Issue if the cause is in the application); the EKO-1-33 login fix; runner/host tuning; retry, skip, loosened bounds; other flaky tests (#192).
  After EKO-1-33; before 2026-12-16 (Exception EKO-1-33/K-06a).
  **Done 2026-11-22:** merged in [PR #229](https://github.com/TanerCRB/Eko_CRM/pull/229) as `b099acc` by the human on 2026-11-21; verified at `81048f8` (the round-2 fix checkpoint; the PR head `1b8b5ea` differs from it only by cost-register rows). Tests only, nothing under `backend/app/`, `backend/migrations/`, `frontend/` or `backend/tests/runtime/conftest.py` (fast lane; gate-1 G-1..G-5 A). Done 1(a) holds: with the old fixed 0.2-s settle and one request sent late, that request answers 503 from its bounded `find` inside the hold (`backend/tests/runtime/eko201/test_eko138_k01_late_request.py`, `[refresh-on-time]` and `[refresh-late]`; K-01). The carrier `test_k04_pool_exhausted_responsive_identity_server_serves_every_request` (`[on-time]`, `[one-late]`) now waits by observation, through `backend/tests/support/eko138_observed_app.py`, until the holder's refresh is unanswered at the stub and nine requests are in the waiting phase, places blockers following the observed holder, and asserts they overlap the unanswered refresh with both pools full (K-02, K-03); its four original assertions, the 2.0-s delay, the 1.5-s hold, `BOUND` and the neighbouring tests are byte-identical (K-04), and a failing run logs the server-side record so a CI red can be attributed. QA's contrasts `test_eko138_qa_holder_on_b.py` and `test_eko138_qa_waiting_not_arrived.py` (with `tests/support/qa138_slow_lock_app.py`). In CI at `1b8b5ea` both runtime jobs ran every EKO-1-38 runtime test, all passed, none skipped (K-06 as amended). A second cause found during implementation — a 503 from `find` before any blocker exists, under host load (5 of 9 local loop iterations) — is outside this task by the human's decision and tracked in #228. Verdicts: QA PROOF HOLDS at `8c1e5e4`, `9fcd4d8` and `81048f8`; Invariant Guardian PASS in all three rounds; Reviewer STOP at `348d80b` (R-01 Medium, R-02 Low) and at `9fcd4d8` (R-03 Medium), PASS at `81048f8` — two fix rounds, the round limit. Gate 2 (the human, 2026-11-22): K-06 met by the CI record; K-07 answered (the EKO-1-33 pre-wait acts only through pool warmth and the gap between the sends and the holder's refresh start); K-04 and K-05 accepted as judged by the guarded-line and path checks rather than in-tree tests; the Reviewer's U-01 accepted (six pool-exhausted scenarios per runtime job instead of one); A-01..A-07 accepted (scope re-locked, fingerprint `87e33ece`); Exceptions EKO-1-38/mutation-1 and -2 (surviving mutations M-R01 and M-R03; block again 2027-05-21) entered in `docs/architecture/exception-register.md`. CI on `main`: [run 44960262167](https://github.com/TanerCRB/Eko_CRM/actions/runs/44960262167) at `b099acc` fully green, both runtime jobs included. Mutation patches: [PR #229](https://github.com/TanerCRB/Eko_CRM/pull/229) description.

- [x] **EKO-1-37** — Replace EKO-1-01's seven scratch-script proofs with a tracked document check (#226).
  *Done when:* `tests/doc-checks/EKO-1-01.sh` is accepted by the evidence chain, carries one check per criterion K-01..K-07 of #6 (history-pinned for the change-set criteria, K-04 acceptance-by-human left to judgement), each shown to fail on its contrast and mutation; the documentation PR removes the seven `EKO-1-01/EC-K-0n` exceptions and `exception-check.sh` passes.
  **Out of scope (explicit):** renewing the exception dates (human's own PR); changing ADR-0001/0002 or the registers; changing `scripts/evidence-chain.sh`; re-litigating EKO-1-01's decisions.
  After EKO-1-01.
  **Done 2026-11-21:** merged in [PR #231](https://github.com/TanerCRB/Eko_CRM/pull/231) as `139711b` by the human on 2026-11-21; verified at `ecb8e1f` (fix round 1 checkpoint; the PR head `4357bfd` differs from it only by cost-register rows). `tests/doc-checks/EKO-1-01.sh` judges EKO-1-01's own merged commits (base `34c9071`, head `8398cfc`, merge `adbb152`), never the working tree or `origin/main`, and prints PR #30's seven `K-n — test:` names as the labels of its result lines: on `main` at `139711b` it gives `35 passed, 0 failed, 0 skipped`, and `scripts/evidence-chain.sh chain` for Issue #6 and PR #30 is `clean — 7 criteria` (seven findings with the file removed from the index). Every PR #30 mutation and every #6/PR #30 contrast, applied as a throwaway commit on `8398cfc`, turns its own criterion's check red (41 document mutations and 3 rebuilt histories); a depth-1 clone, a bad `--base`/`--head`/`--merge` and a helper that cannot read the pinned registers exit 2. Verdicts: QA PROOF HOLDS at `137c4fb` and `ecb8e1f`; Invariant Guardian and Reviewer PASS at both; Security Auditor not run (no risk class). Fix round 1 (the human's choice, no STOP): Q-01 pipefail with a pipe into `grep -q` (48/2100 false misses under load before, 0/2100 after), R-01, R-02. Gate 2: K-05 confirmed; K-06 amended to allow the reservation lines in `docs/PLAN.md` and, with K-07, judged by the human; assumptions A-01..A-09 accepted (scope re-locked, fingerprint `627c3d04`). Recorded exceptions EKO-1-37/M-07 and M-11 (redundant mechanisms; block again 2027-05-21) are entered in `docs/architecture/exception-register.md`; the seven `EKO-1-01/EC-K-0n` entries leave it. Follow-up: #230 (QA Q-03). Not run in CI (the pinned commits are absent from a depth-1 checkout) and not run under Linux bash. Mutation patches: [PR #231](https://github.com/TanerCRB/Eko_CRM/pull/231) description.
- [x] **EKO-1-39** — Make EKO-1-01's document check prove the names PR #30 quotes, not its own constants (#230).
  *Done when:* a tracked check fails, naming the unmatched name, when an L-label is renamed and PR #30's name for it is left only in a comment (M-EC-b) or loses one word (M-EC-a); it fails when EKO-1-01.sh exits non-zero; it shows EKO-1-01.sh exits exactly 2 on a real depth-1 clone and 0 once that clone is unshallowed, so `die` exiting 0 (M-14) is caught on its own. It passes on unmutated `main`, the PR records each mutation as killed, and Issue #6, PR #30, EKO-1-01.sh's output and every other doc-check and process script are unchanged.
  **Out of scope (explicit):** changing Issue #6 / PR #30 records; CI execution of doc-checks or checkout depth; applying the guard to other doc-checks (follow-up Issue).
  After EKO-1-37.
  **Done 2026-11-22:** merged in [PR #234](https://github.com/TanerCRB/Eko_CRM/pull/234) as `635259d` by the human on 2026-11-22; verified at `fe5b599` (the merge of `main` after fix round 1; the PR head `dadd279` differs from it only by one cost-register row). `tests/doc-checks/EKO-1-39.sh` runs `tests/doc-checks/EKO-1-01.sh` and compares the labels of the `ok` lines it prints with PR #30's seven `K-n — test:` names as exact strings, both ways (gate-1 G-1 A, G-5 A); it fails on a non-zero exit of EKO-1-01.sh and proves that a throwaway `file://` clone verified shallow makes EKO-1-01.sh exit exactly 2, and 0 once unshallowed; `--pr-body <file>` adds the byte comparison of the list with PR #30's body (only that run prints K-02's PR #30 name, Reviewer R-01), and `--self-test` (45 cases) shows each contrast failing in throwaway clones, the repository untouched before, during and after (K-07, raw-byte hash, Reviewer R-02). On `fe5b599`: plain and `--pr-body` runs 7 passed, EKO-1-01.sh 35 passed; self-test 45 of 45 at `78e8428` (tests identical); 20 parallel runs green. M-EC-b names only K-05's PR #30 name; M-14 fails only `EKO-1-39 K-04 depth-1 clone exits 2`. Verdicts: QA PROOF HOLDS at `ba896c7` and `c053ba2` (M-4, M-11b and M-17 survived the developer's suite and are killed by QA's contrasts); Invariant Guardian PASS at `06331b5`, `78e8428` and `fe5b599`; Reviewer PASS at `06331b5` (R-01, R-02, Low, fixed in round 1 on the human's choice) and at `78e8428`; Security Auditor not run (no risk class). Gate 2: K-05 and K-06 amended to be judged by the human on QA's comparisons (G2-1 A); assumptions A-01..A-05 accepted (scope re-locked, fingerprint `9a21b6bb`). G-4 A: the chain no longer catches M-EC-a for EKO-1-01 (note on the mutation row of EKO-1-37). No recorded exception. Follow-up: #235 (sub-check names with an apostrophe are shell-quoted, so the chain cannot link them). Not run in CI (G-2 A) and not run under Linux bash. Mutation patches: [PR #234](https://github.com/TanerCRB/Eko_CRM/pull/234) description.
- [x] **EKO-1-41** — Make the sub-check names `tests/doc-checks/EKO-1-39.sh` prints linkable by the evidence chain (#235).
  *Done when:* a PR body quoting `EKO-1-39 K-01 no ok label outside PR #30's seven` and `EKO-1-39 K-02 reference list is PR #30's seven names` exactly as printed passes `scripts/evidence-chain.sh chain` for those lines, and the same names with one character changed still fail; the printed names, the `7 passed` result and the self-test are unchanged; every task that passes the chain today still does; no other doc-check is left with an unlinkable printed name unmentioned.
  **Out of scope (explicit):** editing PR #234, Issue #230 or the EKO-1-39 plan entry; renaming the printed names; moving doc-checks into CI.
  After EKO-1-39.
  **Done 2026-11-23:** merged in [PR #241](https://github.com/TanerCRB/Eko_CRM/pull/241) as `1e30aab` by the human on 2026-11-23; verified at `0c7af6a` (the PR head `cd805a8` differs from it only by cost-register rows). Lines 46-47 of `tests/doc-checks/EKO-1-39.sh` are written as double-quoted literals instead of `'"'"'` shell quoting, so the bytes the file holds equal the bytes it prints (gate-1 G-1 A; `scripts/evidence-chain.sh` unchanged), and `tests/doc-checks/EKO-1-41.sh` (on demand; `--self-test` 26 cases, `--k05-search`) proves the link, its contrasts, the unchanged printed names and the unchanged PR #234 chain. **Re-link of PR #234 (G-2 A; PR #234 itself is not edited):** the two names `tests/doc-checks/EKO-1-39.sh` prints, `EKO-1-39 K-01 no ok label outside PR #30's seven` and `EKO-1-39 K-02 reference list is PR #30's seven names` (the K-02 name from the `--pr-body` run), now link in `scripts/evidence-chain.sh chain` for Issue #230's K-01 and K-02 respectively: with PR #234's K-01/K-02 test lines replaced by these two names, the chain gave 2 findings ("which no test file contains") at `4b7c2e4` and `clean — 7 criteria, 0 warning(s)` at `0c7af6a` (sub-check `EKO-1-41 K-01 the printed names link and the chain is clean`; recorded run in the PR #241 description). On `0c7af6a`: `EKO-1-41 doc-check: 9 passed, 0 failed` (4 passed, 4 failed at `4b7c2e4`); EKO-1-39.sh plain and `--pr-body` runs 7 passed with byte-equal labels and `--self-test` 45 of 45 with byte-equal case names, at both commits. Verdicts: QA PROOF HOLDS at `aa72564` (F-01, Low); Invariant Guardian PASS at `0c7af6a`; Reviewer PASS at `0c7af6a` (R-01, Low); Security Auditor not run (no risk class); Architect skipped (fast lane, approved at gate 1). Gate 2: K-04 amended to allow the plan-number reservation (scope re-locked, fingerprint `f082d84b`); K-05 accepted on the recorded search (only EKO-1-39.sh:46-47 were escaped printed names); no assumptions; no recorded exception. Follow-ups: #239 (F-01 + R-01: EKO-1-39's K-07 snapshot goes red when a sibling worktree commits), #240 (self-test gaps in EKO-1-41.sh; no search pattern for a backslash before a backtick). Not run in CI and not run under Linux bash. Mutation patches: [PR #241](https://github.com/TanerCRB/Eko_CRM/pull/241) description.
- [x] **EKO-1-40** — Stop the pool-exhausted runtime test answering 503 from its find checkout under host load (#228).
  *Done when:* the cause is settled in the Issue, by a named test under `backend/tests/runtime/eko201/` that applies a controlled per-checkout delay on the refresh holder's process and fails with a 503 from the `find` checkout before any blocker, or by recorded evidence that rules it out and names the real cause (then a new Issue, no test change); if confirmed, `test_k04_pool_exhausted_responsive_identity_server_serves_every_request` passes with that delay applied without loosening any assertion or bound and without a retry, the delay test against the old body stays the red contrast, a local 20-iteration loop under load is green and both runtime CI jobs are green at the PR head; nothing under `backend/app/`, `backend/migrations/` or `frontend/` changes.
  **Out of scope (explicit):** the fixed-settle cause (EKO-1-38); changing `POOL_TIMEOUT_SECONDS`, probe cadence or pool size (needs an Architect decision); retries or loosened bounds in the test; renewing Exception EKO-1-33/K-06a (the human's decision).
  After EKO-1-38; before 2026-12-16 (Exception EKO-1-33/K-06a).
  **Done 2026-11-24 (G-1 A, accepted limit):** merged in [PR #246](https://github.com/TanerCRB/Eko_CRM/pull/246) as `662212f` by the human on 2026-11-24; verified at `921b05e` (the merge of `main` after QA's checkpoint; the PR head `520a640` differs from it only by one cost-register row). The cause is confirmed (Definition of done 1, branch a) by `backend/tests/runtime/eko201/test_eko140_k01_checkout_delay.py`: a 0.2-s per-checkout hold on the refresh holder's process makes the unchanged carrier body (as at `b099acc`) answer 503 from the non-retried `find` checkout before any blocker (signature S in 30 of 30 runs, and on both CI runners); all four recorded real loaded reds carry S. No test-only send schedule survives that delay within the guarded bounds (`docs/evidence/EKO-1-40/fix-attempts-2026-11-22.md`), so the carrier is unchanged and the dependency is an accepted limit; Exception EKO-1-33/K-06a was renewed by the human to 2027-02-16. K-03 and K-04 were amended to not applicable under G-1 at gate 2; K-05/K-06 are held by `backend/tests/runtime/eko201/test_eko140_qa_k05_k06_guards.py`. Gate-2 decisions are in the PR description and on #228; Reviewer R-02 is followed up in #248.

- [x] **EKO-1-42** — Complete the app shell against P2: every destination in the sidebar, breadcrumb, customer search trigger, profile avatar and role (#344).
  *Done when:* frontend tests prove: the main navigation holds Pulpit, Mój dzień, Klienci, Wizyty
  and Zadania in that order, plus Kalendarz Google last for sessions holding `rep` only, with exactly one `aria-current` item per path (contrast: `/moj-dzien`
  does not mark Wizyty); the reminders count sits on Zadania with EKO-4-05's description and
  no-badge rules (contrast: Pulpit carries none); the topbar shows "Pulpit › <section>" and a
  "Znajdź klienta" button that lands on `/klienci` with focus in the search field and no term in
  the location (ADR-0005-C13); the profile shows initials and one role line from `roles`
  (contrast: rep+manager shows "Kierownik"); the welcome panel is gone; the ≤700px menu behaves
  as before; only the assertions pinning one sidebar item or the "/" badge are amended, none
  deleted; no backend change.
  **Out of scope (explicit):** P2 packages 2–5 (#345, #346, #347, #348); the Zespół item until its screen exists; a
  Kalendarz Google item for sessions without `rep`; P2's demo material and `.field-note`; the `/` shortcut;
  role-dependent nav hiding; reminders rules (EKO-4-05) and retry (#322); any API change; a formal
  accessibility audit.
  After EKO-4-05.
  **Done 2026-12-08:** merged in [PR #351](https://github.com/TanerCRB/Eko_CRM/pull/351) as `695109909c8a17ee340ff281658785f57dfd8e17` by the human on 2026-12-08; verified at `fb851348197d98fa6da046a848a9eab9f5479e72` (the PR head `40d067c4738ae377b495a900a93662f824553453` differs from it only by cost-register rows), with every required check green at the head, including both runtime jobs and `backend/tests/runtime/test_k01_frontend_shell_browser.py` (six sidebar items; Shift+Tab from the menu button lands on "Kalendarz Google"). This entry is rewritten from the Issue's proposed entry after C-1 A (a sixth item, Kalendarz Google, for `rep` sessions only), which the reservation predated (Reviewer R-02). Gate 1 accepted G-1..G-8 A, C-1 A, C-2 A and C-3 A (three more test files amended under Definition of done 15); the weakening check's finding on `eko405-k06-reminders.test.tsx` went back to the developer, who inlined the assertions instead of recording an exception. The criteria are held by `frontend/tests/eko142-k01-navigation.test.tsx`, `eko142-k02-where-am-i.test.tsx`, `eko142-k03-count-on-zadania.test.tsx`, `eko142-k04-find-customer.test.tsx`, `eko142-k05-profile.test.tsx`, `eko142-k06-no-new-requests.test.tsx`, `eko142-r01-abandoned-find-customer.test.tsx` and QA's `eko142-qa-k02-calendar-without-rep.test.tsx`, `eko142-qa-k05-placeholder-hidden.test.tsx` and `eko142-qa-r01-back-forward.test.tsx` (all under `frontend/tests/`). The Reviewer's R-01 (a "Znajdź klienta" request abandoned before the lazy customer list mounted focused the search on a later arrival) was fixed in fix round 1 by `useSearchFocusExpiry` in `frontend/src/features/customers/searchFocus.ts`. QA's mutations are M-EKO-1-42-01..39 in the mutation register, all killed by the final suite; M-EKO-1-42-32 (the placeholder avatar not hidden) survived the developer's suite and is killed only by QA's placeholder test, and the locale half of K-05 M5 is an equivalent mutation and was not run. At gate 2 the human accepted K-07 (visual fidelity to P2) by their own look at 1280px and at ≤700px, with no screenshots attached, and the developer's assumptions A-01..A-07, amended into the criteria on #344; A-02 (`/klienci/` lands on exactly `/klienci`) has no test. No exception was recorded. Follow-up packages: #345, #346, #347, #348.

- [x] **EKO-1-43** — Stop logout from sometimes starting the next login from the page the user left (#352).
  *Done when:* cause named with evidence; a deterministic test fails before / passes after the
  fix; the K-03 logout test passes in a loop and both runtime jobs are green on the PR head and on
  `main` in consecutive runs; the K-03 assertion `return_to=%2F` after logout is not loosened.
  **Out of scope (explicit):** loosening the K-03 return-path assertion; retry/re-run/xfail
  masking; other runtime flakes (EKO-1-33, EKO-1-34); changing the backend logout contract unless
  the cause requires it (then a gate-1 decision); return-path behavior of expired-session 401s.
  After EKO-2-01.
  **Done 2026-12-09:** merged in [PR #363](https://github.com/TanerCRB/Eko_CRM/pull/363) as `f2f64bd163395d1ab41b1fad8d323973838bd6ec` by the human on 2026-12-09; verified at `a7a7a5a915f820200e52e9a631d94fe230ea7b14` (QA checkpoint of fix round 1; the PR head `80f1965f51b4ecd5c5f1d5026a486ef5ea4b6763` differs from it only by two cost-register rows), with every required check green at the head, including both runtime jobs. Cause (K-01, accepted by the human after the merge): a shell request in redirect mode that answers 401 after the backend has ended the session calls `redirectToLogin()` (`frontend/src/api/client.ts`), and its navigation cancels `useLogout`'s load of `/`; shown by a forced reproduction with initiator stacks that gives exactly CI's login list, in [`docs/evidence/EKO-1-43/README.md`](evidence/EKO-1-43/README.md) (0 of 20 natural local reproductions; no CI run was instrumented). Fix (gate-1 route A): an in-memory latch in `frontend/src/api/client.ts`, set by `logout()` in `frontend/src/api/auth.ts` before the POST and released only on a failed logout; while it is set a redirect-mode 401 starts no login, and a page restored from the back/forward cache with the latch set is loaded as `/` again (Reviewer R-01, fix round 1). Held by `frontend/tests/features/session/useLogout.eko143-k02-held-401.test.tsx`, `useLogout.eko143-k05-expired-session.test.tsx`, `useLogout.eko143-r01-page-restore.test.tsx` and QA's `useLogout.eko143-qa-latch-release.test.tsx`, `useLogout.eko143-qa-page-restore.test.tsx`, the composed-browser `backend/tests/runtime/test_eko143_k02_logout_held_401.py` (red on the pre-fix tree), and the guards `backend/tests/static/test_eko143_k06_k07_guards.py` and `test_eko143_qa_ci_retry.py`. QA's mutations M-EKO-1-43-01..23 are in the mutation table; M-05, M-08 and M-16 survived the developers' suites and are killed by QA's tests, M-22 is an equivalent mutation. At gate 2 (recorded after the merge): K-03 amended to not applicable (route A); K-04 amended — the planned CI probe loop was dropped, K-04 rests on both runtime jobs green at the PR head and two consecutive green runs on `main`; scope re-locked at `8f21436bd96551cb31ef56e518b7dee48f9a6618`. Developer assumptions A-01..A-06 (backend) and A-01..A-05 (frontend) are in the PR description. Exceptions EKO-1-43/weakening-1, EKO-1-43/weakening-2 and EKO-1-43/reviewer-1 (a cancelled load of `/` after a successful logout). Follow-up: #362 (customer-screen frontend tests time out at 5 s under host load).

- [x] **EKO-1-44** — Stop customer screen frontend tests timing out at 5 s when the host is busy (#362).
  *Done when:* cause named with timing evidence; under a stated controlled load (L-8) the pre-fix
  tree is red in the customer tests and the fixed tree's customer failures are at most a tenth of
  the pre-fix tree's in the same alternating sitting, and with no deliberate load the fixed tree
  has none and its slowest customer test is at most 5 s; no retry, skip, weakened assertion or
  blanket timeout raise; `pnpm test` green in CI.
  **Out of scope (explicit):** EKO-1-43 logout latch; runtime (Docker) flakes; retry/skip/global
  timeout raise; tests outside `frontend/tests/features/customers/*` unless the evidence shows the
  same cause; host tuning; application behavior changes; zero failures and a 3500 ms slowest test
  at L-8 (#371).
  After EKO-1-43.
  The Issue's *Definition of done* was amended on #362 at gate-1 return 1 (2026-12-10, R1-1 A:
  load L-8 instead of L-22), at gate-1 return 2 (2026-12-11, R2-1 A: a production change admitted
  only by the K-01 (v) measurement) and after round 6 (2026-12-11, decision A: K-02 and K-03
  rewritten to the measured result, the original L-8 targets moved to #371); its criteria were
  amended again at gate 2 (2026-12-13: assumptions A-01..A-10 and the K-05 guard's A-01/A-02
  written under their criteria). The *Done when* and *Out of scope* lines above are the Issue's
  amended proposed plan entry, replacing the reservation's text.
  **Done 2026-12-13:** merged in [PR #382](https://github.com/TanerCRB/Eko_CRM/pull/382) as `3e136779578199cff936c239a7c51fbcaf261657` by the human on 2026-12-13; verified at `98c79a4da32a59897b6b5d006753f6f4bbd43f1d` (QA's checkpoint after fix round 2; the PR head `7102937bacf1229f96a2a26b3ec3fbac9aa89ac0` differs from it only by a merge of `main` bringing documentation and `.gitignore`, and cost-register rows, no code and no test), with every required check completed green at the head: the required "frontend unit tests" job ran 165 files and 1412 tests, 0 skipped (K-07); the image and runtime jobs were skipped by path filter. **No production change:** `git diff ed3fac5 98c79a4 -- frontend/src` is empty, and `frontend/package.json`, the lock file and `frontend/vite.config.ts` are unchanged. Cause (K-01, accepted by the human at gate 2): specific customer tests are slow in themselves and host CPU contention stretches them past 5 s, plus each file's first-test cold start; worker over-subscription is rejected by its numbers (one file alone on one worker is still red); the K-01 (v) attribution on the tests-only tree put no `frontend/src/` component at the 10% admission line (highest `useMountFocus.ts` 3.49%, `SelectField.tsx` 3.04%; jsdom 55.82% weighted), so the admission list is empty, K-01 (vi) and K-06 (c) are not applicable by measurement and #367 stays open in full ([`docs/evidence/EKO-1-44/2026-12-10.md`](evidence/EKO-1-44/2026-12-10.md), [`2026-12-11.md`](evidence/EKO-1-44/2026-12-11.md) and the per-test CSVs beside them). The fix is in the tests: focus-and-paste field helpers that fail at a non-editable field (`frontend/tests/support/customers-fields.ts`, Reviewer R-02), `beforeAll` warm-ups that move each file's cold start out of the measured test (`frontend/tests/support/customers-warm.ts`), a three-country double of `countryOptions` in the form tests, narrowed presence queries and `userEvent` with no delay. K-02 and K-03, QA's sitting at `77dcd18` on one 16-core Windows machine, recorded in the PR #382 description: at L-8 the pre-fix tree was red in 10 of 10 runs, P = 539 against F = 34 (340 ≤ 539); in five no-spinner pairs the fixed tree was red in 0 of 5 with its slowest customer test at 3212 ms, the pre-fix tree red in 5 of 5 at 5038 to 5419 ms. Held by `frontend/tests/features/customers/eko144-fields-helper.test.tsx`, `eko144-countries-double.test.ts`, `eko144-warm-list-and-form-leave-nothing.test.tsx` and QA's `eko144-qa-k06b-real-country-list.test.tsx`, `eko144-qa-warm-sheet-leaves-nothing.test.tsx`, `eko144-qa-reassign-limit-text-once.test.tsx`, and by the K-05 guard `backend/tests/static/test_eko144_k05_suite_settings.py` (the suite's timeout, retry and run settings and the CI "Unit tests" step); K-04: `scripts/weakening-check.sh` reports only the two recorded exceptions and no customer file lost a test (397 to 414 tests, plus QA's). Verdicts: QA PROOF HOLDS at `5c4d8e1` (K-01 and K-02 undecidable) and at `a4e631e`; after `main` moved (EKO-3-14, merge `fcc8a08`) and a re-verification pass, QA PROOF IS EMPTY at `760816c` (fixed tree red in 2 of 5 no-spinner pairs, slowest 6360 ms, on a host 86 to 100% busy; M41 survived), answered by fix round 2, the last allowed; QA PROOF HOLDS at `77dcd18` with K-02 undecidable; Invariant Guardian PASS at `c436028`, `a4e631e` and `98c79a4`; Reviewer STOP at `c436028` (R-01 Medium: the K-05 guard read only the first `test` block; R-02 Low), PASS at `a4e631e` (R-03 Low) and at `98c79a4` (R-04, R-05 Low); Security Auditor not run (no risk class). Gate 2 (the human, 2026-12-13): K-01 accepted as the causal conclusion of (i) to (iv); K-02 passes — the four flagged L-8 failures (`qa-double-submit.test.tsx:71` in pre-04 and pre-10, the `beforeAll` hook expiries in fix-03 and fix-09, the Testing Library `waitFor` expiry in fix-09) are listed and do not invalidate their runs, a `beforeAll` hook expiry counts as one failure per file, so (b) is 340 ≤ 539, and the (c) contrast clause is taken as met, the pre-fix tree being red in every run of both settings; assumptions A-01..A-10 and the K-05 guard's A-01/A-02 accepted and written under their criteria (scope re-locked, fingerprint `c801001c`); R-04 and R-05 let through to #383. Earlier decisions: R-03 let through to #375 (2026-12-12); a `vi.waitFor` expiry outside the customer files under L-8 is listed, not counted (2026-12-12); M41 routed to #381 (2026-12-13). QA's mutations are M-EKO-1-44-01..56 in the mutation register (M-EKO-1-44-55 written but not run): M41 survived (a wait raised through a constant is invisible to the K-04 carriers, #381); M12, M43, M46, M49, M51 and M54 survived the screen tests and are killed only by tests added for them. Recorded exceptions EKO-1-44/weakening-1 and -2 (blocks again 2027-05-13). Not done: no production change (empty admission list); #367 stays open; the L-8 zero-failure and 3500 ms targets moved to #371 — at L-8 the fixed tree still had 34 customer failures and a slowest customer test of 6413 ms. Not proven: anything beyond one Windows machine, CI under load or Linux/macOS; the pairs ran on a host the human had quieted (17 to 98% busy); the measured tree lacks QA's last test file (evidence identity); the K-02/K-03 kills rest on the stand-in rule; the recount and reporter are scratch tools. Follow-ups: #375 (R-03), #381 (M41), #383 (R-04, R-05). Mutation patches: [PR #382](https://github.com/TanerCRB/Eko_CRM/pull/382) description.

## EKO-2 — Access

- [x] **EKO-2-01** — Require login for the whole application.
  *Done when:* a test proves every API operation except login answers 401 without a valid session
  (contrast: the same call with a valid session succeeds); the frontend sends an unauthenticated
  user to login; a user with no Google account linked can log in.
  **Out of scope (explicit):** user administration screens — the administrator uses the identity
  server's console.
  **Done 2026-11-16:** merged in [PR #176](https://github.com/TanerCRB/Eko_CRM/pull/176) as `7772141` by the
  human on 2026-11-16; code verified at `a522c07` (QA PROOF HOLDS at `1f074dc`, the last QA checkpoint,
  test-code-only fix round 3 after it; Invariant Guardian PASS at `a522c07`; Reviewer PASS at `41a0e3f`;
  Security Auditor PASS at `6cce13a` after PASS WITH RESERVATIONS at the earlier checkpoints; the Reviewer
  and the Auditor were not re-run in later rounds by the human's decisions, as the PR description states).
  Mechanism: every API operation except login start, login callback and health requires a server-side
  session established through the company Keycloak realm (app-wide access dependency with exactly three
  exemptions; OIDC login, callback, session, refresh and logout; sessions and login transactions in
  migration `0003_sessions_and_login_transactions`; one cross-process refresh per session under a
  session-level advisory lock; a 0.5-second pool checkout bound), the SPA session gate and logout, the
  gate-1 realm policy (30-minute idle / 10-hour absolute session, MFA for every staff account,
  12-character passwords, 15-minute lock after 5 failures) and one restricted Polish login theme in the
  custom Keycloak image. Three fix rounds; round 3 (test code only: the API-compatibility step built the
  application without the four authentication settings, and the EKO-1-07 browser carriers were not
  adapted to the login) went beyond the two-round limit with the human's approval. CI, stated plainly: at
  the head `1b735c2` eight of nine checks were green; "runtime tests on the composition" was red, 1
  failed / 592 passed — `test_k06_frontend_replacement.py::test_r01_two_consecutive_lazy_chunk_failures_stop_after_one_recovery`
  failed in `browser_login` with `net::ERR_NETWORK_CHANGED`, judged environmental by the driving session
  (the same test was green in the release-mode runtime job at the same SHA); the human merged without a
  rerun. Gate 2 taken by the human through the merge itself. The UNDECIDABLE items K-07 (human judgement
  of the Polish wording and look of the Keycloak pages, captured in `docs/evidence/EKO-2-01/pages/`),
  U-01 (is there a per-address rate limit in front of the application host) and U-03 (provenance of the
  two pinned images) were carried in the PR description as pending decisions; the description records no
  human decision on them, so they remain open for the human. Five SURVIVED mutations (M-24, M-102, M-103,
  M-116, M-117; QA explains each as equivalent or redundant) were listed for the human in the PR
  description under the `schema` risk class and sit in the mutation table; the PR was merged with them.
  Recorded exceptions B-03 (one anonymous caller can fill the open login-transaction cap; blocks again
  2026-12-15; follow-up #170) and `weakening-1`..`weakening-5` (blocks again 2027-05-15; owner and date
  were proposals in the PR description) are entered in `docs/architecture/exception-register.md`.
  Follow-ups named in the PR description: #161 (G-01, the hand-written frontend auth types are not
  checked against the OpenAPI document), #170 (per-address limit on login starts and a Polish page for a
  refused login start; blocks go-live of the application host to the internet), #171 (tie U-02 to the
  pinned base image).

- [x] **EKO-2-02** — Carry roles and account state into every request.
  *Done when:* tests prove a deactivated account cannot log in and its data stays; the backend
  knows the caller's role and user id; one person holding manager and administrator roles gets
  both; there is no self-registration path.
  **Out of scope (explicit):** per-resource ownership rules — each feature task proves its own.
  **Done 2026-11-17:** merged in [PR #189](https://github.com/TanerCRB/Eko_CRM/pull/189) as `77d2643` by the human on 2026-11-17; code verified at
  `857486a` (QA PROOF HOLDS at `d953190`, product code byte-identical at `857486a`; Invariant Guardian,
  Reviewer and Security Auditor PASS at `857486a`, 0 findings). Mechanism: the application-wide access
  dependency refuses by client role — role-less 403 everywhere outside the three session-exempt routes
  except logout, administrator-only 403 outside the non-CRM list, `manager`+`administrator` as manager;
  roles only from the verified token, rebuilt on every refresh; caller identity typed as
  `app.domain.Caller`; against the running Keycloak, disable and role removal reach existing sessions
  within 300 s while data stays; the SPA no-role screen with a working logout. One fix round (B-01, a
  role-less session could not log out; R-01, the administrator exclusion was opt-in per route), decided by
  the dated ADR-0003 addendum of 2026-11-16, appended in this commit to
  [`ADR-0003-identity-and-access.md`](architecture/decisions/ADR-0003-identity-and-access.md) from the draft
  [`EKO-2-02-adr0003-roles-addendum-draft-2026-11-16.md`](architecture/decisions/EKO-2-02-adr0003-roles-addendum-draft-2026-11-16.md);
  it restates ADR-0003-C5 and supersedes gate-1 OQ-1 A. Gate 2: every developer assumption (backend
  A-01..A-07, frontend A-01..A-04) accepted by the human on 2026-11-17 and recorded as amendment lines
  under the criteria of #22 (scope fingerprint `44af1eb9`); no UNDECIDABLE; no recorded exceptions. The
  K-04 tests are keyed under K-05 in the PR description. CI, stated plainly: at the head `f2ad9ad` (a
  merge of `main` bringing EKO-1-33, no product change after verification) eight of nine checks were
  green; "runtime tests on the composition" was red, 1 failed / 703 passed —
  `test_k06_frontend_replacement.py::test_k06_open_spa_recovers_unloaded_lazy_chunk_after_frontend_replacement`
  with `net::ERR_NETWORK_CHANGED`, a pre-existing flake outside this change (#192); the human merged
  with that classification. Follow-ups: #187 (the `eko-backend` client's full role scope), #192.

- [x] **EKO-2-03** — Make the Keycloak login page match the P2 sign-in screen (#401).
  *Done when:* the `eko-crm` login theme renders the P2 sign-in layout (two panels at desktop
  width, a top band on mobile; "Witaj ponownie", the lead and the claim verbatim; the leaf mark and
  landscape as PNG; fields with icons; the full-width "Zaloguj się" button), within the ADR-0003
  theme rules; the OTP and other realm pages share the frame; dated screenshots under
  `docs/evidence/EKO-2-03/`; a theme review entry; the theme checks stay green.
  **Out of scope (explicit):** the P2 demo-only parts; "Nie pamiętam hasła" (reset disabled);
  other themes and the master realm; flows and MFA policy; pixel-identical fonts.
  Req: ACC-1. After: EKO-2-01.
  **Done 2026-12-19:** merged in [PR #402](https://github.com/TanerCRB/Eko_CRM/pull/402) as
  `f370bfd9815d2497fb242c2dfa7abd1ae1bec958` by the human on 2026-12-19; verified at
  `ed58a90bc22146d55605d8667afa6064247cc7de` (the QA checkpoint of fix round 1; the PR head
  `5923e3477b5f0ea0f5f2a18d4a14008fca2d8f09` differs from it only by four cost-register rows).
  The `eko-crm` login theme now carries the P2 sign-in look from passive content only, with no
  template overridden: `identity/themes/eko-crm/login/resources/css/eko-crm.css` builds the
  two-panel frame at desktop width and the top band at phone width on the parent `keycloak.v2`
  pages, scoped per page by `data-page-id`; five PNG images under `resources/img/` are rasterised
  from the P2 SVGs by `scripts/render-login-images.py`; the message file overrides
  `loginAccountTitle` ("Witaj ponownie"), `doLogIn` ("Zaloguj się", so the OTP code page reads it
  too, Q-A3 A) and the header and OTP keys listed in the review entry; the claim, the lead and the
  wordmark are stylesheet text; the parent's "Eko_CRM" header text stays in the markup, visually
  hidden (G-8 A); the frame keeps the light P2 colours under a dark operating-system scheme
  (G-6 A). The review entry of 2026-12-17 in `identity/theme-review.md` lists the overridden keys,
  the generated text and the parent hooks. Gate 1: C-1..C-5 (Product Owner) and C-6 on #401 (every
  recommendation A, including Q-A6 A, the change-set reader admitting PNG and JPEG under
  `identity/themes/eko-crm/` and `docs/evidence/` and scanning their text-bearing parts, and Q-A2 A,
  the ADR-0003 addendum of 2026-12-17 with ADR-0003-C58). The criteria are held by
  `backend/tests/static/test_eko203_k01_theme_content.py`, `test_eko203_k05_change_set.py`,
  `test_eko203_k06_evidence_images.py`, QA's `test_eko203_qa_guards.py`, the amended
  `test_k07_changeset.py` and `test_eko112_k01_custom_provider_image.py` (its `identity/` scan now
  reads bytes, so it also covers the PNG files), and the runtime walk
  `backend/tests/runtime/test_eko203_sign_in_look.py` against the custom Keycloak 26.8.1 image;
  the dated evidence is `docs/evidence/EKO-2-03/` (run R3 on 2026-12-18, image ID
  `sha256:0a7c1234405c01b0297137d3f81363ef87b45b0980229fa1d213d4839f9982a2`, ten screenshots at 1280
  and 390 px). QA's mutations are listed in the capability register's mutation table: every one is
  killed except N01c–N01f, the button, form-control, input-group and login-main component dark
  resets, each redundant because the theme's own P2 rules paint those properties directly; M09,
  M13b, M15, M16 and M18 survived the developer's tests first and are killed by QA's added tests.
  Verdicts: round 0 at `c7c7a83` (QA at `d92160a`): QA PROOF HOLDS (undecidable K-07), Invariant
  Guardian PASS (undecidable K-07), Reviewer STOP (R-01 Medium: PatternFly component colours under
  a dark scheme on the alert-bearing states; R-02, R-03, R-04 Low), Security Auditor PASS WITH
  RESERVATIONS (B-01 Medium: the image admission blind to pixels and deflated chunks, decided by
  the human as option A); fix round 1 at `ed58a90`: QA PROOF HOLDS, Invariant Guardian PASS,
  Reviewer PASS with one new Low finding (R-01, a premise test stricter than the decision) and
  Security Auditor PASS with one new Low finding (B-01, the guard's exact extent), each undecidable
  K-07. CI: all nine required checks passed at the head, both runtime jobs included. Gate 2: K-07
  accepted by the human on 2026-12-19 (the screenshots reproduce the P2 sign-in look at both
  widths, apart from the excluded demo parts); assumptions A-01..A-04 accepted and amended into
  the criteria on #401 (scope lock `d58a09f221bb44eafc599fce33cfef5902c83b34`); recorded
  exceptions EKO-2-03/B-01 and EKO-2-03/R-01 (exception register); the human decided to remove
  the resets behind N01c–N01f rather than keep them under an exception, and the PR was merged
  before that removal was made, so it is carried by
  [#403](https://github.com/TanerCRB/Eko_CRM/issues/403). Follow-ups:
  [#403](https://github.com/TanerCRB/Eko_CRM/issues/403) (the four redundant resets) and
  [#404](https://github.com/TanerCRB/Eko_CRM/issues/404) (the stale comment at
  `identity/Dockerfile:25`, "theme content is messages and CSS only", noted by the Invariant
  Guardian). Not proven: production behaviour (local Windows runs and CI only); byte-identical
  PNG regeneration on Linux; rendering with other hosts' fonts; pixels and non-text image bytes
  are not scanned by the personal-data guard (Exception EKO-2-03/B-01, with the human's review of
  the screenshots as the control). Mutation patches: [round 0, Base
  `d92160a`](https://github.com/TanerCRB/Eko_CRM/pull/402#issuecomment-7855682204) (PR comment);
  fix round 1, Base `ed58a90`, in the [PR #402](https://github.com/TanerCRB/Eko_CRM/pull/402)
  description.

- [x] **EKO-2-04** — Remove the four redundant dark-scheme resets from the login theme (#403).
  *Done when:* the button, form-control variable, input-group and login-main dark resets
  (EKO-2-03 mutations N01c–N01f) are gone from `eko-crm.css` with every other rule unchanged and in
  order; `identity/theme-review.md` describes the stylesheet after the removal in a new entry; the
  EKO-2-01 and EKO-2-03 static and runtime tests pass on the rebuilt image; under a dark scheme every
  walked state equals the light run, and the light screenshots equal those of the same-host base
  image, within a per-channel tolerance of 1, with any change put in front of the human; the run is
  recorded under `docs/evidence/EKO-2-04/` and `docs/evidence/EKO-2-03/` is not rewritten
  (corrected at gate 3 per Reviewer R-02 and the Definition of done amended at gate 1, C-13 on #403).
  **Out of scope (explicit):** any other change to the theme's look, templates, messages or
  images; loosening any EKO-2-03 test.
  Req: ACC-1. After: EKO-2-03.

  **Done 2026-12-21:** merged in [PR #406](https://github.com/TanerCRB/Eko_CRM/pull/406) as
  `4b4a725858096b0d3e0e0b1c07dd43ba3704362e` by the human on 2026-12-21; verified at
  `cbee39dabfb56cea2e7e2798fec56444490cefba` (the QA checkpoint of fix round 1; the PR head
  `6c8c8a150b33063c2361bc362127f7a5dbe48ff3` differs from it only by two cost-register rows).
  The four component dark resets are removed from
  `identity/themes/eko-crm/login/resources/css/eko-crm.css`, the comment above the remaining reset
  section names only the remaining component resets (C-1 A), and the review entry of 2026-12-19 in
  `identity/theme-review.md` describes the stylesheet after the removal. The criteria are held by
  `backend/tests/static/test_eko204_k01_rule_set.py`, `test_eko204_k03_k04_pixels.py`,
  `test_eko204_k04_evidence_guard.py`, `test_eko204_k05_review_entry.py`,
  `test_eko204_k06_change_set.py`, QA's `test_eko204_qa_guards.py` and `test_eko204_qa_fix1.py`, the
  two EKO-2-03 C58 tests fixed to plant into the last review listing (C-7 A), the QR guard of
  `test_eko203_k06_evidence_images.py` extended to `docs/evidence/EKO-2-04/`, and the runtime
  captures `backend/tests/runtime/test_eko204_k03_k04_captures.py`; the change-set checks are gated
  by `change_set_open` and inert once merged. The dated evidence is `docs/evidence/EKO-2-04/README.md`
  (runs R5 base and R6 head on 2026-12-20, one discarded warm-up capture per state, the
  authenticator-app list masked in cross-run comparisons, per-channel tolerance 1; no screenshot is
  committed because no state differs). QA's mutations are listed in the capability register's
  mutation table: G2, F1-ps_helpers, F1-ps_assign, F1-ps_sig and F1-GATE-HEAD survived the
  developer's tests first and are killed by QA's added tests; N01b and N02 are equivalent for K-04,
  and N01 stands in as its contrast. Verdicts: round 0 at `2362c09` (QA at `41c5ad8`): QA PROOF
  HOLDS (undecidable K-04), Invariant Guardian PASS (undecidable K-02, K-04), Security Auditor PASS
  (undecidable K-04), Reviewer STOP (R-01 Medium: the live change-set checks not inert after the
  merge; R-02, R-03, R-04 Low; undecidable U-01); fix round 1 at `410c27b` (QA at `cbee39d`): QA
  PROOF HOLDS, Invariant Guardian PASS, Reviewer PASS with one new Low finding (R-05). CI: all nine
  required checks passed at the head, both runtime jobs included. Gate 2 (2026-12-21): K-02 passed
  from CI; K-04 accepted (no light-scheme difference beyond tolerance 1, N01 as contrast); U-01
  accepted (the K-03 test stays in both CI runtime jobs); assumptions A-01..A-10 accepted and
  amended into the criteria on #403 (scope lock `81e3b8a3afc8f10a543fee3fcdba6f2da4142d4e`);
  recorded exceptions EKO-2-04/weakening-1, weakening-2, weakening-3 and review-5 (exception
  register). Not proven: production behaviour (one Windows host and CI only); the dark values of
  unwalked states (disabled, read-only, tertiary, warning and danger buttons, hover, focus,
  active); a change of at most 1 per channel; anything inside the masked app list; K-04 in CI (it
  needs a same-host base capture, Exception EKO-2-04/weakening-1); the K-03 tolerance on Linux
  beyond the PR's one CI run. Mutation patches: [round 0, Base
  `2362c09`](https://github.com/TanerCRB/Eko_CRM/pull/406#issuecomment-7892790915) and [fix round
  1, Base `410c27b`](https://github.com/TanerCRB/Eko_CRM/pull/406#issuecomment-7892791260) (PR
  comments).

## EKO-3 — Customers

- [x] **EKO-3-01** — Let a rep create and view their own customers with contacts (#195).
  *Done when:* tests prove: a customer is saved with name and country only, country defaulting to
  Poland (CUS-2); any number of phones and e-mails, each with an optional note on who answers, at
  most one contact primary (CUS-1); phones stored in international format, `+48` by default, and a
  malformed e-mail rejected by the server (CUS-8); a rep sees and creates only own customers; a rep
  reading another rep's customer by id gets a denial that discloses no data, while the manager gets
  the record (ACC-4, PRH-4); an administrator-only account is refused; the SPA lets a rep create a
  customer with contacts and view it, built on the P2 CustomerSheet and ContactEditor material.
  **Out of scope (explicit):** address and NIP validation (EKO-3-02); duplicates (EKO-3-03); list
  search (EKO-3-04); archiving (CUS-9); reassignment (CUS-10); the manager editing another rep's
  customer (ACC-5 edit half); visits, notes, actions, Google Calendar; real customer data. After
  EKO-2-02 and EKO-1-07.
  **Done 2026-11-19:** merged in [PR #198](https://github.com/TanerCRB/Eko_CRM/pull/198) as `416fa46` by the human on 2026-11-19; code verified at
  `8e0c5cc` (QA's checkpoint of fix round 3; its production code is byte-identical to QA's round-3 base
  `e421d12`, which differs only by QA's unit test file; QA PROOF HOLDS at `9ebcc55`, `6228f00`, `f6033ba`
  and `e421d12`; Invariant Guardian, Reviewer and Security Auditor PASS at `8e0c5cc`, 0 findings). Mechanism:
  revision `0004_customers_and_contacts` creates the first product tables, `customer` and
  `customer_contact` (create-only, UUIDv4 keys issued by the application, no sequence or database
  default); `POST /api/customers`, `GET /api/customers` and `GET /api/customers/{customer_id}`; the
  ownership rule enforced by one visibility scope built in `app.domain.ownership` from the caller and
  required by every `data` function on an owned table, applied in the selecting statement (gate-1 O-1 A,
  ADR-0003-C35); another rep's customer answered exactly as an identifier that exists nowhere (C33);
  the access answer given before the request body is decoded, on every route, by `AccessFirstRoute` and
  the `AccessFirstApp` build guard (O-2 A, C34); a `manager`-only account refused when it creates; the
  server-side value rules of CUS-1, CUS-2 and CUS-8; the SPA customer list, create form with its contact
  editor and customer view under `/klienci`. Three fix rounds, all on Reviewer R-01 / Security Auditor B-01
  (the cost of the first body-accepting route) and Reviewer R-02 (the session resolved once per request):
  round 1 (human decision A, 2026-11-18) added the 2 MiB body limit after the access decision, raw-length
  caps before normalisation and the request-scope access cache; round 2 (decision D, 2026-11-18) removed
  `input` from every 422 error and bounded its text to 200 characters and its list to 50 errors; round 3
  (decision D, 2026-11-18, beyond the two-round limit with the human's approval) answers unknown keys with
  one `extra_forbidden` error per request model instead of one per key. The record-ownership addendum of
  2026-11-17, accepted at gate 1 (O-3 A), is appended in this commit to
  [`ADR-0003-identity-and-access.md`](architecture/decisions/ADR-0003-identity-and-access.md) from the draft
  [`EKO-3-01-adr0003-record-ownership-addendum-draft-2026-11-17.md`](architecture/decisions/EKO-3-01-adr0003-record-ownership-addendum-draft-2026-11-17.md),
  with the G-01 sentence (decision A, 2026-11-18) and the request-body rules of the fix rounds, the
  unknown-key validator recorded as `mode="wrap"`, as the human decided at gate 2; it adds controls
  ADR-0003-C33..C35 and restates none. Gate 2: every developer assumption (backend A-01..A-12, frontend
  A-01..A-08, frontend A-05 a deviation from K-07's literal phone value) accepted as built by the human on
  2026-11-19 and recorded as amendment lines under the criteria of #195 (scope re-locked, fingerprint
  `7ee0b16d`); no UNDECIDABLE; the human also kept M09 (the visibility scope's refusal of a caller with no
  CRM role, shadowed by the role gate) as defence in depth, kept the lone-surrogate 422 fallback as a guard
  against a library change, accepted the 200-character and 50-error bounds as part of the contract,
  accepted `ctx.error` of `value_error` as the rule's message text instead of `{}`, and accepted as a known
  limit that a `PydanticCustomError` added later to a request model could answer 500 on the unknown-key
  path. One recorded exception, EKO-3-01/H6-D (the K-07 changeset guard's exact-value allowance for
  K-03's criterion value in its one test file; blocks again 2027-05-19), is entered in
  `docs/architecture/exception-register.md`. CI, stated plainly: at the head `d6c69b7` (only cost-register
  rows after verification) every check was green except "runtime tests on the composition", red with 2
  failed / 857 passed — `test_k06_frontend_replacement.py::test_k06_open_spa_recovers_unloaded_lazy_chunk_after_frontend_replacement`
  and `::test_r01_two_consecutive_lazy_chunk_failures_stop_after_one_recovery`, both with
  `net::ERR_NETWORK_CHANGED` in `browser_login`, the pre-existing flake #192 (fixed on `main` by #197 after
  that run started); the release-mode runtime job ran the same tests green (859 passed); the human merged
  with that classification. CI on `main` at `416fa46` when this entry was written:
  [run 44532033598](https://github.com/TanerCRB/Eko_CRM/actions/runs/44532033598) (`process-ci`) green;
  [run 44532033531](https://github.com/TanerCRB/Eko_CRM/actions/runs/44532033531) (`ci`) still pending, so
  no result of it is claimed here. Mutation patches: the two comments on
  [PR #198](https://github.com/TanerCRB/Eko_CRM/pull/198) (round 0; fix rounds 1-3). Follow-ups: #196 (a
  request-body limit and timeout at the proxy), #161 (frontend API types, now including the customer
  types and the hand-copied country list, checked against the OpenAPI document).

- [x] **EKO-3-02** — Validate Polish addresses and tax IDs on the customer (#208).
  *Done when:* server tests prove: a customer holds an optional address and tax ID; a Polish postal code
  must match `00-000`; a Polish voivodeship is one of the 16; a county outside the chosen voivodeship is
  rejected (same county with its own voivodeship accepted); voivodeship and county optional but valid when
  given; a foreign customer needs neither and its postal code and tax ID are free text; a Polish NIP is
  normalised (hyphens, spaces, `PL`) and checksum-validated; all enforced by the server; a rejected request
  stores nothing and repeats no value; existing customers read back unchanged; the by-id read and list
  scoping of EKO-3-01 still hold; the SPA create form and view carry the fields.
  **Out of scope (explicit):** duplicate-NIP blocking and its messages (EKO-3-03); duplicate warnings
  (EKO-3-03); editing (until customer edit exists); postal-code lookup; list search (EKO-3-04); real data.
  After EKO-3-01.
  **Done 2026-11-21:** merged in [PR #218](https://github.com/TanerCRB/Eko_CRM/pull/218) as `de4471e` by the human on 2026-11-21; code verified at
  `8f48a9a` (QA's checkpoint of fix round 3, test code only; QA PROOF HOLDS at `b82114d`, `ac6bc1e`, `d56fb08`
  and `8f48a9a`; Invariant Guardian, Reviewer and Security Auditor PASS at `8f48a9a`, 0 findings). Mechanism:
  revision `0005_customer_address_and_tax_id`, an expand step on `customer`, adds seven nullable columns with
  no default and no backfill (`street`, `postal_code`, `town`, `voivodeship`, `county`, `nip`,
  `foreign_tax_id`), `nip` `COLLATE "C"` with the ten-digit check `ck_customer_nip` and no unique constraint,
  each column's ADR-0005 category in the revision's docstring (`nip`, `foreign_tax_id` PD-C1; the address
  PD-C2); `POST /api/customers` takes six optional fields (`street`, `postal_code`, `town`, `voivodeship`,
  `county`, `tax_id`) and its create and by-id answers carry all six; the country decides the rules: for `PL`,
  sent or defaulted, the postal code is `00-000` in ASCII digits, the voivodeship one of the 16 and the county
  one of the chosen voivodeship's, both checked against the dated GUS TERYT (TERC) file
  `backend/app/domain/teryt_terc_2026-01-01.json` (16 voivodeships, 380 counties, source and both dates
  inside), a county without a voivodeship refused, and a NIP trimmed, stripped of one `PL` prefix, spaces and
  hyphens and checksum-checked (weights 6, 5, 7, 2, 3, 4, 5, 6, 7, modulo 11, remainder 10 refused); for any
  other country the postal code and tax ID are bounded free text and a voivodeship or county is refused;
  the read-only `GET /api/reference/voivodeships` (Q-3 A) serves the same mapping; the SPA create form and
  customer view carry the address and tax ID (`frontend/src/api/reference.ts`, `useVoivodeships.ts`,
  `NewCustomer.tsx`, `CustomerDetail.tsx`). Tests: `backend/tests/runtime/eko302/`,
  `backend/tests/static/test_eko302_k03_teryt_file.py`, `test_eko302_k06_expand_revision.py`,
  `backend/tests/unit/test_eko302_k04_nip_checksum.py`, `test_eko302_k01_body_bound.py`,
  `test_eko302_k06_step_both_bases.py`, the composition test
  `backend/tests/runtime/test_eko302_k06_expand_on_customer.py` against the published previous release
  v0.1.2 (Q-2 B, published by the human on 2026-11-20 from `be0c5f7`, schema head `0004`), and
  `frontend/tests/features/customers/NewCustomer.address.test.tsx`, `CustomerDetail.address.test.tsx`,
  `qa-a08-missing-part.test.tsx` (rows in `architecture/capabilities.md`). Gate 1 (2026-11-19, every
  recommendation accepted): Q-1 A (`nip` without its unique constraint until EKO-3-03, a declared ADR-0002
  deviation), N-2 A, Q-2 B, Q-3 A, Q-4 A (Polish names, exact match), Q-5 A, G-1..G-7 A; the ADR-0002
  addendum of 2026-11-19 is appended in this commit to
  [`ADR-0002-database-and-migrations.md`](architecture/decisions/ADR-0002-database-and-migrations.md) from
  [`EKO-3-02-adr0002-nip-column-before-uniqueness-addendum-draft-2026-11-19.md`](architecture/decisions/EKO-3-02-adr0002-nip-column-before-uniqueness-addendum-draft-2026-11-19.md).
  **No release that contains EKO-3-02 and not EKO-3-03 is deployed to an environment holding real customer
  data:** until EKO-3-03 merges, two customers may hold the same `nip`. Three fix rounds: round 1 (human
  decision, 2026-11-20, on Invariant Guardian S-01 / Reviewer R-01, Low) made the K-06 `step` fixture fail
  instead of skip on a non-numeric previous-release head; round 2, after the merge of `main` brought in
  EKO-1-35 (#211), registered `reference.ts` in the frontend-vs-OpenAPI check and made the six answer parts
  required `string | null` (human decisions A and B, 2026-11-20); round 3, after the PR's first CI run (both
  runtime jobs red on the first K-06 run against v0.1.2), gave the K-06 test its own synthetic rep account
  (the shared `login` account had been OTP-enrolled by an earlier browser test) and `--no-build` on its
  backend replacement, asserting the backend and worker images equal. Gate 2 (2026-11-21, the human accepted
  every recommendation): backend A-01..A-09 and frontend A-01..A-09 (A-08 in its fix-round-2 form) accepted
  as built and recorded as amendment lines under the criteria of #208 (scope re-locked, fingerprint
  `937b9628`); M06b (the county half of the C-3
  refusal, shadowed by C-2) kept as an equivalent survivor, as defence in depth; M15a (a NIP stored as sent
  is refused by `ck_customer_nip` with EKO-3-01's 503, not a field error) accepted as a backstop; whether the
  TERYT file matches GUS as of 2026-01-01 rests on its recorded source and hashes and is not proven by any
  test (a human spot-check is recommended; none is recorded here). Forwarded by Q-5 A: EKO-1-11's "first
  expand → contract" moves to EKO-3-03, whose unique constraint on `nip` is the first contract migration on a
  product table (it ships a release after the code that stops writing duplicates); ADR-0002-C9's unique half
  and ADR-0005-C3's duplicate-save log case wait for EKO-3-03. One recorded exception, EKO-3-02/weakening-2
  (the K-06 expand-step test skips once the previous release's head is `0005` or later; blocks again
  2026-12-31), is entered in `docs/architecture/exception-register.md`. CI, stated plainly: at the PR head
  `4ed7885` (only cost-register rows after verification) all nine checks were green in
  [run 44890914161](https://github.com/TanerCRB/Eko_CRM/actions/runs/44890914161), the three K-06 runtime
  tests passed in both "runtime tests on the composition" and "runtime tests on the checked images (release
  mode)"; that run started before `main` gained EKO-1-36 (#223), and the merge result was checked locally
  only by the EKO-1-35 and EKO-1-36 checker tests (248 passed). CI on `main` at `de4471e` when this entry was
  written: [run 44906079047](https://github.com/TanerCRB/Eko_CRM/actions/runs/44906079047) (`process-ci`)
  green; [run 44906079018](https://github.com/TanerCRB/Eko_CRM/actions/runs/44906079018) (`ci`) still
  pending, so no result of it is claimed here. Mutation patches: the *Mutation* section of the
  [PR #218](https://github.com/TanerCRB/Eko_CRM/pull/218) description (round 0, fix rounds 1-3).
  Follow-ups: EKO-3-03 (the unique constraint, CUS-6 and the contract step), #161 (frontend API types, now
  including `reference.ts`), #219 (the `eko131` static tests flaky on a Windows host).

- [x] **EKO-3-03** — Block a second customer with an existing NIP (#252).
  *Done when:* server tests prove: a second customer whose Polish NIP equals an existing one after the
  EKO-3-02 normalisation is refused company-wide and the refused request stores nothing (CUS-6); a rep gets
  a byte-equal answer whether the existing customer is theirs or another rep's, carrying the CUS-6 sentence
  and nothing about that customer (PRH-4); a manager gets the same status plus a reference that opens
  through the manager's scope; two concurrent creates leave one customer and the loser gets the refusal,
  not a 503; the unique constraint on `nip` exists after a contract migration, NULL `nip` and equal
  `foreign_tax_id` stay allowed (ADR-0002-C9); the NIP is in neither the backend nor the PostgreSQL log
  (ADR-0005-C3); create, by-id read and list behave as before. The SPA create form shows the refusal.
  **Out of scope (explicit):** duplicate warnings (CUS-7, split off at gate 1); NIP edit (until customer
  edit exists); `foreign_tax_id` uniqueness; archived-NIP reservation (EKO-3-05); merge or take-over flows;
  a pre-save NIP lookup; real data.
  After EKO-3-02.
  **Done 2026-11-25:** merged in [PR #256](https://github.com/TanerCRB/Eko_CRM/pull/256) as `7bca7ad` on 2026-11-25 by the human, from the
  operator's account (TanerCRB; the repository has one account); code verified at `3707144` (the QA checkpoint:
  QA PROOF HOLDS at the developer checkpoint `decc1fa`, QA's one added test committed in `3707144`; Invariant
  Guardian, Reviewer and Security Auditor PASS at `3707144`; no finding above Low); the PR head `d8452d1` adds
  cost-register rows only. Mechanism: revision `0007_customer_nip_unique` on `0006` counts in SQL the NIP values
  held by more than one customer and refuses `migrate` naming only that count, or creates the unique constraint
  `uq_customer_nip` on `customer.nip` (NULLs distinct, nothing on `foreign_tax_id`; the ORM model declares it in
  `backend/app/data/models.py`); `backend/app/data/customers.py` turns only a `UniqueViolation` on that constraint
  name into the domain refusal `NipTaken` (`backend/app/domain/customers.py`) and reads the stored customer's
  identifier by `find_by_nip(scope, nip)`; `backend/app/services/customers.py` asks for it only under the
  all-records scope that `reference_scope` (`backend/app/domain/ownership.py`) gives a caller holding `manager`;
  `POST /api/customers` answers 409 `NipTakenProblem` (`backend/app/api/customers.py`, `backend/app/main.py`),
  byte-equal for every rep and with `existing_customer_id` for a rep+manager. The SPA create form
  (`frontend/src/features/customers/NewCustomer.tsx`, `frontend/src/api/customers.ts` `parseNipTaken`,
  `frontend/src/api/client.ts`, `frontend/src/i18n/pl.ts`) tells the refusal at the NIP field, keeps every typed
  value, and links to the existing customer only from the answer's reference. Tests: `backend/tests/runtime/eko303/`
  (K-01..K-06 and QA's `test_eko303_qa_other_unique_violation.py`), `backend/tests/runtime/test_eko303_k05_previous_release_on_0007.py`,
  `backend/tests/unit/test_eko303_k05_previous_release_both_bases.py`, `test_eko303_k07_nip_taken_openapi.py`,
  `frontend/tests/features/customers/NewCustomer.nip-taken.test.tsx`, the `NipTakenProblem` pair in
  `backend/tests/support/frontend_contract.py` (rows in `architecture/capabilities.md`). Gate 1 (2026-11-24, every
  recommendation accepted): G-1 A (CUS-7 split off as EKO-3-09, #254), G-2 A, G-3 A, G-4/A-1 A, G-5 A, G-6/A-4 A,
  G-7 A, G-8 A, A-2 A (409), A-3 A, A-5 A; the ADR-0002, ADR-0003, ADR-0004 and ADR-0005 addenda of 2026-11-24 are
  appended in this commit to
  [`ADR-0002-database-and-migrations.md`](architecture/decisions/ADR-0002-database-and-migrations.md),
  [`ADR-0003-identity-and-access.md`](architecture/decisions/ADR-0003-identity-and-access.md),
  [`ADR-0004-deployment-and-recovery.md`](architecture/decisions/ADR-0004-deployment-and-recovery.md) and
  [`ADR-0005-personal-data.md`](architecture/decisions/ADR-0005-personal-data.md) from
  [`EKO-3-03-nip-uniqueness-contract-step-adr0002-adr0003-adr0004-adr0005-addendum-draft-2026-11-24.md`](architecture/decisions/EKO-3-03-nip-uniqueness-contract-step-adr0002-adr0003-adr0004-adr0005-addendum-draft-2026-11-24.md)
  (two declared deviations: the ADR-0002 addendum of 2026-11-19's release ordering and ADR-0004 release step 3,
  for revision `0007` only; new control ADR-0003-C38; the `migrate` duplicate count under ADR-0005). The EKO-3-02
  interval without the unique constraint ends with this merge: ADR-0002-C9 holds as written. Scope widened twice
  during implementation (2026-11-24, recorded on #252), each after a developer hard stop 6, not a fix round:
  G-8 to cover the mechanical edits of tests pinned to the shipped head (`0006` to `0007`, test revisions
  re-based, `t_planted_0007` renamed `t_planted_0008`), and one added row in
  `test_eko135_k01_frontend_types.py`; no evaluator `STOP`, so no fix round. Gate 2 (2026-11-25, every
  recommendation accepted): U-01 (the previous-release run of K-05(4), which no local session could execute)
  closed by CI: `test_k05_the_previous_release_creates_and_reads_customers_on_0007` passed in both runtime jobs at
  `d8452d1`; backend A-01..A-05 and frontend A-01..A-03 accepted as built and recorded as amendment lines under
  K-03, K-05, K-06 and K-07 of #252 (scope re-locked, fingerprint `759492da`); backend A-02 (the reference read
  finding nothing or failing) and frontend A-03 (the field error kept after a country switch) have no test. QA's
  first suite let M-02 (the constraint-name check) survive; QA's added test kills it; M-22 and M-23 (a lookup before
  the insert) are caught only by the concurrency, migration and PostgreSQL-log contrast tests. CI: all nine checks
  green at `d8452d1`. One Low finding carried on: Reviewer R-01 (under pool saturation the manager's reference read
  can answer 503 instead of the 409 with the reference), #255. Two recorded exceptions, EKO-3-03/weakening-1 (a
  `# type: ignore[union-attr]` in the K-04 commit gate) and EKO-3-03/weakening-2 (the previous-release test's skip
  from `0007`), both blocking again 2026-12-31 (`architecture/exception-register.md`). Follow-ups: #255 (R-01),
  #254 (EKO-3-09, duplicate warnings).

- [x] **EKO-3-04** — Let users find customers in a list (#215).
  *Done when:* server tests prove: one text query matches a customer's name, town or contact value
  case-insensitively; a rep's search never returns another rep's customer (by name, town or contact), the
  result being indistinguishable from no match; the manager's list shows all customers and narrows by an
  owner filter that a rep cannot use to widen scope or probe; search and owner filter combine; the
  unfiltered list, by-id read and create behave as EKO-3-01; no response hints at an out-of-scope customer;
  query input is bound as data; the SPA Customers screen carries the search field; no owner selector is
  shown to any session (C-1: the manager owner selector follows in #216).
  **Out of scope (explicit):** the active/archived filter (EKO-3-05, which brings archiving); export; search
  by NIP or other address fields; fuzzy search; duplicate warnings (EKO-3-03); real data.
  After EKO-3-02.
  **Done 2026-11-22:** merged in [PR #227](https://github.com/TanerCRB/Eko_CRM/pull/227) as `5ac1a36` by the human on 2026-11-22; code verified at
  `bfa6784` (the developer checkpoint of fix round 1, test code only; QA PROOF HOLDS at `2e4e15c` and
  `bfa6784`; Invariant Guardian and Reviewer PASS at `a91998f` and `bfa6784`, Security Auditor PASS at
  `a91998f`; no finding above Low). Mechanism: `GET /api/customers` takes two optional query parameters,
  declared through one typed dependency (`backend/app/api/customers.py` `customer_search`): `q` (raw cap
  4 x 254, then trimmed, NFC, NUL and lone surrogates refused, at most 254 code points; empty or
  whitespace-only is no query) and `owner` (1..255 characters in U+0021..U+007E, byte-wise, refused on
  form alone; empty is no filter); invalid percent-encoded UTF-8 in either is a 422 `string_unicode`
  judged on the raw query string. `backend/app/data/customers.py` `find_all` applies the caller's
  scope, the owner filter and the term in one statement joined by AND; the term matches the name, the
  town or a contact value (correlated `EXISTS`) as a substring with
  `casefold(x COLLATE pg_unicode_fast) LIKE casefold(:pattern COLLATE pg_unicode_fast) ESCAPE '\'`,
  the term bound and `\`, `%`, `_` escaped; no index, no extension, no schema change (Q-1 A, Q-2 A).
  The scope still comes only from `visibility_scope(caller)`; a rep's owner filter intersects its own
  scope, so another owner, existing or not, gives the byte-equal answer of a search matching nothing
  (G-3 A). The SPA Customers screen (`frontend/src/features/customers/CustomerList.tsx`) carries a
  search field that sends after a 300 ms pause or at once on Enter, drops a late answer to an older
  term, keeps the term out of the location and the history, shows the P2 no-match state, and shows no
  owner selector; `CustomerListQuery` in `frontend/src/api/customers.ts` is checked against the
  OpenAPI document by a new QUERY direction of `backend/tests/support/frontend_contract.py` (Q-6 A).
  Tests: `backend/tests/runtime/eko304/`, `backend/tests/runtime/test_eko304_k06_search_logs_through_proxy.py`,
  `backend/tests/static/test_eko304_adr0003_c36_scope_built_only_in_ownership.py`,
  `test_eko304_q6_list_query_parameters.py`, `frontend/tests/features/customers/CustomerSearch.test.tsx`,
  `frontend/tests/api/customers.list-query.test.ts` (rows in `architecture/capabilities.md`). Gate 1
  (2026-11-20, every recommendation accepted): C-0/C-0b (code after EKO-3-02, its branch merged in by
  the human's decision B), C-1 A (the manager owner selector split to #216), Q-1..Q-6 A, G-1, G-3..G-7
  A, D-1; the ADR-0002 and ADR-0003 addenda of 2026-11-20 are appended in this commit to
  [`ADR-0002-database-and-migrations.md`](architecture/decisions/ADR-0002-database-and-migrations.md)
  and [`ADR-0003-identity-and-access.md`](architecture/decisions/ADR-0003-identity-and-access.md) from
  [`EKO-3-04-list-search-adr0002-adr0003-addendum-draft-2026-11-20.md`](architecture/decisions/EKO-3-04-list-search-adr0002-adr0003-addendum-draft-2026-11-20.md)
  (ADR-0003-C33 restated, a declared deviation; new controls ADR-0002-C17 and ADR-0003-C36). One fix
  round: the PR's first CI run turned both runtime jobs red on the K-06 composition test, which logged
  in as the shared `login` account an earlier browser test OTP-enrols; checkpoint `bfa6784` gives it a
  rep account of its own (the pattern of EKO-3-02's `8f48a9a`). Gate 2 (2026-11-22, the human accepted
  every recommendation): backend A-01..A-03 and frontend A-04..A-09 accepted as built and recorded as
  amendment lines under K-06 and K-07 of #215 (scope re-locked, fingerprint `166393fd`); K-07's visual
  half, fidelity to the P2 Customers screen including the left-out no-match "Dodaj klienta" button,
  accepted as built; the survivors M20a/b/c/e (each access-first layer alone, and any two, are
  redundant) and M23b (`_public_error` strips `input` anyway) kept as defence in depth; the timing
  residual (another rep's match against no match) and the unindexed manager search accepted at gate 1
  stand unmeasured. CI, stated plainly: at the PR head `a04777a` (only cost-register rows after
  verification) all nine checks were green. Two Low findings carried on: the comment above
  `CustomerListQuery` overstates how the query string is built (QA; moved to #216 by the human on
  2026-11-21), and this entry's former wording promised the owner selector (Reviewer R-01; corrected
  above). Follow-ups: #216 (the manager owner selector and the comment fix), EKO-3-05 (the
  active/archived filter).

- [x] **EKO-3-06** — Provide a seed script with synthetic customers (#258).
  *Done when:* server tests prove: an operator script loads a synthetic dataset (several reps, about 200
  customers each, per-rep owner) into an environment declared synthetic-only; every loaded customer
  satisfies CUS-2..CUS-5 and CUS-8 by the same rules as customer create, with no duplicate NIP; an
  invalid record is reported with its rule and not loaded while the valid ones are; running it twice, or
  after an interruption, creates no duplicates; the script refuses a target not declared synthetic-only,
  creates no Keycloak account and leaves every pre-existing customer untouched; a rep sees only their own
  seeded customers.
  **Out of scope (explicit):** real data; Excel import and operator-supplied input files (IMP-1..IMP-4,
  later); creating Keycloak accounts; duplicate warnings (EKO-3-09); archived, edited or reassigned seeded
  customers (EKO-3-05, EKO-3-07); visits, notes, actions; a clean or reset mode; a UI.
  After EKO-3-03.
  **Done 2026-11-26:** merged in [PR #260](https://github.com/TanerCRB/Eko_CRM/pull/260) as `b9b06b7` on 2026-11-26 by the human, from the
  operator's account (TanerCRB; the repository has one account); code verified at `04b878f` (QA PROOF HOLDS at
  the developer checkpoint `80a44b4`, QA's three contrast tests committed in the QA checkpoint `83d70e2`;
  Invariant Guardian and Reviewer PASS and Security Auditor PASS WITH RESERVATIONS at `098802a`; fix round 1 on
  CI red at `66c8f5b`, two static change-set tests failing on two runtime test files only — a mode branch in
  the C22 runtime test and a secret-name literal mapping in the C19 test — fixed in the checkpoint `04b878f`
  with production code unchanged, and QA re-verified PROOF HOLDS there); the PR head `c8fed18` adds cost-register
  rows only. Mechanism: `python -m app.seed <subject> <subject> <subject>` (`backend/app/seed.py`), run as
  `docker compose run --rm --no-deps worker …` (`docs/operations/seed.md`), refuses to start unless the
  `worker` variable `APP_SYNTHETIC_DATA_ONLY` (`compose.yaml`, unset by default) is exactly `declared`
  (`SeedSettings`, `backend/app/core/settings.py`), unless exactly three distinct owner-form subjects are named,
  and unless the schema is at its head or a recorded descendant; it loads the committed dataset `seed-v1`
  (`backend/app/seed_dataset.py`, three shares of 200, `000` NIPs, reserved e-mail domains, pinned by a SHA-256
  fingerprint) through create's own `domain` composition (`backend/app/domain/customers.py`, shared with
  `CustomerCreate`), each customer owned through `operator_creation_scope` (`backend/app/domain/ownership.py`),
  with `CustomerStore.load` (`backend/app/data/customers.py`) inserting by `ON CONFLICT (dataset_key) DO NOTHING`
  on revision `0008_customer_dataset_key` on `0007` (the nullable `customer.dataset_key` and its unique
  index, "not personal data"), one transaction per record and at most one connection; the application engine
  is created with `hide_parameters=True` (`backend/app/data/database.py`). Tests: `backend/tests/runtime/eko306/`
  (K-01..K-07, ADR-0003-C19, ADR-0005-C23 and QA's three `test_eko306_qa_*.py`),
  `backend/tests/runtime/test_eko306_c22_declaration_reaches_the_one_off.py`, `backend/tests/unit/test_eko306_*.py`,
  `backend/tests/static/test_eko306_*.py` (rows in `architecture/capabilities.md`). Gate 1 (2026-11-25, every
  recommendation accepted): G-1 A..G-7 A, A-1 A..A-8 A; the ADR-0003, ADR-0004 and ADR-0005 addenda of
  2026-11-25 are appended in this commit to
  [`ADR-0003-identity-and-access.md`](architecture/decisions/ADR-0003-identity-and-access.md),
  [`ADR-0004-deployment-and-recovery.md`](architecture/decisions/ADR-0004-deployment-and-recovery.md) and
  [`ADR-0005-personal-data.md`](architecture/decisions/ADR-0005-personal-data.md) from
  [`EKO-3-06-operator-seed-adr0003-adr0004-adr0005-addendum-draft-2026-11-25.md`](architecture/decisions/EKO-3-06-operator-seed-adr0003-adr0004-adr0005-addendum-draft-2026-11-25.md)
  (one declared deviation: ADR-0003's owner rule and ADR-0003-C19 restated, new control ADR-0003-C39; new
  controls ADR-0004-C37, ADR-0005-C22 and C23). The tests pinned to the shipped head moved from `0007` to
  `0008` (test revisions re-based, `t_planted_0008` renamed `t_planted_0009`). Gate 2 (2026-11-26, every
  recommendation accepted): infrastructure A-01, A-02 and backend A-01..A-09 accepted and recorded as amendment
  lines under K-01..K-05 and K-07 of #258 (scope re-locked, fingerprint `73415c2d`); backend A-01 (the raw caps
  on the seed path) and A-08 (a storage failure mid-run) were accepted with a test owed for each, which the
  merge preceded, so they are owed by #262. QA ran 53 mutations: two survived the developer suite (the driver
  message on a NIP refusal, the per-subset re-run count) and are killed by QA's contrast tests; two were
  equivalent and are not evidence. CI: all nine checks green at `c8fed18`. Findings carried on: Reviewer R-01
  (a non-NIP integrity refusal stops the seed as storage unavailable), #259; Security Auditor B-01 (the
  declaration can be supplied per run by a shell variable or `-e`), the recorded exception EKO-3-06/B-01,
  blocking again 2026-12-31 (`architecture/exception-register.md`), its residual stated in the ADR-0005
  addendum; Security Auditor B-02 (foreign tax identifiers), added to the coincidence residual in the same
  addendum. EKO-3-05 also adds a revision `0008` and must re-parent it onto `0008_customer_dataset_key`.
  Follow-ups: #259 (R-01), #262 (the tests owed for A-01 and A-08).

- [x] **EKO-3-08** — Let the manager narrow the customer list to one rep (#216).
  *Done when:* server tests prove: each login stores the caller's display-name copy by subject (updated, not
  duplicated, no e-mail or username); a manager reads a list of reps and a rep is refused with an answer
  that discloses nothing; the session read exposes the caller's roles from the verified token; the copy is
  deleted by the ADR-0005 retention rule; deactivation changes no row; list, search, owner filter, read and
  create behave as before. SPA tests prove the owner selector is shown to a manager only and sends the
  EKO-3-04 `owner` parameter; `CustomerListQuery` and `listPath` agree.
  **Out of scope (explicit):** owner name in customer responses; reassignment (EKO-3-07); dashboard owner
  selector; Keycloak admin API; deactivation signal; real data.
  After EKO-3-04.
  **Done 2026-11-24:** merged in [PR #244](https://github.com/TanerCRB/Eko_CRM/pull/244) as `01de381` on 2026-11-24 by the human, from the
  operator's account (TanerCRB; the repository has one account); code verified at `5730229` (the merge
  of `main` into the QA checkpoint `fb43a3c`; QA PROOF HOLDS at `3e28693`; Invariant Guardian, Reviewer
  and Security Auditor PASS at `fb43a3c`, the Guardian again at `5730229`; no finding above Low).
  Mechanism: revision `0006_staff_display_name` (expand-only) adds `staff_display_name` (`subject`
  `COLLATE "C"`, `name`, `is_rep`, `last_login_at`); the login callback writes it in the session's own
  transaction after every check (`backend/app/auth/sessions.py`, `backend/app/data/sessions.py`,
  `backend/app/domain/staff.py`), a refresh never does; `GET /api/reps` (`backend/app/api/reps.py`,
  `manager_caller`) answers a manager the staff whose last login held `rep`; `GET /api/auth/session`
  adds `roles` from the verified token; the worker's retention run (`backend/app/services/retention.py`,
  `backend/app/data/staff.py` `delete_unreferenced_copies`, the one entry of the closed system-read
  list) deletes a copy no `customer.owner_subject` refers to at 180 x 24 h after the last login. The SPA
  Customers screen (`frontend/src/features/customers/CustomerList.tsx`, `ownerOptions.ts`, `useReps.ts`,
  `frontend/src/api/reps.ts`, `frontend/src/api/auth.ts`) shows the owner selector to a manager only and
  sends the EKO-3-04 `owner` parameter. Tests: `backend/tests/runtime/eko308/`,
  `backend/tests/static/test_eko308_adr0003_c35_system_read_list.py`,
  `test_eko308_adr0005_c20_reference_set.py`, `frontend/tests/features/customers/OwnerSelector.test.tsx`,
  `frontend/tests/api/reps.test.ts`, `auth.session-roles.test.ts`, `customers.list-query.test.ts` (rows
  in `architecture/capabilities.md`). Gate 1 (2026-11-22, every recommendation accepted): G-1..G-8 A,
  Q-1..Q-5 A; the ADR-0003 and ADR-0005 addenda of 2026-11-22 are appended in this commit to
  [`ADR-0003-identity-and-access.md`](architecture/decisions/ADR-0003-identity-and-access.md) and
  [`ADR-0005-personal-data.md`](architecture/decisions/ADR-0005-personal-data.md) from
  [`EKO-3-08-staff-display-name-copy-adr0003-adr0005-addendum-draft-2026-11-22.md`](architecture/decisions/EKO-3-08-staff-display-name-copy-adr0003-adr0005-addendum-draft-2026-11-22.md)
  (ADR-0003-C35 restated, a declared deviation; new controls ADR-0003-C37 and ADR-0005-C21, the latter
  drafted as ADR-0005-C20, which the addendum of 2026-11-12 already holds: renumbered by the human at
  gate 3 on 2026-11-24, code and test names in #249). Implementation decisions (2026-11-23): A-01
  `GET /api/reps`, A-11 an unstorable name stored as null with the login succeeding, the EKO-2-01 route
  walk's "valid" scenario as rep+manager. No fix round. Gate 2 (2026-11-24, every recommendation
  accepted): backend A-02..A-10 and frontend A-13..A-23 accepted as built and recorded as amendment
  lines under K-01, K-02, K-04, K-05 and K-07 of #216 (scope re-locked, fingerprint `3ccdf9ba`). QA's
  first suite let M-25, M-29 and M-33b survive; QA's added tests kill them. CI, stated plainly: the
  first run at `234ddfb` turned "runtime tests on the composition" red when the Keycloak image build's
  `mvn dependency:go-offline` failed (environment; the EKO-3-08 runtime tests passed in that run); at the
  PR head `bb50530` (one cost-register row after verification) all nine checks were green. Two Low
  findings carried on: Reviewer R-01 (a copy deleted up to 60 s late) and R-02 (a failed copy deletion
  loses the count line), #243. Follow-ups: #243, #247 (owner-only no-match wording, A-16), #249 (the
  C20/C21 rename), #242 (the session read's 500 on a lone-surrogate name, pre-existing).

- [x] **EKO-3-05** — Let users edit, archive and restore customers (#253).
  *Done when:* server tests prove: a rep edits their own customer and the manager any customer, with
  CUS-2..CUS-5 and CUS-8 re-validated exactly as on create, the owner unchanged, and an edit to a NIP
  another customer holds (active or archived) refused exactly as EKO-3-03's create, also when two saves
  race, while keeping the customer's own NIP is accepted; a rep archives and restores their own
  customer (hidden from the active list, readable by id, restored with every field unchanged) and the
  manager any customer; the list filters active/archived/both and combines with search and owner
  filter; a rep acting on another rep's customer (edit, archive or restore) gets the same answer as for
  an id that does not exist; editing, archiving or restoring changes no other customer and never
  writes or clears a seeded customer's dataset key, and a seed run over a seeded customer that was
  edited and archived adds nothing and changes nothing; nothing is deleted; the previous release keeps
  working over the archived-state step `0009` and a rollback; the SPA Customers screen carries edit,
  archive (with confirmation), restore and the filter.
  **Out of scope (explicit):** effect on visits and actions (EKO-4-06; Google removal EKO-5-02);
  duplicate warnings on edit, and whether an archived customer's phone or e-mail counts for them
  (CUS-7, EKO-3-09); owner change and reassignment (EKO-3-07); concurrent-edit conflict handling;
  erasure; archived-customer retention period (GDPR impact assessment); seeding archived customers,
  or a change that makes a seeded customer stop counting as seeded; real data.
  After EKO-3-04, EKO-3-03 and EKO-3-06.
  **Done 2026-11-26:** merged in [PR #261](https://github.com/TanerCRB/Eko_CRM/pull/261) as `b007270` on 2026-11-26 by the human, from the
  operator's account (TanerCRB; the repository has one account); code verified at `519eb99`, the developer
  checkpoint after the rebase onto EKO-3-06 (D-7, D-8; QA PROOF HOLDS, undecidable K-07, and Invariant
  Guardian, Reviewer and Security Auditor PASS there, round 2, QA adding no file); round 1 had verified
  `6c315c9` (QA PROOF HOLDS at the checkpoint `43c7ece`, QA's three test files committed on top; the three
  other evaluators PASS at `6c315c9`) before EKO-3-06 merged first and its revision `0008` collided with
  this task's; the PR head `f3ec736` adds cost-register rows only. Mechanism: revision
  `0009_customer_archived_at` on `0008` (`backend/migrations/versions/0009_customer_archived_at.py`)
  only adds the nullable `customer.archived_at` (`timestamptz`, no default, NULL meaning active, PD-C4);
  `PUT /api/customers/{customer_id}` (`customer_edit`, body create's `CustomerCreate`, the whole customer
  with its contacts replaced in the customer's transaction), `POST …/{customer_id}/archive` and
  `/restore` (`customer_archive`, `customer_restore`, no body, idempotent, the instant from the injected
  clock through `get_clock` in `backend/app/api/dependencies.py`) in `backend/app/api/customers.py` and
  `backend/app/services/customers.py`; each change is one `UPDATE … WHERE id AND scope AND <state
  condition>` under the visibility scope in `CustomerStore.edit`, `archive` and `restore`
  (`backend/app/data/customers.py`), with `_unchanged` telling a missing from an archived customer under
  the same scope, so another rep's customer answers 404 whatever its state, an archived one's edit 409
  `{"detail":"restore it first"}`, and only a `uq_customer_nip` violation of the edit's own `UPDATE` the
  EKO-3-03 NIP-taken 409 (the reference only through `reference_scope`); no change names `owner_subject`
  or `dataset_key`, and the seed's `load` never names `archived_at`; `GET /api/customers?state=`
  (`StateFilter` in `backend/app/domain/customers.py`, `STATE_CONDITIONS`; empty or absent is `active`)
  joins the state to the scope by AND, and `CustomerOut` and `CustomerItem` gain a required `archived`.
  The SPA (`frontend/src/features/customers/CustomerForm.tsx`, shared with create, `EditCustomer.tsx`,
  `CustomerDetail.tsx`, `CustomerList.tsx`; `frontend/src/api/customers.ts` `editCustomer`,
  `archiveCustomer`, `restoreCustomer`) edits in the customer screen, tells the two 409s apart by exact
  `detail`, archives through `ConfirmDialog`, restores and filters by "Status klienta". Tests:
  `backend/tests/runtime/eko305/` (K-01..K-06 and QA's `test_eko305_qa_mutation_contrasts.py`),
  `backend/tests/runtime/test_eko305_k04_c38_previous_release_over_the_archived_state.py`,
  `backend/tests/unit/test_eko305_k04_c38_previous_release_both_bases.py`,
  `backend/tests/static/test_eko305_k04_archived_state_revision.py`,
  `backend/tests/static/test_eko305_qa_k07_put_contract.py`,
  `frontend/tests/features/customers/k07-eko305-*.test.tsx` (rows in `architecture/capabilities.md`).
  Gate 1 (the human accepted every recommendation each time): D-1 on 2026-11-24 (G-1 A..G-6 A, repeat
  archive and restore A, Q-1 A, Q-2 A, Q-3 A, Q-4 B, Q-5 as proposed, Q-6 A); the implementation stops
  D-2 (S-1 A, S-2 A, S-3), D-3 (W-1 A, F-1 A) and D-4 (S-F1 A, S-F2 A); D-5 and D-6 after EKO-3-03 merged
  first (X-1..X-5 A, re-approved 2026-11-25); D-7 and D-8 after EKO-3-06 merged first (Y-1 A: controls
  ADR-0003-C41 and ADR-0004-C38, revision `0009`; Y-2 A: the dataset-key and seed clauses; 2026-11-26).
  The ADR-0003 and ADR-0004 addenda are appended in this commit to
  [`ADR-0003-identity-and-access.md`](architecture/decisions/ADR-0003-identity-and-access.md) and
  [`ADR-0004-deployment-and-recovery.md`](architecture/decisions/ADR-0004-deployment-and-recovery.md) from
  [`EKO-3-05-changing-customers-archived-state-adr0003-adr0004-addendum-draft-2026-11-24.md`](architecture/decisions/EKO-3-05-changing-customers-archived-state-adr0003-adr0004-addendum-draft-2026-11-24.md)
  (one declared deviation: ADR-0003-C33 restated; new controls ADR-0003-C40, C41 and ADR-0004-C38). Gate 2
  (2026-11-26, every recommendation accepted): K-07's two human-judged texts (the G-1 A notices and the
  D-3 F-1 A restore-first message) accepted; U-01 accepted, the local analogues enough for the mutation
  half of ADR-0004-C38 as with EKO-3-03's row 73; backend round-1 A-01, round-4 A-01..A-03 and frontend
  A-01..A-11 accepted and recorded as amendment lines under K-01, K-04 and K-07 of #253 (scope re-locked,
  fingerprint `37f52f77`); frontend A-07 (an archive or restore answered with the opposite state on the
  detail screen is a failure) and A-10 (clicking the state already pressed sends nothing) have no test,
  owed by #266; Guardian G-01 (this entry stated the pre-EKO-3-03 edit contract) resolved by this entry;
  the exception EKO-3-05/weakening-1 and its date 2026-12-31 confirmed. QA ran 73 mutations in round 1
  (base `43c7ece`) and 36 in round 2 (base `519eb99`, every mechanism the merge or D-8 touched; the other
  round-1 results carried on unchanged code): M-i2 and M-k2 survived the developer suite and are killed
  by QA's contrast tests, M-t and M-v were killed only after QA's scenario fixes; M-c survived as a
  redundant layer (redone as M-c2, killed), M-i gave no clean result and M-n2 was equivalent, none of
  them evidence. CI: all nine checks green at `f3ec736`; both runtime jobs ran
  `pytest -m "runtime or previous_release" tests/runtime` (1527 passed, 119 deselected each), the three
  ADR-0004-C38 legs passing in both. Findings carried on: Reviewer R-01 (a rep or manager with only
  archived customers is told they have no customers yet, which can lead to a NIP-less customer stored
  twice), #265; the recorded exception EKO-3-05/weakening-1, blocking again 2026-12-31
  (`architecture/exception-register.md`). Follow-ups: #265 (R-01), #266 (the tests owed for frontend
  A-07 and A-10).

- [x] **EKO-3-10** — Stop telling a user with only archived customers that they have no customers (#265).
  *Done when:* a test proves that a user whose customers are all archived, opening the default
  (active) Customers list, is not shown the first-customer text and is pointed at the Archiwum /
  Wszyscy state filter; a contrast test proves that a user with no customers at all still gets the
  first-customer text; the other empty states and every other caller's data are unchanged.
  **Out of scope (explicit):** archive/restore/filter semantics (EKO-3-05, no defect there); duplicate
  prevention and NIP handling (EKO-3-03, EKO-3-09); redesign of the Customers screen or other empty
  states. After EKO-3-05.
  **Done 2026-11-27:** merged in [PR #269](https://github.com/TanerCRB/Eko_CRM/pull/269) as `7d36253` on 2026-11-27 by the human, from the
  operator's account (TanerCRB; the repository has one account); code verified at `1c2091d` (QA PROOF
  HOLDS, and Invariant Guardian, Reviewer and Security Auditor PASS there, QA adding no file); the PR head
  `51e2a3d` adds cost-register rows and the merge of `main` after #267 (a `docs/PLAN.md` conflict only).
  Mechanism: when the default list (no term, no owner, Aktywni) answers empty,
  `frontend/src/features/customers/CustomerList.tsx` sends one `listCustomers({ state: "archived" })`
  through the existing typed client and keeps only whether it holds an item; if it does, the screen says
  "Brak aktywnych klientów" and points at Archiwum / Wszyscy (`customer.noActiveTitle`,
  `customer.noActiveExplanation` in `frontend/src/i18n/pl.ts`); no backend production code, no API
  contract change, capabilities row 61 unchanged. Gate 1 (2026-11-26): G-1 B (a second scoped request),
  G-2 A (the wording), G-3 A (a failed check shows the list-failed alert with retry). Gate 2: the
  gate-2 message was not posted before the merge; on 2026-11-27, after it, the human accepted backend
  A-01, A-02 and frontend A-03, A-04, recorded as amendment lines under K-03 and K-05 of #265 (scope
  re-locked, fingerprint `28fdfe2f`); A-03 (a 422 to the check shows the list-failed alert) has no test,
  the contract cannot produce that answer. QA ran 13 mutations (EKO-3-10/M-01..M-13, base `1c2091d`),
  all killed. Tests: frontend 357 → 387, runtime 1519 → 1525, default backend suite unchanged at 3291.
  CI: all nine checks green at `2021832`; all nine green again at `51e2a3d` (the two runtime jobs completed after the merge, which the human made while they were still running).
  Findings carried on: none. Observation (QA, not a finding): jsdom tests can exceed their `findBy` or
  test timeouts under machine load, also in files this task did not touch; no Issue opened.

- [x] **EKO-3-11** — Add the tests owed for EKO-3-05 frontend assumptions A-07 and A-10 (#266).
  *Done when:* a frontend test fails when the customer detail screen treats any 200 answer to an
  archive or restore as success (an opposite-state answer is shown as a failure, the stated state
  unchanged; a matching answer still succeeds), and a frontend test fails when the early return in
  `chooseState` is removed (clicking the already pressed state-filter value sends no request; a
  different value sends one); QA records a mutation killed by each; tests are added first and, only if
  one shows the code does not behave as accepted, a minimal fix in `frontend/src/` limited to the
  mechanism the failing test names is made (test seen failing before the fix); otherwise no file under
  `frontend/src/` changes; no file under `backend/` changes and no existing test changes.
  **Out of scope (explicit):** any production change other than that minimal fix; any backend change;
  changing the accepted A-07 / A-10 behaviour; other EKO-3-05 assumptions; EKO-3-10 A-03; the jsdom
  load-timeout observation. After EKO-3-05.
  **Done 2026-11-27:** merged in [PR #272](https://github.com/TanerCRB/Eko_CRM/pull/272) as `5a4ae72` on 2026-11-27 by the human, from the operator's
  account (TanerCRB; the repository has one account); verified at `f9aea95`, the QA checkpoint of fix
  round 1 (the developer checkpoint `9d00ea9` unchanged); the PR head `5f4cce5` adds cost-register rows
  only. No defect was found: every new test passed against the unchanged production code, so no file
  under `frontend/src/` or `backend/` changed and the PR carries no red-run record. Tests:
  `frontend/tests/features/customers/eko311-k01-k02-archive-restore-opposite-answer.test.tsx` (K-01,
  K-02; A-07, with the answer's name differing, G-4 A) and
  `eko311-k03-k04-pressed-state-sends-nothing.test.tsx` (K-03, K-04; A-10);
  `tests/doc-checks/EKO-3-11.sh` carries K-05 (G-3 A); frontend suite 387 → 398. Gate 1 (2026-11-27):
  fast lane, the Architect skipped (G-1 A); a minimal production fix allowed if a new test showed a
  defect (G-2 B, chosen against the recommendation, so the Product Owner and the Analyst rewrote the
  scope, re-locked as `aef2e176`); the doc-check for K-05 (G-3 A); a distinct name in the A-07 answers
  (G-4 A). Gate 2 (2026-11-27): developer A-01..A-04 and QA A-05..A-09 accepted and recorded as
  amendment lines under K-03, K-04 and K-05 of #266 (scope re-locked, fingerprint `012bd1e2`); A-09 (the
  doc-check's `--base` path trusts the local origin/main ref) has no test, a trust boundary stated in
  the script header. QA ran 9 mutations (EKO-3-11/M-01..M-09, base `9d00ea9`), all killed, the
  one-sided and narrower variants separating K-01 from K-02 and K-03 from K-04; the doc-check's
  self-test holds 36 planted cases. Fix round 1 (the human's choice, no STOP): the Reviewer's three Low
  findings in the doc-check (R-01 the red-run test-name match, R-02 a vacuous mechanism check under
  user git config, R-03 a false red after a merge from main) fixed by QA; the Guardian and the Reviewer
  PASS on the fix diff. Verdicts: QA PROOF HOLDS (twice), Invariant Guardian PASS (twice), Reviewer
  PASS (3 Low, then none); Security Auditor not run (no risk class). CI: green at `5f4cce5` (frontend,
  backend, layer check, process-ci; the image and runtime jobs skipped by the change filter). Findings
  carried on: none. Follow-up: #273 (three doc-check guards no self-test case turns red, Reviewer round 2).

- [x] **EKO-3-09** — Warn about likely duplicate customers without leaking data (#254).
  *Done when:* server tests prove: a create or an edit that matches another customer in the caller's scope on
  phone, e-mail, or name in the same town (ignoring case and edge spaces) is saved unchanged and carries a
  warning (CUS-7); a rep is warned only about their own customers and a rep's save matching only another rep's
  customer is byte-equal to a save with no match (PRH-4, ACC-8); the manager is warned company-wide with a
  reference that opens the matched customer; a customer never matches itself; a refused save carries no
  warning; no value of either customer reaches a log; a save with no match behaves as before; the SPA create
  and edit forms show the warning without blocking.
  **Out of scope (explicit):** duplicate NIP (EKO-3-03); merging, reassignment; a pre-save lookup endpoint;
  fuzzy matching; matching on other fields; sweeps, seed and import warnings; real data; a warning on
  restore, a warning between two overlapping saves of the same value, and keeping the warning after a
  reload (added at gate 1, 2026-11-28).
  After EKO-3-03 and EKO-3-05.
  **Done 2026-11-29:** merged in [PR #280](https://github.com/TanerCRB/Eko_CRM/pull/280) as `0f6630e` on 2026-11-29 by the human, from the operator's
  account (TanerCRB; the repository has one account); verified at `e896bbf`, the QA checkpoint of fix
  round 1, after `fbe1521` in round 0 (the QA checkpoint after the suppression removal, differing from
  `5463771` only in QA's static test and a cost-register row); the developer checkpoint `5644f14` is
  QA's mutation base for M-01..M-49 and `5d3bb56` (the fix checkpoint `5107ecb` plus a merge of main
  bringing documentation only) for M-50..M-57; the PR head `421d933` adds cost-register rows only.
  Mechanism: the create's 201 and the edit's 200 (`response_model=CustomerSaved`,
  `response_model_exclude_unset=True` in `backend/app/api/customers.py`) carry one optional top-level
  field `likely_duplicates`, entries `{customer_id, matched}` with `matched` drawn from `phone`,
  `email`, `name_and_town`, absent when nothing in the caller's scope matches, so an unmatched answer
  is byte-identical to before; `_warned` in `backend/app/services/customers.py` runs
  `CustomerStore.likely_duplicates` (`backend/app/data/customers.py`, one statement under
  `_visible(scope)` returning identifiers and booleans only) after the commit, in a transaction of its
  own, under `visibility_scope(caller)`, and answers a `StorageUnavailable` with the success unwarned
  and one fixed log line; name, town and e-mail are folded on both sides with `casefold()` under
  `pg_unicode_fast` in the statement, the phone compared byte-wise on its stored E.164 form; an edit's
  "already held" values come from its scoped `UPDATE … RETURNING old.*` and a boolean-only contact read
  before the contacts are replaced; no migration, `SYSTEM_READS` and `ownership.py` unchanged. The SPA
  (`frontend/src/api/customers.ts` `parseLikelyDuplicates`, `frontend/src/features/customers/DuplicateWarning.tsx`,
  `CustomerDetail.tsx`, `frontend/src/features/Klienci.tsx`, the G-6 sentences in
  `frontend/src/i18n/pl.ts`) shows the warning on the saved customer's screen with links built only
  from the answer's UUIDs, in page memory only. Tests: `backend/tests/runtime/eko309/` (K-01..K-06 with
  QA's `test_eko309_qa_contrasts.py`; 94 tests), `backend/tests/static/test_eko309_qa_k02_folding_in_the_statement.py`,
  the pairs `CustomerSaved` and `LikelyDuplicate` in `backend/tests/support/frontend_contract.py`
  (pinned by `test_eko135_k01_checked_set_is_g_c`); `frontend/tests/api/customers.likely-duplicates.test.ts`,
  `frontend/tests/features/customers/k07-eko309-duplicate-warning.test.tsx`,
  `eko309-r01-created-answer-consumed.test.tsx`, `eko309-qa-r01-answer-used-on-its-screen.test.tsx`
  (rows in `architecture/capabilities.md`); backend default selection 3326 → 3330, frontend 471 → 528;
  the customer runtime suites eko301..eko305, eko308 and eko310 pass unedited (732). Gate 1
  (2026-11-28): every recommendation accepted (G-1..G-5 A, the G-6 wording in Polish, G-7 / A-5 A,
  G-8..G-12 A, G-13 / A-6 A, A-1 A, A-2 A, A-3 A, A-4 B; the three Analyst Out of scope lines
  approved); A-4 B is the declared ADR-0002 deviation (equality folded in the statement, no
  `_match_key`, no migration; `adr-deviation` label). The re-approval of 2026-11-28 on the backend
  developer's stops: S-1 B (K-06 amended, `sqlalchemy.engine` captured at INFO and every other logger
  at DEBUG; the pre-existing DEBUG result-row exposure of the EKO-3-05 edit read-back is follow-up
  #277), S-2 (one existing-test edit: `test_eko135_k01_checked_set_is_g_c` gains the two pairs, nothing
  weakened), S-3 (the Architect replaced the literal phone and e-mail of the draft's ADR-0002-C18 row
  with synthetic ones); scope re-locked, fingerprint `877a1369`. The ADR-0003 and ADR-0002 addenda are
  appended in this commit to
  [`ADR-0003-identity-and-access.md`](architecture/decisions/ADR-0003-identity-and-access.md) and
  [`ADR-0002-database-and-migrations.md`](architecture/decisions/ADR-0002-database-and-migrations.md) from
  [`EKO-3-09-duplicate-warnings-adr0002-adr0003-addendum-draft-2026-11-28.md`](architecture/decisions/EKO-3-09-duplicate-warnings-adr0002-adr0003-addendum-draft-2026-11-28.md)
  (new controls ADR-0003-C43 and ADR-0002-C18; one declared deviation, ADR-0002-C10 and the CUS-7
  equality paragraph restated). Gate 2 (2026-11-29): U-01 accepted (the previous release against the
  new answer: CI's `openapi_compat` step compared 9 operations against v0.1.2 with no breaking change;
  v0.1.2's own SPA parser a named residual); backend A-01..A-05 and frontend A-06..A-10 accepted and
  recorded as amendment lines under K-01, K-02, K-05, K-06 and K-07 of #254 (scope re-locked,
  fingerprint `16977802`). QA ran 57 mutations (EKO-3-09/M-01..M-49, base `5644f14`; M-50..M-57 and a
  re-run of M-43, base `5d3bb56`), all killed; M-09 (folding moved into Python), M-36 (the lookup
  clearing `dataset_key`) and M-10 (an ICU collation, equivalent for every runtime test, killed only by
  QA's structural static test) survived the developer suite, M-57 (the R-01 drop made one-shot) the
  fix's own tests, each killed by a test QA added; QA's own suppression in its static test was removed
  on the human's decision A and M-09 and M-10 re-run killed. Fix round 1: Reviewer R-01 (High) —
  `Klienci.tsx` kept the create answer for the whole customers destination, so a reopened customer
  showed its create-time record and warning and an edit from it reverted later edits — fixed by
  dropping the answer when the path leaves the created customer's screen, three reproducing tests red
  before the fix. Verdicts: QA PROOF HOLDS (at `5463771`, and at `5d3bb56` in fix round 1), Invariant
  Guardian PASS (at `fbe1521`, and at `e896bbf` on the fix diff), both with U-01; Reviewer STOP at
  `fbe1521` (R-01), PASS at `e896bbf`; Security Auditor PASS at `fbe1521` (risk classes auth,
  personal-data, pipeline, schema), no findings. CI: all nine checks green at `421d933`; the backend
  job's `openapi_compat` step printed `previous release v0.1.2 at be0c5f7…` and `compared 9
  operation(s) of the previous release: no breaking change`. Recorded exceptions: none. Findings
  carried on: none; the Security Auditor's standing risks are #277, v0.1.2's own SPA parser, no read
  registry for personal data, and real data blocked on the ADR-0005 impact assessment; lost updates
  between two tabs or users (the edit `PUT` carries no version) predate this task. Follow-up: #277.

- [x] **EKO-3-12** — Keep personal data out of SQLAlchemy DEBUG result-row log records (#277).
  *Done when:* a runtime test with every logger at DEBUG, `sqlalchemy.engine` included, runs a customer
  create, edit, read and list and finds no marker value in any record's message, arguments or `vars`; a
  contrast shows the capture is live; the protection covers every row read through the application
  engine; the EKO-3-09 K-06 test captures `sqlalchemy.engine` at DEBUG and still passes; the released line
  form, the log levels and every stored row are unchanged, and the text `sqlalchemy` stays under
  `backend/app/data/`.
  **Out of scope (explicit):** the EKO-3-09 warning itself; PostgreSQL's log; other libraries' DEBUG
  records (until a capture shows a value); changes to `LineFormatter`, the logging configuration or the
  released log levels; a general policy for the log levels an operator may set; the migrate and
  revision-check engines; test fixtures' own engines; `sqlalchemy.pool` DEBUG records; overlapping
  requests (added from the Issue's Out of scope list at gate 1, 2026-11-29). After EKO-3-09.
  **Done 2026-11-29:** merged in [PR #291](https://github.com/TanerCRB/Eko_CRM/pull/291) as
  `6411e2ef8a974df98186e4d72a0e5f29215cb86c` on 2026-11-29 by the human, from the operator's account
  (TanerCRB; the repository has one account); verified at `775d28f903b405e996b25607a35b403682c44be9`,
  the merge of main into the branch after #286's head pin (PR #288), after the first verified commit
  `2e834ec2c6b900d1c15aa595ba41e2f54ab16323` (the QA checkpoint; the developer checkpoint after the
  merge of main and the bookkeeping, `96caa68efedf5b99dd2f7c916bbec7294a808703`, is QA's mutation
  base); the merge conflict on the EKO-3-09 carrier's revision line was resolved by the human's
  decision Q-1 A (`SHIPPED_HEAD` kept, main's comment added), and the Invariant Guardian re-verified
  the incoming diff; the PR head `49fdd6d78a3db7a6bb90ea361ef40f1d65ac49e4` adds a cost-register row
  only after `775d28f`. Mechanism: `create_app_engine` (`backend/app/data/database.py`) wraps the
  engine's own logger (`hide_result_rows`, `_RowValueFreeLogger`), so every record of the
  application engine below INFO keeps its format string and loses its arguments, and records at INFO
  and above are unchanged (the statement text stays, its parameters hidden). Tests: backend
  `backend/tests/runtime/eko312/` (K-01, K-02 with the worker-like process probe `engine_probe.py`,
  K-03, the K-04 runtime contrast, K-06; 19 tests, 3 of them QA's two files
  `test_eko312_qa_k03_info_records_keep_their_arguments.py` and
  `test_eko312_qa_k06_answers_unchanged_while_rows_are_logged.py`),
  `backend/tests/runtime/eko309/test_eko309_k06_a_warned_save_leaves_no_trace.py` (K-04: the EKO-3-09
  K-06 carrier now captures `sqlalchemy.engine` at DEBUG, its INFO exception and its references to
  #277 removed, its revision assertion naming `SHIPPED_HEAD`; 5 tests),
  `backend/tests/static/test_eko312_k04_carrier_captures_engine_at_debug.py` (K-04 structural) and
  `backend/tests/unit/test_eko312_k05_line_form_configuration_and_echo_unchanged.py` (K-05). Counts:
  backend default selection 3337 to 3349, runtime-inclusive 5188 to 5219. Gate 1 (2026-11-29):
  Clarifications C-1 A (an in-process log record counts under ADR-0005-C3) and C-2 A (every row read
  through the application engine, whatever the table); D-1, every recommendation accepted (G-1 A,
  G-1b A, G-2 A, G-3 A, G-4 A): the ADR-0005 never-list item on statement text restated, so
  bound-parameter SQL text may stay in an in-process record at INFO (a declared deviation), C-1 A
  recorded in ADR-0005, the result-row-record requirement applied to the contrast run only, the
  EKO-3-09 K-06 revision assertion fixed to name the shipped head, and a marker in another library's
  record a stop for the human (none was found); the draft addendum accepted for implementation and
  appended to
  [`ADR-0005-personal-data.md`](architecture/decisions/ADR-0005-personal-data.md) with this entry from
  [`EKO-3-12-engine-log-records-adr0005-addendum-draft-2026-11-29.md`](architecture/decisions/EKO-3-12-engine-log-records-adr0005-addendum-draft-2026-11-29.md)
  (new control ADR-0005-C24; scope re-locked, fingerprint `ceb1bc23`). At the developer checkpoint
  (2026-11-29): W-1 A and W-2 A (the two weakening-check findings on the EKO-3-09 carrier accepted as
  recorded exceptions) and L-1 A (the draft's file name allowed in `.leftovers-allow`). Gate 2
  (2026-11-29): the four developer assumptions A-01..A-04 accepted and written into the criteria of
  #277 as amendment lines under K-01, K-02 and K-06 (scope re-locked at
  `95b0560e07699223fb0c93c5b1f2dff05ff44372`). QA ran 12 mutations (EKO-3-12/M-01..M-12; base
  `96caa68`), all killed by the final suite; M-06 (the arguments of INFO records dropped too)
  survived the developer's K-03 test, whose notice pattern accepted an unformatted template, and M-08
  (the returned row's values replaced once the row is logged) survived the developer's K-06
  comparison, which ran at WARNING, and QA's two files kill them; M-10 (a numeric `setLevel` on the
  engine's child logger in the carrier) survives the static structural check and the carrier's own
  tests and is killed only by the runtime K-04 contrast. Verdicts: QA PROOF HOLDS (at `96caa68`, QA's
  files committed on top as `2e834ec`), Invariant Guardian PASS (at `2e834ec`; at `775d28f` on the
  incoming diff of the merge of main), Reviewer PASS (1 Low), Security Auditor PASS (risk classes auth,
  personal-data, schema), no findings, with a gate-3 note on three paths outside the protection. CI:
  at the merged head `49fdd6d` all nine required checks completed green before the merge, both runtime
  jobs (the composition and the checked images) included. Recorded exceptions: EKO-3-12/weakening-1
  (the carrier's assertion that no `sqlalchemy.engine` record below INFO was captured, removed as K-04
  requires) and EKO-3-12/weakening-2 (the carrier's revision assertion naming the shipped head
  constant), both blocking again on 2026-12-31, in
  [`architecture/exception-register.md`](architecture/exception-register.md). Findings carried on:
  Reviewer R-01 (an engine derived with `execution_options(...)`, or an assignment to `engine.echo`,
  drops the protection; nothing uses either today) was recorded as a known limit by the human's
  decision Q-2 A and became follow-up [#290](https://github.com/TanerCRB/Eko_CRM/issues/290). Not
  proven by this task: the three paths outside the protection that the Security Auditor named
  (derived engines, `echo` assignments, and the INFO `[raw sql] %r` record of
  `Connection._cursor_execute`, which logs parameters whatever `hide_parameters` says and which no
  application path reaches today), a running uvicorn, worker or seed process, a production sink, and
  other libraries' DEBUG records (a clean capture is an observation, not a claim).

- [x] **EKO-3-14** — Open a customer in a side sheet over a customers table, as P2 designs (#346).
  *Done when:* frontend tests prove: `/klienci` shows the customers as a table in a labelled,
  focusable scroll region (one row per customer the list read returns, in its order; name, country
  and archived mark only); activating a name opens the record in a sheet over the unchanged list at
  `/klienci/<id>`; opening that location directly shows the list with the sheet open, an unreadable
  id and a nonexistent id look the same; the record, edit, archive and restore, notes and follow-ups
  work inside the sheet with the same requests plus one list re-read after each successful change;
  Escape closes only the innermost layer; the sheet is a named modal dialog, closes by button and
  Escape, pushes `/klienci` and puts focus on the opening link (or the "Klienci" heading); create
  still opens `/klienci/nowy` and lands on the new record in the sheet from the create answer;
  search, filter, owner selector and reassignment behave as before; no API change. One real-browser
  runtime test proves focus containment, the nested Escape, close and focus return, and the sheet
  and table geometry at 1280, 700 and 390px; the sheet's look against P2 is judged by the human at
  gate 2.
  **Out of scope (explicit):** list columns the read does not carry (town, next visit, open actions,
  owner) and a manager-specific table, until a backend Story extends the list read; new customer in a
  sheet; closing by backdrop click (until a later design package); column sorting, sticky header and
  virtualised rows, and P2's "/" shortcut (separate Stories); P2's record tabs and plan-visit and
  reassign buttons; any API change; the app shell (EKO-1-42), My day (EKO-4-10), follow-ups board (#347), shared
  controls styling (#348); P2 demo material; accessibility audit.
  After EKO-1-42 (P2 design review, package 3).
  **Done 2026-12-12:** merged in [PR #370](https://github.com/TanerCRB/Eko_CRM/pull/370) as `dc61514` on 2026-12-12 at 17:08 UTC by the human, from
  the operator's account (TanerCRB; the repository has one account, so the gate-2 rule "one person"
  holds); verified at `a49646d` (QA's checkpoint of fix round 2), after the earlier verified commits
  `b02feba` (round 0) and `3e34e0b` (round 1); the merged head `9b29d7a` adds only cost-register rows
  and a merge of main that renewed register exceptions (`docs/architecture/exception-register.md`)
  after `a49646d`. Production change, frontend only (no backend file under `backend/app`, no API or
  schema change): `/klienci` shows the list as a table (name link, country, archived mark) in a
  focusable region named "Lista klientów" that scrolls sideways, and opens a customer at
  `/klienci/<id>` in a modal side sheet (`frontend/src/components/SideSheet.tsx`, a native `dialog`
  opened with `showModal()`) over the list, which stays mounted, so the search term, filter, owner and
  selection survive opening and closing; Escape closes only the innermost layer, a browser close
  request is told apart from Escape, the note and follow-up forms are layers through
  `frontend/src/components/sheetLayer.ts`, and focus returns to the customer's link. Proof:
  `frontend/tests/features/customers/eko314-k01-customers-table.test.tsx`,
  `eko314-k02-sheet-over-list.test.tsx`, `eko314-k03-direct-visit-and-create.test.tsx`,
  `eko314-k04-record-in-sheet.test.tsx`, `eko314-k05-sheet-modal-close.test.tsx`,
  `eko314-k06-nothing-beyond-today.test.tsx`, the fix-round tests `eko314-fix-r01-close-request`,
  `eko314-fix-r02-note-layers`, `eko314-fix-r03-focus-after-loading` and
  `eko314-fix-r04-escape-outside-form` in the same directory, QA's `eko314-qa-native-cancel`,
  `eko314-qa-not-found-after-list`, `eko314-qa-r1-escape-mark`, `eko314-qa-r1-focus-once` and
  `eko314-qa-r1-history-jump` there and `frontend/tests/features/notes/eko314-qa-r1-escape-outside-sheet.test.tsx`
  (13 existing test files amended; frontend suite 1312 before, 1393 at `a49646d`), and, in a real
  Chromium, the one backend file `backend/tests/runtime/test_eko314_customer_sheet_browser.py`
  (`test_eko314_customer_sheet_geometry_containment_nested_escape_and_focus_return`: geometry at
  1280, 700 and 390 px, 30 Tab and 30 Shift+Tab never leaving the sheet, nested Escape, focus return,
  region scroll at 390 px, the only write `POST /api/customers`), which passed unmutated at every QA
  round. Gate 1 (D-1): the sheet wraps Tab and Shift+Tab in script, because Chromium's native modal
  lets Tab reach the browser chrome; scope locked at fingerprint `98ff06be`. Decisions taken in the
  fix rounds and recorded on #346: D-2 (a close request that is not a keyboard Escape goes back in
  history when the entry before the sheet is the list; Escape and the close button push `/klienci`),
  D-3 (the note and follow-up forms are layers; Escape there keeps the sheet and the typed text), D-4
  (focus after a close during a list read is held until the list answers, replacing A-07), D-5 (a
  cancelable close request with no key over typed text is treated like Escape; an uncancellable one
  closes the sheet), D-6 (an unhandled keyboard Escape asks the forms the same way), and A-08 with
  QA's F-01 (Low): a close request goes back only for a sheet a table click opened in this mount, and
  after a multi-entry jump from the history menu it can go back into another customer's sheet.
  Gate 2 (2026-12-12): the human accepted all assumptions, the scope amended and locked at
  fingerprint `382a397d`: backend (runtime test) A-01..A-06 and frontend A-01..A-06 and A-09..A-12
  (A-07 withdrawn, replaced by D-4); frontend A-03 (Escape while a PUT is in flight leaves the form)
  had no test at merge, follow-up #372. K-07 (the table and the sheet look as `customer.png`
  designs them) accepted by the human at gate 2. QA ran its mutations in three rounds, on `13ac611`
  (production code of `b02feba`), `5624195` and `a49646d`; every mutation is killed by the final
  suite except EKO-3-14/M03 (the sheet's keydown nested-dialog guard removed), which survived as
  redundant with today's children, `ConfirmDialog` being the only nested dialog and stopping Escape
  itself; M37, M45, M46, M49, M32, M50, M51 and M59 first survived the developers' tests and are
  killed by QA's added tests, and M04, M05 and the sheet geometry mutations M21..M23 are killed
  only by the Chromium test (M20, the region's overflow, by it and by a jsdom test). Verdicts: Reviewer STOP at round 0 (R-01 Medium, R-02
  Medium, R-03 Low), STOP at round 1 (R-04 Medium, R-02 resolved only with focus inside the form),
  PASS at round 2; Invariant Guardian PASS at `b02feba`, `3e34e0b` and `a49646d`, no finding; QA
  PROOF HOLDS at all three rounds (F-01 Low at round 1, accepted as A-08); Security Auditor PASS at
  round 0 (risk class personal-data; not re-run on the fix diffs, which only change Escape and
  close-request routing and add in-memory state holding opaque ids, the Guardian checking
  ADR-0005-C12 and C13 on both). CI: all nine required checks green at the merged head `9b29d7a`,
  after a merge of main fixed an environmental red of process-ci (expired EKO-1-23 exceptions).
  Recorded exception: EKO-3-14/M03, accepted by the human at gate 2 on 2026-12-12, blocks again
  2027-03-12. Follow-up: #372. Not proven by this task: real Android Back or CloseWatcher
  behaviour (D-2 and D-5 proven in jsdom only, with a hand-built keydown then `cancel` sequence that
  Chromium is assumed to produce); D-6 (Escape outside a form) in jsdom only, the Chromium test
  covering none; browsers other than headless Chromium; screen readers; the manager role in a real
  browser; focus return on a slow real network; background scroll lock (not required); the due-day
  term of a follow-up form's typed-input check (no test types only a due day); the customer edit
  form, which is not a sheet layer and discards its draft on Escape by design (C-7); the known
  limit of A-08. The qualified capability row of the SPA customers screen, the mutation rows and the
  exception entry are in this documentation PR.

## EKO-4 — Visits, notes and actions

- [x] **EKO-4-01** — Let a rep plan visits and see their agenda (#268).
  *Done when:* server and frontend tests prove: a visit belongs to one customer and one owner (the
  planning rep); a rep can plan only for own customers (contrast: another rep customer answers as
  non-existent, the manager is denied); a visit is Planned until its end instant and Held afterwards,
  derived and never stored; times are stored as instants and selected by Europe/Warsaw day ranges,
  including the 23-hour and 25-hour days; nonexistent and ambiguous DST local times are rejected with
  their reason; a per-visit address overrides the customer address without changing it; a rep reads
  only own visits and the manager reads all; the My day screen shows the next visit, the agenda of the
  day and a five-day strip from `warsaw.ts`; no Google call is made and the customer record is unchanged.
  **Out of scope (explicit):** Google sync (EKO-5); move, cancel, Moved (EKO-4-02); notes and actions
  (EKO-4-03, EKO-4-04); archive and reassignment effects on visits (EKO-4-06, EKO-3-07); manager
  planning; recurring visits (later); dashboard; a free-text visit purpose, an idempotent create,
  paging of the visit lists, a next visit in the customer views and a backend "today" (ADR-0002-C14)
  (added at gate 1, 2026-11-26).
  After EKO-3-01.
  **Done 2026-11-28:** merged in [PR #271](https://github.com/TanerCRB/Eko_CRM/pull/271) as `79acda6` on 2026-11-28 by the human, from the operator's
  account (TanerCRB; the repository has one account); verified at `8adda5b`, the merge of main into
  the branch after EKO-3-11's gate 3, with `backend/` and `frontend/src/` identical to the first
  verified commit `736ca6e` (the QA checkpoint; the developer checkpoint `ab2146f` is QA's mutation
  base); the PR head `0a1ff1f` adds cost-register rows only. Tests: backend
  `backend/tests/runtime/eko401/` (K-01..K-05, K-07, with QA's `test_eko401_qa_contrasts.py`; 120
  tests), `backend/tests/runtime/test_eko401_k01_visit_identifiers_after_a_restore.py` and
  `test_eko401_k04_warsaw_zone_in_the_image.py` (both run live by QA),
  `backend/tests/unit/test_eko401_k03_wall_time_resolver.py`, `test_eko401_k03_visit_body_bound.py`,
  `test_eko401_k04_warsaw_ranges.py`, `test_eko401_qa_k01_identifiers_in_a_fresh_process.py`,
  `backend/tests/static/test_eko401_k01_visit_table_revision.py`,
  `test_eko401_adr0003_c42_visit_is_an_owned_table.py`, and the `visit.owner_subject` case of
  `backend/tests/runtime/eko308/test_eko308_k05_display_name_retention.py` (ADR-0005-C21); frontend
  `frontend/tests/time/warsaw.test.ts`, `warsaw-qa-zone-at-import.test.ts`,
  `frontend/tests/api/visits.test.ts` and `frontend/tests/features/visits/` (`MyDay`, `VisitSchedule`,
  `PlanVisit`, `k07-spa-requests`, `qa-guards-and-markup`; K-06 and the K-07 SPA line), 73 tests under
  `TZ=America/New_York`; the six visit pairs in `backend/tests/support/frontend_contract.py`. Gate 1
  (2026-11-26): every recommendation accepted (G-1..G-4, G-6..G-8 and G-10 A, the G-5 foundation risk
  accepted, G-9 needing no decision; A-1..A-7 A); the Definition of done identifier line corrected
  under A-1 A (UUIDv4 from the application, no sequence); the addendum draft accepted (A-5 A) and
  appended to ADR-0003 (new control ADR-0003-C42) and ADR-0005 with this entry. Gate 2 (2026-11-28):
  all 20 developer assumptions (backend A-01..A-10, frontend A-01..A-10) accepted and written into the
  criteria of #268 as amendment lines (scope re-locked, fingerprint `24e16633`); the edits to existing
  tests the developers stopped on (the planted `/api/visits` path renamed in the eko110 and eko115
  tests, `visit` added to the eko306 `TRUNCATE`, the six visit pairs added to the eko135 pin) judged
  one by one by the Guardian. QA ran 50 mutations (EKO-4-01/M-01..M-23b, M-F01..M-F15; base
  `ab2146f`), all killed by the final suite; 8 survived the developers' suites (M-02, M-04r, M-05,
  M-22b, M-F02b, M-F05, M-F06, M-F13) and are killed by QA's four test files; M-04 was a run that did
  not happen, redone as M-04r. Verdicts: QA PROOF HOLDS (at `ab2146f`), Invariant Guardian PASS (at
  `736ca6e`, and at `8adda5b` on the merge of main), Reviewer PASS (2 Low), Security Auditor PASS
  (risk classes auth, personal-data, pipeline, schema). CI: green on every job at `16aca82`, the
  branch before the merge of main, the composition runtime job after one re-run of an environmental
  failure; at the merged head `0a1ff1f` every job green, the two runtime jobs
  completing after the merge (2026-11-28). Recorded exceptions: none. Findings carried on: Reviewer R-01 (My day keeps an ended
  visit as the next visit while the screen stays open) and R-02 (a `rep`+`manager` caller is offered
  other reps' customers when planning). Follow-ups: #275 (R-01), #276 (R-02).

- [x] **EKO-4-02** — Let the owner move and cancel visits (#279).
  *Done when:* server and frontend tests prove: changing the start of a Planned visit sets Moved at
  most once, and changing place or duration, or naming the same start, does not; deleting asks
  reschedule (Moved) or cancel (Cancelled) and removes no row; a Held visit can be marked "did not
  happen" and becomes Cancelled; a Cancelled visit cannot be moved or cancelled again; only the
  owner of the visit can move or cancel (contrast: the manager is denied, another rep visit answers
  as non-existent); Planned and Held stay derived; visits stored by EKO-4-01 read as before; no
  Google call is made and the customer record is unchanged.
  **Out of scope (explicit):** changes from Google and Awaiting decision (EKO-5-03, EKO-5-04);
  mirroring to Google and Unsynchronised (EKO-5-02); notes (EKO-4-03); archive and reassignment
  effects on visits (EKO-4-06, EKO-3-07); restoring a Cancelled visit; a visit description field;
  recurring visits (later); dashboard; follow-ups #275 and #276 (not absorbed); changing a visit's
  customer, a stored cancel reason or history, an idempotency key for move and cancel, paging, and
  detecting a conflict between two edits of one visit (the last committed edit wins, a Cancelled
  visit refuses every later change) (added from the Issue's Out of scope list at gate 1, 2026-11-28;
  the edit-conflict line was added at gate 1).
  After EKO-4-01.
  **Done 2026-11-29:** merged in [PR #281](https://github.com/TanerCRB/Eko_CRM/pull/281) as `fba856e` on 2026-11-29 by the human, from the operator's
  account (TanerCRB; the repository has one account); verified at `b5da1ed`, the merge of main into
  the branch after EKO-3-09's PR #280, after the first verified commit `3861005` (the QA checkpoint;
  the developer checkpoint `5e8da2e` is QA's mutation base) and the round 1 fix `58173ec`; the PR
  head `0b32a26` adds cost-register rows only after `b5da1ed`. Tests: backend
  `backend/tests/runtime/eko402/` (K-01..K-06, 135 tests, 13 of them QA's three files
  `test_eko402_qa_moved_is_never_cleared.py`, `test_eko402_qa_cancel_contrasts.py` and
  `test_eko402_qa_upgrade_whatever_the_run_date.py`),
  `backend/tests/static/test_eko402_k06_moved_and_cancelled_revision.py`,
  `backend/tests/static/test_eko402_adr0003_c43_a_change_takes_the_own_scope.py`,
  `backend/tests/unit/test_eko402_k02_change_body_bound.py`, and the two visit request pairs
  (`VisitChangeInput`, `VisitTimesInput`) in `backend/tests/support/frontend_contract.py`; earlier
  EKO-4-01 tests amended for the new facts only, each judged by the Guardian
  (`backend/tests/runtime/eko401/test_eko401_k05_state_derived_from_the_clock.py`, with a planted
  state-column contrast added, and
  `backend/tests/runtime/test_eko401_k01_visit_identifiers_after_a_restore.py`, whose round 1 fix
  pins the exact defaulted visit columns); frontend
  `frontend/tests/api/visits.eko402-k07-change-client.test.ts`,
  `frontend/tests/features/visits/eko402-k07-visit-actions.test.tsx`,
  `frontend/tests/features/visits/eko402-k07-my-day-cancelled.test.tsx` and
  `frontend/tests/time/warsaw.eko402-wall-time-of.test.ts` (K-07). Counts: backend default selection
  3326 to 3333, runtime-inclusive 4948 to 5090; frontend 471 to 533. Gate 1 (2026-11-28, D-1): every
  recommendation accepted (G-1..G-6 A, Q-1..Q-5 A, A-1..A-7 A, A-4b A, A-8 A): only the visit's owner
  changes it (new control ADR-0003-C44, with ADR-0003-C41 restated to customer
  changes, a declared deviation); `PUT /api/visits/{visit_id}` with the whole body, no `DELETE` route,
  `POST .../reschedule` always sets Moved, `POST .../cancel` also serves "did not happen" and a repeat
  answers 200, `state` gains `"cancelled"` and `VisitOut` a required `moved`, and no new ADR-0004
  control (K-06's migration test is the proof); the draft addendum accepted for implementation and
  appended to ADR-0003 with this entry (scope re-locked, fingerprint `0ef619eb`). Gate 2
  (2026-11-29, recorded after the merge): all 13 developer assumptions (backend A-01..A-06, frontend
  A-F01..A-F07) accepted and written into the criteria of #279 as amendment lines (scope re-locked,
  fingerprint `a3c41f80`); A-06 (a customer restored between the refused `UPDATE` and the reason read
  is answered `restore it first`) has no test, and its test is follow-up #285. QA ran 51 mutations
  (EKO-4-02/M-01..M-39 with M-35b, M-F01..M-F12; base `5e8da2e`), all killed by the final suite
  except M-16 (`cancelled.is_(False)` removed from the cancel `UPDATE`), which is equivalent: a
  second cancel writes `true` over `true` and the answer is byte-equal, so it is evidence neither
  way; M-02 (Moved re-derived on every edit) and M-19 (Held judged before Cancelled) survived the
  developers' suite, and M-33 (a backfill of Cancelled on the database clock) passed its runtime
  half on a run date before the test's "past" visit, and QA's three backend files kill them. Verdicts:
  QA PROOF HOLDS (at `5e8da2e`, QA's files committed on top as `3861005`), Invariant Guardian PASS
  (at `3861005`; at `58173ec` on the round 1 fix diff; at `b5da1ed` on the incoming diff of the merge
  of main), Reviewer PASS (3 Low), Security Auditor PASS (risk classes auth, personal-data, pipeline,
  schema). Round 1: CI at `fb84eab` was red in both runtime jobs on one EKO-4-01 test, which
  asserted that no `visit` column has a default while revision `0011` gives `moved` and `cancelled` a
  `false` default; the test was over-broad for its invariant, and the fix (`58173ec`, test only) pins
  the exact result over every `visit` column. CI: at `2a964ea` (verified `58173ec`) all nine required
  checks passed, both runtime jobs included. At the merged head `0b32a26` the seven checks other
  than the two runtime jobs had passed, and the human merged while the two runtime jobs (the
  composition and the checked images) were still in progress; their result at that head:
  both failed on one test only, 1 failed and 1850 passed in each ([composition](https://github.com/TanerCRB/Eko_CRM/actions/runs/46253411654/job/141316586755),
  [checked images](https://github.com/TanerCRB/Eko_CRM/actions/runs/46253411654/job/141317191166)): EKO-3-09's no-trace test pinned the
  migration head at `0010`, which the merge of EKO-3-09 into this branch brought in and EKO-4-02's `0011`
  outdated; `main` was red until the head bump of [#286](https://github.com/TanerCRB/Eko_CRM/issues/286)
  ([PR #288](https://github.com/TanerCRB/Eko_CRM/pull/288)). Recorded exceptions: none. Findings carried on: Reviewer R-01 (the read-back
  guard of a visit write runs after the commit, so a write whose read-back comes back empty is already
  committed) became follow-up #283, R-02 (after a refused or failed change the screen keeps the stale
  visit and its actions until a reload) became follow-up #284, and R-03 (a browser tab still running
  the previous SPA fails closed on a list holding a Cancelled visit until a full reload) was accepted
  as it is, with no follow-up. Not proven by this task: the previous release on schema `0011` (A-8 A,
  no release at `0010` exists; during a rollback a Cancelled visit reads as Planned or Held), and the
  lab and image runtime tests touched by the head bump, which were edited mechanically and run only in
  CI.
- [x] **EKO-4-07** — Add the test owed for EKO-4-02 assumption A-06 and rename the visit-change control from ADR-0003-C43 to C44 (#285, #287).
  *Done when* (restated at gate 3 to the text locked at gate 1, C-1..C-3): a deterministic test (stubbed or
  interleaved read, no timing race) proves that a move or reschedule refused for an archived customer,
  with the customer restored between the refused scoped `UPDATE` and the reason read, is answered 409
  `restore it first` with the visit row byte-equal, with the contrast that the same restore committed
  before the request lets the change succeed, and fails when the reason path re-reads the customer or
  the refused `UPDATE` is retried (QA records both mutations killed by it); every reference to the
  visit-change control in `backend/app/`, `backend/tests/` and `frontend/src/` says ADR-0003-C44 while the
  EKO-3-09 references still say C43, the renamed static test passes, the weakening and leftovers checks
  are clean, and the ADR-0003 numbering paragraph and the EKO-4-02 draft keep their printed text (C-1,
  C-2; the gate-3 documentation PR appends a dated note to ADR-0003); no behavior of the visit API
  changes.
  **Out of scope (explicit):** any behavior change of the visit API (a minimal fix only if the new test
  shows the code does not behave as accepted); R-01/R-02 follow-ups #283 and #284; changing the
  restore-first answer; the EKO-3-09 C43 text and references; rewriting dated records.
  After EKO-4-02.
  **Done 2026-11-30:** merged in [PR #292](https://github.com/TanerCRB/Eko_CRM/pull/292) as `d86c69d` on 2026-11-30 by the human, from the
  operator's account (TanerCRB; the repository has one account, so the gate-2 rule "one person" holds);
  verified at `a5ea6d1`, the developer's fix checkpoint that added the K-05 test, after the first verified
  commit `be87948`; the merged head `4eec692` adds cost-register rows only after `a5ea6d1`, and all nine
  required checks passed at it, both runtime jobs included. Tests: backend
  `backend/tests/runtime/eko407/test_eko407_k01_restored_between_the_update_and_the_reason.py` (K-01, 6 tests on real
  PostgreSQL: an `after_cursor_execute` listener on the application's own engine commits the restore right
  after the refused `UPDATE`, no production seam),
  `backend/tests/static/test_eko407_k02_the_visit_change_control_is_cited_as_c44.py` (K-02, K-03, 13 tests),
  `backend/tests/static/test_eko407_k05_the_dated_records_keep_their_printed_text.py` (K-05, 4 tests), and
  `backend/tests/static/test_eko402_adr0003_c44_a_change_takes_the_own_scope.py` (K-04, the renamed static
  test, 3 tests, detected by git as a rename); the only existing test amended is the docstring of
  `backend/tests/runtime/eko402/test_eko402_k04_only_the_owner_changes_a_visit.py`, and the frontend change is one
  comment in `frontend/src/features/visits/VisitActions.tsx`. Counts: backend default selection 3337 to 3354,
  runtime selection +6. Gate 1 (2026-11-29): the Story's Part 2 was re-cut by the clarifications C-1 (the
  ADR-0003 numbering paragraph is kept, and the gate-3 documentation PR appends a dated note), C-2 (the
  EKO-4-02 draft keeps its printed C43) and C-3 (the contrast is the same restore committed before the
  request, and the A-06 mutations are the re-read and the retry); the scope was locked at fingerprint
  `1f349a3`. Gate 2 (2026-11-30, recorded after the merge): the three developer assumptions accepted and
  written into the criteria of #285 as amendment lines (scope re-locked, fingerprint `fb1da26`): A-01 (the
  contrast commits the same restore statement, `archived_at = NULL`, on a separate connection rather than
  through the HTTP restore operation), A-02 (the renamed static test cites "the ADR-0003 addendum
  2026-11-28, first rule; C35, C36" instead of the draft's "section 1"), A-03 (the hook stays armed for
  the whole request, so a retried `UPDATE` fires it twice and fails `fired == 1`); the frontend developer
  had none. QA ran 15 mutations (EKO-4-07/M-EKO-4-07-01..14 with 08b; bases `be87948` for 01..10 and
  `a5ea6d1` for 11..14), every one killed or reported by the final suite and none surviving; M-EKO-4-07-02
  (the refused scoped `UPDATE` retried once in `_change`) passes every eko401 and eko402 runtime test, 220
  of them, so the new K-01 test is A-06's only guard. Verdicts: QA PROOF HOLDS (at `be87948` and `a5ea6d1`),
  Invariant Guardian PASS (at `be87948`, at `a5ea6d1`, and on the local merge of the later main, never pushed,
  because the listener goes through the engine's event dispatch, which EKO-3-12's wrapper on the engine's
  logger does not touch), Reviewer PASS and Security Auditor PASS (at `be87948`; the later fix adds one static
  test and changes nothing they judged; risk classes auth and personal-data), no finding of any severity.
  No role returned STOP, so there was no fix round. CI: at `4eec692` all nine required checks passed, both
  runtime jobs included. Recorded exceptions: none. Not proven by this task: the K-01 guarantee holds at the
  application engine's default READ COMMITTED isolation and nothing pins the level (under REPEATABLE READ the
  re-read mutation M-EKO-4-07-01 would become equivalent); the hook relies on psycopg reporting rowcount 0
  for the refused `UPDATE ... RETURNING`, shown only by the contrast's `fired` count of 0 against 1; the
  restore in the test is SQL, not the HTTP restore operation; the permanent K-02 test pins only the listed
  files, so a new C43 citation of the visit-change control elsewhere is caught only by a sweep (the QA sweep
  of `backend/` and `frontend/src/` left exactly the EKO-3-09 lines and the test's own literals); the K-05 test
  checks content by substring, so it cannot tell a legitimate appended note from an edit made elsewhere in
  ADR-0003, and the diff half of K-05 (no change under `docs/architecture/`, one append-only hunk of this
  entry in this file) was QA's recorded diff at `a5ea6d1`, not a permanent test. The ADR-0003 numbering
  paragraph, the EKO-4-02 draft and the dated EKO-4-02 rows stay as printed; the dated note is appended to
  ADR-0003 and the capability and mutation rows are in this documentation PR.

- [x] **EKO-4-08** — Roll back a visit write whose read-back is empty and re-read visits after a refused change (#283, #284).
  *Done when:* in `VisitStore._change` and `VisitStore.create` the read-back is checked before commit, and a
  runtime test that empties it asserts nothing stored (contrast: a normal request stores), QA records the
  commit-first mutation killed in each; a Vitest test shows a 409 on a visit change reads the visit lists
  again so the visit shows its current state and actions, in contrast 422 keeps the dialog and values; no
  change to visit API answers.
  **Out of scope (explicit):** any change to visit API answers; optimistic updates; success notice;
  recovery for an empty read-back; visit rules.
  After EKO-4-02, EKO-4-07.
  **Done 2026-12-01:** merged in [PR #300](https://github.com/TanerCRB/Eko_CRM/pull/300) as `ec24643` on 2026-12-01 by the human, from the
  operator's account (TanerCRB; the repository has one account, so the gate-2 rule "one person" holds);
  verified at `7d7a996`, QA's checkpoint of fix round 1, after the round-0 commits judged at `bf4418f` (the
  developers' checkpoint) and `0c2febd` (QA's); the merged head `e1696a8` adds after `7d7a996` only
  cost-register rows and a merge of main carrying the #298 fix ([PR #301](https://github.com/TanerCRB/Eko_CRM/pull/301), the eko201 route walk dated on a
  fixed far-future day), which the Invariant Guardian judged PASS at `d03b039`, and the full CI passed at
  `e1696a8`, both runtime jobs included. Tests: backend
  `backend/tests/runtime/eko408/test_eko408_k01_create_with_an_empty_read_back_stores_nothing.py` (K-01, K-06, 3 tests),
  `backend/tests/runtime/eko408/test_eko408_k02_change_with_an_empty_read_back_stores_nothing.py` (K-02, K-06, 4 tests, edit and
  reschedule) and QA's `backend/tests/runtime/eko408/test_eko408_qa_another_reps_change_is_rolled_back.py` (the EKO-4-02 M-20
  re-run asked by the Architect, 4 tests), all on real PostgreSQL 18, the read-back emptied by a
  `before_cursor_execute` listener on the application's own engine (`backend/tests/runtime/eko408/conftest.py`) that swaps the
  written visit's identifier in the read-back `SELECT`, so nothing is deleted and no production seam is added;
  frontend `frontend/tests/features/visits/eko408-k03-refusal-rereads.test.tsx` (K-03, 9 tests),
  `eko408-k04-no-reread-on-rejection.test.tsx` (K-04, 7 tests), `eko408-k05-refused-dialog-closes-or-stays.test.tsx` (K-05,
  5 tests), `eko408-r-fix-dialog-follows-visit.test.tsx` (Reviewer R-01..R-03 and A-06, 9 tests), and QA's
  `eko408-qa-k05-dialog-closes-in-place.test.tsx` (3 tests) and `eko408-qa-r03-answered-change-clears-refusal.test.tsx` (3 tests);
  K-06 also rests on the unaltered eko401, eko402 and eko407 runtime suites and the OpenAPI contract checks.
  No existing test was altered. Production change: in `backend/app/data/visits.py` the read-back guard of
  `VisitStore.create` and `VisitStore._change` runs before `connection.commit()`, so leaving the block
  uncommitted rolls the write back and the request answers 500 as before; in the SPA the open change and its
  refusal live in the new `frontend/src/features/visits/RefusalScope.tsx`, one per listed screen, which renders the
  dialog keyed `visitId:action`, and `useVisits` keeps the last listed answer while the same request is
  retried. Counts: backend runtime selection eko401+eko402+eko407+eko408 237; frontend 626 tests in 69 files.
  Gate 1 (2026-11-30): G-1 A with G-1a (a change refused with 409 `visit held`, `visit cancelled`,
  `restore it first` or with 404 reads the visit lists again; 422, a plain failure and 403 do not), G-2 A with
  G-2a (after the re-read the open dialog closes when the visit no longer offers its action, the refusal text
  kept visible, and stays open with the typed values when it still does), G-3 A (the read-back is checked
  before the commit and the transaction rolls back), G-4 A (the same read-back-after-commit shape in
  `VisitStore.cancel` and in `CustomerStore` edit, archive and restore is follow-up #297); the scope was
  locked at fingerprint `7fa45c5`. Gate 2 (2026-12-01): the eight developer assumptions accepted and written
  into the criteria of #283 as amendment lines (scope re-locked, fingerprint `cfcd076`): backend A-01 (the
  shared runtime client does not raise, so the K-01 and K-02 tests assert 500 and identify the guard by the
  exception the request layer logs on `app.main`, its type and exact message) and A-02 ("no row in any scope"
  is a scope-free count by the identifier taken from the `INSERT`'s own parameters, on a separate
  connection); frontend A-01 (closing a still-open refused dialog takes its refusal text with it), A-02 (the
  refusal text outside the dialog stays until the next answered change of any visit in that list, a dialog
  closed by the user, a new refusal, or leaving the list), A-03 (that text is a focusable `role="alert"`
  paragraph at the top of the list area, its position not asserted), A-04 (a re-read does not show the
  loading state; the previous rows stay until the new answer), A-05 (focus after a re-read close goes to the
  refusal text, after a user close to the opener or to the same action where the visit is now listed, and
  after a success whose row left the list nowhere, as before) and A-06 (after a re-read that fails and a
  retry that lists the visit still offering the action, the dialog stays closed and the text stays outside).
  QA ran 32 mutations (EKO-4-08/M-EKO408-01..32; base `bf4418f` for 01..17 and `fe769f2` for 18..32, 18..23
  re-running the round-0 frontend mechanisms on the new structure): 31 killed and one surviving,
  M-EKO408-23 (`key={next.id}` removed from `NextVisit`), an equivalent mutation because after the fix the
  next-visit card's subtree holds no per-visit state, recorded as exception EKO-4-08/M-EKO408-23. Two
  mechanisms survived the developers' own tests and are killed only by QA's added files: M-EKO408-15 (the
  dialog never closed by the re-read, masked in round 0 by the next-visit card's remount) and M-EKO408-30 (an
  answered 422 or plain failure of another visit no longer clearing the refusal text). M-EKO408-01 is killed
  only by the K-01 tests and M-EKO408-02 only by the K-02 tests, so each method's fix has its own proof; with
  the owner condition removed from the change `UPDATE` (M-EKO408-03) another rep's change is now rolled back
  behind a 500, and only with the commit also moved first (M-EKO408-04) is the other owner's row rewritten.
  Verdicts: QA PROOF HOLDS (at `bf4418f` and `fe769f2`), Invariant Guardian PASS (at `0c2febd`, at `7d7a996` and on
  the merge of main at `d03b039`), Security Auditor PASS (at `0c2febd` and `7d7a996`; risk classes auth,
  personal-data, schema), no finding from either. One fix round: the Reviewer returned STOP at `0c2febd` with
  R-01 Medium (in My day a refused change whose visit becomes the next-visit card on re-read lost its open
  dialog and refusal text), R-02 Low (focus dropped to `<body>` after the automatic close) and R-03 Low (the
  refusal text outside the dialog could outlive later changes), all three fixed in the frontend in round 1
  (the naming part of R-03, naming the visit in the refusal text, left out by the human's decision); the
  Reviewer's round-1 verdict at `7d7a996` was PASS with one new R-04 Low (after a successful change whose row
  leaves the list or moves between the card and the agenda, keyboard focus drops to `<body>`), moved to
  follow-up #302 at gate 2 with A-05 accepted. Recorded exceptions: EKO-4-08/M-EKO408-23, accepted at gate 2,
  blocks again 2027-06-01. Not proven by this task: that an empty read-back can happen in production (the
  tests force it); the same shape in `VisitStore.cancel` and `CustomerStore` (#297); the backend at any
  isolation other than READ COMMITTED with psycopg and the pool's default rollback on return; the SPA outside
  jsdom (no real `showModal` top layer, `inert`, focus or screen-reader announcement); the relocation of a
  dialog between card and agenda in My day only, since the Visits layouts have no such split; the QA R-03
  tests in My day only, with 403 as the clearing answer not exercised on its own; focus after a successful
  change whose row leaves the list (#302); a second refusal arriving while a re-read is in flight (Out of
  scope). The capability and mutation rows and the exception entry are in this documentation PR.

- [x] **EKO-4-03** — Let users write notes on visits and customers (#296).
  *Done when:* server and frontend tests prove: a rep adds a note to a visit of its own customer in
  any state and it is linked to the customer with its author; only the author edits a note
  (contrast: the manager cannot edit a rep note, a rep cannot edit the manager note); the manager
  adds a note to any customer and it is shown as a manager note; cancelling a visit keeps its notes;
  a rep never reads or writes another rep notes (another rep record answers as non-existent);
  note text appears in no log line; visits and customers stored earlier read as before.
  **Out of scope (explicit):** actions (EKO-4-04); reminders (EKO-4-05); archive and reassignment
  effects on notes (EKO-4-06, EKO-3-07); deleting a note; rich text and history; dashboard; erasure;
  an idempotent note create and detecting a conflict between two edits of one note (the last
  committed edit wins); an "edited" mark or an edit time on a note; telling apart two authors with
  one display name; notes on a visit in Awaiting decision (EKO-5-04); notes on a past visit whose
  owner is no longer the customer's owner (EKO-3-07) (the last five added from the Issue's Out of
  scope list at gate 1, 2026-11-30, D-1).
  After EKO-4-02.
  **Done 2026-12-01:** merged in [PR #299](https://github.com/TanerCRB/Eko_CRM/pull/299) as `4c7d699` on 2026-12-01 at 12:49 UTC by the human, from
  the operator's account (TanerCRB; the repository has one account, so the gate-2 rule "one person"
  holds); verified at `2c1ae1b`, the round 2 fix, after the first verified commit `0b7d8fe` (QA's
  checkpoint; the developer checkpoint `0dfd22d` is QA's mutation base) and the round 1 fix
  `4595018`; after `2c1ae1b` the branch took `main` twice (`ceaef71`, which brought the fix of #298 from
  [PR #301](https://github.com/TanerCRB/Eko_CRM/pull/301), and `f8b982c`, which brought EKO-4-08 from
  [PR #300](https://github.com/TanerCRB/Eko_CRM/pull/300), `docs/PLAN.md` keeping both entries) and
  the step-15 integration fix `7286696` (frontend only, below); the merged head `c6e71f6` adds
  cost-register rows only after `7286696`. Tests: backend `backend/tests/runtime/eko403/` (K-01..K-06,
  96 runtime tests on real PostgreSQL with OIDC-stub tokens, three of them in QA's two files
  `test_eko403_qa_rep_requirement_of_a_visit_note.py` and
  `test_eko403_qa_the_first_note_changes_no_other_record.py`),
  `backend/tests/unit/test_eko403_k04_note_text_bound.py` (K-04),
  `backend/tests/static/test_eko403_k05_note_table_revision.py` (K-05, K-06) and
  `backend/tests/static/test_eko403_adr0003_c45_note_is_an_owned_table.py` (ADR-0003-C45, the note
  table in the C35 check), and the three note pairs (`NoteInput`, `Note`, `NoteList`) in
  `backend/tests/support/frontend_contract.py`; existing tests amended for the new facts only, each
  judged clean by the Guardian (the head pins `0011` to `0012`, the planted test revision
  `t_planted_0012.py` renamed to `t_planted_0013.py` and the 12 test revisions chained onto `0012`,
  the note operations and the `note` table added to exact sets, `note.author_subject` added to the
  retention planters of `backend/tests/runtime/eko308/test_eko308_k05_display_name_retention.py`
  and to `HELD` in `backend/tests/static/test_eko308_adr0005_c20_reference_set.py`,
  `LARGEST_NOTE_BODY` set aside in the visit body-bound test, the eko201 walk bodies,
  `FIELD_NAMED_TABLES` in the C35 check, and in the round 2 fix the note bodies of the eko301 C34
  walk and `note` in the eko306 truncate); frontend
  `frontend/tests/features/notes/eko403-k07-note-list.test.tsx`,
  `frontend/tests/features/notes/eko403-k07-note-form.test.tsx`,
  `frontend/tests/features/notes/eko403-qa-note-form-submit-guard.test.tsx` (QA's),
  `frontend/tests/api/notes.eko403-k07-client.test.ts` and
  `frontend/tests/api/visits.eko403-k07-read-visit.test.ts` (K-07), and from the integration fix
  `frontend/tests/features/visits/eko403-int-visit-view-changes.test.tsx` (2 tests). Counts: backend
  default selection 3366 to 3400, runtime-inclusive 5242 to 5373; frontend 590 to 665 at `2c1ae1b`,
  and the 2 integration tests at `7286696`. Gate 1 (2026-11-30, D-1): every recommendation accepted
  (the Story's G-1..G-6 A, the Analyst's G-7..G-10 A, the Architect's Q-A..Q-G A): the manager writes
  customer-level notes only, never on a visit (G-1 A), and a rep also writes customer-level notes on
  its own customers (G-2 A); 10 000 characters of the stored form, empty and whitespace-only text
  refused (G-3 A), and the text stored trimmed and in NFC with its inside kept (G-9 A); VIS-12 proven
  through cancel and "did not happen" (G-4 A); notes allowed on an archived customer (G-5 A) and any
  number of notes per visit (G-6 A); the manager mark stored at write time when the author held
  `manager` (G-7 A); the author's display name from the EKO-3-08 copy, with a fixed fallback when
  absent (G-8 A); newest first by creation time, an edit not moving a note (G-10 A); a note's owner
  is its customer's owner, by join (Q-A A); a caller that can read a note but did not write it is
  told 403 `not permitted` on an edit (Q-B A); the ADR-0003-C33 create clause restated, a declared
  deviation (Q-C A, label `adr-deviation` on #296); a closed list of the answers that carry a staff
  display name, ADR-0005-C25 (Q-D A); an "authored by caller" flag and no staff subject in a note
  answer (Q-E A); a note answer carries the visit identifier only (Q-F A); the draft addendum
  accepted for implementation (Q-G A: new controls ADR-0003-C45, C46 and ADR-0005-C25, and
  `note.author_subject` in the ADR-0005-C21 reference set) and appended to ADR-0003 and ADR-0005 with
  this entry; the scope was first locked at fingerprint `e606eb32`, and re-locked at `826312ba` after
  the Analyst's second round added the criteria lines the Architect asked for. Gate 2 (2026-12-01,
  recorded after the merge): all fifteen developer assumptions accepted, backend A-01..A-06 (the JSON
  names `by_manager`, `authored_by_caller` and `author_name`; the tie-break on `id` for an equal
  `created_at`; a note on the planted visit, the writer's own visit on another rep's customer,
  follows the customer's owner, so it is absent from the writer's lists and its edit answers 404;
  that note's create answer is read back under the visit scope (201), with no dedicated test; a note
  list outside the caller's scope answers 404; Pydantic's own `missing` and `string_type` at
  `["body","text"]`) and frontend A-F01..A-F09 (the visit add form offered only to a session holding
  `rep`; customer notes read on demand behind "Pokaż notatki"; a new visit view at `/wizyty/<uuid>`
  linked from every visit row; the fallback author "Nieznany autor"; a visit note in the customer view
  showing only "Notatka z wizyty"; any 403 on a write shown as not permitted; a list holding a foreign
  note treated as a failed read; the list read again after each write; no client-side text check);
  the Low findings became follow-up Issues and no exception was recorded (below). QA ran 63 mutations
  (EKO-4-03/M-01..M-46 and M-F01..M-F17; base `0dfd22d`): M-42 was a run that did not happen (the
  upgrade fixture reads at revision `0011`, where `note` does not exist) and was replaced by M-46;
  every other one was killed by the final suite except M-07 (`extra="ignore"` on `NoteIn`), which
  survived as a redundant mechanism, the shared `RequestModel` wrap validator refusing unknown keys
  first (its own removal, M-45, killed by 14 tests), and was accepted at gate 2 as a redundant
  survivor; the lone-surrogate half of M-28 is redundant in the same way (pydantic-core's strict
  `str` refuses first) while its U+0000 half is killed; M-04 (the `rep` requirement of a visit
  note), M-38 and M-39 (a side effect of the first note on a visit or a customer) and M-F08 (the
  form's `inFlight` ref) survived the developers' suites and are killed only by QA's added tests; the
  schema-class mutations M-32..M-34 (a cascading or SET NULL action on a note link) and M-40, M-41
  (rewrites in revision `0012`) are all killed. Verdicts: QA PROOF HOLDS (at `0dfd22d`, QA's files
  committed on top as `0b7d8fe`), Invariant Guardian PASS (at `0b7d8fe` with one Low finding, S-01; on
  the round 1 fix diff `0b7d8fe..4595018`; on the round 2 fix diff `df4295b..2c1ae1b`; at `7286696`
  after the merge of EKO-4-08, the plan merge checked; S-01 carried over each time), Reviewer PASS
  (two Low, R-01 and R-02; again at `7286696`, with no finding), Security Auditor PASS (no finding;
  risk classes auth, personal-data, pipeline and schema). Round 1: CI at `299cd23` was red in
  "backend unit tests and static checks", step "Lint and types", where `ruff format --check` flagged
  two missing blank lines, because the developer's local gates run `ruff check` and `mypy` but not the
  format check; the fix `4595018` inserts the two lines and changes no behavior. Round 2: CI at
  `df4295b` was red in both runtime jobs on three causes: the eko201 route walk named the literal day
  2026-11-30, the day CI ran (#298, pre-existing on `main` and fixed there by PR #301); the eko301
  C34 access-first walk knew no valid body for the three note write operations; and the eko306
  side-database fixture truncated its tables without `note`, whose foreign keys refuse the truncate.
  The last two were this task's defects, because the developer's local proof ran the eko403 runtime
  tests and not the whole runtime selection; the fix `2c1ae1b` (tests only) adds a valid note body per
  note write operation and `note` to the truncate. QA was not rerun after either round, no mutated
  mechanism having changed. Step 15 after EKO-4-08 (not a fix round): merging `main` (`f8b982c`)
  turned 35 note tests red, because EKO-4-08 makes `VisitActions` throw outside a `RefusalScope` and
  the new visit view rendered it without one; the fix `7286696` (developer-frontend) wraps the view's
  content in `<RefusalScope visits={found ? [visit] : null}>` and adds the integration test (a 409
  re-reads the visit once, closes the dialog and shows the refusal on the view; in contrast a 422
  reads nothing again and keeps the dialog and its typed values; both failed before the fix), and
  the Invariant Guardian and the Reviewer passed it. CI: at `ceaef71` (`2c1ae1b` with `main` merged)
  all nine required checks passed, both runtime jobs included. At the merged head `c6e71f6` the PR was merged at 12:49Z while the backend unit tests and both runtime jobs were still running; all nine required checks then completed green, the runtime jobs at 15:45Z and 16:06Z. Recorded exceptions:
  none. Follow-ups: S-01 (the C35 static check exempts the quoted name `note` through
  `FIELD_NAMED_TABLES`, so a `table("note", …)`, `Table("note", …)` or `metadata.tables["note"]`
  construct would go unseen; `NoteRow` and every SQL form are still caught) is #303; the C34 walk
  counting only customer tables when it checks that a refused request stores nothing (the Guardian's
  round 2 observation, judged pre-existing with no path to harm) is #304; R-01 (an unsaved note edit
  is lost without warning when a sibling action re-reads or unmounts the list) is #305; R-02 (the
  `useNotes` stale-read guard has no test) is #306; F-01 (a note create or edit commits before it
  checks its read-back, unreachable with this code) is #307; F-02 (the note list disappears until the
  re-read after a save answers) is #308; process Issue #309 adds `ruff format --check` and the route-
  and table-walking runtime tests to the local gates; #298, found during the task, was fixed by
  PR #301. Not proven by this task: the two tests of the integration fix
  (`frontend/tests/features/visits/eko403-int-visit-view-changes.test.tsx`, the 409 and the 422)
  were not mutated by QA (accepted at gate 2); the previous release on schema `0012` (only the
  shipped app before and after the upgrade was run); the containerised composition with Keycloak
  (in-process app with OIDC-stub tokens only); logs outside the process (the proxy, uvicorn's access
  log, PostgreSQL's server log); two concurrent edits of one note and a cancel racing a note write
  (the last committed edit wins, out of scope); a staff name or note text leaking into an unrelated
  answer (customers, visits, reps), K-02 and K-06 reading the note answers and the logs only; the
  unknown-key refusal rests on the shared `RequestModel` validator, whose own evidence is EKO-3-02's,
  and the lone-surrogate refusal on pydantic-core's strict `str`; reassignment (EKO-3-07), for which
  the planted row stands in; the `rep` requirement against an administrator-only or role-less owner
  of a visit, refused earlier by the access decision; A-04 (the planted note's create answer) has no
  dedicated test; the SPA in a real browser and against the running backend (jsdom with stubbed
  answers under `TZ=America/New_York`), P2 visual fidelity, focus on the new route and screen-reader
  behaviour; the role-based offer of the visit add form (A-F01) is display only, and on screen a role
  403 cannot be told apart from `not permitted` (A-F06); lists are unpaged and their behaviour with
  thousands of notes is unknown. The draft
  `docs/architecture/decisions/EKO-4-03-notes-adr0003-adr0005-addendum-draft-2026-11-30.md` stays as
  printed; its accepted text is appended to ADR-0003 and ADR-0005 as dated addenda, and the
  capability and mutation rows, the qualified EKO-3-08 K-06 row and the sensitive-paths rows of
  `backend/app/domain/ownership.py`, `backend/tests/support/ownership_checks.py` and
  `backend/tests/support/retention_checks.py` are in this documentation PR.

- [x] **EKO-4-04** — Let users create actions from notes and move them through statuses (#312).
  *Done when:* server and frontend tests prove: an action exists only from a note, its
  author creates it (description required, due date optional), owner defaults to the note’s
  author, and a manager-created action (from the manager’s own note) is owned by the customer’s
  owner and shown as the manager’s; only glossary transitions are accepted (every other
  one rejected by the server, stored status unchanged); every accepted status change records who made
  it and when (full history, not only the latest); manager can close (Done or Cancelled) a
  rep’s action but cannot edit it or move it otherwise (contrast: refused); Overdue is
  computed at read time and never stored (contrast: due today, no due date, Done and Cancelled
  are not Overdue); rep never reads or changes another rep’s action or note (answers as
  non-existent); action text appears in no log line; notes, visits and customers stored
  earlier read as before.
  **Out of scope (explicit):** reminders and due-today count (EKO-4-05); archive and
  reassignment effects on actions (EKO-4-06, EKO-3-07); deleting actions; manually changing
  an action’s owner; comments, attachments, priorities; dashboard; erasure; an idempotent create
  and detecting conflict between concurrent status changes (last committed change wins);
  searching or paging actions; several actions created in one form submission (G-1 A); a defined
  order of action lists, the screen keeping the server's order with no sort or tie rule asserted
  (the last three added from the Issue's Out of scope list at gate 1, 2026-12-01, D-1).
  After EKO-4-03.
  **Done 2026-12-03:** merged in [PR #314](https://github.com/TanerCRB/Eko_CRM/pull/314) as `7b7243a` on 2026-12-03 at 08:00 UTC by the human, from
  the operator's account (TanerCRB; the repository has one account, so the gate-2 rule "one person"
  holds); verified at `93c59cf`, the round 2 fix, after the first verified commit `76a9d62` (QA's
  checkpoints `534097a` and `76a9d62` on the developer checkpoint `9e85f24`, which is QA's mutation
  base; `9e85f24` itself is the developer's layer fix on `68b87a1`) and the round 1 fix, verified at
  `536805e` (the developer fix `2ac73c3`, QA's second mutation base, with QA's test on top); the
  branch never took `main`, and the merged head `2583b0a` adds one cost-register row only after
  `93c59cf`. Tests: backend `backend/tests/runtime/eko404/` (K-01..K-05, K-07; 134 runtime tests on
  real PostgreSQL with OIDC-stub tokens, 14 of them in QA's `test_eko404_qa_contrasts.py`),
  `backend/tests/unit/test_eko404_k02_description_bound.py` (K-02),
  `backend/tests/unit/test_eko404_k05_warsaw_today.py` (K-05, ADR-0002-C14),
  `backend/tests/unit/test_eko404_qa_k05_today_in_a_child_process_zone.py` (QA's, K-05),
  `backend/tests/unit/test_eko404_k05_action_answer_keys.py` (K-05),
  `backend/tests/static/test_eko404_k07_action_tables_revision.py` (K-07) and
  `backend/tests/static/test_eko404_adr0003_c47_action_is_an_owned_table.py` (ADR-0003-C47, the
  action tables in the C35 check), and the six action pairs (`ActionInput`, `ActionStatusInput`,
  `Action`, `ActionList`, `ActionStatusChange`, `ActionHistory`) in
  `backend/tests/support/frontend_contract.py`; existing tests amended for the new facts only, each
  judged clean by the Guardian and the weakening check (the head pins `0012` to `0013`, the planted
  test revision `t_planted_0013.py` renamed to `t_planted_0014.py` and the 12 test revisions chained
  onto `0013`, the eight action operations added to the route walks, the admin-surface and OpenAPI
  lists and the C34 walk, the action tables added to `OWNED_TABLES` and `OWNED_MODELS` and to the
  table lists of the eko309 and eko312 K-06 tests, the three action subjects added to the
  retention planters of `backend/tests/runtime/eko308/test_eko308_k05_display_name_retention.py`
  and to `HELD` in `backend/tests/static/test_eko308_adr0005_c20_reference_set.py`,
  `LARGEST_ACTION_BODY` set aside in the visit body-bound test, and in the round 2 fix
  `action_status_change, action` in the eko306 truncate); frontend
  `frontend/tests/features/actions/eko404-k06-note-actions.test.tsx`,
  `eko404-k06-status-control.test.tsx`, `eko404-k06-follow-ups.test.tsx`,
  `frontend/tests/api/actions.eko404-k06-client.test.ts` (K-06),
  `frontend/tests/features/actions/eko404-qa-status-control-guard.test.tsx` (QA's), and from the
  round 1 fix `frontend/tests/features/actions/eko404-r01-refusal-rereads.test.tsx` and
  `eko404-qa-r01-refusal-lifecycle.test.tsx` (QA's). Counts: at the merged head the backend unit
  tests and static checks passed 3529 and both runtime jobs 2121 passed with 0 skipped; frontend 802
  at `536805e`. Gate 1 (2026-12-01, D-1): every recommendation accepted (the Story's G-1..G-5 A, the
  Analyst's G-6..G-12 A, the Architect's Q-A..Q-F A): one action per form submission, any number per
  note through repeated submissions (G-1 A); the owner edits description and due date and the
  manager is refused (G-2 A); on a manager-created action the owner rep changes its status and the
  manager closes it (G-3 A); the manager only moves to Done or Cancelled, on any action, its own
  included (G-4 A); actions allowed on an archived customer's notes, EKO-4-06 deciding what
  archiving does (G-5 A); an action read under the note scope of its customer's owner, by join
  (G-6 A); a past due day accepted and the action Overdue at once (G-7 A); a transition judged
  against the status in the statement that writes it, so the history never holds a pair outside the
  glossary (G-8 A); an edit needs the caller to be both owner and author, so nobody edits the text of
  a manager-created action (G-9 A); a description bound of 1 000 characters of the stored form
  (G-10 A); no history row at creation (G-11 A); the manager's Follow-ups screen lists every action
  with an owner column (G-12 A); the scope owner is the customer's owner by join and
  `action.owner_subject` stores the ACT-1 owner and never decides visibility (Q-A A); a caller that
  can read the action but may not make the change is told 403 `not permitted` (Q-B A); the
  permission 403 before the transition 409 (Q-C A); owner, author and changer display names,
  ADR-0005-C26 (Q-D A); the history in a separate owned table (Q-E A); the draft addendum accepted
  for implementation (Q-F A: new controls ADR-0003-C47, C48, C49 and ADR-0005-C26,
  `action.owner_subject`, `action.author_subject` and `action_status_change.changer_subject` in the
  ADR-0005-C21 reference set, `action` and `action_status_change` in the ADR-0003-C35 owned tables)
  and appended to ADR-0003 and ADR-0005 with this entry; no deviation, and `adr-deviation` was not
  applied; the scope was first locked at fingerprint `f4abaa93`, and re-locked at `4e0962a9` after
  D-1 added the Out of scope line on list order. Gate 2 (2026-12-03, recorded after the merge at
  fingerprint `19fed74a`): every developer assumption accepted as recommended, backend A-01..A-04
  (action lists oldest first by `created_at`, then `id`, not part of the contract and with no test;
  an owner-author edits an action in any status, Done and Cancelled included; two changes at one
  instant keep their recording order through a per-action `position`, `max + 1` serialized by the
  row lock of the status update, with `UNIQUE(action_id, position)` as backstop; a database CHECK
  on every stored status value, the allowed pairs enforced in code only) and frontend A-01, A-02 and
  A-04..A-09 (a note's actions loaded only when opened; the create form offered only on a note whose
  answer says `authored_by_caller`; a `rep` session not owning the action offered no status control;
  the status history behind a per-card toggle read from `GET /api/actions/{id}/history`; the
  Follow-ups screen at `/zadania` reached by a "Zadania" link on the dashboard; no client-side check
  of description or due day; the status wording Do zrobienia / W toku / Wykonane / Anulowane as a
  named button group; a 403 or a failure on a status change re-reading nothing, while a 409 or a 404
  re-reads the list), frontend A-03 (a stale status after a 409) having been withdrawn in fix round
  1; the human also accepted on the same terms the API shape (the eight operations, `note_id` in the
  create body, the separate history read, `POST /api/actions/{id}/status`, the 409 detail
  `transition not allowed`), the absence of an SPA form for editing an action's text, and the fix of
  the ADR-0005 addendum's PD-C4 list in this documentation PR (`action_status_change.position`,
  below); no finding was left open and no exception was recorded (below). QA ran
  EKO-4-04/M-01..M-41 (with M-18b, M-21b, M-23b and M-39b) and M-F01..M-F10 against `9e85f24`, and in
  fix round 1 M-F11..M-F20 and re-runs of M-F04 and M-F06 against `2ac73c3`, and returned PROOF
  HOLDS both times: every mutation was killed by the final suite except M-18b (the history ordered
  by `changed_at` alone), which survived as equivalent on PostgreSQL 18, rows with equal sort keys
  coming back in recording order, is not a schema mutation, is unreachable at the HTTP boundary and
  is recorded in the PR's *Mutation* section with no exception; M-03 (the note scope dropped from the
  create insert only), M-22 (the scope dropped from the edit), M-41 (409 judged before 403), M-34 (the
  source note's timestamp overwritten), the schema-class M-37, M-38 and M-39b (the status CHECKs, and
  `UNIQUE(action_id, position)` dropped from the migration and the model together; `alembic check`
  ignores CHECK constraints), M-32 (a process-local "today", which survived on the Windows host in
  Europe/Warsaw), M-F04 (the status control's in-flight ref), and in fix round 1 M-F14 (the remembered
  refusal not cleared after an accepted change) and M-F16 (the attempt guard of `useActions`)
  survived the developers' suites and are killed only by QA's added tests; the schema-class
  mutations M-37..M-40 and M-39b are all killed. Verdicts: QA PROOF HOLDS (at `9e85f24`, QA's files
  committed on top as `534097a` and `76a9d62`; at `2ac73c3` in fix round 1, QA's file committed as
  `536805e`), Invariant Guardian PASS (at `76a9d62` with no finding; on the round 1 fix diff
  `76a9d62..536805e`; on the round 2 fix diff, at `93c59cf`), Reviewer STOP at `76a9d62` (R-01,
  Medium: after a refused status change, 409 or 404, the card kept the old status and kept offering
  changes that would be refused again, the developer's assumption A-03 never accepted) and PASS at
  `536805e` on the fix diff, Security Auditor PASS at `76a9d62` (no finding; risk classes auth,
  personal-data, pipeline and schema; not rerun, the round 1 fix touching only
  `frontend/src/features/actions/`). Round 1 (Reviewer R-01): the fix `2ac73c3` (developer-frontend)
  adds `refresh()` beside `reread()` in `useActions`, so after a 409 or a 404 the list is read again
  while the last answer stays shown, the card then shows the stored status and offers only the
  transitions allowed from it, and a refused action that has left the caller's scope has its message
  shown once above the list; QA reran on the fix (M-F11..M-F20, M-F04, M-F06). Round 2: CI at
  `f7f13ae` was red in both runtime jobs with 24 setup errors, because the `side` fixture of
  `backend/tests/runtime/eko306/test_eko306_k02_same_rules_as_create.py` truncated `note` and
  `customer` without the new action tables whose foreign keys refuse the truncate; this was this
  task's defect, the developer's local proof having run the eko404 runtime tests and the head-pin
  tests and not the whole runtime selection; the fix `93c59cf` (developer-backend, tests only) lists
  `action_status_change, action` in that truncate, with no cascade and no assertion touched, and the
  full runtime selection then ran locally with 2109 passed and 4 skipped; QA, the Reviewer and the
  Auditor were not rerun, no mutated mechanism having changed. CI: at the merged head `2583b0a` all
  nine required checks completed green before the merge, the runtime jobs at 15:44Z and 16:02Z on
  2026-12-02. Recorded exceptions: none. Follow-ups: none; no evaluator reported a finding but R-01,
  which round 1 fixed. Not proven by this task: the database rewrite of an action's or a history row's
  manager mark, which ADR-0003-C47 names, is not tested (the code reads the mark for display only;
  the Reviewer's and the developer's note); the "UTC" and "America/New_York" process-zone parameters
  of the K-02 and K-05 runtime files change nothing on a Windows host (no `time.tzset`), so zone
  independence on any host rests on QA's child-process test and on the Linux CI run; one interleaving
  only (In progress to Done against In progress to Cancelled), and `UNIQUE(action_id, position)` is
  reached by no HTTP scenario and pinned only by QA's SQL test; ordering by `changed_at` alone cannot
  be told apart from ordering by `position` (M-18b); an upgrade rewrite that loses precision (M-36)
  is caught only by the static revision test, the runtime upgrade test planting whole-second
  instants; except QA's moved-clock test, K-07 runs at a single instant; a write missing its scope
  (M-03, M-21b, M-22) is rolled back by the scoped read-back but answers 500 instead of 404, so the
  read-back limits the damage and does not replace the scope (QA's observation); `RETURNING
  old.status` and every runtime proof run on PostgreSQL 18 only; the previous release running on
  schema `0013` (only the shipped app before and after the upgrade was run) and the containerised
  composition with Keycloak (in-process app with OIDC-stub tokens only); A-01 (list order) has no
  test and A-02 is shown for an In progress action, not a Done one; the SPA has no form to edit an
  action's text (the edit is proven on the server only); the SPA runs in jsdom with typed stubs under
  `TZ=America/New_York`, not against the running backend or in a real browser, its same-tick guard
  tests depend on React 19 applying discrete-event updates in a microtask, and P2 visual fidelity is
  not claimed; after the round 1 fix, a failed re-read loses the message above the list, a stale
  card's buttons can be clicked during the refresh, out-of-order refreshes are not raced, and a
  failed status change other than a 403 is not tested; the manager's `GET /api/actions` is unpaged
  (out of scope); erasure, archive and reassignment effects on actions are not built (out of scope),
  and the actions and their history stay while their foreign keys do not cascade. The draft
  `docs/architecture/decisions/EKO-4-04-actions-adr0003-adr0005-addendum-draft-2026-12-01.md` stays
  as printed; its accepted text is appended to ADR-0003 and ADR-0005 as dated addenda, the ADR-0005
  one with `action_status_change.position` added to its PD-C4 list as a dated gate-3 note, and the
  capability and mutation rows, the qualified rows touched by the action tables and the
  backend "today", and the sensitive-paths rows of `backend/app/domain/ownership.py`,
  `backend/tests/support/ownership_checks.py` and `backend/tests/support/retention_checks.py` are in
  this documentation PR.

- [x] **EKO-4-05** — Show in-app reminders for due actions (#313).
  *Done when:* server and frontend tests prove: after login the user sees a count and a list
  of their actions that are due today or earlier and not Done or Cancelled; an action with no
  due date never appears and an action due tomorrow does not (contrast: due today and due
  yesterday do); the day boundary is the Europe/Warsaw day, proven with a frozen clock and the
  process zone set to UTC and to America/New_York; the answer is computed at read time and
  changes nothing stored; a rep never sees another rep's action in the list or the count; the
  list and count refresh when the Warsaw day changes or a status change moves an action out
  of due, without a reload; no e-mail, push or Google call is made.
  **Out of scope (explicit):** e-mail, push and SMS reminders (non-goal 12); snooze, dismiss
  and reminder preferences; lead-time reminders; dashboard counts; archive effects on actions
  (EKO-4-06); creating or changing actions (EKO-4-04); live polling for other users' changes;
  follow-up #275 (not absorbed); searching or paging the reminders; erasure of actions with a
  customer; the order among actions with the same due day and creation instant; the device
  clock's skew at the Warsaw midnight; P2's open follow-ups column on My day and its complete
  button; the reminder effects of reassigning a customer (EKO-3-07) (the last four added from
  the Issue's Out of scope list at gate 1, 2026-12-02, D-1; the Issue's EKO-4-04 line was amended by
  D-2 on 2026-12-03 so that an accepted status change or create on the Follow-ups screen or in
  a note's action list triggers a reminders read, changing none of their own behavior).
  After EKO-4-04.
  **Done 2026-12-04:** merged in [PR #323](https://github.com/TanerCRB/Eko_CRM/pull/323) as `36ecbfb` on 2026-12-04 at 14:42 UTC by the human, from
  the operator's account (TanerCRB; the repository has one account, so the gate-2 rule "one person"
  holds); verified at `d7a3026` (QA's checkpoint on the implementation checkpoint `7819e51`, QA's
  mutation base), then, after two merges of `main` into the task branch, at `0eb3b1a` (QA's
  re-verification test on the merge `ff57133`, which brought EKO-4-06, #321) and at `c0ff035` (QA's
  re-verification test on the merge `de5bd22`, which brought the EKO-4-06 re-read fix, #324); the
  merged head `c2076a2` adds only the merge of the EKO-4-06 gate-3 documentation after `c0ff035`.
  Tests: backend `backend/tests/runtime/eko405/` (K-01..K-05; 52 runtime tests on real PostgreSQL 18
  with OIDC-stub tokens and a fixed injected clock, 1 of them in QA's
  `test_eko405_qa_k03_archive_through_the_api_leaves_the_reminders.py`, the shared K-03 world and the
  `answered()`/`due_ids()` carriers in its `conftest.py`, EKO-4-04's fixtures bound by import) and
  QA's `backend/tests/unit/test_eko405_qa_k02_reminders_today_in_a_child_process_zone.py`; frontend
  `frontend/tests/api/actions.eko405-k06-client.test.ts`,
  `frontend/tests/features/actions/eko405-k05-no-notifications.test.tsx`,
  `eko405-k06-reminders.test.tsx`, `eko405-k07-rereads.test.tsx` and QA's
  `eko405-k07-qa-note-list-refusals.test.tsx` and `eko405-k07-qa-create-on-a-frozen-day.test.tsx`,
  and QA's `frontend/tests/features/customers/eko405-k07-qa-archive-no-reminders-read.test.tsx` (80
  eko405 tests in 7 files), with `frontend/tests/support/reminders-http.ts`; existing tests amended
  for the new operation only, each judged clean by the Guardian and the weakening check: `GET
  /api/reminders` added to the path list of `backend/tests/unit/test_k04_c7_openapi.py` and to the
  no-session walk `backend/tests/runtime/test_eko202_no_session_walk.py`, the `ActionReminders`
  pair to `backend/tests/support/frontend_contract.py` and to the pinned set of
  `backend/tests/static/test_eko135_k01_frontend_types.py`, and, by the human's decision D-3, the
  route walk `backend/tests/runtime/eko201/test_eko201_k01_route_walk.py` exiting each walked
  operation's two clients at the end of the operation, so each application's pool is closed (the
  walk had kept two applications open per operation until teardown, and the one more operation
  pushed its `[signature]` scenario over the `eko_app` role's connection limit, `FATAL: too many
  connections for role "eko_app"`), with no assertion, scenario or walked operation changed; no
  EKO-4-04 test file changed. Counts: locally at `d7a3026` the backend default suite passed 3533,
  the eko405 runtime selection 51 and the frontend 880; at `0eb3b1a` the eko405 runtime selection
  52, the default suite 3533 and the frontend 884; at `c0ff035` the 8 eko405 and eko406-r01 frontend
  files 85, the full frontend suite of 891 timing out under machine load on the local host (every
  failing file green alone), CI being the authority. Gate 1 (2026-12-02, D-1): every recommendation
  accepted (the Story's G-1..G-5 A, the Analyst's G-6 A and G-7 A, the Architect's Q-A..Q-C A):
  "their actions" are the actions the caller owns or authored, inside the EKO-4-04 action read scope
  (G-1 A); one count and one list of actions due today or earlier, Overdue marked on the entries (G-2
  A); an always-present, non-dismissable reminders area with no stored seen state (G-3 A); a re-read
  at the Warsaw day change and after the user's own status change, with no polling (G-4 A); the
  earliest due day first, then the oldest creation instant (G-5 A); the count a badge on the sidebar
  navigation item and the full list on the `/` landing screen (G-6 A); P2's manager badge counting
  every action read as a prototype simplification (G-7 A); a new control ADR-0003-C50 for the
  reminders read, C47 unchanged (Q-A A); a short ADR-0005 addendum with no new control (Q-B A); the
  draft addendum accepted for implementation (Q-C A) and appended to ADR-0003 and ADR-0005 with this
  entry; the four Out of scope lines the Analyst proposed added; no deviation. D-2 (2026-12-03), on
  the impact map re-read against `main` after EKO-4-04 merged: K-07 option (b), the reminders read
  again after every accepted status change and every accepted create made in the SPA, on the
  Follow-ups screen and in a note's action list, the Analyst amending the Definition of done, the
  Out of scope line on the EKO-4-04 screens, K-06 and K-07; K-06 option (i), the badge on the
  existing "/" sidebar item, no navigation destination added; C50 kept its number. D-3 (2026-12-03),
  on implementation questions, every recommendation A: the route-walk failure diagnosed locally
  before any push (above); an administrator-only session makes no reminders read and shows neither
  the area nor the badge, display only (frontend A-01); the reminders state in a provider in
  `frontend/src/mount.tsx`, inside the SessionGate's per-subject fragment, instead of `App.tsx`,
  still above the route switch and per user; the contract pair given to developer-backend. The
  scope was first locked at fingerprint `e33994e0`, re-locked at `1de2c8f2` after D-1 and at
  `e7137351` after D-2, and held at the verified SHA. Gate 2 (2026-12-04): the developer's backend
  assumptions A-01 (`GET /api/reminders`, `action_reminders`, answering `{"count", "items":
  [ActionOut]}`, a path outside `/actions/`), A-02 (the identifier as a third tiebreak, not
  asserted), A-03 (an unknown query value ignored, 200 with the same set) and A-04 (401, 403 and 503
  declared, no 404) and the frontend assumptions A-02 (no retry control after a failed read, see
  #322), A-03 (a count differing from the list fails closed), A-04 (the badge's number hidden from
  assistive technology, described as "Zadania na dziś i zaległe: N", the link's name staying
  "Pulpit"), A-05 (the area's copy, above the welcome panel), A-06 (the last answer shown while a
  re-read is pending) and A-07 (navigation tested as `/` → `/zadania` → `/` → `/klienci` → `/`)
  accepted by the merge; the Reviewer's R-01 deferred to #322; no exception was recorded (below). QA
  ran its B01..B24 and F01..F28 (with B08a/b, B19b/c, F03a/b and F18a/b), recorded in QA's order
  as EKO-4-05/M-EKO-4-05-01..27, 30..57, 60 and 61 in the mutation register, against `7819e51`, re-cut the fourteen whose mechanism lives in
  `backend/app/data/actions.py` against `ff57133` and added B25 and E01 (M-EKO-4-05-28, 29), and
  re-cut seven K-07 frontend mutations against `de5bd22` and added F26a and F26b (M-EKO-4-05-58,
  59), returning PROOF HOLDS each time: every mutation was killed by the final suite except
  M-EKO-4-05-20 and 21 (the service's role refusal swallowed; the route listed as non-CRM), which
  survived as redundant layers, removing both being killed (M-EKO-4-05-22), and M-EKO-4-05-40 (the
  client's `typeof count` check), which survived as equivalent; M-EKO-4-05-11 ("today" from the
  process zone) survived the developers' suite on the Windows host and is killed by QA's
  child-process test and by the runtime file under `TZ=EST5EDT`; M-EKO-4-05-52 (a create re-reading
  only when the SPA judges it due) and M-EKO-4-05-56 (the note list's stale-refusal refresh
  re-reading) survived the developers' suite and are killed only by QA's frozen-day and note-list
  refusal tests; M-EKO-4-05-58 and 59 (the EKO-4-06 archive re-read also reading the reminders) are
  killed only by QA's archive test. Verdicts: QA PROOF HOLDS (at `7819e51`, QA's files committed on
  top as `d7a3026`; at `ff57133`, QA's test committed as `0eb3b1a`; at `de5bd22`, QA's test committed
  as `c0ff035`), Invariant Guardian PASS (at `d7a3026` with no finding, the route-walk edit judged a
  harness resource release; at `ff57133` and `de5bd22` on the merge resolutions), Reviewer PASS at
  `d7a3026` with R-01 (Low: a single failed reminders read leaves the area failed with no retry until
  the next accepted write, the Warsaw midnight or a reload), Security Auditor PASS at `d7a3026` (no
  finding; risk classes auth, personal-data and pipeline; not rerun on the merges of `main`), no
  item UNDECIDABLE for any evaluator. CI: at the merged head `c2076a2` all nine required checks
  completed green before the merge, the runtime jobs at 14:13Z and 14:31Z on 2026-12-04. Recorded
  exceptions: none. Follow-up: #322 (no retry after a failed reminders read, the Reviewer's R-01);
  no other evaluator finding is left open. Not proven by this task: concurrency (nothing shows the
  read consistent under concurrent writes); the order of ties on the due day and the creation
  instant (out of scope); the role refusal's three layers one by one (only their union is guarded,
  M-EKO-4-05-20..22); zone independence of the SQL bind and the route on a host without
  `time.tzset` other than under `TZ=` set at process start, QA's child-process test proving the
  service only; the reminders' consistency with an archive in the open SPA: a confirmed archive
  cancels the customer's open actions on the server (EKO-4-06) but reads no reminders, so the badge
  and the list keep counting them until the next accepted write, the Warsaw midnight or a reload, K-07
  as written and pinned by QA's archive test; the API-archive contrast covers the owning rep's
  archive only; changes by other users or sessions show only on the next read (no polling); the
  device-clock skew at the Warsaw midnight; the SPA runs in jsdom with typed stubs, K-07's counts
  taken without StrictMode and after a 20 ms settle, P2 visual fidelity not claimed, the pending
  window of a re-read (A-06) pinned by no test, and no browser interface other than the
  notification, push and service-worker ones and storage checked; the log proof is the in-process
  capture and the outbound guard sees Python sockets only; the OIDC stub runs in process, not
  Keycloak; the `ActionReminders` RESPONSE pair checks compatibility, not that every key is
  mirrored; the route walk passed in isolation, while the whole eko201 directory was not reliably
  green on the local Windows host (the eko138 timing tests flaky with and without this change).
  The draft
  `docs/architecture/decisions/EKO-4-05-reminders-adr0003-adr0005-addendum-draft-2026-12-01.md`
  stays as printed; its accepted texts are appended to ADR-0003 and ADR-0005 as dated addenda of
  2026-12-02, the ADR-0003 one after the addendum of 2026-12-03 (ADR-0003-C51), keeping the number
  ADR-0003-C50 that the code and tests cite; the capability and mutation rows, the qualified rows of
  the backend "today" (row 123) and the archive's action effects (row 128), and the sensitive-paths
  sentence for `backend/app/domain/ownership.py` (`OwnedOrAuthored`, `reminder_selection`) are in
  this documentation PR.

- [x] **EKO-4-06** — Apply archiving to a customer's visits and actions (#317).
  *Done when:* tests prove: archiving a customer cancels only that customer's future visits
  (without the reschedule prompt, Moved not set) and sets its open actions (To do, In progress)
  to Cancelled with a status-history row; its past visits, notes and Done actions remain
  unchanged; restoring reopens none of them; no other customer's records change (contrast: another
  customer of the same rep, and another rep's); the archive and its effects are one outcome
  (a failed part leaves the customer active and every record unchanged); a repeat archive changes
  nothing further; a rep archiving another rep's customer gets the not-found answer and nothing
  changes; the SPA archive confirmation and restore message state the true effects; no Google
  call is made.
  **Out of scope (explicit):** removal from Google and the Unsynchronised flag (EKO-5-02);
  reassignment effects (EKO-3-07); reminder list and due-today count (EKO-4-05); dashboard counts;
  automatic reopening on restore; erasure and retention; a stored archive-cancel reason;
  detecting a conflict between an archive and a concurrent edit of the same visit or action (the
  last committed change wins); the rules for notes, visits and actions created on an archived
  customer, which this task leaves as EKO-4-04 G-5 A set them (G-6 A; whether a visit may be
  planned for an archived customer is #320); a bound on the duration of one archive or on the
  number of records it cancels; a visit planned concurrently with its customer's archive, which
  may stay Planned and which its owner can still cancel (Q-E A, #319); records of the customer
  owned by someone other than the customer's owner, which are not reachable before reassignment
  and which the effects select all the same (Q-C A, EKO-3-07); backfilling the effects onto
  customers archived before this task (A-2 A) (the last four added from the Issue's Out of scope
  list at gate 1, 2026-12-03, D-1, which also pointed the G-6 line at #320).
  After EKO-3-05, EKO-4-04.
  **Done 2026-12-04:** merged in [PR #321](https://github.com/TanerCRB/Eko_CRM/pull/321) as `25b4d7b` on 2026-12-03 at 20:45 UTC by the human, from
  the operator's account (TanerCRB; the repository has one account, so the gate-2 rule "one person"
  holds); verified at `1ab2185` (QA's checkpoint on the developer checkpoint `8d5b900`, which is
  QA's mutation base); the merged head `7f478aa` adds three cost-register rows only after
  `1ab2185`. The Reviewer's R-01, which the human decided at gate 2 to fix in #321, was not in that
  head, because #321 was merged before the fix commits were pushed; by the human's decision of
  2026-12-03 the fix followed in the code PR [PR #324](https://github.com/TanerCRB/Eko_CRM/pull/324), merged as `547023d` on 2026-12-04 at
  07:24 UTC by the human, verified at `e5e70c3` (QA's checkpoint on the fix checkpoint `430e1f7`,
  QA's second mutation base), its commits cherry-picked onto `main` with the code byte-identical to
  `e5e70c3`, and its merged head `7b38758` adding cost-register rows only after the fix. Tests:
  backend `backend/tests/runtime/eko406/` (K-01..K-06; 44 runtime tests on real PostgreSQL 18 with
  OIDC-stub tokens and a fixed injected clock, 2 of them in QA's
  `test_eko406_qa_k03_the_caller_decides_the_effects.py`, the SQL planters and the before/after
  comparison of the owned tables in its `conftest.py`); frontend
  `frontend/tests/features/customers/eko406-k07-archive-texts.test.tsx` (K-07) and, from the R-01
  fix, `frontend/tests/features/customers/eko406-r01-archive-rereads-actions.test.tsx` (5 tests,
  the last QA's); existing tests amended for the new facts only (A-3 A), every assertion kept and
  each judged clean by the Guardian and the weakening check: the archived state planted by SQL in
  `backend/tests/runtime/eko402/test_eko402_k03_cancel_reschedule_and_terminal_states.py` (the
  archived-customer edge), `test_eko402_k05_writes_only_the_named_visit_no_call_no_log.py` (the
  `on_archived` scene) and
  `backend/tests/runtime/eko407/test_eko407_k01_restored_between_the_update_and_the_reason.py`, the
  action created after the archive in
  `backend/tests/runtime/eko404/test_eko404_k03_only_glossary_transitions_each_with_one_history_row.py`,
  the two changed texts re-pinned in
  `frontend/tests/features/customers/k07-eko305-archive-restore.test.tsx` and
  `eko311-k01-k02-archive-restore-opposite-answer.test.tsx`, and the EKO-3-05 "floor" test of the
  first now requiring the visit and action words in the confirmation and the restored notice while
  still forbidding them in the unchanged archived notice (its `it(...)` title, left stale in #321,
  renamed to match in #324). Counts: locally at `1ab2185` the backend default suite passed 3529 and
  the runtime selection eko201, eko301..eko312 and eko401..eko408 passed 1578 plus QA's 2, and the
  frontend 806; at `e5e70c3` the frontend 811. Gate 1 (2026-12-03, D-1): every recommendation
  accepted (the Story's G-1..G-7 A, the Analyst's A-1..A-4 A, the Architect's Q-A..Q-F A): a future
  visit is every visit Planned at the archive instant, one under way included (G-1 A); To do and In
  progress actions become Cancelled (G-2 A); the history row records the archiving user, its manager
  mark and the instant, with no reason column (G-3 A); the archive and its effects are one
  transaction (G-4 A); the SPA texts state the true effects and make no Google claim (G-5 A);
  planning a visit for an archived customer is untouched, follow-up #320 (G-6 A); actions created or
  reopened after the archive stay as the user left them (G-7 A); no frontend test of the read line,
  the server reads being the proof (A-1 A); no backfill (A-2 A); existing tests keep their
  assertions and rebuild their preconditions (A-3 A); only `archiveConsequence` and
  `restoredNotice` change (A-4 A); the effects follow the customer under the new control
  ADR-0003-C51, while ADR-0003-C44 and C48 stay the rules for operations naming one visit or one
  action (Q-A A); the one transaction lives in the `data` function that writes the archived state,
  with non-committing, scope-taking statement builders (Q-B A); every record of the archived
  customer is selected, whoever owns it (Q-C A); the ADR-0003-C42 clause "archiving a customer
  changes no visit list" is restated, a declared deviation, and `adr-deviation` was applied to #317
  (Q-D A); a visit planned concurrently with the archive is out of scope, follow-up #319 (Q-E A);
  the draft addendum accepted for implementation (Q-F A) and appended to ADR-0003 with this entry;
  the scope was first locked at fingerprint `e4e1b0f1`, and re-locked at `0c045340` after D-1 added
  the Out of scope lines above. Gate 2 (2026-12-03): the K-07 wording accepted as written, the
  under-way visit being covered by the status name "Planned" it still holds; the Reviewer's R-01 to
  be fixed (in #324, above); the developer's backend assumptions A-01 (the cut-off shown to follow
  the injected clock in both directions by two archives of two customers with clocks 2001-03-14 and
  2201-03-14, the test asserting that the wall clock lies between them) and A-02 (past visits and
  visits of a subject other than the customer's owner planted by SQL with explicit flags,
  customers, notes, actions and status changes created through the API) accepted as test technique
  and written under K-01 as amendments, the scope re-locked at fingerprint `a55aa40f`; the
  fix-round frontend assumptions A-01..A-03 of #324 (a restore sends no re-read; the re-read shows
  loading, closing an open status-history panel and dropping a refusal message on the card; a note
  action region not expanded is not touched and reads fresh when opened) accepted by the merge of
  #324; no exception was recorded (below). QA ran EKO-4-06/M-EKO-4-06-01..37 (with 04b) against
  `8d5b900` and, in the R-01 fix round, M-EKO-4-06-38..46 against `430e1f7`, and returned PROOF
  HOLDS both times: every mutation was killed by the final suite except M-EKO-4-06-20 (the effect
  statements' own scope widened to all records, the gate kept), which survived as equivalent, the
  archive `UPDATE` already selecting and locking the customer under the same predicate; the
  gate-only removal M-EKO-4-06-18 survived the K-03 file as a redundant layer and is killed by K-05
  and, through M-EKO-4-06-35, by the K-04 double submit; M-EKO-4-06-37 (both effect calls removed)
  survived the developer's K-03 contrast, which asserted only that some row changed, and is killed
  only by QA's added pair; and in the fix round M-EKO-4-06-46 (the revision guard of `useActions`)
  survived the developer's four R-01 tests and is killed only by QA's held-read test. Verdicts: QA
  PROOF HOLDS (at `8d5b900`, QA's file committed on top as `1ab2185`; at `430e1f7` in the fix round,
  QA's test committed as `e5e70c3`), Invariant Guardian PASS (at `1ab2185` with no finding, the A-3
  amendments and the floor-test reversal judged legitimate; on the fix diff at `e5e70c3`), Reviewer
  PASS at `1ab2185` with R-01 (Low: on the customer screen a note's action list expanded before the
  archive kept showing To do / In progress after the archive had cancelled those actions, until a
  click or a reload) and PASS at `e5e70c3` with R-01 resolved, Security Auditor PASS at `1ab2185` (no
  finding; risk classes auth, personal-data and schema; not rerun, the fix adding a presentation
  counter and no data flow), K-07's wording half UNDECIDABLE for every evaluator and decided by the
  human. R-01 fix: `CustomerDetail.tsx` keeps an `actionsRevision` raised only on a confirmed archive
  and passed through `CustomerNotes`, `NotesSection` and `NoteActions` to `useActions`, so every
  open action region of the customer screen is read again and shows loading until answered, an
  answer read at an older revision never shown. CI: at the merged head `7f478aa` all nine required
  checks completed green before the merge, the runtime jobs at 17:19Z and 17:37Z on 2026-12-03; at
  the merged head `7b38758` all nine completed green before the merge, the runtime jobs at 00:12Z and
  00:24Z on 2026-12-04. Recorded exceptions: none. Follow-ups: #319 (a visit planned concurrently
  with its customer's archive) and #320 (whether a visit may be planned for an archived customer),
  both opened at gate 1; no evaluator finding is left open. Not proven by this task: concurrency
  beyond two interleavings (an owner's Done committed just before the archive's action write, and a
  double submit), so the #319 race, a concurrent visit edit or cancel and any isolation level other
  than the engine's default READ COMMITTED, which nothing pins, are not exercised; `RETURNING
  old.status` runs on PostgreSQL 18 only; atomicity is proven for statement errors injected at four
  points (the first and the second history insert, the visit write and the read-back), not for a
  commit failure, a lost connection or process death; the K-02 `changed_at` check has no guard
  against a run at exactly the fixed test instant, while the two-direction cut-off test holds
  whatever the run date until 2201; the effect statements' own scope is reached by no test
  (M-EKO-4-06-20); records owned by someone other than the customer's owner exist only as planted
  rows (Q-C A); the read line (not the next visit on My day, not counted in the five-day strip) is
  proven only through the server's by-id, list and period reads (A-1 A); large archives (one history
  insert per action) are not timed or bounded; customers archived before this task keep their open
  records on a repeat archive (A-2 A); the outbound guard sees Python sockets only and the log proof
  is the in-process capture; the OIDC stub runs in process, not Keycloak; nothing about Google, sync
  or the reminder list (EKO-4-05, #313, not on `main`); the SPA runs in jsdom with typed stubs, the
  wording's truth is the human's, the R-01 re-read is shown for one expanded note with two actions,
  an archive confirmed while the first action read is in flight is not tested, the A-02 side effects
  are pinned by no test and the collapsed regions and the other screens (the visit screen and
  `/zadania`) are argued from the code, and a status change in flight when a confirmed archive
  arrives, then refused, loses its refusal message while the card shows the true Cancelled status
  (the Reviewer's note at `e5e70c3`). The draft
  `docs/architecture/decisions/EKO-4-06-archive-effects-adr0003-addendum-draft-2026-12-03.md` stays
  as printed; its accepted text is appended to ADR-0003 as a dated addendum, keeping the number
  ADR-0003-C51 that the code and tests cite, ADR-0003-C50 being reserved by EKO-4-05 (#313) and
  appended by that task's gate-3 documentation PR; the capability and mutation rows and the
  qualified rows of the archive (row 86), the SPA archive texts (row 90), the visit owner rule (row
  106) and the action rule (row 122) are in this documentation PR; no sensitive-paths row changes,
  `backend/app/domain/ownership.py` and the check modules under `backend/tests/support/` being
  untouched.
- [x] **EKO-3-07** — Let the manager reassign customers between reps (#318).
  *Done when:* server and frontend tests prove: only the manager can reassign (contrast: a rep
  and an administrator without the manager role are denied); single and bulk; the customer, its
  future visits and its open actions move to the new owner without changing any visit's state;
  past visits keep their owner, notes their author, Done and Cancelled actions their owner; no
  other customer changes (contrast: another customer of the old and of the new owner); the new
  owner must be an active rep; a bulk request is all or nothing; an archived customer can be
  reassigned and whatever is still future or open moves with it; future visits are marked for
  calendar transfer and no call to Google is made; the old owner reads only their own past visits
  and own notes of the moved customer, never the customer itself; the SPA reassignment dialog is
  shown to the manager only and states the true consequences.
  **Out of scope (explicit):** the actual move between Google calendars (EKO-5-06); archiving
  effects (EKO-4-06); editing a single visit's or action's owner; reassignment history and
  notifications; non-rep targets; dashboard counts; concurrent-edit conflicts; erasure; a
  reassignment interleaved with another write on the same customer (an archive, restore or edit of
  it, or a visit, note or action created, moved or cancelled on it while the reassignment runs; a
  create that read the old owner can commit after the move); what a transfer mark means once its
  visit is moved, cancelled or erased before EKO-5-06 runs, and any operation or screen that reads
  the mark (EKO-5-06); in-app reminders after reassignment (EKO-4-05); hiding write controls in the
  SPA on the retained records the server refuses under G-10 A (the last four added from the Issue's
  Out of scope list at gate 1, 2026-12-03; the fix rounds of the Reviewer's R-01 and R-02 narrowed
  the first of them, a create racing a reassignment now being refused or given the new owner).
  After EKO-4-04.
  **Done 2026-12-05:** merged in [PR #326](https://github.com/TanerCRB/Eko_CRM/pull/326) as `d474dc4` on 2026-12-05 at 08:30 UTC by the human, from
  the operator's account (TanerCRB; the repository has one account, so the gate-2 rule "one person"
  holds), with the Reviewer's STOP at `f848a96` still open (below); verified at `f739371` (QA's
  checkpoint on the developer checkpoint `b844fc6`, QA's first mutation base, which follows the merge
  `4c97898` of `main` that brought EKO-4-06, #321), then at `9da45d3` (QA's checkpoint on the R-01 fix
  checkpoint `563326f`, QA's second mutation base), at `0bf4567` (QA's checkpoint on `e010475`, the
  R-02 fix `6f12460` merged with `main`, which brought the EKO-4-06 re-read fix, #324; QA's third
  mutation base), at `96549da` (the CI fix, re-verified by QA with two mutations) and at `f848a96`
  (QA's re-verification test on the merge `b281fcf`, which brought EKO-4-05, #313, after the merge
  `8fe7b56` of the EKO-4-06 gate-3 documentation); the merged head `275b35e` adds only cost-register
  rows after `f848a96`. Tests: backend `backend/tests/runtime/eko307/` (K-01..K-06 and the R-01 and
  R-02 races; 98 runtime tests at `f848a96` on real PostgreSQL 18 with OIDC-stub tokens and a fixed
  injected clock, in 16 files with the shared world in `conftest.py`, 8 of them QA's:
  `test_eko307_qa_k03_visit_already_the_targets.py`, `test_eko307_qa_k03_previous_owner_never_logged.py`,
  `test_eko307_qa_k04_duplicate_textual_forms.py`, `test_eko307_qa_k05_written_visit_answer_values.py`,
  `test_eko307_qa_k06_new_owner_reads_but_does_not_write.py`,
  `test_eko307_qa_r01_failed_read_back_stores_nothing.py`,
  `test_eko307_qa_r02_action_read_back_stores_nothing.py` and
  `test_eko307_qa_reminders_follow_the_reassignment.py`), with the transfer mark's member of the
  reference set in `backend/tests/runtime/eko308/test_eko308_k05_display_name_retention.py` and
  `backend/tests/static/test_eko308_adr0005_c20_reference_set.py`; frontend
  `frontend/tests/features/customers/eko307-k07-reassign-dialog.test.tsx`, QA's
  `eko307-qa-k07-refusal-texts.test.tsx` and
  `frontend/tests/features/visits/eko307-k07-visit-without-customer.test.tsx` (27 tests in the three
  files at `e010475`), with `frontend/tests/support/visits-http.ts`; existing tests amended, each
  judged by the Guardian, with the one weakening-check finding removed (D-6, below): by the human's
  decision D-1 the planted-row assertions of
  `backend/tests/runtime/eko401/test_eko401_k02_a_rep_reads_only_its_own_visits.py`,
  `backend/tests/runtime/eko402/test_eko402_k04_only_the_owner_changes_a_visit.py` and
  `backend/tests/runtime/eko403/test_eko403_k02_a_rep_reads_only_the_notes_of_its_own_customers.py`
  rewritten to the restated ADR-0003-C42, C44, C45 and C46, each changed assertion listed old to new
  in the developer's report and the Guardian's; by D-2 a named exemption for routes answering 204
  with no body in `backend/tests/support/api_surface.py` (checked by
  `backend/tests/static/test_eko110_k05_api_surface.py`, with two contrasts); by D-3 the ADR-0005-C2
  body-route walk's synthetic caller holding `rep` and `manager` and the route walk
  `backend/tests/runtime/eko201/test_eko201_k01_route_walk.py` disposing each operation's databases;
  the head pins moved from `0013` to `0014`; the EKO-4-06 byte-equal fixtures
  (`backend/tests/runtime/eko406/conftest.py`) comparing `visit_calendar_transfer` too; the
  reassignment route added to the no-session walk, the OpenAPI path list, the frontend-contract pair
  (`ReassignmentInput`) and, after CI failed at `da4163d`, the `VALID_BODIES` of the C34 walk
  `backend/tests/runtime/eko301/test_eko301_k06_refused_before_any_customer.py`. Counts: locally
  the backend default suite passed 3528 and, after the merge of EKO-4-05, 3532, each with the same 4
  eko131 failures, which pass alone and fail the same way on a copy of `origin/main` (the nested
  pytest losing `%TEMP%` paths other sessions delete); the eko307 runtime selection 79 at `f739371`,
  96 at `96549da` and 98 at `f848a96`, with eko405 52 there; the frontend 833 at `f739371`, and at
  `e010475` 832 of 838 with 6 load timeouts in two eko305 files, whose 34 tests all pass at a 30 s
  test timeout; CI being the authority. Clarification round 1 (2026-12-03): C-1 A (an archived customer
  may be reassigned, whatever is still future or open moving with it), C-2 A (the new owner a user
  holding the rep role), C-3 A (a bulk request all or nothing), C-4 A (the old owner reads only its
  own past visits and own notes, through its own records). Gate 1 (2026-12-03): every recommendation
  accepted: a future visit is one not cancelled whose end is after one injected instant, the
  definition of EKO-4-06 (G-1 A); To do and In progress actions move (G-2 A); reassigning to the
  current owner succeeds with no write and no mark (G-3 A); the mark is its own table
  `visit_calendar_transfer`, the previous owner and the instant, the new owner read from the visit
  (G-4 A), one row per visit with the first previous owner kept (its refinement A); the target is
  judged by the display-name copy's last-login `rep` item, read in the writing transaction, a
  declared deviation from ADR-0003-C37 (G-5 A); the old owner's past visit carries the customer's
  identifier only (G-6 A); the old owner reads the notes it authored on visits it still owns (G-7 A);
  a reassignment deletes no copy, the 180-day bound applying (G-8 A); 1 to 500 identifiers, an empty
  list, more than 500 or a duplicate being 422 (G-9 A); retained records are read-only, a write on a
  record the caller can read but may not write answering 403 `not permitted` (G-10 A); one visit
  predicate, the visit's owner or its customer's owner, in every visit read and list (G-11 A); the
  draft addendum accepted as a declared deviation restating ADR-0003-C37, C41, C42, C44, C45 and C46,
  with `adr-deviation` on #318, and appended to ADR-0003, ADR-0005 and ADR-0006 with this entry; the
  four Out of scope lines added; the session-only hand-off paths removed from the Issue's *Basis*.
  The scope was first locked at fingerprint `2a6bc4df`, re-locked at `6195e4e3` after the gate-1
  edits, and held at the verified SHA. Implementation decisions (the human, on #318): D-1
  (2026-12-03) the three planted-row tests rewritten (above); D-2 the 204 exemption, the 204 of
  `POST /api/customers/reassign` kept as accepted; D-3 both test-tooling fixes (above); D-4 the
  request body `{"customer_ids": [...], "target": "<subject>"}` accepted (backend A-01, a public
  contract); D-5 (2026-12-03) the merge of EKO-4-06 into the branch resolved by keeping both sides
  in `.leftovers-allow` and this plan, `main`'s entry first, and `backend/app/data/customers.py`
  taking `main`'s import form and both docstring paragraphs, the affected runtime suites run again,
  EKO-4-06's included; D-6 (2026-12-04) the `noqa: S608` the weakening check flagged in the R-01
  race test removed, its table name composed with `psycopg.sql.Identifier`. Gate 2 (2026-12-05): the
  developer's backend assumptions A-02 (the fixed 409 detail `target not accepted`, naming no
  subject), A-03 (the 422 error types), A-04 (duplicates judged on the parsed UUID), A-05 (a write's
  read-back always carrying the customer's values) and A-06 (the target's copy read without a lock)
  and the frontend assumptions A-01 ("Dane klienta niedostępne" wherever a withheld customer's name
  would be), A-02 ("Adres klienta niedostępny" for a withheld customer on a visit with no address of
  its own), A-03 ("disables confirm" applying to "Przekaż zaznaczonych klientów"), A-04 ("Zaznacz
  wszystkich na liście"), A-05 (the selection cleared on every new list request), A-06 (the dialog
  naming every selected customer), A-07 (the refusal texts), A-08 (selection and target kept after a
  refusal, the list not read again) and A-09 (identifiers sent in list order) accepted by the merge;
  the seven BREAKING items of the API-compatibility check (`customer.name` of a visit answer
  nullable) accepted at gate 1 as G-6 A; `ManagerFirstRoute` in `backend/app/auth/gate.py`, a
  sensitive auth path the impact map did not name, reviewed by the Guardian and the Security
  Auditor; the R-01 and R-02 fixes going further than the Out of scope line on a reassignment interleaved
  with another write; the
  surviving mutations of a range whose risk classes include `schema` (below) put to the human as a
  gate-2 question in the PR description, the merge recording no exception for them. QA ran
  EKO-3-07/M-EKO-3-07-01..64 (its B01..B46 with B21b, B22b, B34b, B39b and B40b, and F1..F12 with
  F3b) against `b844fc6`, M-EKO-3-07-65..75 (R01..R10 with R09b) against `563326f`, M-EKO-3-07-76..80
  (A1..A5) against `e010475`, where it also re-ran the thirteen frontend mutations after the merge
  of `main`, M-EKO-3-07-81 and 82 against `96549da` and M-EKO-3-07-83..85 against `b281fcf`, and
  returned PROOF HOLDS each time: every mutation was killed by the final suite except
  M-EKO-3-07-14 and 75 (the reassignment's lock order; no test runs two reassignments at once),
  M-EKO-3-07-16 (the actions' `owner != target`, equivalent), M-EKO-3-07-54 (the `inFlight` ref
  alone, redundant), M-EKO-3-07-73 and 74 (`FOR SHARE` instead of `FOR KEY SHARE`, a stricter lock
  the tests cannot tell apart) and M-EKO-3-07-77 (the action lock under the scope instead of by
  identifier, equivalent by reasoning), while M-EKO-3-07-49 (`refused_write_scope` as the own-records
  scope) is equivalent for a rep and killed for a manager by the EKO-4-02 and EKO-4-03 suites;
  M-EKO-3-07-13 (the reassignment's `FOR UPDATE`) survived the first suite and is killed, as
  M-EKO-3-07-72, only by the race test's positive control; M-EKO-3-07-15, 23, 33, 37, 44, 60, 62..64,
  70, 71 and 78 survived the developers' suites and are killed only by QA's tests. Verdicts: QA PROOF
  HOLDS (at `b844fc6`, QA's files committed as `f739371`; at `563326f`, as `9da45d3`; at `e010475`,
  as `0bf4567`; at `96549da`; at `b281fcf`, QA's test committed as `f848a96`), Invariant Guardian
  PASS with no finding at `f739371`, `9da45d3`, `0bf4567`, `96549da` and `f848a96`, Reviewer STOP at
  `f739371` with R-01 (Medium: a visit or note create racing a reassignment read the owner without a
  lock, leaving a future visit nobody could change or a stored note answered 500; fixed in round 1,
  `7dfdc77`), STOP at `9da45d3` with R-02 (Medium: a manager's action create racing a reassignment
  committed an action owned by the previous rep; fixed in round 2, `6f12460`), PASS at `0bf4567` and
  at `96549da`, and STOP at `f848a96`, after the merge of EKO-4-05, with two findings numbered afresh,
  R-01 (Medium: an owner's reopen of a Done or Cancelled action racing a reassignment leaves an open
  action owned by the previous rep on the new owner's customer, because the status change takes no
  customer lock; since EKO-4-05 it appears in nobody's reminders and only a manager can close it)
  and R-02 (Low: a caller holding `rep` and `manager` that reassigns customers to or from itself
  keeps a stale reminders badge and list until the next re-read); the fix-round limit having been
  reached with two rounds, the task stopped there, and the human merged with that STOP open;
  Security Auditor PASS at `f739371` (no finding; risk classes auth, personal-data, pipeline and
  schema), at `0bf4567` on the fix diff (no finding) and at `f848a96` on the EKO-4-05 merge (no
  finding; standing risks: the transfer marks have no deletion path or consumer until EKO-5-06, and
  no register lists personal-data reads); no item UNDECIDABLE for any evaluator. CI: at `da4163d` one
  runtime test failed (the C34 walk had no valid body for the new route), fixed in `96549da`; at the
  merged head `275b35e` all nine required checks completed green before the merge, the runtime jobs
  at 22:53Z and 23:04Z on 2026-12-04. Recorded exceptions: none; PR #326 was merged with the
  Reviewer's STOP at `f848a96` open and no exception recorded for it or for the surviving mutations.
  Follow-up: #330 carries both open findings of that STOP, R-01 and R-02; no other evaluator finding
  is left open. Not proven by this task: concurrency beyond the four creates racing one
  reassignment, each through one interleaving with a positive control bounded at 30 s: two
  overlapping reassignments (the lock order, M-EKO-3-07-14 and 75), an archive, restore or edit
  racing a reassignment, and an owner's status change or edit of an action racing one (the open R-01,
  #330) are not exercised, the lock strength (`FOR KEY SHARE` against `FOR SHARE`) and the action
  lock's form are not told apart, and everything holds at the engine's default READ COMMITTED,
  which nothing pins; the read-back tests stand in for a race through a trigger; a deactivated rep,
  or one whose role was removed, stays a valid target until its next login or its copy's deletion,
  and the copy is read without a lock (G-5 A, A-06); the transfer mark has no consumer and no
  deletion path (EKO-5-02, EKO-5-06), so nothing proves it usable; the previous owner's notes on the
  customer itself or on a moved visit have no read path, the author branch without "on a visit it
  owns" being seen only through the K-06 edit refusal; atomicity is proven for statement errors
  injected at three points, not for a commit failure, a lost connection or process death; bulk
  requests are run at two customers and at 500, not timed; the C34 walk does not see the
  reassignment route lose `ManagerFirstRoute`, only the K-01 non-JSON test does; the new owner's My
  day, agenda and five-day strip may list the previous owner's ended visits of a moved customer
  (G-11 A); the SPA runs in jsdom with typed stubs, the Polish texts' truth is the human's, write
  controls on retained records stay visible (Out of scope), and a `rep`+`manager` session's
  reminders go stale after its own reassignment (the open R-02, #330); the outbound guard sees Python
  sockets only and the log proof is the in-process capture; the OIDC stub runs in process, not
  Keycloak. The draft
  `docs/architecture/decisions/EKO-3-07-reassignment-adr0003-adr0005-adr0006-addendum-draft-2026-12-03.md`
  stays as printed; its accepted texts are appended to ADR-0003, ADR-0005 and ADR-0006 as dated
  addenda of 2026-12-03, the ADR-0003 one after the addendum of 2026-12-02 (ADR-0003-C50), keeping
  the numbers ADR-0003-C52 and C53, ADR-0005-C27 and ADR-0006-C27 that the code and tests cite; the
  ADR-0003 text cites ADR-0003-C51's lock order and gains a clause that a visit, note or action
  create takes `FOR KEY SHARE` on its customer before judging the owner, both recorded there as
  changes made at gate 3; the capability and mutation rows, the qualified rows of customer ownership
  (row 46), the session read and the copy (row 66), retention and the reference set (rows 67, 69, 98,
  117 and 125), a rep's customer changes (row 83), the visit owner rules (rows 93 and 106), the note
  rules (rows 111, 112 and 113), the action rules (rows 119 and 122), the archive effects (rows 127,
  128 and 129) and the reminders scope (row 136), the sensitive-paths rows for
  `backend/app/data/customers.py` and `backend/app/auth/gate.py` and the sentence for
  `backend/app/domain/ownership.py` are in this documentation PR.

- [x] **EKO-3-13** — Close the reopen-versus-reassignment race on actions and refresh reminders after a reassignment (#330).
  *Done when:* server and frontend tests prove: a status change or an edit of an action by a caller
  holding `rep` without `manager`, racing a reassignment of the action's customer, waits for the
  reassignment and is judged on the committed owner, the status change and the edit each locking the
  customer first, so it never leaves an open action owned by the previous rep on a customer the new
  rep owns (deterministic race tests; contrast: the same write while a reassignment of another
  customer is held completes at once); the customer lock keeps the order of ADR-0003-C51, so no
  deadlock appears; outside any race, a rep's status change or edit of an action on a customer it no
  longer owns is answered as for one that does not exist; reassignment moves exactly what
  ADR-0003-C52 says and adds no history row; every accepted reassignment re-reads the reminders
  count and list without a reload, whatever the caller's roles (a caller holding `rep` and
  `manager`, or `manager` alone, and a reassignment between two other owners included), while a
  refused or failed reassignment reads nothing and the existing refresh triggers are unchanged; no
  Google call, e-mail or push is made, and no status change or edit adds a calendar-transfer mark
  (rewritten at gate 3 for the gate-1 decisions C-1 A and G-2 B, the Invariant Guardian's and the
  Reviewer's X-01 at `bc5b31c`).
  **Out of scope (explicit):** general concurrent-edit conflicts; races of a reassignment with visit
  or note writes; live reminders for other users; repair of rows already produced by the race;
  reassignment history and notifications; changes to the reassignment contract; a reopen, after a
  committed reassignment, by a caller holding `rep` and `manager` of a Done or Cancelled action it
  still owns (the last added from the Issue's Out of scope list at gate 1, 2026-12-05, G-3 A).
  After EKO-3-07 and EKO-4-05.
  **Done 2026-12-06:** merged in [PR #332](https://github.com/TanerCRB/Eko_CRM/pull/332) as
  `152f6bf` on 2026-12-06 at 18:15 UTC by the human, from the operator's account (TanerCRB; the
  repository has one account, so the gate-2 rule "one person" holds); verified at `bc5b31c` (QA's
  checkpoint on its mutation base `6ce6777`, which follows the developer checkpoint `07b8e64` with
  only the leftovers-check allowance for the draft's name; the SHA the evaluator verdicts name),
  then at `069b258` (QA round 2, one frontend test file) and at `f2d2f9b` (QA round 3, the same
  file), the production code identical at all three; the merged head `7b66e3b` adds only a
  cost-register row after `f2d2f9b`. Production change: `ActionStore.change_status` and
  `ActionStore.edit` in `backend/app/data/actions.py`, and
  `frontend/src/features/customers/ReassignCustomers.tsx`. Tests: backend
  `backend/tests/runtime/eko313/` (K-01..K-04 and the backend half of K-07; 27 runtime tests on real
  PostgreSQL 18 with OIDC-stub tokens and a fixed injected clock, in 6 files, with the scene, the
  two pause points (`AFTER_WRITES`, the eko307 trigger on the transfer-mark insert, and
  `BEFORE_ACTIONS`, a BEFORE UPDATE trigger on `visit`) and the K-07 helper
  `nothing_sent_but_the_moves` in its `conftest.py`, the eko307 fixtures and the C52 `outbound`
  recorder bound by import; 4 of them in QA's
  `test_eko313_qa_k07_an_accepted_status_change_or_edit_adds_no_mark_and_no_call.py` and
  `test_eko313_qa_c54_lock_strength_an_archive_in_flight_holds_no_status_change_or_edit.py`);
  frontend `frontend/tests/features/customers/eko313-k05-k06-reassign-rereads-reminders.test.tsx`
  (K-05, K-06 and the frontend half of K-07; 34 tests, 16 of them QA's: the K-07 request lists of
  round 1, the 409 target-refused cases and the rewritten in-flight test of round 2, and the
  same-task double confirm of round 3); no existing test changed, the EKO-3-07 reassignment,
  EKO-4-04 action, EKO-4-05 reminders and C51 archive-versus-action tests passing unmodified.
  Counts: the developer's full backend runtime run passed 2327 with 4 skipped (2331 collected, 23 of
  them eko313; whether the 4 skips exist on `main` was not checked, none is in eko313), and its
  default suite 3534 of 3538 with 4 eko131 failures that pass alone and on `main` (the nested pytest
  losing `%TEMP%` paths); at `bc5b31c` the default suite passed 3538, the eko313 runtime selection
  27 and the eko406 and eko307 runtime selections 142; the frontend 936 at the developer checkpoint,
  944 at `bc5b31c`, 950 at `069b258` and 952 at `f2d2f9b`; CI being the authority. Clarification
  round 1 (2026-12-05): C-1 A (the action status change and the action edit both lock the customer).
  Gate 1 (2026-12-05, the human): G-1 B′ (the rule recorded as a new ADR-0003 addendum with control
  ADR-0003-C54, which adds a rule and restates none, so no `adr-deviation`); G-2 B (the SPA re-reads
  the reminders after every accepted reassignment, whatever the caller's roles, ADR-0003-C48
  allowing an action owner that holds `manager` alone; K-06 rewritten accordingly); G-3 A (the
  sequential reopen by a caller holding `rep` and `manager` out of scope, an Out of scope line
  added); the Architect's impact map: ADR-0003-C47, C48, C49, C51, C52 and C53 fit unchanged, the
  new rule C54, no HTTP API change, risk classes auth, personal-data and schema. The scope was first
  locked at fingerprint `8aedaeb8`, re-locked at `32b1906e` after the gate-1 decisions rewrote K-06
  and items 3 and 4 of the Definition of done and added the Out of scope line, and held at the
  verified SHA. Gate 2 (2026-12-06, the human, on #330, the first record of A-01 and A-02 there
  corrected the same day): the developer's backend assumptions A-01 (K-03 holds the reassignment
  after it locked the customer and before its action statement with a BEFORE UPDATE trigger on
  `visit` instead of editing the shared runtime conftest, relying on the scene's future visit on the
  customer) and A-02 (Done to In progress and Cancelled to In progress, refused by the glossary with
  409 outside a race, are answered 404 inside it like every pair, equal to a nonexistent action,
  because scope is judged before the transition, EKO-4-04 Q-C A) accepted; the frontend assumption
  A-03 (the in-flight test allowing "at most one extra read") accepted as superseded by QA round 2,
  whose rewritten test asserts exactly one; the criteria's "422 (target refused)" corrected here:
  the code answers a refused target 409 `target not accepted` and maps 422 to a rejected body, the
  code stands, and both are covered as refusals; the surviving mutation M07a (M-EKO-3-13-11)
  accepted as a recorded exception, an equivalent mutation, following EKO-1-24/M5 (also a
  schema-class task); the surviving mutation F07 (M-EKO-3-13-28) not accepted as an exception, the
  risk class being `schema` and the QA probe showing that two confirms in one task send two requests
  under it, so QA round 3 (a frontend test only, no production change) killed it before gate 2 was
  reached again at `7b66e3b`. QA ran its M01..M09d (with M03a, M03b, M04a, M04b, M05a, M05b, M06a,
  M06b, M07a..M07c, M08a..M08d and M09a..M09d) and F01..F05 against `6ce6777`, F06..F08 against
  `bc5b31c` and F07 again against `069b258`, recorded as EKO-3-13/M-EKO-3-13-01..29 in the mutation
  register, and returned PROOF HOLDS each time: every mutation is killed by the final suite except
  M-EKO-3-13-11 (M07a, the `is not None` guard dropped before the lock, which then locks `WHERE
  customer.id IS NULL`, no row: equivalent, the recorded exception below); M-EKO-3-13-14 and 15 (a
  transfer-mark insert after an accepted status change or edit), 18..21 (the C54 lock strengthened
  to `FOR SHARE` or `FOR UPDATE`) and 26 (an extra outbound request after an accepted reassignment)
  survived the developers' suites and are killed only by QA's tests; M-EKO-3-13-27 (a re-read on a
  409 target refusal) survived round 1 and is killed only by QA's round-2 cases; M-EKO-3-13-28 (the
  `inFlight` ref dropped) survived rounds 1 and 2, no user input reaching it, and is killed only by
  QA's round-3 same-task double confirm. Verdicts: QA PROOF HOLDS (at `6ce6777`, QA's files
  committed as `bc5b31c`; at `bc5b31c`, round 2, QA's test committed as `069b258`; at `069b258`,
  round 3, committed as `f2d2f9b`), Invariant Guardian PASS at `bc5b31c` with X-01 (Low: this
  entry's *Done when* still described G-2 A, a manager without rep triggering no read; rewritten
  above), Reviewer PASS at `bc5b31c` with the same X-01 (Low; the entry also omitted the edit that
  C-1 A put in scope) and two test notes for QA (no 409 target-refused contrast; the double-confirm
  test never confirmed twice), closed by QA rounds 2 and 3, Security Auditor PASS at `bc5b31c` (no
  finding; risk classes auth, personal-data and schema; standing risks, not caused by this change:
  the isolation level not pinned, no `lock_timeout` or `statement_timeout` and no rate limit for
  request transactions, and the G-3 A reopen open until its own Issue); the Guardian's and the
  Security Auditor's verdicts were delivered again once for the verdict format, substance unchanged;
  no item UNDECIDABLE for any evaluator; the production code is identical at `bc5b31c`, `069b258`
  and `f2d2f9b`, so the verdicts at `bc5b31c` cover it. CI: at the first gate-2 head `56f05c7` and
  at the merged head `7b66e3b` all nine required checks completed green before the merge, at
  `7b66e3b` the runtime jobs at 17:36Z and 17:40Z on 2026-12-06. Recorded exceptions: EKO-3-13/M07a
  (the exception register). Follow-ups: #333, #334, #335 and #336 (the four the human named at gate 2: the
  eko404 interleaving helper `ChangeBeforeTheUpdate` without a timeout, which a stronger C54 lock
  hangs instead of failing; the eko313 `AFTER_WRITES` trigger masking mark inserts; the unexplained
  red frontend runs; the runtime skips not compared with `main`); the evaluators' X-01 is closed by
  this entry, and no other evaluator finding is left open. Not proven by this task: everything holds
  at the engine's default READ COMMITTED, which nothing pins (register rows 130 and 143; under
  REPEATABLE READ the write after its wait would fail with 40001 and be answered 503, the Reviewer's
  reading); no `lock_timeout` or `statement_timeout` bounds a request transaction, so a write waits
  as long as the reassignment or archive holding its customer; the interleavings run are the
  reassignment held after its writes and before its action statement, plus the sequential orders,
  the order in which the write locks first and the reassignment waits being reasoned, not run; an
  archive against a write is run only with the archive holding the customer first, at one point, and
  the lock strength is pinned against an archive only, not a customer edit; the races run for
  callers holding `rep` without `manager`, a manager's wait is untested, and a caller holding `rep`
  and `manager` can still reopen a Done or Cancelled action it owns after its customer moved (G-3 A,
  out of scope until its own Issue); M-EKO-3-13-11 is argued equivalent from the compiled SQL, not
  separated by a test; the `inFlight` ref is reached only by two clicks dispatched in one task, no
  real user path depending on it, and that equivalence for user input rests on React 19 committing
  discrete-event updates before the next task; the SPA runs in jsdom with typed stubs and a mocked
  `fetch`, so nothing here shows what the server's reminders hold after a reassignment or another
  user's badge (no polling, out of scope), and a 409 with any other detail maps to a failure,
  covered only through the 500 and network cases; the outbound recorder sees Python sockets in the
  test process only, and the outbound mutations relied on live DNS for the Google host; the eko406,
  eko307 and eko404 runtime suites ran under M09b and M09d only, every other mutation against eko313
  alone, and mutmut and Stryker were not run; races of a reassignment with visit or note writes stay
  out of scope; the OIDC stub runs in process, not Keycloak. The draft
  `docs/architecture/decisions/EKO-3-13-action-writes-wait-for-reassignment-adr0003-addendum-draft-2026-12-05.md`
  stays as printed; its accepted text is appended to ADR-0003 as a dated addendum of 2026-12-05,
  after the addendum of 2026-12-03 on reassigning customers (ADR-0003-C52, C53), keeping the number
  ADR-0003-C54 that the code and tests cite; the capability and mutation rows, the restated
  reminders-trigger row (row 140), the qualified rows of the action rules (row 122), the archive
  effects (rows 128 and 129), the reminders scope (row 136), the reassignment (rows 142 and 143) and
  the SPA reassignment (row 148), the exception EKO-3-13/M07a and the sensitive-paths row for
  `backend/app/data/customers.py` are in this documentation PR.

- [x] **EKO-4-09** — Keep an unsaved note edit when a sibling action re-reads the note list (#305).
  *Done when:* a Vitest test proves that an unsaved edit of a note survives a re-read of the notes
  list caused by another action (a save of another note, a new note added, or a failed re-read of
  the visit on the visit view), or that the user is told before it is dropped (the behavior chosen
  by the Analyst at gate 1); in contrast, a saved edit shows the server's text.
  **Out of scope (explicit):** server-side drafts, edit-conflict detection, rich text; whether the
  note list stays visible while a re-read is pending (#308, QA F-02 of EKO-4-03); a test of the
  `useNotes` stale-read guard, out-of-order re-read answers included (#306, R-02 of EKO-4-03);
  typed note text lost by "Edit customer" or "Hide notes" on the customer view, by leaving or
  reloading the page, and the add form's own unsaved text (follow-up #349, gate-1 G-3 A) (the last
  three added from the Issue's Out of scope list at gate 1, 2026-12-08, D-1).
  After EKO-4-03 (Reviewer finding R-01, PR #299).
  **Done 2026-12-09:** merged in [PR #350](https://github.com/TanerCRB/Eko_CRM/pull/350) as `12c97f5` on 2026-12-09 at 07:35 UTC by the human, from
  the operator's account (TanerCRB; the repository has one account, so the gate-2 rule "one person"
  holds); verified at `c69f6f2` (QA's checkpoint of fix round 1, on the fix checkpoint `aadcb0c`, QA's
  second mutation base), after the first verified commit `3fa05f2` (QA's checkpoint on the developer
  checkpoint `bd59e70`, QA's first mutation base); the merged head `e0b9a59` adds only two
  cost-register commits after `c69f6f2`. Production change, frontend only (no API, schema or
  dependency change): in `frontend/src/features/notes/NotesSection.tsx` the single `editing` id is
  replaced by a per-note draft map (`ReadonlyMap<noteId, HeldDraft>`) that the section, which stays
  mounted, holds, so each note's edit is independent (G-2 A), an add no longer closes the open edits
  and a save closes only its own draft; each new list answer prunes the drafts at render time,
  before anything of it is shown, through `keptFor` (a listed answer keeps only the ids it lists as
  the caller's own, a 404 keeps none, a failed read keeps all); a per-opening token taken from a
  `useRef` counter on each Edit click and checked in `updateOf` and `close` keeps a save's late
  answer off a later opening of the same note's edit (the R-01 fix); `NoteForm.tsx` takes an
  optional `held` prop carrying the draft and its updater, and its submit guard also checks `busy`;
  `frontend/src/features/visits/VisitView.tsx` keeps a `found` flag, so the notes section stays
  mounted under the failure alert on a failed re-read of a visit that was found, while a 404 still
  removes it. Tests: `frontend/tests/features/notes/eko409-k01-edit-survives-add.test.tsx` (K-01),
  `eko409-k02-edit-survives-sibling-save.test.tsx` (K-02),
  `eko409-k04-server-changed-note.test.tsx` (K-04), `eko409-k05-edit-stays-with-its-note.test.tsx`
  (K-05), `eko409-k06-unsaved-text-stays-local.test.tsx` (K-06, each of the three triggers),
  `eko409-assumptions-held-edit.test.tsx` (A-01, A-02, written after the code),
  `eko409-r01-late-save-after-cancel.test.tsx` (R-01) and
  `frontend/tests/features/visits/eko409-k03-edit-survives-failed-visit-reread.test.tsx` (K-03),
  with the helpers `frontend/tests/support/note-edits.tsx`, and QA's
  `frontend/tests/features/notes/eko409-qa-held-save-submit-guard.test.tsx`,
  `eko409-qa-k05-twins-after-shift.test.tsx`, `eko409-qa-r01-late-save-after-prune.test.tsx` and
  `frontend/tests/features/visits/eko409-qa-k03-found-guard.test.tsx`; 47 new tests in twelve
  files (the developer 35 and 3 for R-01, QA 9); no existing test file changed. Counts: the frontend
  suite 1043 before the task, 1078 at `bd59e70`, 1084 in 112 files at `3fa05f2`, 1087 at `aadcb0c`
  and 1090 in 114 files at `c69f6f2`, with `pnpm lint`, `pnpm typecheck` and `pnpm build` green
  (timeouts of untouched customer form tests under machine load, green when run alone, not counted).
  Gate 1 (2026-12-08, D-1): G-1 A (an open edit survives a note changed on the server meanwhile:
  the field keeps the typed text, Save wins, Cancel shows the server's newest text), G-2 A (each
  note's edit is independent, so a sibling save can happen while another edit is open), G-3 A (typed
  text lost when the user leaves the notes area, and the add form's own text, out of scope with
  follow-up #349), G-4 A (an edit dropped because its note is no longer listed, no longer the
  caller's or answered 404 vanishes without a notice); the three Out of scope lines above added; no
  deviation; the scope locked at fingerprint `5f85506d`, re-locked after D-1, and held at the
  verified SHA. Gate 2: the developer's assumptions A-01 (a failed, 500 or network, re-read of the
  notes list keeps the open edits, hidden while the list shows its failure, back on the next listed
  answer and pruned by it), A-02 (an open edit's own refusal, the 422 field marking or the 403, 404
  or failure alert, stays shown after a re-read), A-R01-1 (a save that succeeds after its edit was
  cancelled or pruned still re-reads the list and shows the "edited" notice) and A-R01-2 (a save
  that fails after its edit was cancelled or pruned tells the rep nothing) accepted by the human on
  2026-12-09, after the merge, and written into the criteria of #305 as gate-2 amendment lines
  (fingerprint `53db854e`). QA ran 29 mutations, EKO-4-09/M-01..M-22 against `bd59e70` and, in fix
  round 1, M-23..M-29 against `aadcb0c` with re-runs of M-01, M-04, M-05, M-12, M-13, M-14 and M-17
  on the token rewrite, and returned PROOF HOLDS both times: every mutation is killed by the final
  suite except M-15 (the render-side `authored_by_caller` check alone removed), which survived as an
  equivalent mutation, removing both halves together (M-16) being killed; M-08 (the notes rendered
  after a failed first visit read), M-11 (the edit keyed by the note's text), M-22 (`busy` dropped
  from the submit guard) and M-28 (the token raised on Cancel instead of per opening) survived the
  developer's suite and are killed only by QA's found-guard, twins, submit-guard and prune-path tests;
  the K-05 (b) runs and the K-03 success and 404 edges pass on the base too, so their proof is
  M-12, M-13, M-14 and M-16; the storage mutation M-21 is killed by the ADR-0005-C12 grep and the
  EKO-4-03 note-form storage test, no eko409 test reading storage; the reference M-00 (the three
  production files put back to the base) fails 27 of the first 35 eko409 tests. Verdicts (product-owner
  on sonnet, every other role on opus): QA PROOF HOLDS (at `bd59e70`, QA's files committed as
  `3fa05f2`; at `aadcb0c`, QA's file committed as `c69f6f2`), Invariant Guardian PASS (at `3fa05f2`
  and at `c69f6f2`, no finding), Reviewer PASS at `3fa05f2` with R-01 (Low: a save still in flight
  after Cancel landed on the re-opened edit of the same note, clearing its typed text on success
  and putting a refusal it never earned on failure), fixed in fix round 1 on the human's choice, and
  PASS at `c69f6f2` with nothing new, Security Auditor PASS at `3fa05f2` (risk class personal-data,
  no finding; not rerun on the fix, whose diff is an in-memory `useRef` counter only, the Guardian
  checking rule 5 on it), no item UNDECIDABLE for any evaluator. CI: at the merged head `e0b9a59`
  all nine required checks completed green before the merge; the release runtime job first failed
  on the flaky EKO-2-01 K-03 logout test, which failed on `main` too, and passed on its rerun
  (follow-up #352). Recorded exceptions: EKO-4-09/M-15, recorded on 2026-12-09 after the merge,
  blocks again 2027-03-09. Follow-ups: #349 (G-3 A), #352 (the flaky logout test); #306 and #308
  stay open as before. Not proven by this task: a real browser (jsdom with stubbed `fetch` only, K-06
  reading jsdom's `window.location.href` and `history.state`); a screen reader telling apart several
  open edit forms that share their accessible names; the K-06 storage half, which rests on the
  ADR-0005-C12 grep, run by no CI step (the Security Auditor's standing risk), and on the EKO-4-03
  storage test; M-18 and M-19 caught only on the failed-visit trigger and by the EKO-4-03 test, and
  an autosave tied to the visit re-read not mutated on its own; the order at the server of two saves
  from two openings of one note (the last write wins, out of scope); the "edited" notice of A-R01-1
  (the re-read is checked, the notice is not) and A-R01-2 only as "no alert appears"; the R-01
  prune-path tests on the visit view only, not the customer view; the `busy` submit guard reachable
  only through a programmatic submit (the button is disabled while busy); `VisitView`'s `found` flag
  not cleared on a 404 (harmless, the server authorizes the remounted read; the Security Auditor's
  standing risk); the EKO-4-08 visit-view integration tests themselves still not mutated; #306 and
  #308; no backend run (no backend file changed). The qualified capability row of the SPA notes
  (row 118), the mutation rows and the exception entry are in this documentation PR.

- [x] **EKO-4-10** — Make "Mój dzień" the day view P2 designed (#345).
  *Done when:* frontend tests prove: My day shows the agenda and a second column side by side
  (about 1.8:1) and stacked below the breakpoint; each strip day shows up to four dots for its
  non-cancelled visit count, none for zero, none while the count is unknown, hidden from assistive
  technology with the count still announced; the next-visit card carries the field-lines motif as
  a decorative image with content and actions unchanged; `/` is still Pulpit, not redirected, with
  the sidebar's six items and the reminders area unchanged; the second column is read-only and
  shows the entries the reminders read returns for the caller (owned or authored), in the server's
  order, Overdue marked by the server, with a "Wszystkie zadania" link to `/zadania`, the same
  entries as the reminders from one read, no complete button; no API call added, EKO-4-01,
  EKO-4-02 and EKO-4-05 tests pass unmodified.
  **Out of scope (explicit):** My day as the landing screen and the Pulpit heading (until the
  dashboard task, DSH); complete button, future-dated actions, P2's three-entry cap and "Otwarte:
  N" count in the second column (#347 or later); shell (#344); customer sheet/table (#346);
  follow-ups board and week tiles (#347); shared controls styling (#348); Google Calendar status
  panel and decision banner on My day (EKO-5); P2 demo material; any API change; accessibility
  audit; the strip's visible count text, kept next to the dots where P2 shows dots only (until a
  later task drops it and amends the EKO-4-01 tests that pin it).
  After EKO-4-01, EKO-4-05 and EKO-1-42 (P2 design review, package 2).
  **Done 2026-12-09:** merged in [PR #358](https://github.com/TanerCRB/Eko_CRM/pull/358) as `09d70f1` on 2026-12-09 at 21:40 UTC by the human, from
  the operator's account (TanerCRB; the repository has one account, so the gate-2 rule "one person"
  holds); verified at `6bf8a5f` (QA's checkpoint of the tests for the assumptions accepted at gate 2,
  `2697bea`, with one of its test files renamed), after the first verified commit `abd7c71` (QA's
  checkpoint on the developer checkpoint `7d20c55`, QA's first mutation base) and the re-verified
  merge `9538505`, which brings `origin/main` (EKO-5-02, EKO-4-09) into the task branch, its only
  conflict, `docs/PLAN.md`, resolved by keeping both entries unchanged on the human's choice, and
  the task's frontend diff byte-identical to the one verified at `abd7c71`; the merged head
  `213e8db` adds only two cost-register commits after `6bf8a5f`. This entry's *Done when* and
  *Out of scope* lines are rewritten from the Issue's proposed entry, approved at gate 1, which the
  reservation predated; the last *Out of scope* item is taken from the Issue's own list. Production
  change, frontend only (no API, schema or dependency change, and `App.tsx` and `mount.tsx`
  untouched): `frontend/src/features/visits/MyDay.tsx` puts the agenda section and a new second
  column in one container, which carries the `my-day-columns` class only when the session has a
  reminders read (G-5 A, A-06), the agenda first; `frontend/src/styles/visits.css` gives that
  container two tracks, `minmax(0, 1.8fr) minmax(290px, 1fr)`, at the top level, P2's step
  `minmax(0, 1.45fr) minmax(270px, 1fr)` with a 20px gap and the dots hidden under
  `max-width: 1200px` (G-3 A), and one track under `max-width: 1000px` (G-1 A), placed after the
  1200px rule; `frontend/src/components/DateStrip.tsx` shows at most four dots per day (G-2 A) in
  an `aria-hidden` span between the day label and the kept count text, from the non-Cancelled counts
  My day already holds and none while the count is unknown, the button's name and description
  unchanged; the next-visit card carries the bundled `frontend/src/assets/field-lines.svg` as an
  `<img alt="">` layered behind its content (`isolation: isolate` on the card, `z-index: -1` and
  `pointer-events: none` on the image); the column, `frontend/src/features/actions/FollowUpColumn.tsx`,
  headed "Sprawy do załatwienia", renders the session-wide reminders answer from `useReminders()`
  through `RemindersEntries.tsx`, extracted from `RemindersArea.tsx` so that Pulpit and the column
  share one rendering of the loading, failed, empty and listed states, with no number of its own
  (G-4 A), no control and one link, "Wszystkie zadania", to `/zadania`; `frontend/src/i18n/pl.ts`
  adds `reminders.columnTitle` and `reminders.allFollowUps`. Tests:
  `frontend/tests/features/visits/eko410-k01-two-columns.test.tsx` (K-01),
  `eko410-k02-strip-dots.test.tsx` (K-02), `eko410-k03-next-visit-flourish.test.tsx` (K-03),
  `eko410-k05-follow-up-column.test.tsx` (K-05), `eko410-k06-column-read-only.test.tsx` (K-06 (a))
  and `frontend/tests/eko410-k04-start-screen.test.tsx` (K-04), with the CSSOM helper
  `frontend/tests/support/cssom.ts`; QA's `frontend/tests/features/visits/eko410-qa-k02-dots-unknown-after-answer.test.tsx`
  and `eko410-qa-k05-no-own-count.test.tsx`; after gate 2, QA's
  `eko410-qa-a01-a02-column-text.test.tsx`, `eko410-qa-a03-a04-dots-colour-order.test.tsx`,
  `eko410-qa-a05-flourish-layers.test.tsx` and `eko410-qa-a06-a07-layout-panel.test.tsx` (same
  directory); K-06 (b) is held by the unmodified `frontend/tests/eko142-k06-no-new-requests.test.tsx`.
  65 new tests in twelve files (the developer 49 in six, QA 2 in two before gate 2 and 14 in four
  after it); no existing test file changed. Counts: the frontend suite 1150 tests in 112 files
  before the task, 1199 in 118 at `7d20c55`, 1201 in 120 at `abd7c71`, 1263 in 134 after the merge
  of `main` at `9538505` and 1277 in 138 with the assumption tests, with `pnpm lint`,
  `pnpm typecheck` and `pnpm build` green at `9538505` (intermittent `findBy` timeouts of untouched
  tests of other screens under machine load, a different set each run and green when run alone, not
  counted; no EKO-4-10 test failed). Gate 1 (2026-12-08): the Product Owner's
  clarifications C-1 A (`/` stays Pulpit, with no redirect and the reminders area where it is) and
  C-2 A (the second column in scope, read-only, with no complete button), and G-1 A (the columns
  stack at 1000px and narrower, the value P2's CSS implements), G-2 A (at most four dots), G-3 A
  (P2's ≤1200px step carried: a 1.45:1 split and the dots hidden, the kept count text carrying the
  number at every width), G-4 A (the column shows no number of its own), G-5 A (no column for a
  session without a reminders read, an administrator-only one); the Architect's impact map: fits
  within the architecture, no deviation and no new decision, no fast lane (`frontend/src/**`
  carries the personal-data class); the scope locked at fingerprint `9ca3c6e1`. Gate 2
  (2026-12-09, before the merge): K-07 (the screen at real widths against
  `docs/prototype/P2/screenshots/desktop.png`) accepted by the human after looking at the running
  development profile of the branch with a synthetic rep account, no screenshot attached; the
  Reviewer's R-01 (Low: the next-visit card's new `overflow: hidden` clips a long unbroken customer
  name or address without any sign) not fixed in this PR, follow-up #361; the developer's
  assumptions A-01 (the column's intro is the reminders intro "Twoje zadania z terminem na dziś i
  zaległe.", not P2's "Kolejne kroki po spotkaniu."), A-02 (the column's list is labelled with the
  column's title, the Pulpit list keeping "Przypomnienia"), A-03 (the dots use `--color-muted`, and
  `--color-leaf` on the selected day, `tokens.css` unchanged), A-04 (the dots sit between the day
  label and the kept count text), A-05 (the flourish is an `<img alt="">` behind the card's content
  with `pointer-events: none`), A-06 (with no column the agenda's wrapper carries no grid class) and
  A-07 (the column uses P2's panel values, a 12px radius, 22px padding and a 17px heading, and the
  ≤1200px step P2's 20px gap) accepted and written into the criteria of #345 as gate-2 amendment
  lines (fingerprint `e25c881c`), and each given a QA test before the merge. QA ran 36 mutations,
  EKO-4-10/M1..M36, against `7d20c55`, with two sensitivity probes of the CSSOM helper (H1, H2), and
  returned PROOF HOLDS: every mutation is killed by the final suite; M12 (the strip's dots carried
  over from an earlier answer while the new count is unknown) and M36 (a labelled count of the
  column's own, "Do zrobienia: N") survived the developer's suite and are killed only by QA's two
  tests; M34 (`RemindersProvider` keyed by path in `mount.tsx`) is killed only by the unmodified
  EKO-1-42 test `eko142-k06-no-new-requests.test.tsx`, the EKO-4-10 files rendering their own
  provider. After gate 2 QA ran 15 more mutations against `77ad665` on the accepted assumptions
  (QA's gate-2 M01..M15: the intro text, both list labels, both dot colours, the dots before the
  label and after the count, the flourish's `pointer-events` and `z-index` and the card's
  `isolation`, the column class kept with no column, the panel's radius, padding and heading size,
  and the 1200px gap), all killed by the four assumption test files, and returned PROOF HOLDS again.
  Verdicts (product-owner on sonnet, every other role on opus): QA PROOF HOLDS (at `7d20c55`, QA's
  files committed as `abd7c71`; at `77ad665`, QA's files committed as `2697bea`), Invariant Guardian
  PASS (at `abd7c71`, at the merge `9538505` and over `9538505..6bf8a5f`, tests and cost rows only,
  no finding), Reviewer PASS at `abd7c71` with R-01 (Low), Security Auditor PASS at `abd7c71` (risk
  class personal-data, no finding; not rerun on the merge or the assumption tests, which change no
  production file); K-07 UNDECIDABLE for every evaluator, judged by the human. CI: at the first
  gate-2 head `77ad665` eight of nine checks passed, the release runtime job failing
  `test_k03_anonymous_deep_links_login_without_google_reload_and_logout`, which failed the same way
  on `main` at `12c97f5` (the flaky EKO-2-01 K-03 logout test, #352); at the merged head `213e8db`
  all nine required checks completed green before the merge. Recorded exceptions: none.
  Follow-ups: #361 (R-01); #352 stays open as before. Not proven by this task: the layout at real
  widths, which the tests hold only as CSSOM rules (jsdom computes no layout and evaluates no width
  media query: the tests show the rules exist at the top level and under `max-width: 1200px` and
  `max-width: 1000px`, match the rendered elements and win by source order, not the cascade, so a
  more specific rule elsewhere overriding `.my-day-columns` would go unseen), the real 1.8:1 and
  1.45:1 widths, the stacking at 1000px but not at 1001px, the dots hidden at ≤1200px, the
  flourish's place behind the card's actions, its click-through and text contrast over it, the dot
  colours and the panel's look all resting on the human's look at K-07; the A-03 selected-day test
  takes the last matching rule in document order, not the more specific one, and the A-07 tests pin
  literal values, so a move to an equal token would turn them red; the flourish's static image
  request is not recorded by the `fetch` stubs (the limit of the My day row), its source checked
  only as neither a `data:` URI nor an absolute URL; M34 caught only by the EKO-1-42 test, so a
  weakened `eko142-k06-no-new-requests.test.tsx` would lose it; K-06 (c) and (d), no existing test
  changed and no `frontend/src/api/**` or `backend/**` file changed, rest on the weakening and scope
  checks in `scripts/`; the server's reminders rules (future-dated, Done, Cancelled and other users'
  actions left out) are not proven again here and rest on the EKO-4-05 backend tests; the
  `aria-hidden` variant of the K-03 flourish and a manager-only redirect were not mutated, and no
  Stryker baseline exists in `frontend/`; text clipped on the card (R-01, #361); jsdom with typed
  stubs, not the running backend; no backend run (no backend file changed). The new capability row
  of My day's P2 day view, the qualified My day and reminders rows (rows 100 and 139) and the
  mutation rows are in this documentation PR.

## EKO-5 — Google Calendar sync

- [x] **EKO-5-01** — Let a rep link and relink their Google account (#328).
  *Done when:* a rep links a private Gmail account for the calendar only, bound to their own
  session, the token stored per ADR-0006 and a wrong-scope grant refused; the app works with no
  account linked; an expired or revoked link shows a persistent "reconnect" notice until relinked,
  with no change to any visit; unlinking revokes the grant and deletes no Google event; another
  rep's link is indistinguishable from none; services, worker and API depend only on a
  provider-neutral calendar interface with Google as sole implementation (static check: nothing
  outside the Google adapter imports it; contrast test against a fake provider); dated runtime
  evidence under `docs/evidence/EKO-5-01/` with a synthetic test account.
  **Out of scope (explicit):** Google login; any other provider; changing ADR-0006 rules; sending
  or reading events (EKO-5-02, EKO-5-03); "removals not carried out" display (EKO-5-04); relink
  ownership comparison (EKO-5-02, EKO-5-06); manual control ADR-0006-C23 and the Gmail test-user
  rule (pre-pilot); Google verification (before go-live).
  After EKO-1-05, EKO-4-01.
  **Done 2026-12-08:** merged in [PR #338](https://github.com/TanerCRB/Eko_CRM/pull/338) as
  `40c5966` on 2026-12-08 at 06:42 UTC by the human, from the operator's account (TanerCRB; the
  repository has one account, so the gate-2 rule "one person" holds); verified at `087b63d` (QA's
  checkpoint on its round-1 mutation base `6428079`, which has the same production code, adding
  QA's two test files; the SHA the first evaluator verdicts name), then at `49ec25b` (fix round 1,
  checkpoint `34d88ff`, plus QA's round-2 test file; the production code every evaluator passed),
  and re-verified by the Invariant Guardian alone in round 3 at `5ab854b`, whose changes after
  `49ec25b` touch no production code: the K-07 marker string in one frontend test, the G-3
  record, the merge of `main` after EKO-3-13 and cost rows; the merged head `3f9cead` adds only a
  cost-register row after `5ab854b`. Production change: backend routes `POST
  /api/calendar-link/start`, `POST /api/calendar-link/complete`, `GET /api/calendar-link` and
  `DELETE /api/calendar-link` (`backend/app/api/calendar_link.py`), the services
  `backend/app/services/calendar_link.py` and `calendar_link_jobs.py`, the store
  `backend/app/data/calendar_links.py`, the rules `backend/app/domain/calendar_link.py`, the
  provider-neutral interface `backend/app/integrations/calendar.py` and the Google adapter
  `backend/app/integrations/google/`, `CalendarSettings` read in `backend/app/core/settings.py`
  and loaded in `serve.py` before Uvicorn and in `worker.py`, the AES-GCM primitives moved to
  `backend/app/core/crypto.py` (re-exported by `auth/crypto.py`), and revision
  `0015_calendar_link` (expand only: `calendar_link`, `calendar_link_transaction`,
  `background_job`; renumbered from `0014` after EKO-3-07 took that number); the SPA's Google
  Calendar screen `/kalendarz-google`, the callback page `/google-link/callback`, the shell-wide
  reconnect notice and `<meta name="referrer" content="no-referrer">` in `frontend/index.html`;
  the four calendar settings in `compose.yaml` for `backend` and `worker` only, and their
  synthetic development values in `scripts/dev-env.sh`. Tests: backend
  `backend/tests/runtime/eko501/` (K-01..K-07 server side on real PostgreSQL 18 against the
  Google test double `backend/tests/support/google_double.py` and the fake provider
  `backend/tests/support/fake_calendar_provider.py`; QA's
  `test_eko501_qa_binary_columns_in_the_dump.py` and `test_eko501_qa_worker_races.py` among
  them), `backend/tests/static/test_eko501_k07_only_the_adapter_names_google.py`,
  `backend/tests/static/test_eko501_composition_calendar_settings.py`,
  `backend/tests/runtime/test_eko501_calendar_settings_in_the_composition.py` and the unit files
  `backend/tests/unit/test_eko501_k02_serve_refuses_calendar_settings.py`,
  `test_eko501_k07_google_adapter.py` and `test_eko501_k07_provider_configuration.py`; frontend
  `frontend/tests/features/calendar/` (the reconnect notice, the neutral and unavailable status,
  the callback page and the link screen; QA's `qa-callback-error-wins.test.tsx` among them) and
  `frontend/tests/index-html.eko501-referrer.test.ts`; the existing ADR-0005-C2 body walk made
  stricter for a field-less body (below), no assertion removed. Counts: at QA's round 1 the
  eko501 runtime tests 66 passed, the EKO-5-01 static and unit tests 103, the backend non-runtime
  suite 3552 and the frontend calendar suite 85; at round 2 the eko501 runtime tests 76 and the
  frontend calendar suite 91; at the merge checkpoint `5ab854b` the backend suite 3671 passed,
  with four frontend customer files failing under load and passing alone; CI being the authority.
  Clarification round 1 (2026-12-04): C-1..C-4 all A (no request carries a provider and the
  application offers only Google; the worker checks each link at least every 2 minutes; link,
  relink and unlink need `rep`; an unconfirmed revocation is retried here). Gate 1 (2026-12-04,
  the human): every recommended option, G-1..G-6 A, Q-G1..Q-G3 A and Q-A1..Q-A7 A (the draft
  addendum accepted, controls drafted as ADR-0006-C27..C31, with no declared deviation, so no
  `adr-deviation`), and two *Definition of done* wording amendments on the Analyst's gaps (the
  static check names the composition points; the start answer's authorization URL may carry
  `state`); the Architect's impact map: ADR-0001-C10, ADR-0004 *Secret handling* and *HTTPS exposure* (no proxy change), and
  ADR-0006 *Secrets*, *Logging* and C1, C3, C4, C14, C15 fit unchanged, one additive revision,
  risk classes schema, auth, personal-data, external and secrets. The scope was first locked at
  fingerprint `fbab6146`, re-locked at `a4ffc9d7` after the gate-1 amendments, and held at every
  verified SHA and at gate 2. Implementation decisions (the human, on #328): on 2026-12-04, the
  ADR-0005-C2 body walk sends a JSON array for a field-less body model (developer-backend's hard
  stop 6, option b), `calendar_link.id` is accepted as the record identifier a job names and the
  token column is named `token`, `background_job.due_at` and `created_at` are PD-S3 while `kind`,
  `record_id` and `attempts` are not personal, "held unused" is left out of the `0015` state
  constraint, and the worker polls the queue, sleeping at most 60 s, with `LISTEN`/`NOTIFY` not
  built; on 2026-12-05, the start answer's field renamed `consent_url` (developer-frontend's hard
  stop 6), the no-referrer policy added, `main` merged with this task's revision renumbered to
  `0015`, two `noqa` suppressions removed, the ADR-0006 controls renumbered C28..C32 after
  EKO-3-07's addendum took C27, one fix round on every Low finding, and the real-Google run
  before gate 2. Gate 2 (2026-12-08, the human, by merging PR #338 at `3f9cead`): the backend
  assumptions A-01..A-10 (the HTTP contract with 409 `link refused`, 409 `try again later`, 503
  and 422; the consent-refused callback never reaching the server; bounded `state` and `code`; a
  wrong `state` discarding only the caller's own transactions in that session; a link due 100 s
  after its last successful check with the worker sleeping at most 60 s; a failed check's next
  attempt kept in worker memory, so a restart re-checks at once; an access-lost link restored when
  its kept token opens again; a refused or never-stored grant revoked once; a rate-limited first
  revocation waiting at least 30 s and as long as Google asks, capped at 24 hours; the AES-GCM
  associated data) and the frontend assumptions A-01..A-05 and A-07 (the status read on sign-in,
  on navigation and after a link change, with no polling; an inline load error with a retry; only
  absolute `https:` consent URLs opened; the screen at `/kalendarz-google`, linked from the
  dashboard for `rep` holders; no unlink confirmation, unlink offered for `linked` and
  `access_lost`; "Połącz ponownie" while linked starting a fresh link) accepted as listed in the
  PR (the human's explicit acceptance recorded on #328 on 2026-12-08), and the frontend assumption A-06 (an uncapped `error_description` shown) superseded by the
  B-01 fix, which shows only a fixed message chosen by the `error` code. QA ran its round-1
  mutations against `6428079` and its round-2 mutations against `34d88ff`, recorded as
  EKO-5-01/M-EKO-5-01-01..69 in the mutation register (01..35 being the Analyst's names), and
  returned PROOF HOLDS each time: every mutation is killed by the final suite except
  M-EKO-5-01-52 (the start hook's `inFlight` guard, redundant with the button's `disabled`
  attribute and outside every criterion, recorded for the Architect, with no exception recorded);
  M-EKO-5-01-49 (the callback's `error` check) survived the first suite and M-EKO-5-01-07 (the
  refresh token stored unsealed) escaped the dump search, both test defects QA fixed in the test
  directory; M-EKO-5-01-61..63 (the worker's `token == seen` guard, `SKIP LOCKED` and the lease of
  the revocation claim, the three gaps the Reviewer named) survived the producers' suite and are
  killed only by QA's round-2 tests; M-EKO-5-01-09 (the relink upsert) is killed by the unique
  constraint, the two guarding "one link per rep" together. Verdicts: QA PROOF HOLDS (at
  `6428079`, QA's files committed as `087b63d`; at `34d88ff`, round 2, committed as `49ec25b`),
  Invariant Guardian PASS at `087b63d` with S-01 (Low: the human's polling decision missing from
  the addendum draft, and migration `0015`'s docstring attributing it to gate 2) and rule 8
  UNDECIDABLE (whether Google grants exactly `calendar.events.owned` for a private Gmail primary
  calendar), PASS at `49ec25b` with rule 8 still undecidable, and PASS at `5ab854b` with rule 8
  settled by the G-3 record; Reviewer PASS at `087b63d` with R-01 (Low: a page restored from the
  back/forward cache left the start buttons disabled) and R-02 (Low: an unlink answered 503 after
  a confirmed revocation left the screen showing linked), and three mechanisms no test reached
  (the worker's `_attempted`, the `token == seen` guard, the claim's `SKIP LOCKED` and lease), then
  PASS at `49ec25b` with no finding; Security Auditor PASS at `087b63d` with B-01 (Low: the
  callback page showed a free-text `error_description` from the URL as Google's answer), then PASS
  at `49ec25b` with no finding (standing risks, not caused by this change: deactivated staff keep a
  working link, as ADR-0006 *Deactivated staff* accepts, and no write endpoint has an
  application-level rate limit); fix round 1 (2026-12-05) closed S-01, B-01, R-01 and R-02 and
  pinned `_attempted` by a runtime test; no criterion was UNDECIDABLE for any evaluator. G-3
  (2026-12-06, the human, against a Google Cloud project in testing mode with one synthetic test
  Gmail account, on a composition built at `f4f9200`, whose code equals `49ec25b`): consent
  granted exactly `calendar.events.owned`, a relink issued a new refresh token, an unlink revoked
  the grant, and a revoked grant reached `access_lost` with its token deleted within one 100 s
  check and the notice on every page
  ([`docs/evidence/EKO-5-01/google-consent-2026-12-06.md`](evidence/EKO-5-01/google-consent-2026-12-06.md)),
  so ADR-0006 *Scope*'s stop condition does not fire and A-4 holds for that account. CI: at the
  merged head `3f9cead` the `process-ci` run was green on its first attempt and the
  [`ci` run](https://github.com/TanerCRB/Eko_CRM/actions/runs/47711301503) completed green on
  attempt 3 at 21:45Z on 2026-12-07, every required check completed green before the merge;
  attempt 1 failed in the runtime composition job when the `keycloak` image's Maven go-offline
  download failed, and attempt 2 failed 2 of 2442 runtime tests, both in
  `test_k06_frontend_replacement`, on `net::ERR_NETWORK_CHANGED` at the first page load, every
  eko501 test passing and the other eight jobs green; both were environment failures, not code,
  and the human chose each rerun. Recorded exceptions: none (PR #338 records none, and the
  exception check was clean at gate 2). Follow-ups: (a) #339, the repository README's
  "Run the development profile" still starts Keycloak before `scripts/keycloak-bootstrap.sh`; only
  [`docs/evidence/EKO-5-01/README.md`](evidence/EKO-5-01/README.md) was corrected, after the G-3
  bootstrap failed on that order; (b) EKO-5-02 must read the visit job queue at least every
  10 seconds and start a first attempt within 15 seconds (ADR-0006 *Change detection*, unchanged
  by the polling reading) (#340), while this task's worker polls at up to 60 s, so EKO-5-02 polls more
  often or adds a `NOTIFY` wake-up; (c) #341, `test_k06_frontend_replacement` failed again on
  `net::ERR_NETWORK_CHANGED` at its first page load, the class #192 (EKO-1-34) closed; the
  Architect's two redundant-mechanism notes (the unique constraint beside the upsert, the
  `disabled` attribute beside `inFlight`) stand as recorded. Not proven by this task: every Google
  behaviour except the one G-3 run is proven against the local test double, whose fidelity is
  unproven (ADR-0006 A-6, A-7 and A-16 beyond that run); the 7-day testing-mode expiry was not
  observed (recorded as "not observed", Q-G2 A), only the same `invalid_grant` after a manual
  revocation; that a revocation ends the whole grant (A-23) is shown for one account and client
  only, and the refresh load of about 864 refreshes a day per link against Google's limits (A-22)
  is unproven; no shared environment ran this release, and every shared environment needs real
  Google values before it starts, even where no rep links (ADR-0004-C9, C10); the 2-minute
  cadence is proven by stepping `run_once` on the injected clock, not by the real `worker.py`
  loop, its sleep, its `MIN_WAIT_SECONDS` clamp or its combination with the retention sweep, and
  a worker restart re-checks at once; the relink race is one interleaving, an unlink during a
  check is not run, and `SKIP LOCKED` and the lease are shown with a second connection in one
  process, not two worker processes under load; the SPA runs in jsdom with typed stubs and a
  mocked `fetch`, so history entries, `Referer`, StrictMode and the back/forward cache in a real
  browser are not shown, and the `pageshow` listener's removal on unmount is untested; the log
  checks see Python log records in the test process only, not uvicorn's access log, Caddy,
  container output or non-Python sockets; the notice's wording and its truth are claimed by no
  test (G-4 A); the runtime composition test was not run under the infrastructure mutations;
  which `error` codes Google sends to the callback is unproven. The draft
  `docs/architecture/decisions/EKO-5-01-calendar-link-adr0006-adr0005-addendum-draft-2026-12-04.md`
  stays as printed, with its `.leftovers-allow` entry; its accepted texts are appended as dated
  addenda of 2026-12-04 to ADR-0006 (after the addendum of 2026-12-03 on the calendar-transfer
  mark, ADR-0006-C27, keeping the numbers ADR-0006-C28..C32 that the code and tests cite, with
  the two readings on polling and "held unused" and assumptions A-22 and A-23) and to ADR-0005
  (the link subjects in the reference set and the items of a link and a link transaction, no new
  control); the ADR-0004 addendum of 2026-12-08 fills in the forwarded Google secrets row of
  *Secret handling* by name only, from ADR-0006 *Secrets* and the merged composition, with no new
  rule; the capability rows for K-01..K-07, the calendar settings and the G-3 run, the corrected
  development-profile row (the worker's work) and migration-safety row (the shipped tree to
  `0015`), the mutation rows M-EKO-5-01-01..69 and the sensitive-paths edits (the `secrets` class
  on `backend/app/integrations/**` and a `pipeline` row for the K-07 static test) are in this
  documentation PR.

- [x] **EKO-5-02** — Mirror app visits into the owner's Google Calendar (#329).
  *Done when:* tests against a Google test double, through the EKO-5-01 provider interface, prove: create, move and cancel of a visit in the app creates, updates and deletes the event in the owner's primary calendar only, within about 1 minute; event title `Wizyta: <customer>`, location the visit or customer address, description the primary phone, no attendee and no invitation ever sent (contrast: a request carrying an attendee is caught); with no link, or Google unavailable, the visit change is saved, flagged Unsynchronised and synchronised later with the latest data, without a second event; a dated manual check against a real test account is recorded.
  **Out of scope (explicit):** reading changes from Google (EKO-5-03); deletion decision UI (EKO-5-04); link-loss behaviour beyond flagging (EKO-5-01, EKO-5-05); moving events on reassignment (EKO-5-06); the provider interface (EKO-5-01); erasure deletion in Google; the Unsynchronised badge.
  Req: VIS-1, VIS-3, VIS-6, VIS-7, PRH-1. After: EKO-5-01, EKO-4-02.
  **Done 2026-12-09:** merged in [PR #355](https://github.com/TanerCRB/Eko_CRM/pull/355) as
  `39dd58b` on 2026-12-09 at 07:36 UTC by the human, from the operator's account (TanerCRB; the
  repository has one account, so the gate-2 rule "one person" holds); verified at `0ca69f1` (QA's
  round-0 checkpoint: QA's six contrast tests on the developer checkpoint `cd5db88`; the SHA the
  round-0 verdicts name), then at `54fe7ac` (fix round 1: QA's five contrast cases on `686cf27`,
  which is the fix checkpoint `1e0f63f` plus a merge of `main` after EKO-1-42; the production
  code every evaluator passed); the merged head `4fd477c` adds only cost-register rows after
  `54fe7ac`. Production change: the visit-job service `backend/app/services/calendar_sync.py`
  (`VisitJobs`, run by `backend/app/worker.py` in its own thread, polling every 5 s with four
  slots and a 5-minute lease), the event-record store `backend/app/data/calendar_events.py` with
  the closed calendar-sync read list (`read_sync_visit`, `end_stopped_jobs`,
  `queue_unmirrored_visits`), job queueing in the visit and customer write transactions of
  `backend/app/data/visits.py` and `customers.py`, the held link in
  `backend/app/data/calendar_links.py`, the event operations of the Google adapter
  `backend/app/integrations/google/provider.py` (create under a chosen identifier, PATCH with
  `If-Match`, delete, read; `sendUpdates=none`, `visibility=private`, no attendee; four additive
  neutral outcomes; usage-limit reasons retried), the required setting
  `APP_CALENDAR_ENVIRONMENT_ID` in `CalendarSettings`, `unsynchronised` on every visit answer and
  `held` on the link status, and revision `0016_calendar_event` (expand only: `calendar_event`,
  `visit_calendar_sync`, the nullable `background_job.position`, the job-kind and link-state CHECKs
  widened); the SPA's `Visit.unsynchronised`, the link status `held` and the shell-level
  `HeldNotice` (`frontend/src/features/calendar/HeldNotice.tsx`); `APP_CALENDAR_ENVIRONMENT_ID`
  in `compose.yaml` for `backend` and `worker` with a required interpolation, and its synthetic
  development value `eko-dev` in `scripts/dev-env.sh`. Tests: backend
  `backend/tests/runtime/eko502/` (K-01..K-06 and fix round 1 on real PostgreSQL 18 against the
  Google test double `backend/tests/support/google_double.py`; QA's `test_eko502_qa_contrasts.py`
  and `test_eko502_qa_fix1_contrasts.py` among them), `backend/tests/static/test_eko502_*.py`
  (the ADR-0003-C35 and C55 check, the interface signatures), `backend/tests/unit/test_eko502_*.py`
  (the neutral outcomes, the usage limits, the environment identifier); frontend
  `frontend/tests/features/calendar/held-notice.test.tsx` and
  `frontend/tests/api/visits.eko502-unsynchronised-client.test.ts`; the EKO-5-01 composition test
  extended by the new setting. Counts: at QA's round 0 the eko502 runtime tests 73 passed, the
  EKO-5-02 static tests 65 and the frontend calendar and api suites 307; at round 1 the EKO-5-02
  runtime, unit and static tests 200, the backend default run 3731 and the frontend 1165 after
  the merge of `main`; CI being the authority. Clarification round 1 (2026-12-07): C-1 A (the
  provider interface extended additively with four neutral outcomes and `read_event`), C-2 A (an
  update reads first and writes on the version read; on a Google time change, a cancelled or
  absent event or a refused version it writes nothing, ends the job and flags the visit) and C-3 A
  (the relink comparison and the ownership hold deferred to EKO-5-05 / EKO-5-06; a link whose
  owner has a confirmed event keeps the owner's jobs suspended). Gate 1 (2026-12-07, the human):
  every recommended option, decisions D-1..D-4 in the Issue body: the draft addendum accepted
  (Q-A1..Q-A10 A: a closed calendar-sync read list restating ADR-0003-C35, a declared deviation;
  the flag in `visit_calendar_sync`; the worker flags an unlinked owner's change within 15 s; C-2 A
  and C-3 A recorded as interim ADR-0006 deviations; the `held_unused` link state answered
  `held`; polling at least every 10 s for visit jobs; removals not carried out recorded and taken
  up, the notice deferred; the transfer mark read only as a stop; visits planned before the
  release queued by the worker), G-1 A (archiving deletes events), G-2 A (the flag is a visit API
  field only), G-3 A (one dated real-account record), G-4 A (erasure deletion left to the erasure
  task, the event record written before the first attempt), the Analyst's Q-1..Q-6 A, and D-4
  (under testing mode an owner's mirroring stops at their first relink after a confirmed event
  until EKO-5-05 / EKO-5-06, accepted for synthetic data only); the Architect's impact map:
  REQUIRES A HUMAN DECISION, answered by the draft addendum, with controls ADR-0006-C33..C38,
  ADR-0003-C55 and ADR-0005-C28 drafted, three declared interim deviations from ADR-0006 and the
  ADR-0003-C35 restatement declared as a deviation. The scope was locked at fingerprint
  `0fa699ee` and held at every verified SHA and at gate 2. Implementation decisions (the human,
  on #329, 2026-12-08): D-5 (developer-backend's hard stop 6: five groups of existing tests
  adjusted to the decided design, each declared in the PR: the EKO-5-01 adapter's
  `NotImplementedError` cases, the EKO-4-01 visit field set, the "a visit write touches only the
  visit table" tests, an SQL rewind order and three upgrade snapshots taken by SQL), D-6 (the
  event location `street, postal_code town, country`), D-7, D-10 and D-11 (a removal not carried
  out is retried every 24 hours only; the deviation widened to the notice and the link-time
  take-up, ending at the P2 Google Calendar screen task and at EKO-5-05 / EKO-5-06), D-8 (the
  date-dependent EKO-5-01 frontend fixture fixed inside this task; superseded by `main`'s clock
  freeze of #328 at the merge), D-9 (the held-notice wording), D-12 (the EKO-3-07 K-02 head pin
  admitting `visit_calendar_sync`), D-13 (an added `type: ignore` replaced by
  `monkeypatch.setattr`, so `weakening-check` was clean), D-14 (fix round 1 on the Reviewer's
  R-01..R-05), D-15 (the Invariant Guardian's S-01 and S-02: the read-list wording names the
  three functions; the migration's lock comment corrected), D-16 (ADR-0003-C35 gains the
  calendar-sync clause and its static check) and D-17 (S-03 added at gate 3, R-06 and Q-01 moved
  to #354). Gate 2 (2026-12-09, the human, by merging PR #355): D-18, every remaining developer
  assumption accepted as written in the PR (backend A-02..A-15: the environment identifier's
  form, the event identifier's layout with no customer value, the `eko=<environment>:<visit>`
  marker, the PATCH naming every field with `location: null`, "exists" with this visit's marker
  confirmed, a `removal_not_carried_out` record counting as confirmed for C-3, the 5 s / 4 slots /
  5 minutes tuning, the minute counted from the job's creation, an update without a confirmed
  create retrying the create under the same identifier, a job on a since-cancelled visit ending as
  done, a refused refresh during a visit job retried, "alters nothing Google holds" judged per
  field, a first link making waiting jobs due at once, reassignment queuing nothing; frontend
  A-02..A-04; infrastructure A-01, A-02; backend A-01 and frontend A-01 were D-6 and D-9), and
  D-19, the K-07 run after the merge. QA ran its round-0 mutations against `cd5db88` and its
  round-1 mutations against `686cf27`, recorded as EKO-5-02/M-EKO-5-02-01..37 (the Analyst's
  names) and QA's QA-S1..S5, QA-F1..F5, QA-R01..R05, QA-SC1..SC4 and QA-C35a..c in the mutation
  register, and returned PROOF HOLDS both times: every mutation that changes behaviour is killed by
  the final suite; M-EKO-5-02-06 and 06b and the schema mutations QA-S1, S2, S3 and S5 survived the
  round-0 suite and QA-R02b, QA-R05job and QA-R05state the round-1 suite, each killed by a QA
  contrast; M-EKO-5-02-18 (first form), QA-F3b, QA-R01d, QA-R01e and QA-R03ver are equivalent and
  QA-R05token redundant, each argued in QA's reports; M-EKO-5-02-34 (title-match targeting) cannot
  be expressed, since no lookup operation exists. Verdicts: QA PROOF HOLDS (at `cd5db88`, committed
  as `0ca69f1`; at `686cf27`, committed as `54fe7ac`; K-07 UNDECIDABLE, Q-01 Low in round 1);
  Invariant Guardian PASS at `0ca69f1` with S-01 and S-02 (Low) and PASS at `54fe7ac` with S-03
  (Low: `calendar_event.sending_starts_at` and `sending_ends_at` missing from the draft's schema
  table, added to the ADR-0005 addendum in this record); Reviewer STOP at `0ca69f1` (R-01 and R-02
  Medium: a lost update answer taken for a Google change; a backlog pushing a new visit past
  15 s; R-03..R-05 Low: outcomes escaping a job, `dailyLimitExceeded` ending a job, the serve
  thread's death), then PASS at `54fe7ac` with R-06 (Low: the adoption log label); Security
  Auditor PASS at both SHAs with no finding; K-07 UNDECIDABLE for every evaluator, judged by the
  human. K-07 (2026-12-09, the human, against a Google Cloud project in testing mode with one
  synthetic consumer Gmail account and a second synthetic inbox, on a composition built from the
  merge `39dd58b`): create, move and cancel arrived with the decided fields, `private` and no
  attendee; no mail reached either inbox; a visit saved before the link was sent at the link; with
  Google refused inside the `worker` container the save did not wait, the visit was flagged,
  retried at 30 s and 60 s and sent when Google answered; a hand-made twin kept its `etag`
  throughout; probes showed a taken or deleted chosen identifier refused `409 duplicate`, the
  marker filtering in `events.list` and a stale `If-Match` refused `412`
  ([`docs/evidence/EKO-5-02/real-account-2026-12-09.md`](evidence/EKO-5-02/real-account-2026-12-09.md)),
  so ADR-0006 A-8, A-11, A-15 and A-19 hold for that account and A-9 and A-17 partly hold; the run
  found F-1: a project without the Calendar API enabled answers `403 accessNotConfigured`, which
  ends the job for good, and the visit is sent only after a later change (#357). CI: the merged
  head `4fd477c` completed green on all nine checks of the
  [`ci` run](https://github.com/TanerCRB/Eko_CRM/actions/runs/48167047821) and `process-ci` on
  their first attempt, before the merge. Recorded exceptions: none (PR #355 records none, and the
  exception check was clean at gate 2). Follow-ups: #340 (the visit job queue read within
  10 seconds) is met by ADR-0006-C33 and `test_eko502_k01_first_attempt_within_15s`, and is left
  for the human to close; #354 (R-06, the adoption log label, and Q-01, a due retry with no bound
  while first attempts keep arriving); #357 (F-1). Standing risks, accepted for synthetic data only
  before go-live: a reassigned visit's event stays in the previous owner's calendar until
  EKO-5-06; a held link also holds the owner's deletions; a refused deletion carries no notice
  until the P2 Google Calendar screen; erasure deletion in Google is not built; every shared
  environment needs its own environment identifier, which nothing checks. Not proven by the task:
  every Google behaviour except the one K-07 run is proven against the local test double; the
  15 s and 1-minute bounds were measured on the test host with one worker process, a 2-connection
  pool and backlogs of 50 to 60 jobs; `SKIP LOCKED` and the lease were not run under two worker
  processes; a lost PATCH answer was not reproduced against Google; a lost update that changed
  only text fields is re-sent, not adopted; the thread is not restarted after a `BaseException`;
  the queue-time-values mutation was emulated in process; the SPA runs in jsdom with typed stubs;
  the unreachable case against Google was a refused connection in one container, not a host
  outage or a timeout; sharing hiding a `private` event (A-17) and Google's "duplicate" copying
  private properties (A-9) were not tried. The draft
  `docs/architecture/decisions/EKO-5-02-visit-mirroring-adr0006-adr0003-adr0005-addendum-draft-2026-12-07.md`
  stays as printed, with its `.leftovers-allow` entry; its accepted texts are appended as dated
  addenda of 2026-12-07 to ADR-0006 (controls ADR-0006-C33..C38, and the K-07 record's status of
  A-8, A-9, A-11, A-15, A-17 and A-19), ADR-0003 (the calendar-sync read list, ADR-0003-C35
  restated with the D-16 clause, ADR-0003-C55) and ADR-0005 (`calendar_event.owner_subject` in the
  reference set, the column categories with `sending_starts_at` and `sending_ends_at` added per
  S-03, ADR-0005-C28).

- [x] **EKO-5-07** — Retry visit jobs answered with a Google project-level 403 instead of ending them (#357).
  *Done when:* tests against a Google test double prove: a create, update or deletion answered
  `403 accessNotConfigured` stays Unsynchronised, is retried on the ADR-0006 cadence and, once the
  double answers success, is sent with the same event identifier (one event, flag cleared) with no
  further edit of the visit; the log names the reason; contrast: other 403 reasons and 400 still
  end the job without holding back the visit's later jobs, and a rate limit is still retried.
  **Out of scope (explicit):** re-queueing jobs already ended before the change (synthetic data
  only); an operator screen or notice (P2 Google Calendar screen task); project-level reasons not
  yet observed; #354 (adoption log identifier, claim-order fairness); changing the cadence.
  Req: VIS-7. After: EKO-5-02.
  **Done 2026-12-10:** merged in [PR #360](https://github.com/TanerCRB/Eko_CRM/pull/360) as
  `08dec77471ebce22717e4f330a43c49b9cb04bc9` by the human on 2026-12-10; verified at
  `9a143ce4b68923eb407ab4562313245dafd9e388` (the PR head
  `291ae8f59dcebc940a710668df15b68df9c9dd5e` differs from it only by cost-register rows), with
  every required check green at the head, both runtime jobs included (the composition job after one
  rerun: its first attempt failed only
  `test_eko201_k03_shell_browser.py::test_k03_anonymous_deep_links_login_without_google_reload_and_logout`,
  the logout race fixed by EKO-1-43, while all 27 eko507 tests passed in both jobs). The Google
  adapter maps a `403` whose reason is exactly `accessNotConfigured`, on event operations only, to
  the existing unavailable-provider outcome, so the worker retries the job on the ADR-0006 cadence
  with no bound while the link works, keeps the create's event identifier and records no removal as
  not carried out; the reason joins the known list, so the log names it; no worker, interface,
  schema or API change (clarifications C-1..C-4 A; gate 1 Q-A1 A, Q-A2 A, G-1 A, OOS-1 A; the
  ADR-0006 addendum of 2026-12-09 with C19, C25, C36, C37 restated, C39 and A-24). The criteria are
  held by `backend/tests/runtime/eko507/` (`test_eko507_k01_create_retried_on_cadence.py`,
  `test_eko507_k02_retried_create_lands.py`, `test_eko507_k03_update_and_delete_retried.py`,
  `test_eko507_k04_log_names_the_reason.py`, `test_eko507_k05_other_refusals_end_the_job.py`,
  `test_eko507_k06_no_other_job_held_back.py` and QA's `test_eko507_k06_qa_other_owner_alone.py`)
  and `backend/tests/static/test_eko507_k07_reason_code_only_in_the_adapter.py`; the EKO-5-02
  carriers named as contrasts are unchanged. QA's mutations are M-EKO-5-07-01..23 in the mutation
  register: 22 killed, M-EKO-5-07-17 equivalent. Verdicts: QA PROOF HOLDS at `9eedbfa`; Invariant
  Guardian PASS, Reviewer PASS (R-01, Low) and Security Auditor PASS (B-01, Low) at `9a143ce`. R-01
  and B-01 found that the gate-1 cost line understated the traffic of a stuck project; by the
  human's gate-2 decision the ADR-0006 addendum states it as two Google requests (a token refresh
  and the call) per stuck job every 15 minutes, linear in the number of stuck jobs, with no code
  change. At gate 2 the human accepted the developer's assumptions A-01..A-04, amended into the
  criteria on #357 (scope re-locked, fingerprint `99d5a4cb`); A-01 (revocation-pending and
  access-lost of a job already retrying) and A-02 (a 403 body with no `errors` key or not JSON)
  have no test of their own. No exception was recorded. Not proven: Google answering
  `accessNotConfigured` to get, patch and delete (only an insert was observed); the propagation
  time after enabling the API; a bound longer than 24 hours; the request volume with many owners;
  jobs ended by this answer before the change are not re-queued (synthetic data only). Mutation
  patches: [PR #360](https://github.com/TanerCRB/Eko_CRM/pull/360) description.

- [x] **EKO-5-08** — Bound the wait of retried and old first-attempt visit jobs, and name the job in the adoption log line (#354).
  *Done when:* tests against a Google test double with a fixed clock prove: under sustained
  first-attempt inflow, a retry that has become due and the oldest first attempt of a burst are
  sent no later than 1 minute after they became due or were committed; contrast: a job committed
  just after a pass is still first attempted within 15 seconds (ADR-0006-C33), a visit's later job
  never overtakes an earlier one, and a job of an owner without a working link is still not
  claimed; the adoption log line carries the job identifier, not the event record's, while the
  job's other lines are unchanged.
  **Out of scope (explicit):** the ordering or ageing mechanism (Architect); changing the retry
  cadence; raising worker throughput; reading changes from Google (EKO-5-03); an operator screen or
  notice (P2 Google Calendar screen task); other log lines.
  Req: VIS-7. After: EKO-5-02.
  **Done 2026-12-12:** merged in [PR #368](https://github.com/TanerCRB/Eko_CRM/pull/368) as
  `1839f37bb403bb7e0689e5a5720f170177bcfa8a` by the human on 2026-12-12; verified at
  `da652a611e4ab865937df0691b451fa1574db22c` (the PR head
  `a28873b53119aff7d0ad2d38830be5b6465f1e45` differs from it only by the exception-register renewals
  of PR #369, merged from main), with every required check green at the head, both runtime jobs
  included. The visit-job claim now serves jobs due for 30 s or more first (earliest due first),
  then first attempts newest first, then the rest, never overtaking an earlier job of the same visit
  and never taking a job of an owner without a working link; a job's due instant is written when its
  visit's earlier job ends, when a first link or the relink of a link that was not working resumes
  the owner's jobs, and when a restored link resumes the jobs that fell due while it was lost; the
  stopped-visit sweep locks its job rows in identifier order; the adoption log line names the visit
  job; no migration, no API change (clarification C-1 A; gate 1 Q-A1 A, Q-A2 A; the ADR-0006
  addendum of 2026-12-10 with ADR-0006-C40). The criteria are held by `backend/tests/runtime/eko508/`
  (`test_eko508_k01_*` to `test_eko508_k06_*`, `test_eko508_r02_*`, `test_eko508_r03_*` and QA's
  `test_eko508_qa_contrasts.py`, `test_eko508_qa_fix1_contrasts.py`); the eko502 and eko507 runtime
  suites pass unchanged. QA's mutations are M-EKO-5-08-01..28 in the mutation register: 26 killed,
  M-EKO-5-08-15 and M-EKO-5-08-24 equivalent and held as recorded exceptions until 2027-03-11.
  Verdicts: QA PROOF HOLDS at `0c817d8` and, after fix round 1, at `cb07f07`; Invariant Guardian
  PASS and Security Auditor PASS in both rounds; Reviewer STOP at `631289f` (R-01 Medium: a restore
  or a relink left due instants stale or reset them wrongly; R-02 Low: the stopped-visit sweep locked
  rows in scan order; R-03 Low: a missed deadline in the overload carrier carried no diagnosis), PASS
  at `cb07f07` with all three resolved. At gate 2 the human accepted the developer's assumptions
  A-01..A-08, amended into the criteria on #354 (scope re-locked, fingerprint `7aafbf97`); A-07 and
  A-08 are written into the ADR-0006 addendum. Not proven: real Google, production throughput or
  more than one worker process (every bound was measured against a local double slowed to about
  2 jobs/s on one host); no concurrent run of the sweep against a job end or a link shows the absence
  of a deadlock; a job whose worker died mid-attempt has no bound (out of scope). Mutation patches:
  [PR #368](https://github.com/TanerCRB/Eko_CRM/pull/368) description and the QA reports it cites.

- [x] **EKO-5-03** — Bring Google-side changes back into the app (#377).
  *Done when:* tests against a Google test double, through the EKO-5-01 provider interface, prove:
  only events carrying this environment's marker and a visit's stored event identifier are read —
  an unmarked event, another environment's marker, a twin and another owner's event change no
  visit and count nowhere (contrast: an app event is synchronised); only date, time, duration and
  deletion flow back, title, location and description changes in Google are ignored and a Google
  time the visit cannot hold is not applied; a start change sets Moved at most once per visit and a
  duration-only change does not; the later change wins on conflict (equal instants: the app), both
  at update jobs' read-before-write and in polling; an event deleted in Google, confirmed by a
  direct read under a working link, puts the visit into Awaiting decision (contrast: a failed read,
  an app-made deletion or a Cancelled visit never counts); only Planned visits take Google changes,
  a Held visit's are ignored; a Google change is applied within 5 minutes and when a page is opened
  (at most one read per owner per 30 s); the EKO-5-02 mirroring is unchanged; the ADR-0006 interim
  answers of 2026-12-07 are replaced for what this task builds; a dated manual check against a real
  test account is recorded.
  **Out of scope (explicit):** the deletion decision, prompt, postponing and visibility (EKO-5-04);
  loss of access and relink replay (EKO-5-05); reassignment and the old owner's event (EKO-5-06);
  Google changes to Held visits; recurring occurrences (later, no task yet); reading title,
  location or description back; push notifications and sync tokens (rejected in ADR-0006).
  Req: VIS-2, VIS-4, VIS-5, VIS-6, VIS-9, PRH-2. After: EKO-5-02.
  **Done 2026-12-15:** merged in [PR #386](https://github.com/TanerCRB/Eko_CRM/pull/386) as
  `0d015e2e027aa01e0c2af5c2d3787cbffb81f4d5` by the human on 2026-12-15; verified at
  `c29f3fa48c3ddfe0aba41e04dbe7e8e773ee0d51` (the PR head `ebe477c3a8daf9765c91d7c116adec27db6caa74`
  differs from it only by one cost-register row), with all nine required checks green at the head,
  both runtime jobs included. The worker polls each working link's own primary calendar at least
  every 2 minutes, listing only events that carry this environment's second private key `eko_env`
  and end after the poll instant minus one day; a time change made in Google reaches a Planned visit
  through the stored event identifier and sets Moved, title, location and description never flow
  back, a time the visit cannot hold is written back, the later change wins with the application
  winning a tie on both the poll and the update job's read-before-write, and the application's own
  writes, including one in flight while the poll lists, are never taken for a Google change; an event
  Google answers deleted or absent on a direct read under a working link puts a Planned visit into
  Awaiting decision (migration 0017, `visit.awaiting_decision`), which every visit read reports and the
  SPA shows as the "decision" badge with no action; opening Wizyty, My day or a visit detail with a
  linked calendar asks `POST /api/calendar-link/read` for an immediate read, at most one per owner in
  any 30 s, answered with `requested_at`, and the SPA waits for `last_read_at` to reach it (gate 1
  Q-A1..Q-A5, G-1 A; code phase Q-FE-1 A; the ADR-0006 and ADR-0003 addenda of 2026-12-14 with
  ADR-0006-C41..C43 and ADR-0003-C56, ADR-0003-C35 widened by `VisitRow.owner_subject`). The criteria
  are held by `backend/tests/runtime/eko503/` (`test_eko503_k01_*` to `test_eko503_k07_*`,
  `test_eko503_r03_the_list_window.py` and QA's `test_eko503_qa_*` contrasts), the eko503 unit and
  static tests and `frontend/tests/` (`eko503-k05-*`, `eko503-k06-*`); the eko502, eko507 and eko508
  suites pass. QA's mutations are M-EKO-5-03-01..100 in the mutation register: 91 killed, 9 survived
  and held as recorded exceptions (-26, -68, -80 until 2027-03-15; -05, -29, -38, -58, -59, -90 until
  2027-01-14, owed by follow-up [#387](https://github.com/TanerCRB/Eko_CRM/issues/387)). Verdicts:
  round 0 at `1321f35`: QA PROOF HOLDS, Invariant Guardian PASS, Reviewer STOP (R-01 Medium: an
  update in flight while the poll listed was taken for a Google change; R-02 Medium: the page-open
  wait ended on any completed read; R-03 Low: the list had no window), Security Auditor PASS WITH
  RESERVATIONS (S-01 Medium: the visit's owner was not re-checked at the write); fix round 1 at
  `39b8d4b`: QA PROOF HOLDS (at `baa17ef`), Invariant Guardian, Reviewer and Security Auditor PASS
  with every finding resolved; fix round 2 at `c29f3fa` after CI went red on three whole-application
  route registries that did not list the new operation: Invariant Guardian PASS. At gate 2 the human
  accepted the developer assumptions (backend A-01..A-18, frontend A-01..A-04, A-06, A-07) and the
  amendments, written under the criteria on #377 (scope re-locked, fingerprint `6c3a3104`); the
  assumptions with no test behind them are owed by #387. The real-account run of 2026-12-15
  ([`docs/evidence/EKO-5-03/real-account-2026-12-15.md`](evidence/EKO-5-03/real-account-2026-12-15.md))
  saw a Google time change and a deletion reach the visit through page-open reads, hand-made events
  stay out, the `eko_env` filter hold on Google's side, and `timeMin` act as an exclusive bound on the
  end with an all-day end at Warsaw midnight. Not proven: the 2-minute poll timed on a real account,
  conflicts, Held visits and impossible times against real Google, true concurrency (a reassignment
  committing while a write waits on the row lock; several worker processes), and the SPA against a
  real backend beyond that run. Mutation patches: the two patch-set comments on
  [PR #386](https://github.com/TanerCRB/Eko_CRM/pull/386) (Base `77fe612`, Base `baa17ef`) and the
  QA reports its description cites.

- [x] **EKO-5-04** — Ask the owner to decide on visits deleted in Google (#378).
  *Done when:* tests prove: a visit in Awaiting decision shows its owner a prompt on any page after
  login with reschedule (leaves Awaiting decision, counts as Moved, creates a new Google event) or
  cancel for good (Cancelled, nothing sent to Google); postponing keeps the visit in Awaiting
  decision and the prompt returns on every later visit until decided; no other user (another rep,
  manager, administrator) sees the prompt or can decide; a decision on a visit not in Awaiting
  decision is refused; a note on such a visit is accepted and survives both choices; EKO-5-03's
  reads and badge are unchanged.
  **Out of scope (explicit):** recurring occurrences (EKO-6); detecting the deletion (EKO-5-03,
  done); loss of access and relink (EKO-5-05); reassignment (EKO-5-06); the "removals not carried
  out" display (P2 Google Calendar screen task, no number yet; gate-1 G-2); a manager deciding for a
  rep; notifications outside the app.
  Req: VIS-11. P2: sync decision notice. After: EKO-5-03.
  **Done 2026-12-16:** merged in [PR #390](https://github.com/TanerCRB/Eko_CRM/pull/390) by the
  human on 2026-12-16 (`main` at `dff2026d158fadba99ebca3cabf93030bdddaea8` after the merge);
  verified at `475a5e8ece20340415a198af7959fced4b790c04` (the PR head
  `f15ecef265904f7969afdc2f8cfc652c37bb256f` differs from it only by cost-register rows; every
  required CI check passed at that head). The SPA
  shell shows the owner of an Awaiting-decision visit a prompt on every page, one visit at a time,
  earliest start first, naming the customer and the Warsaw start, read from
  `GET /api/visits/awaiting-decision` (rep only, the caller's own visits its decision could write).
  Reschedule (`POST /api/visits/{id}/decision/reschedule`) writes the new times, sets Moved, clears
  Awaiting decision and writes a new event record whose create reaches Google exactly once under an
  identifier never used for that visit, the deleted record left untouched; cancel for good
  (`POST /api/visits/{id}/decision/cancel`, confirmed in a dialog) makes the visit Cancelled, Moved
  unchanged, and sends nothing; postponing writes nothing, holds in page memory only and returns on a
  reload, in a new tab and after a new login. Only the owner is prompted or may decide (another rep
  404, a rep holding `manager` on another's visit, manager-only and administrator-only callers 403);
  a decision on a visit not in Awaiting decision, a repeated or concurrent one included, is answered
  409 `not awaiting decision` with nothing changed; the reschedule decision locks the visit's
  customer `FOR SHARE`, so it is serialised with an archive or a reassignment (fix round 1, Reviewer
  R-01); the open Wizyty, visit and My day screens re-read after a prompt decision and a VIS-10
  change re-reads the prompt (Reviewer R-02, C-18). No migration (gate 1 Q-A1..Q-A6 A, G-1..G-5 A,
  G-6 a B, G-6 b A; the ADR-0006 and ADR-0003 addenda of 2026-12-15 with ADR-0006-C44 and
  ADR-0003-C57). The criteria are held by `backend/tests/runtime/eko504/` (`test_eko504_k02_*` to
  `test_eko504_k07_*`, `test_eko504_k02_r01_decision_racing_archive_or_reassignment.py`,
  `test_eko504_c44_a_job_left_on_the_deleted_record.py`, `test_eko504_a01_*` and QA's
  `test_eko504_qa_k05_customer_owner_is_not_the_visit_owner.py`),
  `backend/tests/static/test_eko504_adr0003_c57_prompt_read_takes_the_decision_condition.py` and
  `frontend/tests/features/visits/` (`eko504-k01-*`, `eko504-k02-*`, `eko504-k04-*`,
  `eko504-k05-*`, `eko504-a02-*`, `eko504-r02-*` and QA's `eko504-qa-*`), with
  `frontend/tests/eko142-k06-no-new-requests.test.tsx` amended with the human's approval to count
  the new shell read. QA's mutations are M-EKO-5-04-01..45 in the mutation register (no -15 was
  reported): every one is killed except -23, -34 and -36, each a single double-submit guard covered
  by the other, whose removal together (-28, -35) is killed; -08, -37, -39 and -44 survived the
  developers' tests first and are killed by QA's added tests. Verdicts: round 0 at `9889055`: QA
  PROOF HOLDS (at `ed8f1af`), Invariant Guardian PASS (G-01 Low: no two-record test of the leftover
  job on the deleted record; U-01), Reviewer STOP (R-01 Medium: the reschedule decision was not
  serialised with an archive or a reassignment of the customer; R-02 Low: visit screens stale after
  a prompt decision; U-01), Security Auditor PASS; fix round 1 on `9889055..475a5e8`: QA PROOF
  HOLDS (at `2062539`), Invariant Guardian, Reviewer and Security Auditor PASS with every finding
  resolved. At gate 2 the human decided Guardian U-01 (C-16: the new owner of a visit that moved
  with its customer is prompted) and Reviewer U-01 (C-17: a confirmation dialog before cancel for
  good), and accepted every developer assumption (backend A-01..A-03, frontend A-01, A-02,
  A-04..A-12), written under the criteria on #378 (scope re-locked, fingerprint
  `6a17fc28dfcce1444ca63e6f352d3560754ff8a6`); backend A-02 and frontend A-11 have no test yet and
  are owed by follow-up [#394](https://github.com/TanerCRB/Eko_CRM/issues/394); backend A-03 (the
  cancel decision takes no customer lock) is accepted without a test, as a decision not to change
  behaviour. Follow-up risks found during verification, not caused by this change:
  [#391](https://github.com/TanerCRB/Eko_CRM/issues/391) (a visit create racing an archive),
  [#392](https://github.com/TanerCRB/Eko_CRM/issues/392) (the VIS-10 edit of an ended
  Awaiting-decision visit racing an archive or a reassignment) and
  [#393](https://github.com/TanerCRB/Eko_CRM/issues/393) (no worker-side refusal of a create for an
  archived or reassigned-away customer); known flake [#389](https://github.com/TanerCRB/Eko_CRM/issues/389)
  (eko409-qa-r01, frontend). Not proven: anything against real Google (no real-account run was made
  for this task) or in a real browser against a real backend (reload, new tab and new login are
  simulated in jsdom); the reverse race order; a cancel decision racing a reassignment; the Polish
  wording (accepted on the human's reading). Mutation patches: the two QA patch-set
  comments on [PR #390](https://github.com/TanerCRB/Eko_CRM/pull/390) (round 0, Base `ed8f1af`; fix round 1,
  Base `2062539`).

- [x] **EKO-5-05** — Keep visits intact when Google access is lost, and resume after relinking (#379).
  *Done when:* tests prove: an expired or revoked grant and an unlink change no visit state and
  raise no prompt (kept proven from EKO-5-01..04); after the same Google account is linked again,
  an owner with confirmed events has the link used, and the pending changes run in order after a
  read of the calendar, a later Google change wins, and no visit gets a second event; an event
  really deleted in Google during the loss is reported as a deletion once the relink has read it
  (contrast), a failed read never is; a dated real-account record exists.
  **Out of scope (explicit):** relink to a different Google account and the owner's choice
  (EKO-5-09, proposed); the Ownership hold at link and polls (EKO-5-06 gate 1); reassignment
  (EKO-5-06); the "removals not carried out" display (P2 screen task).
  Req: VIS-8, PRH-3. After: EKO-5-04.
  **Done 2026-12-17:** merged in [PR #398](https://github.com/TanerCRB/Eko_CRM/pull/398) as
  `0afe753000c3ce11c41ef1dffe4799d06b3eaf42` by the human on 2026-12-17; verified at
  `f4d50164e7a08efd302a120cec3cce770b3a5801` (the PR head `409ea5e2008789269def9a8d2b68dde3e8579023`
  differs from it only by two cost-register rows). A link completed by an owner with a confirmed
  event record is stored `held_unused` and, in the completion's transaction, gets one
  `compare_link` job (revision `0018`, expand only, widens the job-kind CHECK; no column and no link
  state added). The worker's new `link-comparisons` thread (`LinkComparisons` in
  `backend/app/services/calendar_relink.py`) claims it, refreshes, lists the relinked calendar from
  a fixed floor through the existing `ends_after`, and counts a record found only under its stored
  identifier with that visit's marker. Some or all found: the poll's own work on that list
  (`read_listed`), then, in one transaction conditional on the token and state it read, `linked`,
  every job of the owner due (`Resumed.ALL`) and the owner's removals not carried out due at once.
  None found: the link stays held, nothing is read or sent. A failed refresh or list retries on the
  ADR-0006 *Retry* cadence, and a refused grant is lost access. At each worker start the loop
  queues one job for every held link with a token and no job. The SPA's held notice carries the
  human's C-10 wording. Gate 1: C-1, C-2 (Product Owner), C-3..C-13 A on #379; the ADR-0006
  addendum of 2026-12-16 with ADR-0006-C45, C46 and A-25, ADR-0006-C31 and C35 restated. The
  criteria are held by `backend/tests/runtime/eko505/` (the K-01..K-06 files,
  `test_eko505_c35_revision_0018.py`, `test_eko505_k04_instants_and_late_races.py`,
  `test_eko505_c16_held_links_queued_at_worker_start.py` and QA's `test_eko505_qa_*`), the declared
  C-12 amendment of `test_eko502_k04_relink_with_confirmed_event_keeps_jobs_suspended` ("no
  request at all" reads "no write; the comparison's refresh and one list only"), and
  `frontend/tests/features/calendar/held-notice.test.tsx` (the whole C-10 body). QA's mutations are
  M-EKO-5-05-01..36 in the mutation register: every one is killed except -04c and -20a/-20b, each a
  redundant guard (-04c: the comparison's own application of a listed Google change, behind the
  replayed update's read-before-write; -20a/-20b: the two "no job yet" filters of the start-up
  queueing, each covering the other, -20c with both removed killed); -03, -04, -08a and -13
  survived the developers' tests first and are killed by QA's added tests or a corrected test.
  Verdicts: round 0 at `561ef26`: QA PROOF HOLDS (at `9fc38d1`; undecidable K-01, K-07), Invariant
  Guardian PASS (undecidable K-01, K-07), Reviewer STOP (R-01 Medium: links already held without a
  job were never compared; R-02 Medium: instants taken from the start of the pass; U-01), Security
  Auditor PASS (undecidable K-07); fix round 1 at `f4d5016`: QA PROOF HOLDS (at `ccea668`),
  Invariant Guardian PASS (undecidable K-07) and Reviewer PASS with both findings resolved. During
  verification the human decided U-01 (C-14: a relink of a working link by an owner with confirmed
  events is held for its comparison, and its outcome makes every job due), R-01 (C-15) and its
  reading (C-16: the queueing once per worker start, so a link left held by "none found" gets one
  more list per worker start), amending K-01 and K-05 on #379. CI: attempt 1 at the head failed in
  both runtime jobs on environment causes (a backup-scheduler leftover in the composition job; a
  Keycloak bootstrap "admin listener did not become reachable" cascade in the release-mode job;
  the eko50x tests green in both); the human chose a rerun, and attempt 2 passed every required
  check at the head. Recorded exceptions: none. Follow-ups:
  [#396](https://github.com/TanerCRB/Eko_CRM/issues/396) (EKO-5-09, the relink to a different
  account and the owner's choice) and [#397](https://github.com/TanerCRB/Eko_CRM/issues/397) (the revocation job's retry measured from the start of the worker pass, the same pattern as R-02, outside this diff).
  **Not decided at the merge, for the human at this gate 3:** K-07 (judged by the human) has no
  record: there is nothing under `docs/evidence/EKO-5-05/` and PR #398 carries no decision line
  on it, so this entry's *Done when* clause "a dated real-account record exists" is not met and
  A-25 is unproven; the developer assumptions listed in PR #398 for the human (backend A-01..A-08,
  frontend A-01) have no recorded answer and are open, not accepted. Not proven: anything against
  real Google; the start-up queueing under several workers at once or against a relink committing
  inside its locking statement (M-EKO-5-05-20a); real thread interleavings beyond the passes the
  tests place; the worker start through `app/worker.py` in the composed container; the Polish
  wording beyond the exact string. Mutation patches: the two QA patch-set comments on PR #398
  ([round 0, Base `9fc38d1`](https://github.com/TanerCRB/Eko_CRM/pull/398#issuecomment-7787698001);
  [fix round 1, Base `ccea668`](https://github.com/TanerCRB/Eko_CRM/pull/398#issuecomment-7787698569)).
