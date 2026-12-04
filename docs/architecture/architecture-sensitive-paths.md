# Architecture-sensitive paths

The task command reads this file through `scripts/risk-check.sh` (`.claude/commands/task.md`,
"Fast lane: when the Architect is skipped", step 14 and gate 2). A task touching any path below
always goes through the Architect, and its risk classes decide whether the Security Auditor runs
and whether a surviving mutation may be let through. A path missing from this list is a path the
fast lane will wave through — when in doubt, add it.

Paths follow the layout fixed by ADR-0001, ADR-0002, ADR-0003 and ADR-0004; the personal-data
class follows ADR-0005 (*Where personal data is held*).
A row cites the decision that governs it: an unmarked citation names an Accepted decision; a row
that marks a decision "pending <id>" is rewritten by that decision's own task when it is accepted.

| Path (glob) | Risk classes | Governing decisions | Why it's sensitive |
|---|---|---|---|
| `backend/app/data/**` | schema, personal-data, auth | ADR-0002, ADR-0003, ADR-0005 | persistence of contacts and customer records; server-side sessions holding encrypted tokens |
| `backend/migrations/**` | schema, personal-data | ADR-0002, ADR-0005 | expand → deploy → contract; defines the tables and columns holding personal data, and a data migration processes it |
| `backend/alembic.ini` | schema, personal-data | ADR-0002, ADR-0005 | migration tool configuration, where revisions are found; `migrate`'s log form is set in code, and a logging section here would reconfigure it |
| `backend/app/auth/**` | auth, personal-data | ADR-0003, ADR-0005 | authentication, the browser session, the shared access dependency, permissions; the session, subject and display name |
| `backend/app/api/**` | auth, personal-data | ADR-0001, ADR-0003, ADR-0005 | every endpoint is an access decision over personal data |
| `backend/app/main.py` | auth, personal-data | ADR-0001, ADR-0003, ADR-0005 | wires the app-wide access dependency and the error handling of requests carrying personal data |
| `backend/app/domain/**` | personal-data | ADR-0001, ADR-0005 | the contact model and what it keeps out of logs |
| `backend/app/domain/ownership.py` | auth | ADR-0003 | the only place that builds a visibility, creation or reference scope (`OwnedBy`, `AllRecords`; ADR-0003-C36): since EKO-3-03, `reference_scope` decides which caller gets the stored customer's identifier in the duplicate-NIP refusal (ADR-0003-C38), so a widened scope discloses another rep's customer to a rep (EKO-3-03); since EKO-3-06, `operator_creation_scope` builds an `OwnedBy` from an operator-named subject, reached only from `backend/app/seed.py` (ADR-0003-C39); since EKO-4-01, `visit_creation_scope` builds the own-records scope under which a visit create looks up the customer it names, for every caller, a caller holding `manager` included, and `not_permitted_scope` decides which caller is told 403 `not permitted` for a customer it can read but does not own (ADR-0003-C42), so a widened scope lets a `rep`+`manager` caller plan a visit for another rep's customer, and a widened `not_permitted_scope` tells a rep that another rep's customer exists (EKO-4-01); since EKO-4-02, `visit_change_scope` builds the own-records scope under which a visit change selects the visit it writes, for every caller, a caller holding `manager` included, and requires `rep` (ADR-0003-C44), so a widened scope lets a `manager` caller, or a rep, move or cancel another owner's visit, and a `not_permitted_scope` widened for a change tells a rep that another rep's visit exists (EKO-4-02); since EKO-4-03, `visit_note_scope` builds the own-records scope under which a note create selects the visit it names, for every caller, a caller holding `manager` included, and requires `rep`, `note_scope` is the visibility scope applied to a note's customer's owner on every note read, list and customer-note create, and `note_authorship` (`AuthoredBy`) is the condition a note edit adds to that scope (ADR-0003-C45, C46), so a widened `visit_note_scope` lets a `manager` caller, or a rep, write on another owner's visit, a widened `note_scope` shows a rep another rep's notes and their authors' names (ADR-0005-C25), and a dropped or widened authorship lets a reader that did not write a note edit it (EKO-4-03); since EKO-4-04, `action_scope` is the visibility scope applied to an action's customer's owner on every action read, list, history read, status change and edit, never to `action.owner_subject`, `action_owner` makes a new action's owner the caller or, for a caller holding `manager`, the owner of the note's customer, `status_changer` adds the owner condition to a status change unless the caller holds `manager` and the target is Done or Cancelled, and `action_editor` requires the caller to be both the action's owner and its author (ADR-0003-C47, C48, C49), so a widened `action_scope` shows a rep another rep's actions and the names of their owners, authors and changers (ADR-0005-C26), a dropped owner condition lets a reader move an action it does not own, a widened manager exception lets a manager move a rep's action to To do or In progress, and a dropped owner or author condition lets a manager edit a rep's action (EKO-4-04); since EKO-4-05, `reminder_selection` builds `OwnedOrAuthored`, the owner-or-author selection that the reminders read joins by AND to `action_scope` in its one statement, never a visibility scope and never in its place (ADR-0003-C50), so a selection used instead of the scope shows a rep its own action on another rep's customer, and a dropped or widened selection puts every due action a manager may read into its reminders and their count (EKO-4-05) |
| `backend/app/services/**` | personal-data | ADR-0001, ADR-0005 | every read and write of contacts goes through here |
| `frontend/src/**` | personal-data | ADR-0001, ADR-0003, ADR-0005 | renders contacts; holds no token (ADR-0003: HttpOnly session cookie, one origin) |
| `backend/app/core/settings.py` | secrets | ADR-0001, ADR-0004 | the one place configuration and secrets are read |
| `backend/app/core/logs.py` | personal-data, secrets | ADR-0005, ADR-0004 | the one line form of `backend`, `migrate` and `worker`: decides that an exception or warning is written as type and location only, never its message, arguments or values |
| `backend/app/core/**` | secrets | ADR-0001, ADR-0004 | configuration code beside settings.py |
| `backend/app/integrations/**` | external, personal-data | ADR-0001, ADR-0005, ADR-0006 | adapters to external systems receive personal data |
| `backend/app/serve.py` | schema, secrets, personal-data | ADR-0001, ADR-0004, ADR-0005 | the backend entry point: reads the settings before uvicorn and refuses a schema revision other than its code's head or a recorded descendant; installs the log form and keeps uvicorn's access log off |
| `backend/app/worker.py` | schema, external, personal-data, secrets | ADR-0001, ADR-0004, ADR-0005, ADR-0006 | the worker's entry point: refuses an older schema and never migrates, drives the Google sync jobs carrying customer data, reads the Google secrets through settings |
| `backend/app/seed.py` | schema, personal-data, auth, secrets | ADR-0003, ADR-0004, ADR-0005 | the operator seed: decides every seeded customer's owner through the operator creation scope (ADR-0003-C39), refuses a non-head schema and never migrates (ADR-0004-C37), reads the synthetic-only declaration and the database secret through settings (ADR-0005-C22), writes customer data and its report (ADR-0005-C23) |
| `backend/app/seed_dataset.py` | personal-data | ADR-0005 | the one file built to look like customer data: synthetic only, generated from committed stems, NIPs and phones built at run time (ADR-0005-C23) |
| `backup/**` | personal-data, secrets, external | ADR-0004, ADR-0005 | the backup service: reads both databases in full, holds the destination write credential and the encryption public key, encrypts and ships every set, and documents the failure line IT monitoring reads; a change here can leave a dump unencrypted or at rest, leak a secret into a log, or weaken the write-only use of the destination |
| `backend/pyproject.toml` | dependencies | ADR-0001 | backend package manifest |
| `backend/*.lock` | dependencies | ADR-0001 | backend lock file (`uv.lock`) |
| `frontend/package.json` | dependencies | ADR-0001 | frontend package manifest |
| `frontend/pnpm-lock.yaml` | dependencies | ADR-0001 | frontend lock file |
| `frontend/vite.config.*` | secrets | ADR-0001 | `VITE_*` values end up in the public bundle |
| `frontend/env-allowlist.json` | secrets | ADR-0001, ADR-0004 | the `import.meta.env` names the bundle may read (checklist rule 4); a name added here is public by construction |
| `**/.env*` | secrets | ADR-0004 | environment configuration |
| `.env*` | secrets | ADR-0004 | environment files at the repository root (`**/.env*` needs a slash) |
| `.gitignore` | secrets | ADR-0004 | keeps `.env*` files out of the repository; a dropped line lets a secret be committed |
| `**/.gitignore` | secrets | ADR-0004 | a nested `.gitignore` can re-include a `.env*` file below it |
| `**/Dockerfile*` | dependencies | ADR-0001, ADR-0004 | container images |
| `Dockerfile*` | dependencies | ADR-0001, ADR-0004 | container images at the repository root (`**/Dockerfile*` needs a slash) |
| `*compose*.y*ml` | dependencies, schema, auth, secrets, personal-data | ADR-0002, ADR-0003, ADR-0004, ADR-0005 | container composition; holds the PostgreSQL init content (roles, limits, privileges, the ICU application database), the services' required secrets and PostgreSQL's log settings; a `logging` key would override the host runtime's log deletion |
| `.dockerignore` | secrets | ADR-0001, ADR-0004 | what enters the image build context at the root (`**/.dockerignore` needs a slash) |
| `**/.dockerignore` | secrets | ADR-0001, ADR-0004 | what enters the image build context; a dropped `.env` line bakes secrets into an image |
| `Caddyfile*` | auth, secrets, personal-data | ADR-0004, ADR-0005 | entry-point routing at the repository root (`**/Caddyfile*` needs a slash): HTTPS, the public/admin split of Keycloak's pages, which paths the internet reaches |
| `**/Caddyfile*` | auth, secrets, personal-data | ADR-0004, ADR-0005 | entry-point and static-file-server configuration: a dropped refusal rule exposes Keycloak's admin console or account console to the internet; a dropped log filter writes queries, headers or client addresses |
| `frontend/index.html` | dependencies, personal-data | ADR-0001, ADR-0003, ADR-0005 | a script tag here runs in the SPA beside personal data and same-origin requests carrying the session cookie |
| `frontend/public/**` | dependencies, personal-data | ADR-0001, ADR-0003, ADR-0005 | static files served unbundled from the SPA's origin, the origin the session cookie belongs to |
| `identity/**` | auth, secrets | ADR-0003, ADR-0004 | realm export: roles, registration off, token lifespans, client and scope settings, SMTP settings |
| `.npmrc` | dependencies, secrets | ADR-0001 | registry, ignore-scripts, auth tokens at the repository root (`**/.npmrc` needs a slash) |
| `**/.npmrc` | dependencies, secrets | ADR-0001 | registry, ignore-scripts, auth tokens |
| `frontend/pnpm-workspace.yaml` | dependencies | ADR-0001 | onlyBuiltDependencies, overrides, catalogs |
| `**/.pnpmfile.cjs` | dependencies | ADR-0001 | pnpm install hooks run arbitrary code and rewrite manifests |
| `backend/uv.toml` | dependencies | ADR-0001 | package index URL and resolver settings |
| `uv.toml` | dependencies | ADR-0001 | uv also reads a uv.toml from parent directories |
| `**/ruff.toml` | pipeline | ADR-0001 | per-layer banned-api config (ADR-0001-C11); weakening it silently drops layer enforcement |
| `ruff.toml` | pipeline | ADR-0001 | ruff config at the repository root (`**/ruff.toml` needs a slash) |
| `.ruff.toml` | pipeline | ADR-0001 | ruff config at the repository root; takes precedence over `ruff.toml` in its directory |
| `**/.ruff.toml` | pipeline | ADR-0001 | ruff config; takes precedence over `ruff.toml` and `pyproject.toml` in its directory |
| `frontend/tsconfig*.json` | pipeline | ADR-0001 | `strict` (ADR-0001-C3) |
| `docs/operations/**` | personal-data | ADR-0005 | the documented log form the IT department's monitoring reads; the tests read its key-set table |
| `.github/workflows/**` | pipeline, secrets, dependencies | ADR-0004 | who runs what, with which secrets; the release workflow alone holds `packages: write`, pushes the images by digest and publishes the release composition (ADR-0004-C29..C31), and any workflow on any pushed ref can request that permission |
| `backend/tests/support/release_composition.py` | pipeline, dependencies, secrets | ADR-0004 | renders the release composition the shared environments run: a tag-only reference, a kept `build:` or a substituted environment value ships in the release (ADR-0004-C29, C9) |
| `backend/tests/support/openapi_compat.py` | pipeline | ADR-0004 | the API-compatibility step: a pull request runs its own copy, so a weakened comparison or document source passes that pull request (DoD 7 narrowing of EKO-1-15) |
| `backend/tests/support/frontend_contract.py` | pipeline | ADR-0001 | the check of the frontend's API types against the OpenAPI document (ADR-0001 Constraint 3, checklist rule 12; EKO-1-35): a pull request runs its own copy, so a weakened comparison, reader or document source passes that pull request |
| `backend/tests/support/ownership_checks.py` | auth | ADR-0003 | the ADR-0003-C35 check, restated by the addendum of 2026-11-22, and its closed system-read list (`SYSTEM_READS`): a pull request runs its own copy, so an entry added to the list or a weakened scope rule passes that pull request (EKO-3-08); since EKO-4-01 `OWNED_TABLES` and `OWNED_MODELS` also hold `visit` and `VisitRow` (ADR-0003-C42), so a pull request dropping them there exempts the visit table from the scope rule; since EKO-4-03 they also hold `note` and `NoteRow` (ADR-0003-C45), and `FIELD_NAMED_TABLES` exempts the bare quoted name `note`, which also names the customer contact's field, so a pull request widening that exemption hides more references, and a `table("note", …)`-style construct already goes unseen (Invariant Guardian S-01, follow-up #303); since EKO-4-04 they also hold `action`, `action_status_change`, `ActionRow` and `ActionStatusChangeRow` (ADR-0003-C47), so a pull request dropping them there exempts the action and status-history tables from the scope rule, while `FIELD_NAMED_TABLES` stays exactly `{"note"}`, pinned by `backend/tests/static/test_eko404_adr0003_c47_action_is_an_owned_table.py` |
| `backend/tests/support/retention_checks.py` | personal-data | ADR-0005 | the ADR-0005-C21 reference-set check (every `*_subject` column is in `REFERENCE_SET`, addendum of 2026-11-22): a pull request runs its own copy, so a weakened check lets a referring column escape the retention's reference set and an author's display name be deleted while still referred to (EKO-3-08); since EKO-4-01 the set is `customer.owner_subject` and `visit.owner_subject` (the ADR-0005 addendum of 2026-11-26; `REFERENCE_SET` in `backend/app/data/staff.py`, the set this check compares against), so a check weakened here lets a visit owner's copy be deleted while a visit still refers to it; since EKO-4-03 the set also holds `note.author_subject` (the ADR-0005 addendum of 2026-11-30), so a check weakened here lets a note author's display name be deleted while its notes still show it; since EKO-4-04 the set also holds `action.owner_subject`, `action.author_subject` and `action_status_change.changer_subject` (the ADR-0005 addendum of 2026-12-01), so a check weakened here lets an action owner's, author's or changer's display name be deleted while its actions still show it |
| `backend/tests/support/releases.py` | pipeline | ADR-0004 | release admission and the previous-release selection: tag form, order, account, reachability from `main` and "cannot tell" decide what is published and what the compatibility and C13 checks compare against |
| `backend/tests/support/release_backend.py` | pipeline | ADR-0004 | obtains the previous release's OpenAPI document from its own backend started by digest; a document taken from elsewhere, or a failure read as "no release", empties the compatibility check |
| `backend/tests/support/release_workflow.py` | pipeline | ADR-0004 | the static checks of the release path and of `ci.yml` (C30, C31, K-07's listed differences); a widened allowance lets a registry write or a changed check through |
| `backend/tests/runtime/conftest.py` | pipeline | ADR-0004 | the runtime harness decides which images a release run's checks run on (`checked_images_override`, ADR-0004-C31); a kept `build:` or a missing `image:` tests an image that is never published (EKO-1-19 G-8) |
| `backend/tests/support/workflow_checks.py` | pipeline | ADR-0004 | the static checks of `ci.yml`; `RECORD_JOBS` is the closed list of jobs that may hold `packages: read` for the release record, so a widened list grants it to another job (EKO-1-19 G-8) |
| `.githooks/**` | pipeline | — | the pre-push guard on `main` |
| `scripts/**` | pipeline | — | the process checks the task command and CI rely on |
| `docs/architecture/layer-dependencies.md` | pipeline | ADR-0001, ADR-0003, ADR-0006 | the layer table the CI layer check and the ruff bans read (ADR-0001-C9, C11); an emptied row drops a ban |
| `agents/**` | model | — | role definitions: prompts that drive the agents |
| `.claude/**` | model | — | commands and permission settings of the agent environment |

**One glob per row**, in backticks (the class table below is deliberately without backticks — `risk-check.sh` reads every row whose first cell is in backticks as a path); `*` and `**` both match across directories. **Classes** are a
closed list, comma-separated:

| Class | Covers | The Security Auditor runs | A `SURVIVED` mutation may be excepted |
|---|---|---|---|
| schema | migrations, the data schema | yes | no — it is fixed |
| auth | authentication, authorization, isolation context, permission catalog | yes | yes |
| money | prices, invoices, payments, refunds | no | no — it is fixed |
| personal-data | files that read, store or send personal data | yes | yes |
| pipeline | CI/CD configuration, the runner | yes | yes |
| dependencies | package manifests, lock files, container images | yes | yes |
| secrets | configuration, environment variables, anything that looks like a secret | yes | yes |
| external | the adapter layer to external systems | yes | yes |
| model | code that calls a language model or defines its tools, prompt templates | yes | yes |

A class the script doesn't know fails the check (exit 2) instead of being ignored. If you add a
class, add it to `CLASSES` (and, where it applies, `AUDITOR_CLASSES` or `NO_EXCEPTION_CLASSES`) in
`scripts/risk-check.sh`, and a self-test case for it.
