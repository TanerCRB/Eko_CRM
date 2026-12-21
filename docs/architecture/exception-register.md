# Exception register

Holds every **recorded exception** that outlived the pull request it was accepted in:
a finding the human let through gate 2 on purpose, with an owner and a date after which it
blocks again (`TEAM-CONTRACT.md`, §3a). Without this file, an exception lives
only in a merged PR description, and nobody reads that again once the date passes.

Rules:

- **One exception per line, in the §3a format** — `scripts/exception-check.sh` reads this file,
  and a line in any other shape counts as no exception at all.
- An entry arrives through the gate-3 documentation PR, like every other register entry. It leaves
  through the gate-3 documentation PR of the task that fixed the finding. A renewal — a new date
  and a new reason — is the human's own edit, in a PR they merge.
- An agent never changes a date here. An expired entry is reported, not repaired.

Check:

```bash
bash scripts/exception-check.sh docs/architecture/exception-register.md
```

## Exceptions

The seven EKO-1-01/EC-K-01..07 entries (accepted at gate 2 of EKO-1-01 in [PR #30](https://github.com/TanerCRB/Eko_CRM/pull/30)) were removed at gate 3 of EKO-1-37 (#226): their document check is tracked as `tests/doc-checks/EKO-1-01.sh` ([PR #231](https://github.com/TanerCRB/Eko_CRM/pull/231)).

Accepted at gate 2 of EKO-1-03 in [PR #39](https://github.com/TanerCRB/Eko_CRM/pull/39); fixes are
entry conditions of EKO-1-08 (#36) and, for R-22, EKO-1-12 (#53):

- Exception EKO-1-03/F-01 — owner: @TanerCRB — reason: port 80 also serves the ACME challenge path, a consequence of the accepted ACME auto-renewal (C-6), accepted 2026-10-24 — blocks again: 2027-03-31
- Exception EKO-1-03/B-02 — owner: @TanerCRB — reason: a break-glass holder with Docker or PostgreSQL superuser rights can clear master-realm and application-realm events stored only on the server, accepted 2026-10-24; ADR-0005 (EKO-1-04, #17) closes it for events already shipped once EKO-1-09 (#41) ships them, and the residual case stays open: such a holder can suppress or alter events before they are shipped, checked by the reviewer against each announced break-glass use — blocks again: 2027-03-31
- Exception EKO-1-03/B-05 — owner: @TanerCRB — reason: a server-root attacker can write backup sets that pass the monthly verification because the application dump is checked only against itself; a check against a fact from outside the server is an entry condition of EKO-1-08 (#36) — blocks again: 2027-03-31
- Exception EKO-1-03/B-10 — owner: @TanerCRB — reason: a restore leaves the backup private key, destination read access and the decrypted set on the restored server; their removal at step 14, checked in C25, is an entry condition of EKO-1-08 (#36) — blocks again: 2027-03-31
- Exception EKO-1-03/R-16 — owner: @TanerCRB — reason: a restore onto empty volumes has no certificate for the public names while the company-only public listener blocks ACME; settled before the first tested restore in EKO-1-08 (#36) — blocks again: 2027-03-31
- Exception EKO-1-03/R-17 — owner: @TanerCRB — reason: a repeat restore test beside live production writes into production's backup destination; a test-restore rule is an entry condition of EKO-1-08 (#36) — blocks again: 2027-03-31
- Exception EKO-1-03/R-18 — owner: @TanerCRB — reason: restore step 2 forces the release that was rolled back after the backup; corrected in EKO-1-08 (#36) — blocks again: 2027-03-31
- Exception EKO-1-03/R-19 — owner: @TanerCRB — reason: an entered but not yet performed approval fails the monthly record comparison; corrected in EKO-1-08 (#36) — blocks again: 2027-03-31
- Exception EKO-1-03/R-20 — owner: @TanerCRB — reason: restore step 10 names the console, which only regenerates the client secret, instead of the admin REST API; corrected in EKO-1-08 (#36) — blocks again: 2027-03-31
- Exception EKO-1-03/R-21 — owner: @TanerCRB — reason: restore step 9 says "the previous value" where two rotations since the backup need the value in effect at the backup's time; corrected in EKO-1-08 (#36) — blocks again: 2027-03-31

Accepted at gate 2 of EKO-1-04 in [PR #44](https://github.com/TanerCRB/Eko_CRM/pull/44); fixed by
an ADR-0005 addendum tracked in #43:

- Exception EKO-1-04/R-17 — owner: @TanerCRB — reason: an erasure withdrawn while its run is in flight is carried out and its entry marked completed with no report to the human; fixed by an ADR-0005 addendum tracked in #43 — blocks again: 2027-03-31
- Exception EKO-1-04/R-18 — owner: @TanerCRB — reason: a report carrying only the identifier and the entry reference cannot name its condition, the set that holds the customer or when that set expires, and naming the customer needs a decrypted set on an unlisted occasion; fixed in #43 — blocks again: 2027-03-31
- Exception EKO-1-04/R-19 — owner: @TanerCRB — reason: the D-12 condition rests on whether a restore's host became the server, a fact ADR-0004's restore record does not hold; fixed in #43 — blocks again: 2027-03-31
- Exception EKO-1-04/B-09 — owner: @TanerCRB — reason: the live-database check guarding a failed or cancelled mark is not required to come after the erasure can no longer commit; fixed in #43 — blocks again: 2027-03-31
- Exception EKO-1-04/F-01 — owner: @TanerCRB — reason: row ADR-0005-C19 does not carry D-10's condition on a cancelled mark, which C15 carries; fixed in #43 — blocks again: 2027-03-31
- Exception EKO-1-04/F-02 — owner: @TanerCRB — reason: the channel that carries a report to the human and any copy the human keeps are not listed holders bound by the deletion rule (security auditor U-07); fixed in #43 — blocks again: 2027-03-31

Accepted at gate 2 of EKO-1-05 in [PR #49](https://github.com/TanerCRB/Eko_CRM/pull/49); fixed by
an ADR-0006 addendum tracked in #46:


Accepted at gate 2 of EKO-1-06 in [PR #57](https://github.com/TanerCRB/Eko_CRM/pull/57); B-01 was fixed by EKO-1-15 (#56) and left this register at its gate 3, when the `v0.1.1` release composition named `proxy` (on a digest-pinned `caddy` base), `keycloak` and `postgres` by digest; R23 and R18 record surviving mutations whose mechanism stays covered as the PR describes:

- Exception EKO-1-06/R23 — owner: @TanerCRB — reason: the proxy's OpenAPI refusal on the app site is a deliberate second layer (A-08) over backend serving its docs outside /api/, so removing it alone fails no test — blocks again: 2027-03-31
- Exception EKO-1-06/R18 — owner: @TanerCRB — reason: the root-decoy mutation could not reach any image; the mechanism is covered by QA's decoy test (R18c) and the vacuous CI step was removed — blocks again: 2027-03-31

Accepted at gate 2 of EKO-1-10 in [PR #65](https://github.com/TanerCRB/Eko_CRM/pull/65) (decided by the human on 2026-10-29 at the developer checkpoint, recorded on #51); both cover `scripts/weakening-check.sh` findings on test data inside EKO-1-10's own test files, which the check sees only in that task's change set:

- Exception EKO-1-10/weakening-1 — owner: @TanerCRB — reason: the seven noqa strings are test data of the rule-19 suppression check and suppress nothing — blocks again: 2027-03-31
- Exception EKO-1-10/weakening-2 — owner: @TanerCRB — reason: the type ignore makes the rule-9 fixture's bare dict return possible, which is the violation under test — blocks again: 2027-03-31

Accepted at gate 2 of EKO-1-14 in [PR #77](https://github.com/TanerCRB/Eko_CRM/pull/77) (decided by the human on 2026-10-31 and 2026-11-02, recorded on #55):

- Exception EKO-1-14/weakening-1 — owner: @TanerCRB — reason: `# noqa: S108` on a path QA plants inside the run container as the at-rest scan's contrast (`test_adr0004_backup_no_dump_at_rest.py`), not a temporary file of the test — blocks again: 2027-05-02
- Exception EKO-1-14/weakening-2 — owner: @TanerCRB — reason: `# noqa: S108` on the run-directory pattern the cleanup tests look for inside the backup container (`backup_lab.py`), never opened by the test — blocks again: 2027-05-02
- Exception EKO-1-14/weakening-3 — owner: @TanerCRB — reason: `# noqa: S608` on test SQL whose table name is a hex value the test generates (`test_adr0004_c15_backup_set_contents.py`) — blocks again: 2027-05-02
- Exception EKO-1-14/M12 — owner: @TanerCRB — reason: a backup point read milliseconds after the snapshot export cannot be told apart by any test without a hold point inside the shipped image, which the addendum forbids; the code reads the export statement's own time — blocks again: 2027-05-02

Accepted at gate 2 of EKO-1-13 in [PR #81](https://github.com/TanerCRB/Eko_CRM/pull/81) (decided by the human on 2026-11-02 and 2026-11-04, recorded on #54):

- Exception EKO-1-13/weakening-1 — owner: @TanerCRB — reason: `# type: ignore[method-assign]` on the `build_middleware_stack` override that places the request layer outside ServerErrorMiddleware, as the accepted ADR-0005 addendum requires (`backend/app/main.py`) — blocks again: 2027-05-04
- Exception EKO-1-13/weakening-2 — owner: @TanerCRB — reason: `# type: ignore[method-assign]` on a planted `Database.from_settings` failure in test support (`backend/tests/support/fixture_app.py`) — blocks again: 2027-05-04
- Exception EKO-1-13/weakening-3 — owner: @TanerCRB — reason: `# noqa: S608` on a test statement built from a synthetic marker identifier (`backend/tests/runtime/test_adr0005_c3_postgres_error_log.py`) — blocks again: 2027-05-04
- Exception EKO-1-13/weakening-4 — owner: @TanerCRB — reason: `# noqa: S102` on test-only `exec` of a constant probe compiled under an `app/` file name, the only kill of M61/M62 (`backend/tests/unit/test_adr0005_qa_warning_location.py`) — blocks again: 2027-05-04

Accepted at gate 2 of EKO-1-15 in [PR #85](https://github.com/TanerCRB/Eko_CRM/pull/85) (decided by the human on 2026-11-05, recorded on #56); security-1 is tracked in #84. EKO-1-15/security-2 (Security Auditor B-02) is not entered: EKO-1-18 (#83) closed it before the first release tag, in PR #88, raised to proven at gate 3 in PR #93:

- Exception EKO-1-15/weakening-1 — owner: @TanerCRB — reason: read_only_token narrowed so that ci.yml's backend and runtime jobs that read the release record may hold packages: read (C-3, C-8), guarded by three contrast cases. — blocks again: 2027-11-05
- Exception EKO-1-15/weakening-2 — owner: @TanerCRB — reason: EKO-1-10 test test_eko110_k06_no_previous_release_says_compared_nothing amended to run the step's arguments against an empty record double, with a subprocess contrast requiring exit 2 without the token (C-9). — blocks again: 2027-11-05
- Exception EKO-1-15/weakening-3 — owner: @TanerCRB — reason: pytest.skip in test_eko115_k06_c13_previous_release.py:37 while no release is reachable from main (K-06(1)); CannotTell fails, never skips. — blocks again: 2027-11-05
- Exception EKO-1-15/security-1 — owner: @TanerCRB — reason: a push-triggered workflow with packages: write can plant or overwrite a release-record entry whose revision annotation the reachability guard accepts; CI readers are narrowed to run only its backend digest under the head's compose, but that image still decides the compat-check and C13 outcomes and a planted higher version blocks admission of every real release (B-01, B-03; provenance in #84, blocks earlier if EKO-1-08 starts reading the record). — blocks again: 2027-02-05

Accepted at gate 2 of EKO-1-19 in [PR #96](https://github.com/TanerCRB/Eko_CRM/pull/96) (decided by the human on 2026-11-07, recorded on #95); follow-up #98:

- Exception EKO-1-19/M17 — owner: @TanerCRB — reason: a branch on the resolved image name passes both modes, so the literal-name mode-branch grep cannot see it; left to review, follow-up #98 — blocks again: 2027-05-07
- Exception EKO-1-19/M21 — owner: @TanerCRB — reason: weakening-check sees patterns, not a looser assertion; K-05 (b) is judged by evaluator review, which found none in this diff — blocks again: 2027-05-07

Accepted at gate 2 of EKO-1-20 in [PR #113](https://github.com/TanerCRB/Eko_CRM/pull/113) (decided by the human on 2026-11-09, recorded on #76); follow-up #110:

- Exception EKO-1-20/M3 — owner: @TanerCRB — reason: the surviving mutation removes a redundant mechanism, because psql under ON_ERROR_STOP already ends the control session on the 55P03 error — blocks again: 2027-05-09
- Exception EKO-1-20/weakening-1 — owner: @TanerCRB — reason: the EKO-1-15 K-07 and EKO-1-19 K-03 existing-CI-job checks no longer report a changed integer job-level timeout-minutes or the one comment line directly above it, so the runtime jobs could be raised to 75 minutes (CI run 42591459348); removing or adding the key, a non-integer value and every other job change stay red (mutations EKO-1-20/M13–M18); the live-base defect itself is #110 — blocks again: 2027-05-09

Accepted at gate 2 of EKO-1-22 in [PR #132](https://github.com/TanerCRB/Eko_CRM/pull/132) (decided by the human on 2026-11-10, recorded on #48); follow-up #131:

- Exception EKO-1-22/M-05-narrow — owner: @TanerCRB — reason: the surviving mutation removes guards whose job the retained Accepted-comparison already does (duplicate-file and Status-less citations both fail there; QA proved it by hand at `27fe842`), and planting the missing contrasts would open a third fix round against the two-round limit — blocks again: 2027-01-15

Accepted at gate 2 of EKO-1-23 in [PR #129](https://github.com/TanerCRB/Eko_CRM/pull/129) (decided by the human on 2026-11-10, recorded on #110):

- Exception EKO-1-23/weakening-1 — owner: @TanerCRB — reason: the five findings in backend/tests/static/test_eko120_ci_timeout_retune.py (:38, :52, :113, :220, :228) keep the same assertions and only move their input from the live worktree to EKO-1-20's own PR #113 base/head pair, which is the change this Story makes; renewed 2026-12-11: the tests behind it are unchanged since 2026-11-10 and the mutation is still equivalent; no follow-up has hardened them — blocks again: 2027-03-10
- Exception EKO-1-23/M20c — owner: @TanerCRB — reason: the surviving mutation removes the is_eko_1_06_change_set() guard of test_k07_register_check_fails_on_any_other_edit, an equivalent mutation because without the guard the test still asserts that every register variant is flagged and every variant is; hardening that permanently vacuous test is out of scope by gate 1; renewed 2026-12-11: the tests behind it are unchanged since 2026-11-10 and the mutation is still equivalent; no follow-up has hardened them — blocks again: 2027-03-10

Accepted at gate 2 of EKO-1-24 in [PR #125](https://github.com/TanerCRB/Eko_CRM/pull/125) (decided by the human on 2026-11-10, recorded on #71); follow-ups #127, #128:

- Exception EKO-1-24/M5 — owner: @TanerCRB — reason: the widened-gate mutant is equivalent on every surface K-01..K-04 pin and differs only in the dual-failure corner the Story declares out of scope — blocks again: 2027-05-10
- Exception EKO-1-24/B-01 — owner: @TanerCRB — reason: no charset rule binds revision identifiers reaching the pre-existing plain-text refusal sink; the same actor can already ship arbitrary migration code — blocks again: 2027-02-10

Accepted at gate 2 of EKO-1-25 in [PR #139](https://github.com/TanerCRB/Eko_CRM/pull/139) (decided by the human on 2026-11-11, recorded on #133); follow-ups #137, #138, #140–#144:

- Exception EKO-1-25/weakening-1 — owner: @TanerCRB — reason: the two skip-added findings in backend/tests/static/test_eko125_k04_runtime_collection_unchanged.py (:272, :301) are the text of K-04's skip plants, written only into throwaway repositories so the check is shown to turn red on an added skip marker; no test in the suite is skipped, and removing them would remove K-04's skip mutations; renewed 2026-12-11: the condition is unchanged: the two skip plants in backend/tests/static/test_eko125_k04_runtime_collection_unchanged.py are unchanged since 2026-11-11 and still write only into throwaway repositories — blocks again: 2027-03-10
- Exception EKO-1-25/boundary-1 — owner: @TanerCRB — reason: developer-infrastructure edited .github/workflows/ci.yml (the two runtime jobs' timeout-minutes and the one comment line above each) outside its closed write set, approved by the human on Issue #133 on 2026-11-11 (precedent EKO-1-20, G-4 A); the role gap is follow-up #137; renewed 2026-12-11: the condition is unchanged: the edit is history and the role gap, follow-up #137, is still open — blocks again: 2027-03-10
- Exception EKO-1-25/B-01 — owner: @TanerCRB — reason: a hung runtime job now holds a runner up to 6 h — up to 720 Actions minutes across both jobs — against the private repository's monthly allowance, which is not known (Auditor B-01, option A accepted at gate 2); at `timeout-minutes: 360` (C-5, GitHub's job maximum) removing the key falls back to the same 360, so the EKO-1-20/weakening-1 mask no longer separates any behaviour — that entry is flagged for the human's revisit; renewed 2026-12-11: the condition is unchanged: both runtime jobs in .github/workflows/ci.yml still carry timeout-minutes: 360 and the monthly allowance is still not known — blocks again: 2027-03-10

Accepted at gate 2 of EKO-1-27 in [PR #154](https://github.com/TanerCRB/Eko_CRM/pull/154) (decided by the human on 2026-11-13, recorded on #138); follow-ups #137, #152, #153:

- Exception EKO-1-27/boundary-1 — owner: @TanerCRB — reason: developer-infrastructure edited .github/workflows/release.yml (the runtime job's timeout-minutes and the one provenance comment line above it) outside its closed write set, authorized by the human at gate 1 of Issue #138 on 2026-11-12 (C-4; precedent EKO-1-25/boundary-1); the role gap is follow-up #137; renewed 2026-12-11: the condition is unchanged: the edit is history and the role gap, follow-up #137, is still open — blocks again: 2027-03-10

Accepted at gate 2 of EKO-1-26 in [PR #157](https://github.com/TanerCRB/Eko_CRM/pull/157) (decided by the human on 2026-11-12 and 2026-11-13, recorded on #118); follow-ups #137, #140–#144 (closed by their own tasks), the refusal-path assertion gap #172 (Reviewer/Guardian R-01):

- Exception EKO-1-26/weakening-1 — owner: @TanerCRB — reason: the weakening findings are #135's transitional keycloak prebuild subsystem removed wholesale under the route-A resolution the human accepted at gate 1 of #118 and confirmed by name on 2026-11-12 ("A"): the carrier test_eko112_k04_keycloak_prebuild_ci_step.py (201 lines, 30 IDs) existed only to pin a step route A forbids, the :117 comparison rewrite dropped the prebuild tolerance and is strictly stronger, the :228 ordering assertion died with its mechanism — the successor rule (any build in the release-mode job, at any position, is red) is plant-killed; renewed 2026-12-11: the condition is unchanged: the removed subsystem stays removed under route A and the successor rule is still plant-killed — blocks again: 2027-03-10
- Exception EKO-1-26/boundary-1 — owner: @TanerCRB — reason: developer-infrastructure edited .github/workflows/ci.yml and .github/workflows/release.yml (fifth-image build/save/identity/push steps) outside its closed write set, authorized by the human at gate 1 of Issue #118 on 2026-11-12 (the #137 workflow-write allowance named in the approved gate-1 flags; precedent EKO-1-25/boundary-1, EKO-1-27/boundary-1); the role gap is follow-up #137; renewed 2026-12-11: the condition is unchanged: the edit is history and the role gap, follow-up #137, is still open — blocks again: 2027-03-10

Accepted at gate 2 of EKO-1-12 in [PR #117](https://github.com/TanerCRB/Eko_CRM/pull/117) (decided by the human on 2026-11-09, recorded on #53); the boot-identity correction [PR #135](https://github.com/TanerCRB/Eko_CRM/pull/135) added no new exception and removed none; entry conditions: #118 (R-02) was met and its entry removed at gate 3 of EKO-1-26 (the gate-3 documentation PR on Issue #118); #119 (R-32) was met and its entry removed at gate 3 of EKO-1-28 ([PR #151](https://github.com/TanerCRB/Eko_CRM/pull/151)); #120 (Q3-1) was met and its entry removed at gate 3 of EKO-1-29 ([PR #159](https://github.com/TanerCRB/Eko_CRM/pull/159)):

- Exception EKO-1-12/qa2-7 — owner: @TanerCRB — reason: the async-mail race behind the pre-fix snapshot shape is host-time-dependent and did not reproduce on demand; the recorded red-before history (QA round 1, reviewer, dev) stands as the evidence for the bounded poll; renewed 2026-12-11: the condition is unchanged: the recorded red-before history still stands as the evidence for the bounded poll — blocks again: 2027-03-10
- Exception EKO-1-12/G-02 — owner: @TanerCRB — reason: Keycloak 26.8.1 emits neither RESET_PASSWORD nor any brute-force-disable event under the accepted configuration; the reachable-set encoding is sanctioned by the gate-3 ADR-0005 Retention amendment — blocks again: 2027-03-31
- Exception EKO-1-12/S-03 — owner: @TanerCRB — reason: a proxy kept running across a Keycloak recreation is not revoked — host-tier race accepted inside the operator trust tier of EKO-1-03/B-02 until EKO-1-08 — blocks again: 2027-01-31

Accepted at gate 2 of EKO-2-01 in [PR #176](https://github.com/TanerCRB/Eko_CRM/pull/176) (merged by the human on 2026-11-16, recorded on #21); B-03 is held until the per-address login limit of #170 lands; the five `weakening-N` lines are test-code suppressions under W-1 A (2026-11-12) with the owner and the date proposed in the PR description:

- Exception EKO-2-01/B-03 — owner: @TanerCRB — reason: one anonymous caller can fill the open login-transaction cap and block new logins until the per-address limit of #170 lands, which blocks go-live; renewed 2026-12-11: the condition is unchanged: the per-address login limit of #170 has not landed and still blocks go-live; the short date keeps it in view — blocks again: 2027-01-15
- Exception EKO-2-01/weakening-1 — owner: @TanerCRB — reason: two `# type: ignore[attr-defined]` on SQLAlchemy pool internals `pool.timeout()` and `pool.size()` in backend/tests/unit/test_eko201_settings_and_pool.py (:136, :137), the C16 assertion of the 0.5-second checkout bound, accepted under W-1 A on 2026-11-12 — blocks again: 2027-05-15
- Exception EKO-2-01/weakening-2 — owner: @TanerCRB — reason: one `# type: ignore[method-assign]` on the refresh holder's pause point in test support (backend/tests/support/eko201_fixture_app.py:123), accepted under W-1 A on 2026-11-12 — blocks again: 2027-05-15
- Exception EKO-2-01/weakening-3 — owner: @TanerCRB — reason: four `# type: ignore` on process and login helpers in the K-04/K-05 runtime carriers (backend/tests/runtime/eko201/processes.py:100; test_eko201_k05_holder_death.py:48, :55, :70), accepted under W-1 A on 2026-11-12 — blocks again: 2027-05-15
- Exception EKO-2-01/weakening-4 — owner: @TanerCRB — reason: one `# noqa: BLE001` on the checkout-timeout retry in test support (backend/tests/support/eko201_fixture_app.py:38), where any exception only means retry, accepted under W-1 A on 2026-11-12 — blocks again: 2027-05-15
- Exception EKO-2-01/weakening-5 — owner: @TanerCRB — reason: one `# noqa: T201` with `leftovers-allow` on the print that records K-04's required opposite case (backend/tests/runtime/eko201/test_eko201_k04_refresh_concurrency.py:151), accepted under W-1 A on 2026-11-12 — blocks again: 2027-05-15

Accepted at gate 2 of EKO-1-33 in [PR #190](https://github.com/TanerCRB/Eko_CRM/pull/190) (decided by the human on 2026-11-17, recorded on #186); K-06a is lifted when #188 fixes the pool-exhausted test:

- Exception EKO-1-33/M-11 — owner: @TanerCRB — reason: mutation M-11 (SHORT_LIFESPAN_SECONDS 6 → 5) survives because the suite only requires life at minting above the 2.0-s hold; the choice of 6 s rests on the analytic bound exp = floor(t_mint) + 6 > t_mint + 5 against the 5-s read timeouts, and a test that kills it needs a hold near those timeouts, the thin-margin flake risk Reviewer R-01 rejected; accepted by the human at gate 2, 2026-11-17; renewed 2026-12-11: the condition is unchanged: SHORT_LIFESPAN_SECONDS is still 6 in backend/tests/runtime/eko201/processes.py and the thin-margin flake risk of Reviewer R-01 still applies — blocks again: 2027-03-10

Renewed at gate 2 of EKO-1-40 in [PR #246](https://github.com/TanerCRB/Eko_CRM/pull/246) (decided by the human on 2026-11-24 under the gate-1 decision G-1 A, recorded on #228); it replaces the K-06a entry accepted at gate 2 of EKO-1-33 above, which blocked again on 2026-12-16:

- Exception EKO-1-33/K-06a — owner: @TanerCRB — reason: renewed at gate 2 of EKO-1-40 under G-1 A; the cause of the pool-exhausted test's 503 is confirmed (host checkout latency on the refresh holder's process, K-01) and no test-only change removes it within the guarded bounds, so the dependency is an accepted limit until an Architect decision on the pool timeout, the probe cadence or the pool size — blocks again: 2027-02-16

Accepted at gate 2 of EKO-3-01 in [PR #198](https://github.com/TanerCRB/Eko_CRM/pull/198) (the allowance decided by the human as H6-D A on 2026-11-18, the owner and the date given at gate 2 on 2026-11-19, recorded on #195); the allowance is the `criterion_values` entry in `backend/tests/static/fixtures/changeset_cases.yaml`, held exact and bound to `backend/tests/runtime/eko301/test_eko301_k03_phone_and_email.py` by `test_k07_criterion_value_allowance_is_exact_and_bound_to_its_file` in `backend/tests/static/test_k07_changeset.py` (mutations G1..G3 killed):

- Exception EKO-3-01/H6-D — owner: @TanerCRB — reason: the K-07 changeset guard allows the exact criterion value of K-03 in its one test file — blocks again: 2027-05-19

Accepted at gate 2 of EKO-1-34 in [PR #197](https://github.com/TanerCRB/Eko_CRM/pull/197) (weakening-1 decided by the human on 2026-11-18, recorded on #192); the boundary exception EKO-1-34/boundary-1 (the transient probe workflow `.github/workflows/eko134-probe.yml`, present only in branch commits `58ab4aa` through `5685e32`, and the throwaway branch `EKO-1-34-probe-r1`, now kept only as tag `EKO-1-34-probe-r2`) was authorized at gate 1 on 2026-11-17 (Q-2 A) and is recorded here as a note, as in the PR, because nothing of it remains in the tree:

- Exception EKO-1-34/weakening-1 — owner: @TanerCRB — reason: the K-02 reproducer module skips itself by a named engine fact only on Docker Desktop or a non-Linux host, where the composition bridges are not in the host namespace and the test cannot be red; on the runner the probe counts any skip as a problem — blocks again: 2027-02-18

Accepted at gate 2 of EKO-1-35 in [PR #211](https://github.com/TanerCRB/Eko_CRM/pull/211) (weakening-1 decided by the human as option A on 2026-11-20, recorded on #161).

- Exception EKO-1-35/weakening-1 — owner: @TanerCRB — reason: the six skip/xfail strings in test_eko135_k04_ci_unconditional.py (lines 85-86, 188-191) are the K-04 forbidden-token list and the mutation fixtures its contrast tests plant into copies of the check modules; none marks or skips a test — blocks again: 2027-05-20

Accepted at gate 2 of EKO-3-02 in [PR #218](https://github.com/TanerCRB/Eko_CRM/pull/218) (W2 decided by the human at step 10b on 2026-11-20, narrowed in fix round 1 after Invariant Guardian S-01 / Reviewer R-01; the owner and the date given at gate 2 on 2026-11-21, recorded on #208); the skip is the `step` fixture's `int(head) >= int(HEAD)` in `backend/tests/runtime/test_eko302_k06_expand_on_customer.py`, both bases tested by `backend/tests/unit/test_eko302_k06_step_both_bases.py`:

- Exception EKO-3-02/weakening-2 — owner: @TanerCRB — reason: the K-06 expand step test skips when the previous release's head is already 0005 or later, because then there is no 0004 base to step from; renewed 2026-12-21 (#409): the condition is unchanged — blocks again: 2027-06-30

Accepted at gate 2 of EKO-1-37 in [PR #231](https://github.com/TanerCRB/Eko_CRM/pull/231) (decided by the human on 2026-11-21, recorded on #226).

- Exception EKO-1-37/M-07 — owner: @TanerCRB — reason: fe_case survives at the label level because the fe-time row comparison of K-05-4f fails every register mutation it would catch; the sub-check still flips — blocks again: 2027-05-21
- Exception EKO-1-37/M-11 — owner: @TanerCRB — reason: the fatal exit of pinned() survives because the second-parent check and resolve() still end a depth-1 run with exit 2 — blocks again: 2027-05-21

Accepted at gate 2 of EKO-1-38 in [PR #229](https://github.com/TanerCRB/Eko_CRM/pull/229) (decided by the human on 2026-11-22, recorded on #188).

- Exception EKO-1-38/mutation-1 — owner: @TanerCRB — reason: mutation M-R01 (the late send anchored on the refresh start alone, the midpoint rule dropped) survives because the hold end is a guarded line at S + 1.5 and with the refresh lag at 0.2 s no lag separates the two rules with a usable margin; a regression shows as a named hold-margin red under load, attributable from the logged run record; the Reviewer judged it test timing, not a mechanism — blocks again: 2027-05-21
- Exception EKO-1-38/mutation-2 — owner: @TanerCRB — reason: mutation M-R03 (the round-1 send rule restored, holder on process b) survives because Reviewer R-03 was a margin, not a mechanism; the evidence is the measured minimum blocker-side margin rising from 0.047 s to 0.281 s — blocks again: 2027-05-21

Accepted at gate 2 of EKO-3-03 in [PR #256](https://github.com/TanerCRB/Eko_CRM/pull/256) (both weakening findings decided by the human on 2026-11-24 at the developer checkpoint, recorded on #252; the `blocks again` date confirmed at gate 2 on 2026-11-25).

- Exception EKO-3-03/weakening-1 — owner: @TanerCRB — reason: the K-04 commit gate's `# type: ignore[union-attr]` on the checked-out DBAPI connection's rollback in `backend/tests/runtime/eko303/conftest.py`, which fixes a hang in which the pool returned an unrolled-back connection; renewed 2026-12-21 (#409): the condition is unchanged — blocks again: 2027-06-30
- Exception EKO-3-03/weakening-2 — owner: @TanerCRB — reason: the K-05 previous-release test skips once the previous release's head is already 0007 or later (G-7 A, the both-bases pattern of EKO-3-02/weakening-2), and fails rather than skips on 0005 or 0006; renewed 2026-12-21 (#409): the condition is unchanged — blocks again: 2027-06-30

Accepted at gate 2 of EKO-3-06 in [PR #260](https://github.com/TanerCRB/Eko_CRM/pull/260) (Security Auditor B-01, decided by the human on 2026-11-25 and recorded on #258; the residual is stated in the ADR-0005 addendum of 2026-11-25).

- Exception EKO-3-06/B-01 — owner: @TanerCRB — reason: the synthetic-only declaration can also be supplied per run by a shell variable or -e, which Compose cannot prevent, so only the operator procedure in docs/operations/seed.md guards it (accepted by the human on 2026-11-25; the residual goes into the ADR-0005 addendum at gate 3); renewed 2026-12-21 (#409): the condition is unchanged — blocks again: 2027-06-30

Accepted at gate 2 of EKO-3-05 in [PR #261](https://github.com/TanerCRB/Eko_CRM/pull/261) (the weakening finding decided by the human on 2026-11-24, D-3 W-1 A, and its threshold moved to 0009 on 2026-11-26, D-8 Y-1 A, both recorded on #253; the `blocks again` date confirmed at gate 2 on 2026-11-26).

- Exception EKO-3-05/weakening-1 — owner: @TanerCRB — reason: the K-04 C38 previous-release test (test_eko305_k04_c38_previous_release_over_the_archived_state.py) skips once the previous release's head is already 0009 or later (D-3 W-1 A, threshold moved by D-8 Y-1 A, the both-bases pattern of EKO-3-02/weakening-2), and fails rather than skips below 0004 or on a missing or non-numeric head; renewed 2026-12-21 (#409): the condition is unchanged — blocks again: 2027-06-30

Accepted at gate 2 of EKO-3-12 in [PR #291](https://github.com/TanerCRB/Eko_CRM/pull/291) (both weakening findings on the EKO-3-09 K-06 carrier decided by the human on 2026-11-29 at the developer checkpoint, W-1 A and W-2 A, recorded on #277; weakening-2 kept in the conflict resolution with #286, Q-1 A). EKO-3-12 closes the EKO-3-09 INFO capture exception (S-1 B, #254), which was an amendment of that task's criteria and never an entry here.

- Exception EKO-3-12/weakening-1 — owner: @TanerCRB — reason: the EKO-3-09 K-06 carrier drops its assertion that no sqlalchemy.engine record below INFO was captured, because K-04 and Definition of done item 4 require that carrier to capture the engine at DEBUG (accepted by the human on 2026-11-29, W-1 A); renewed 2026-12-21 (#409): the condition is unchanged — blocks again: 2027-06-30
- Exception EKO-3-12/weakening-2 — owner: @TanerCRB — reason: the EKO-3-09 K-06 carrier's revision assertion names the shipped head constant instead of a fixed literal (G-3 A; accepted by the human on 2026-11-29, W-2 A, kept in the #286 conflict resolution Q-1 A), so a new revision that also bumps that constant no longer turns it red; renewed 2026-12-21 (#409): the condition is unchanged — blocks again: 2027-06-30

Accepted at gate 2 of EKO-4-08 in [PR #300](https://github.com/TanerCRB/Eko_CRM/pull/300):

- Exception EKO-4-08/M-EKO408-23 — owner: @TanerCRB — reason: removing `key={next.id}` on `NextVisit` is an equivalent mutation, because after the fix the next-visit card's subtree holds no per-visit state, so the key guards nothing observable and no test can kill it; accepted 2026-12-01 — blocks again: 2027-06-01

Accepted at gate 2 of EKO-3-13 in [PR #332](https://github.com/TanerCRB/Eko_CRM/pull/332) (decided by the human on 2026-12-06, recorded on #330); the mutation is M-EKO-3-13-11 of the capability register's mutation table, and F07 (M-EKO-3-13-28), not accepted as an exception, was killed by QA round 3:

- Exception EKO-3-13/M07a — owner: @TanerCRB — reason: equivalent mutation; dropping the `is not None` guard locks `WHERE customer.id IS NULL`, which matches no row because the primary key is never NULL, so answers and lock set are identical; accepted at gate 2 on 2026-12-06 following EKO-1-24/M5 — blocks again: 2027-03-06

Recorded for EKO-4-09 in [PR #350](https://github.com/TanerCRB/Eko_CRM/pull/350) (decided by the human on 2026-12-09, after the merge of the same day, the owner and the date given once the PR had merged; recorded in the PR's *Recorded exceptions*); the mutation is EKO-4-09/M-15 of the capability register's mutation table:

- Exception EKO-4-09/M-15 — owner: @TanerCRB — reason: equivalent mutant; the render-side authored_by_caller check in NotesSection never decides anything, because keptFor prunes a draft of a not-own note on the same render (QA and the Reviewer agree; both halves removed together, EKO-4-09/M-16, are killed) — blocks again: 2027-03-09

Recorded for EKO-1-43 in [PR #363](https://github.com/TanerCRB/Eko_CRM/pull/363) (decided by the human on 2026-12-09 in the driving session and recorded on #352: the two weakening findings at the developer checkpoint, R-01 case (2) in fix round 1); the weakening findings are plant strings of the K-06 masking guard, and R-01 case (1) was fixed:

- Exception EKO-1-43/weakening-1 — owner: @TanerCRB — reason: the xfail marker at test_eko143_k06_k07_guards.py:230 is test data of the K-06 masking check and marks no test — blocks again: 2027-06-30
- Exception EKO-1-43/weakening-2 — owner: @TanerCRB — reason: the pytest.skip call at test_eko143_k06_k07_guards.py:232 is test data of the K-06 masking check and skips no test — blocks again: 2027-06-30
- Exception EKO-1-43/reviewer-1 — owner: @TanerCRB — reason: after a successful logout whose load of / the user cancels before it commits, the page keeps the latch and later 401s start no login until a manual reload; no browser event reports the cancelled navigation and the server refuses every request — blocks again: 2027-06-30

Accepted at gate 2 of EKO-3-14 in [PR #370](https://github.com/TanerCRB/Eko_CRM/pull/370) (decided by the human on 2026-12-12, recorded on #346):

- Exception EKO-3-14/M03 — owner: @TanerCRB — reason: the surviving mutation removes the sheet's keydown nested-dialog guard, which is redundant with today's children: ConfirmDialog, the only nested dialog, prevents and stops Escape itself and its buttons are filtered out of the Tab stops; the guard is kept as a defence for future nested dialogs (decided by the human at gate 2 on 2026-12-12) — blocks again: 2027-03-12

Accepted at gate 2 of EKO-5-08 in [PR #368](https://github.com/TanerCRB/Eko_CRM/pull/368) (decided by the human on 2026-12-12, recorded on #354):

- Exception EKO-5-08/M-EKO-5-08-15 — owner: @TanerCRB — reason: equivalent mutation in reachable states; removing the `next_job due_at < now` guard in `_end_job` sets a visit's next job to `now`, but that job is never due in the future when its head ends, so nothing observable changes; accepted at gate 2 on 2026-12-12 following EKO-3-13/M07a — blocks again: 2027-03-11
- Exception EKO-5-08/M-EKO-5-08-24 — owner: @TanerCRB — reason: equivalent mutation; turning the OVERDUE boundary `<` into `<=` sets a job due exactly at `now` to `now`, which leaves it unchanged; accepted at gate 2 on 2026-12-12 following EKO-3-13/M07a — blocks again: 2027-03-11

Accepted at gate 2 of EKO-1-44 in [PR #382](https://github.com/TanerCRB/Eko_CRM/pull/382) (both weakening findings decided by the human on 2026-12-12 at the developer checkpoint `5c4d8e1`, recorded on #362; the owner and the `blocks again` date confirmed at gate 2 on 2026-12-13); copied verbatim from the PR's *Recorded exceptions*:

- Exception EKO-1-44/weakening-1 — owner: @TanerCRB — reason: `# type: ignore[arg-type]` in `backend/tests/static/test_eko144_k05_suite_settings.py` (line 385 at the checkpoint, line 500 at head), where the new K-05 guard test passes `None` on purpose to exercise the missing-file case; it sits in a test added by this task and suppresses nothing in an existing test or in production code — blocks again: 2027-05-13
- Exception EKO-1-44/weakening-2 — owner: @TanerCRB — reason: `docs/evidence/EKO-1-44/2026-12-11.md:437` is a prose row of the evidence document that lists the suppression words that were searched for and not found; it is documentation, not code — blocks again: 2027-05-13

Accepted at gate 2 of EKO-5-03 in [PR #386](https://github.com/TanerCRB/Eko_CRM/pull/386) (decided by the human on 2026-12-15, answered in the session right after the merge and recorded on #377; the six redundant-mechanism survivors are owed by follow-up [#387](https://github.com/TanerCRB/Eko_CRM/issues/387)):

- Exception EKO-5-03/M-EKO-5-03-26 — owner: @TanerCRB — reason: equivalent mutation in reachable states; dropping the time comparison when the `updated` instants are equal changes nothing, because every path that records `written_updated_at` also records the synchronised times; accepted at gate 2 on 2026-12-15 — blocks again: 2027-03-15
- Exception EKO-5-03/M-EKO-5-03-80 — owner: @TanerCRB — reason: equivalent mutation; taking `max` instead of `min` of the standing page-open request changes nothing, because a link holds at most one read job (`_delete_read_jobs`); accepted at gate 2 on 2026-12-15 — blocks again: 2027-03-15
- Exception EKO-5-03/M-EKO-5-03-68 — owner: @TanerCRB — reason: the poll's snapshot without the in-flight update's times only delays a Google change until the job's read-before-write takes it; no criterion covers the delay and no stored value differs; accepted at gate 2 on 2026-12-15 — blocks again: 2027-03-15
- Exception EKO-5-03/M-EKO-5-03-05 — owner: @TanerCRB — reason: redundant mechanism: the read-time owner filter; the lock-time owner check (S-01) refuses the same writes and both copies together are killed; follow-up #387 isolates or removes it; accepted at gate 2 on 2026-12-15 — blocks again: 2027-01-14
- Exception EKO-5-03/M-EKO-5-03-90 — owner: @TanerCRB — reason: redundant mechanism: the read-time transfer-mark filter; the lock-time check refuses the same writes and both copies together are killed (-91, -92); follow-up #387 isolates or removes it; accepted at gate 2 on 2026-12-15 — blocks again: 2027-01-14
- Exception EKO-5-03/M-EKO-5-03-29 — owner: @TanerCRB — reason: redundant mechanism: the record-state and Cancelled-visit guards each refuse the deletion alone; both together are killed; follow-up #387 isolates or removes one; accepted at gate 2 on 2026-12-15 — blocks again: 2027-01-14
- Exception EKO-5-03/M-EKO-5-03-38 — owner: @TanerCRB — reason: redundant mechanism: the poll-side guard against a DELETED record; the EKO-5-02 update job also finishes such a job unsent (-39 kills both); follow-up #387 isolates or removes it; accepted at gate 2 on 2026-12-15 — blocks again: 2027-01-14
- Exception EKO-5-03/M-EKO-5-03-58 — owner: @TanerCRB — reason: redundant mechanism: the SQL copy of the Planned check under the row lock matters only in an unforced race between the visit's end and the locked write; follow-up #387 forces the race or removes the copy; accepted at gate 2 on 2026-12-15 — blocks again: 2027-01-14
- Exception EKO-5-03/M-EKO-5-03-59 — owner: @TanerCRB — reason: redundant mechanism: the poll write-back for a Held visit; the update job also ends unsent (-60 kills both); follow-up #387 isolates or removes it; accepted at gate 2 on 2026-12-15 — blocks again: 2027-01-14

Accepted at gate 2 of EKO-2-03 in [PR #402](https://github.com/TanerCRB/Eko_CRM/pull/402) (decided by the human on 2026-12-19, recorded on #401):

- Exception EKO-2-03/B-01 — owner: @TanerCRB — reason: the personal-data guard reads only the text chunks of PNG (tEXt, zTXt, iTXt) and the APPn/COM segments of JPEG, not pixels or any other image bytes (other ancillary chunks, bytes after a zlib stream, other JPEG segments), and the committed images are generated by this repository from synthetic values and reviewed by a human at gate 2 — blocks again: 2027-03-19
- Exception EKO-2-03/R-01 — owner: @TanerCRB — reason: test_k07_qa6_a_the_committed_images_yield_only_their_text_chunks is stricter than the image-scan decision and will fail on the first committed JPEG or tool-written PNG text chunk; it is kept as a guard of today's state and is to be loosened by the task that adds such an image — blocks again: 2027-03-19

Accepted at gate 2 of EKO-2-04 in [PR #406](https://github.com/TanerCRB/Eko_CRM/pull/406) (decided by the human during the task, recorded in the PR's Recorded exceptions section):

- Exception EKO-2-04/weakening-1 — owner: @TanerCRB — reason: `pytest.skip` in `base_root()` (`backend/tests/runtime/test_eko204_k03_k04_captures.py`) when `EKO204_BASE_CAPTURES` names no same-host base capture; K-04's premise is a base capture from the same host and session, which the CI runtime job does not build, so K-04 is proven by the local R6 run and the README record — blocks again: 2027-06-20
- Exception EKO-2-04/weakening-2 — owner: @TanerCRB — reason: `# noqa: E501` on the verbatim copy of the four removed base CSS blocks (`backend/tests/support/eko204_stylesheet.py`), which K-01 compares against and which cannot be wrapped — blocks again: 2027-06-20
- Exception EKO-2-04/weakening-3 — owner: @TanerCRB — reason: the `skip-added` match at `backend/tests/static/test_eko204_qa_fix1.py:63` is a fixture string (QA plants the decorator text `@pytest.mark.skip` into a copy of a C58 test to show the K-06 plant-step rule names an added decorator, mutation EKO-2-04-F1-ps_sig); no test is skipped — blocks again: 2027-06-20
- Exception EKO-2-04/review-5 — owner: @TanerCRB — reason: Reviewer R-05 (Low): a side-effecting helper assignment in a C58 plant step (e.g. `_ = setattr(t3, ...)`) passes the K-06 S-1 allowance in `backend/tests/support/eko204_test_edits.py`; the check is live only for this PR and the actual plant-step edit (`rpartition`) was read by the Reviewer and the Guardian — blocks again: 2027-06-20
