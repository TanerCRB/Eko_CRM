# EKO-5-05 — Keeping visits intact through lost access, and resuming after a relink of the same account: the relink comparison, its job, its outcomes and the replay — ADR-0006 addendum draft — 2026-12-16

**Status:** Draft — pending approval
<!-- Only a human changes this status. The "Addendum text" section below is appended to ADR-0006
as a dated addendum (date = human acceptance) in this task's gate-3 documentation PR. This file is
never itself appended to or edited inside an accepted text.
Numbering, as of 2026-12-16 on the EKO-5-05 worktree (origin/main f3c8115): the last control
appended to ADR-0006 is ADR-0006-C44 (addendum of 2026-12-15, EKO-5-04); the last assumption is
A-24 (addendum of 2026-12-09). No draft in this directory uses ADR-0006-C45 or higher, or A-25.
The new controls are ADR-0006-C45 and ADR-0006-C46; the new assumption is A-25. If another
addendum takes these numbers first, they are renumbered by the order of appending and the
substance is unchanged. The current Alembic head is `0017`
(`0017_visit_awaiting_decision.py`); the revision proposed here is `0018`. If another task's
revision reaches `main` first, this one takes the next number and descends from it. -->

## Context

EKO-5-05 (Issue #379) makes an owner whose Google access was lost, and who links the same Google
account again, get the link used and their pending changes synchronised. The decided rule exists;
an interim answer stands in for it.

What the accepted decisions already settle:

- ADR-0006 *OAuth flow and scope*, *Relinking a different Google account*: "At every link and
  relink, before any change is sent or read, the backend lists, in the newly linked primary
  calendar, the live events carrying this environment's marker, and compares them with every
  confirmed event the application records for that owner …, past and planned alike … Until the
  outcome below is settled, the link is held unused, no event counts as deleted, no visit state
  changes and no prompt is raised. A record whose create Google has not confirmed is neither
  compared nor read directly here; its create runs once the link is used." Then: "When it finds
  every confirmed event of the calendar in use … the link is used"; "When it finds some confirmed
  events of the calendar in use and not others, the link is used, and each confirmed event not
  found is read directly by its identifier, as polling does".
- ADR-0006 *Retry*, *While access is lost*: the owner's jobs "run in order once the owner links or
  relinks, with the visits' latest data. Before they run, the worker reads the owner's calendar
  once as polling does, so a Google change made during the loss is compared under *Conflict
  rule*".
- ADR-0006 *Conflict rule*, *Read before write*: "Jobs suspended while access was lost run only
  after a first read of the owner's calendar at the link or relink (*Retry*)."
- ADR-0006 *Lost access*: for expiry, revocation and unlink alike, no visit state changes, no
  prompt, no event counts as deleted, and removals due during the loss are "kept, suspended,
  carried out at relink".
- ADR-0006 *Background work*, *A record counts once Google confirms it*: a pending record is
  neither compared nor read directly by "the link check (*Relinking a different Google account*)
  and polling".
- ADR-0006 addendum of 2026-12-04, *Revocation retry is a job*: "No retry state is stored on the
  link row." *Token storage*'s list of link states is closed.
- ADR-0006 addendum of 2026-12-10, *Became due*: "A link stored `linked` whose owner's previous
  link row was not `linked` with a token (a first link, or a relink after lost access or of a link
  held unused) sets every visit job of the owner to the link instant".
- ADR-0006 addendum of 2026-12-14: matching ("a listed event is a visit's event only when its
  identifier is the one stored for a confirmed event record of the calendar's own owner and it
  carries that visit's marker in this environment"); only a Planned visit takes a Google change or
  a deletion; a failed list is never an empty one.
- ADR-0003-C35 as restated (the closed calendar-sync read list): `read_owner_events`,
  `apply_provider_times` and `record_awaiting_decision` are on it; the event-record and link tables
  are not owned tables (ADR-0003-C55; ADR-0006 addendum of 2026-12-04, *The link tables*).

What they leave open, or answer only in the interim:

1. **The interim relink hold** (addendum of 2026-12-07, declared deviation from *Relinking a
   different Google account* and *Ownership*, "until EKO-5-05 / EKO-5-06"): "A link whose owner has
   a confirmed event is stored "held unused", and its owner's jobs stay suspended." No relink ever
   lists the calendar. `CalendarLinkStore.store` decides from `has_confirmed_event` alone.
2. **Where and when the comparison runs.** The decision says "the backend lists"; the link check,
   polling and the job queue are the worker's. A failed list must leave the link held and be
   retried (Issue G-3); a held link after "none found" must get no further request
   (ADR-0006-C35, C31 as restated).
3. **The list window.** Polling lists events ending after the poll's instant less one day
   (addendum of 2026-12-14). The comparison covers "past and planned alike"; `list_events` has a
   required lower bound (ADR-0006-C36 as restated pins the signature).
4. **Records written before the environment key.** The list filters on `eko_env`. A confirmed
   event written before 2026-12-14 carries no `eko_env` unless the rewrite reached it, and the
   rewrite reaches only Planned visits' events; such an event of a past visit is never listed.
5. **Take-up of removals not carried out at the relink** (addendum of 2026-12-07, interim "the
   take-up at link time until the relink hold is lifted"; addendum of 2026-12-10, "the jobs of an
   event record whose removal was not carried out keep their 24-hour instant").
6. **The suspended create of a decided reschedule** (addendum of 2026-12-15: "when the suspended
   create runs belongs to EKO-5-05").
7. **The interim answers that stay:** the "none found" branch (C-1 A on #379: the owner's choice
   goes to the proposed EKO-5-09), and the *Ownership* hold at link time and at polls (C-2 A on
   #379: EKO-5-06 gate 1).

## Decision (proposed)

### 1. The comparison runs in the worker, as a `compare_link` job (Q-A1 A)

- The link's completion stores the link as today. For an owner with a confirmed event record it
  stores `held_unused` and, in the same transaction, writes one `compare_link` job naming the link
  by record identifier, due at once. It holds no token, Google message or customer value, as the
  revocation job and the page-open read job hold none. A relink replaces the link's earlier
  `compare_link` job in that transaction, so a link has at most one. The completion makes no list
  or event request; its answer stays `held`.
- No column is added and no state is added: the link stays `held_unused` until the outcome, so
  *Token storage*'s closed list of states is unchanged. The only schema change is revision `0018`
  (expand only), which widens `ck_background_job_kind` to admit `compare_link`, as `0016` and
  `0017` widened it. ADR-0005: the job's `record_id` is the link's opaque identifier (not personal
  data); its `due_at` and `created_at` are PD-S3 (the link's use), as for `read_calendar`. No new
  category.
- The worker claims a due `compare_link` job only while its link is `held_unused` with a token.
  It refreshes, lists, compares, reads directly as section 3 says, and writes the outcome in one
  transaction conditional on the link still holding the token it used and the state
  `held_unused`. A relink or an unlink in between wins, and the outcome is discarded. An unlink
  deletes the link's `compare_link` job, or leaves one that the claim then refuses.
- A job claimed and not reported (a worker restart) comes back after its lease. The link stays
  `held_unused`, and nothing counts.

### 2. What is compared, and what "found" means (fits *Relinking a different Google account*; C-2 A)

- **The owner's records compared:** every event record naming the relinking owner as the calendar's
  owner whose create Google confirmed and that still holds an event there (states `confirmed` and
  `removal_not_carried_out`, `confirmed_at` set), whatever its visit's state: past, Planned,
  cancelled with its deletion still due, or Awaiting decision. A `deleted` record is not compared.
  A pending record is neither compared nor read directly (C24). The read touches the event-record
  table only, or functions already on the closed calendar-sync read list. A new function that
  reads `visit` or `customer` with no caller is not allowed here.
- **Found:** a listed event is found when its identifier is the one stored for one of those records
  and it carries that record's visit's marker in this environment (the matching rule of the
  addendum of 2026-12-14). A twin, an unmarked event, an event with another environment's marker,
  and an event recorded for another owner are never found. Another owner's event is also never
  changed or deleted, holds no link and raises no notice (the *Ownership* interim continues, C-2
  A).
- **The list:** the environment-key filter and the read-back fields of every list, every page,
  with a lower bound on the event's end fixed before any event the application can have written,
  a constant held in the domain (Q-A4 A). The `list_events` signature is unchanged. Up to 200
  pages are followed. A longer list, a list answered "not found", a list failing after its first
  page, or any other failure is a failed list, never "none found".
- **Records written before the environment key** cannot be listed. When every one of an owner's
  records is such a record, or is absent for another reason (the rep deleted every event during
  the loss), the comparison finds none, and the link stays held (section 4). This is accepted as
  a named residual for synthetic data (Q-A5 A).

### 3. Outcomes (lifts the 2026-12-07 interim hold for these branches; Q-A3 A)

- **Every record found, or some found:** the link is used. Before the outcome is written, the
  worker reads the owner's calendar once, as polling does, from the comparison's own list and
  under the link's grant. For each record of a Planned visit that still takes changes (still its
  record's owner's, with no transfer mark), the worker does what a poll does. A listed event's
  time change is applied under *Conflict rule*, with an update of the application that is queued
  winning when it was committed at or after Google's `updated` instant. Each such record not
  listed is read directly once by its identifier. Only an answer "deleted or absent" under the
  grant puts the visit into Awaiting decision, and a failed direct read changes nothing. A record
  of a visit that is not Planned is not read directly. Then, in one transaction, the link is
  stored `linked` and the owner's suspended jobs are made due as the addendum of 2026-12-10 says
  for a link whose previous row was not `linked` with a token: every job, those due later
  included, at the instant of that transaction. The jobs then run in queue order with the visits'
  latest data, under *Read before write*. No job of the owner is claimable before that
  transaction, so no write precedes the list.
- **None found while the owner has some:** the link stays `held_unused`, the job is deleted, and
  no further request is made for it until the owner relinks or unlinks. No visit state changes, no
  prompt is raised, the jobs stay suspended, and nothing is deleted or sent. This keeps the
  declared deviation from *Relinking a different Google account* (the owner's choice of three),
  now until EKO-5-09.
- **Failure** (Issue G-3; Q-A2 A). A failed refresh, list or direct read decides nothing it did not
  answer.
  - A failed refresh or list leaves the link `held_unused` with its job. The job is retried after
    30 seconds, then with the wait doubling up to 15 minutes, then every 15 minutes, waiting at
    least as long as a rate-limit answer asks, until it has an outcome or the link is relinked,
    unlinked or lost.
  - After a list that found some records, a failed direct read leaves that event unread. The link
    is still used, and the next poll reads the event again as polling does.
  - A grant refused as invalid at the refresh, the list or a direct read is lost access: the link
    becomes `access_lost`, its token is deleted, its job is deleted, and nothing else changes.
- **Records of a calendar the owner left** do not exist until EKO-5-09 builds "confirm a new
  calendar". That branch stays with EKO-5-09.

### 4. The replay and the cases it carries (fits *Retry*, *Conflict rule*, *Lost access*, C9, C18, C24)

- A cancellation, an archiving or an erasure made during the loss has its deletion carried out by
  the resumed jobs (*Lost access* table). A visit whose create was suspended or never answered gets
  that create, under its own identifier or the retry rules of *No second event*. It is never read
  directly or counted as deleted. This includes the create of a reschedule decided during the
  loss (addendum of 2026-12-15).
- **Removals not carried out (Issue G-1; Q-A6 A):** at the outcome "used", each event record of
  the owner in `removal_not_carried_out` has its deletion job made due at that instant, as *Removals
  not carried out* requires ("taken up again … at each link or relink of that calendar"). This
  restates, for this outcome only, the 2026-12-10 sentence "In each of these three cases, the jobs
  of an event record whose removal was not carried out keep their 24-hour instant". The notice
  part of the 2026-12-07 interim stays until the P2 Google Calendar screen task. *Under Q-A6 B
  this bullet is replaced by: "The 24-hour take-up is unchanged; the link-time take-up stays
  interim until EKO-5-09."*

### 5. What does not change

- **API surface.** The completion answer and the status read keep exactly `not_linked`, `linked`,
  `held` and `access_lost`. A link whose comparison is pending reads `held`, and reads `linked`
  once the outcome is written. No route, field or body is added (Q-A7 A).
- **The link check and polling** never reach a `held_unused` link. A held link gets no request but
  its comparison's.
- Another owner's link, jobs, due instants and calendar are untouched by one owner's comparison.
- The provider interface and its types are unchanged (ADR-0006-C36 as restated), and nothing
  outside the Google adapter names Google (ADR-0006-C28).
- The 2026-12-14 *Ownership* interim at polls, and the *Ownership* hold at link time, stay interim
  until EKO-5-06 gate 1.

## Options considered

### Q-A1 — Where the comparison runs

| Option | Cost | Closes off |
|---|---|---|
| **A. A `compare_link` job in the worker, queued by the completion; the link `held_unused` until its outcome; expand revision `0018` widening the job-kind CHECK** (recommended) | One expand migration; one job kind; the status reads `held` for the seconds the comparison takes. | Nothing. |
| B. A new link state (for example `comparing`) | Changes *Token storage*'s closed list of link states (a further declared deviation), widens the link-state CHECK and restates ADR-0006-C35; the retry still needs a job, since no retry state may sit on the link row. | *Token storage* as written. |
| C. In the completion request, synchronously | No migration; but a request lists up to 200 pages and reads events directly before it answers, a failure needs the worker's retry anyway (or G-3 B), and the completion's time grows with the owner's history. | G-3 A without a second mechanism. |

### Q-A2 — After a failed comparison (the Analyst's G-3)

| Option | Cost | Closes off |
|---|---|---|
| **A. The job is retried by the worker on the *Retry* cadence (30 s doubling to 15 min, then every 15 min, `Retry-After` honoured), until an outcome, a relink, an unlink or a loss; after a list that found some, a failed direct read leaves the link used and the next poll reads again** (recommended) | One retry path, with the same cadence as the revocation job; one refresh plus one list every 15 minutes per held link while Google fails. | Nothing. |
| B. The link stays held until the rep relinks again | No retry path; a transient Google failure stops the owner until they notice the held notice and relink. | Nothing; an owner stays stopped after a blip. |

### Q-A3 — What the relink's first read does once the link is used

| Option | Cost | Closes off |
|---|---|---|
| **A. A poll's work on the comparison's own list before the outcome: Google time changes applied to Planned visits under *Conflict rule*, each unlisted record of a Planned visit read directly; then `linked` and the jobs resumed** (recommended) | The poll's compare step is reused at relink. A visit with no pending job takes a Google change made during the loss at the relink instead of at the next poll. | Nothing. |
| B. The comparison decides found or none only, and reads directly the unlisted records of Planned visits; Google time changes are taken by the replayed updates' read-before-write and the next poll | Less at relink; but "reads the owner's calendar once as polling does" is met only in part, and a Google change on a visit with no job waits up to one poll. | The plain reading of *While access is lost*. |

### Q-A4 — The comparison list's lower bound

| Option | Cost | Closes off |
|---|---|---|
| **A. A fixed floor before any event the application can have written, a domain constant, passed as the existing required `ends_after`** (recommended) | Every page of the owner's whole marked history at each relink (once every 7 days in testing mode); within A-14's budget for about ten reps. | Nothing. |
| B. The earliest end among the owner's records, less a margin | An event that Google moved earlier during the loss can fall below the bound, be "not found", and turn "some found" into "none found". | Nothing; a false hold. |
| C. A list without a lower bound (an optional parameter) | Restates ADR-0006-C36 (the signature pin) and the adapter's contract. | C36 as written. |

### Q-A5 — Records written before the environment key

| Option | Cost | Closes off |
|---|---|---|
| **A. Accepted residual: such records are never found; an owner whose every record is one of them, or whose every event was deleted during the loss, stays held until EKO-5-09** (recommended) | Owners of a pre-2026-12-14 history with no Planned visit since stay held at their next relink; synthetic data only (ADR-0005). | Nothing. |
| B. When the list finds none, read records directly by identifier, and count a live marked one as found | Restates *Relinking a different Google account* ("none found" leads to the owner's choice) and G-12 ("one filtered list"). It decides the account by direct reads, which are the EKO-5-09 "same calendar" step without the owner's choice. | The C-1 A boundary. |

### Q-A6 — Take-up of removals not carried out at the relink (the Story's G-1)

| Option | Cost | Closes off |
|---|---|---|
| **A. At the outcome "used", the owner's removals not carried out are made due at once** (recommended, as the Product Owner's G-1 A) | One restated sentence of the addendum of 2026-12-10, for this outcome only; one test. | Nothing. |
| B. The 24-hour take-up only | The 2026-12-07 interim stays open, restated to end at EKO-5-09. | Nothing. |

### Q-A7 — What the SPA shows while the comparison runs, and the held notice's text

| Option | Cost | Closes off |
|---|---|---|
| **A. No API change: `held` until the outcome, then `linked`; the shell already reads the status at each location change; the held notice's text reworded (value-free, the human chooses the words) because its current reason, "bo są w nim wydarzenia z poprzedniego połączenia", no longer matches the one case left held** (recommended) | One i18n string and its test; the notice may show for the seconds of a comparison until the next page. | Nothing. |
| B. As A, wording unchanged | No frontend change; the notice gives a wrong reason for a different-account hold until EKO-5-09. | Nothing; a misleading notice. |
| C. A new status value (for example `checking`) | The status enum is the contract between the two developers: the backend enum, OpenAPI, the SPA's closed client set (fails closed on an unknown value) and its tests all change. | Nothing; more to change than the case is worth. |

### Q-A8 — The Google test double's account model (the Analyst's note 1)

| Option | Cost | Closes off |
|---|---|---|
| **A. Calendars keyed by account; each issued grant (refresh token) maps to an account; `issue` names the account, defaulting to a new account per grant; the helpers taking a grant resolve its account** (recommended) | Test support only. Existing tests keep their meaning, because a new grant is still a new empty calendar unless the test names the account. The one named amendment (Q-A9) still applies. | Nothing. |
| B. A new grant of the same owner reaches the same calendar by default | Every existing relink test silently changes meaning (a relink would now find the earlier events), which `scripts/weakening-check.sh` cannot see. | Honest reading of the EKO-5-01..08 tests. |

Revocation in the double stays per grant. This task needs no account-wide revocation (A-23), and
none is modelled.

### Q-A9 — The amended EKO-5-02 test, and the Out of scope line

| Option | Cost | Closes off |
|---|---|---|
| **A. `test_eko502_k04_relink_with_confirmed_event_keeps_jobs_suspended` is amended by declaration: "no request at all" reads "no write; the comparison's refresh and one list only", and the Analyst's Out of scope line is added (an owner every one of whose confirmed events is absent from the relinked calendar stays held, also when it is the same account)** (recommended) | One declared test amendment (weakening check: expected and declared); capability row 173's held clause narrows to "none found". | Nothing. |
| B. Keep the test unchanged and skip the list for that case | The test cannot hold: telling "none found" from "found" needs the list. | Item 8 of the Definition of done. |

## Addendum text — ADR-0006

> ### <acceptance date> — Lost access and the relink of the same account: the relink comparison as a job, its outcomes, the replay, and the interim answers that stay
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-5-05, Issue #379).
>
> **What it changes.** From this date:
>
> - **The relink comparison is built (the interim relink hold of the addendum of 2026-12-07 is
>   lifted for the branches below).** A link completed by an owner with a confirmed event record
>   is stored "held unused" and, in the same transaction, gets one `compare_link` job naming it by
>   record identifier, due at once. The job holds no token, provider message or customer value. A
>   relink replaces it, an unlink deletes it, and a link has at most one. The completion makes no
>   list or event request. Revision `0018` (expand only) widens the job-kind CHECK to admit
>   `compare_link`. No column and no link state is added; *Token storage* is unchanged. The job's
>   instants are PD-S3, as a `read_calendar` job's are.
> - **What is compared.** Every event record of the owner whose create Google confirmed and that
>   still holds an event there (`confirmed`, `removal_not_carried_out`), whatever the visit's
>   state, past included. A pending record is neither compared nor read directly. A listed event is
>   found only under the record's stored identifier, carrying that visit's marker in this
>   environment. Another owner's recorded event is never found, changed or deleted, holds no link
>   and raises no notice. The list is that of polling (the environment key, the read-back fields,
>   every page up to 200), with a lower bound on the event's end fixed before any event the
>   application can have written. A failed list, a list answered "not found" and a list failing
>   after its first page are failures, never "none found".
> - **Every record found, or some found: the link is used.** The worker first does a poll's work on
>   the comparison's own list for the owner's Planned visits (a Google time change applied under
>   *Conflict rule*; each unlisted record of a Planned visit read directly once; only "deleted or
>   absent" under the grant gives Awaiting decision; a failed direct read changes nothing). Then,
>   in one transaction conditional on the link still holding the token the comparison used and the
>   state "held unused", the link is stored `linked` and the owner's visit jobs are made due at
>   that instant, as the addendum of 2026-12-10 says for a link whose previous row was not
>   `linked` with a token. "The link instant" there, and "at the relink" in ADR-0006-C40, read for
>   such a link as the instant of this transaction. No job of the owner is claimable before it.
> - **None found while the owner has some: the link stays "held unused"** (declared deviation from
>   *Relinking a different Google account*, kept until EKO-5-09 decides otherwise at its gate 1).
>   The job is deleted, and no further request is made until the owner relinks or unlinks. No
>   visit state changes, no prompt is raised, the jobs stay suspended, and nothing is deleted or
>   sent. An owner every one of whose records is absent from the relinked calendar is held so, also
>   when it is the same account. This includes the case where the rep deleted every event during
>   the loss, and the case where every record was written before the environment key existed and
>   was never rewritten.
> - **Failure.** A failed refresh or list leaves the link "held unused" with its job, which is
>   retried after 30 seconds, doubling to 15 minutes, then every 15 minutes, and waits at least as
>   long as a rate-limit answer asks. After a list that found some records, a failed direct read
>   leaves that event for the next poll, and the link is used. A grant refused as invalid at the
>   refresh, the list or a direct read is lost access: the link becomes "access lost", its token
>   and its job are deleted, and nothing else changes. A relink or an unlink before the outcome is
>   written discards that outcome.
> - **Removals not carried out** *(under Q-A6 A)*: at the outcome "used", each of the owner's
>   removals recorded as not carried out is made due at that instant. The 2026-12-10 sentence "In
>   each of these three cases, the jobs of an event record whose removal was not carried out keep
>   their 24-hour instant" reads "… keep their 24-hour instant, except at the outcome of a relink
>   comparison that uses the link, which makes them due at once". The link-time take-up part of
>   the interim of 2026-12-07 is lifted. Its notice part stays until the P2 Google Calendar screen
>   task.
> - **Answered forward items.** The suspended create of a reschedule decided during the loss
>   (addendum of 2026-12-15) runs with the owner's other resumed jobs, in queue order, once the
>   comparison uses the link.
> - **Interim answers that stay.** The *Ownership* hold, at a link or relink and at polls, stays
>   as the addenda of 2026-12-07 and 2026-12-14 answer it. Their "until EKO-5-05 / EKO-5-06" reads
>   "until EKO-5-06". The owner's choice of three when none is found, the earlier calendar relinked
>   again, and a confirmed new account (the rest of ADR-0006-C12, C16's relink clause and C21) stay
>   with EKO-5-09. The interim relink hold of the addendum of 2026-12-07 therefore reads: "a link
>   whose relink comparison found none of its owner's confirmed records stays "held unused" …,
>   until EKO-5-09".
> - The status read and the completion answer keep their four values; a link whose comparison is
>   pending reads `held`.
> - **Assumption A-25** is added to *Assumptions about Google* (below).
>
> **Restated controls ADR-0006-C31 and C35; new controls ADR-0006-C45 and C46** (table below).
> This lifts parts of two declared interim deviations and keeps their remainder under new end
> tasks. It restates two controls and (under Q-A6 A) one sentence of the addendum of 2026-12-10,
> so it is a declared deviation. Every other rule and control is unchanged.
>
> **Why.** In testing mode the interim hold stops an owner's mirroring at their first relink after
> a confirmed event, that is every 7 days. VIS-8 and PRH-3 need the pending changes to synchronise
> after a relink of the same account, with no hidden deletion prompt. The Product Owner chose C-1 A
> and C-2 A on 2026-12-16 (Issue #379). Approved by the human at gate 1 of EKO-5-05 on <acceptance
> date>; the text is that of
> [`EKO-5-05-relink-comparison-adr0006-addendum-draft-2026-12-16.md`](EKO-5-05-relink-comparison-adr0006-addendum-draft-2026-12-16.md).
>
> **Assumption A-25**, added to *Assumptions about Google* (unproven):
>
> | # | Assumption | Rests on | Rule that depends on it |
> |---|---|---|---|
> | A-25 | A new consent of the same Google account to the same OAuth client (a relink after expiry, revocation or unlink) reaches the same primary calendar, and the events the application inserted under an earlier grant are listed and read under the new grant with the same identifiers and private extended properties | Google's OAuth 2.0 and Calendar API documentation (a grant authorises the client for the user's data, not for a copy); the EKO-5-01 record shows only that a relink issues a new refresh token | *Relinking a different Google account* as built by this addendum: a relink of the same account is used only if it holds |

## Controls

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C31 (restated) | With the clock fixed, against the test double: each "linked" link gets a refresh and a filtered list of its calendar at least once in every 2 minutes; a refresh answered as an invalid grant makes the link "access lost", sets the instant it was lost and deletes the token; a server error, a rate limit and an unreachable double, at the refresh, the list or a direct read, change no link and no visit; "unlinked", "access lost" and never-linked owners get no request, and a "held unused" link gets none but its relink comparison's (ADR-0006-C35 as restated); no status read sends a request to the double; a successful poll sets the instant the link was last used successfully. |
| ADR-0006-C35 (restated) | A link completed by an owner with no confirmed event record runs that owner's suspended jobs in queue order with the latest data; one completed by an owner with a confirmed event record is stored `held_unused` with exactly one `compare_link` job naming it, reads `held` on the status read, is not polled, and sends no write and no request but its comparison's refresh, list and direct reads until the comparison stores it `linked`; one whose comparison found none of its owner's confirmed records stays `held_unused`, has no job and gets no further request; the completion sends no list or event request; the link-state CHECK admits exactly `linked`, `access_lost`, `unlinked` and `held_unused`, and after `alembic upgrade head` the job-kind CHECK admits `compare_link` besides the kinds it admitted at revision `0017`, and no column is added to the link or job table. |
| ADR-0006-C45 | Against the test double, with the worker running and a relink reaching the same account's calendar under a new grant: an owner whose confirmed events, past ones included and spread over more than one list page, are all listed gets `held` from the completion, no write before the comparison's list, a list whose lower bound on the event's end is the fixed floor, and then `linked` on the status read; with some listed and others not, each unlisted record of a Planned visit is read directly exactly once, one deleted in the double gives its visit Awaiting decision and one live changes nothing, and an unlisted record of a visit not Planned gets no request; a pending record is neither compared nor read directly; a relink to an account holding none of the owner's confirmed records (an empty calendar, only twins, only another environment's events, only another owner's events) stays `held_unused` after exactly one list, with no direct read, no write, no visit change and no Awaiting decision over several poll intervals; another owner's recorded event in the relinked calendar neither counts as found nor holds the link, and it, that owner's link row and jobs are byte-equal afterwards; a list answered with a server error, hanging, failing after its first page or answered "not found" leaves the link `held_unused` with every visit byte-equal, and the job is retried at 30 seconds doubling to 15 minutes and completes when the double answers; a direct read that fails after a list that found some leaves that visit unchanged and the link `linked`; a grant refused at the comparison makes the link `access_lost` with its token and job deleted; a relink and an unlink committed during the comparison each discard its outcome; the job row holds no token, provider message or customer value; no log line of the comparison holds a customer value, an event identifier or a token. |
| ADR-0006-C46 | Against the test double, with the clock fixed, for a loss by a refused refresh and, separately, by an unlink, followed by a same-account relink that the comparison uses: while access is lost no request for the owner reaches the double and every visit, note, action and customer row is byte-equal; after the relink the owner's suspended jobs reach the double in queue order with the visits' latest data, the first of them after the comparison's list; a Google time change made during the loss later than the application's change wins and no write carries the application's times, an earlier one loses, and a tie goes to the application; a create suspended or never answered during the loss is created exactly once, is never read directly and gives no Awaiting decision, a reschedule decided during the loss included; a cancellation and an archiving made during the loss delete their events; every visit has at most one live marked event; *(under Q-A6 A)* each removal recorded as not carried out for the owner is attempted at the outcome, not after 24 hours; every event of the earlier link not touched by a replayed job is byte-equal; another owner's link rows (linked, lost and held), jobs, due instants and calendar are unchanged; the tests of ADR-0006-C9, C24 (first link) and C40 pass unchanged. |

## Open questions for gate 1

- **Q-A1, where the comparison runs.** A (recommended): a `compare_link` job in the worker, plus
  an expand revision `0018` widening the job-kind CHECK. B: a new link state. C: synchronously in
  the completion.
- **Q-A2, after a failed comparison (the Analyst's G-3).** A (recommended): retried by the worker
  on the *Retry* cadence, and a failed direct read after a partial find leaves the link used. B:
  held until the rep relinks.
- **Q-A3, the first read once used.** A (recommended): a poll's work on the comparison's list
  before the jobs resume. B: found or none, plus direct reads only.
- **Q-A4, the list's lower bound.** A (recommended): a fixed floor through the existing parameter.
  B: the earliest recorded end less a margin. C: no bound (restates C36).
- **Q-A5, records written before the environment key.** A (recommended): an accepted residual,
  held until EKO-5-09. B: direct reads when none is found (restates the decided rule).
- **Q-A6, take-up of removals at the relink (the Story's G-1).** A (recommended): made due at the
  outcome. B: the 24-hour take-up only, interim restated.
- **Q-A7, the SPA during the comparison and the held notice.** A (recommended): no API change, and
  the held notice reworded with words the human chooses. B: no frontend change. C: a new status
  value.
- **Q-A8, the test double's account model.** A (recommended): calendars keyed by account, with a
  new account per grant by default. B: the same calendar per owner by default.
- **Q-A9, the EKO-5-02 test and the Out of scope line.** A (recommended): a declared amendment,
  and the Analyst's line added. B: no amendment.
