# EKO-5-04 — The owner's decision on a visit deleted in Google: the decision operations, the new event of a reschedule, and the prompt read — ADR-0006 and ADR-0003 addendum draft — 2026-12-15

**Status:** Draft — pending approval
<!-- Only a human changes this status. The two "Addendum text" sections below are appended to
ADR-0006 and ADR-0003 as dated addenda (date = human acceptance) in this task's gate-3
documentation PR. This file is never itself appended to or edited inside an accepted text.
Numbering, as of 2026-12-15 on the EKO-5-04 worktree (origin/main 2b9145f): the last control
appended to ADR-0006 is ADR-0006-C43 (addendum of 2026-12-14, EKO-5-03); the last control of
ADR-0003 is ADR-0003-C56 (addendum of 2026-12-14). No draft in this directory uses ADR-0006-C44
or ADR-0003-C57 or higher. The new controls are ADR-0006-C44 and ADR-0003-C57. If another
addendum takes these numbers first, they are renumbered by the order of appending and the
substance is unchanged. -->

## Context

EKO-5-04 (Issue #378) builds the way out of Awaiting decision (VIS-11): a prompt shown only to the
visit's owner, with reschedule or cancel for good, and a postponement. EKO-5-03 (#377) stores the
state and leaves "the prompt and the way out" to this task (its clarification C-1 A).

What the accepted decisions already settle:

- ADR-0006 *Retry of Unsynchronised visits*, *A new create uses a new identifier*: "Every create
  other than a retry of the same create (rescheduling after a deletion in Google, …) chooses a new
  event identifier (*Event content*), so it never meets an identifier Google already holds (A-8)."
  A-8 holds for the account observed on 2026-12-09: "the same identifier, taken or deleted,
  refused `409 duplicate`".
- ADR-0006 *Conflict rule*: "An application change made after the deletion stays on the visit, and
  rescheduling from the prompt creates the event with it."
- ADR-0006 *Background work*, *The event record comes first*: "The record of an event (its
  identifier and the owner in whose calendar it is created) is written in the same transaction
  that queues its create, before the first attempt".
- ADR-0006 addendum of 2026-12-14: "Awaiting decision is a stored state of the visit. … An edit of
  an Awaiting-decision visit is accepted, keeps the state and sends nothing to Google; a cancel
  makes it Cancelled." A confirmed deletion "moves the visit's event record to the existing state
  `deleted`, so it is neither compared nor read directly again".
- ADR-0006-C16: "rescheduling after a deletion in the double … create[s] a live event under an
  identifier not used before for that visit".
- ADR-0003 addendum of 2026-11-28 (ADR-0003-C44): "Every operation that changes a visit named by
  identifier … needs `rep`. The visit is selected under `OwnedBy` the caller's subject for every
  caller, a caller holding `manager` included, in the statement that writes the row", with the
  answer order access, body (422), `rep` (403), own-records scope (404), all-records caller not
  own (403 `not permitted`), then "the state-dependent answers, judged on the row the own-records
  statement selected, in the transaction that writes it"; and the customer condition for a caller
  holding `rep` without `manager` (ADR-0003-C44 as restated on 2026-12-03, G-10 A).
- ADR-0003 addendum of 2026-12-02 (the reminders read): a read narrowed by the caller's own subject
  is "a selection within the scope, never a visibility scope".
- ADR-0005 *The user's browser*: "The single-page application holds personal data only in the
  memory of an open page. It writes no customer data and no staff data to `localStorage`,
  `sessionStorage`, IndexedDB or the Cache Storage API"; ADR-0005-C12 checks it by a `grep` of
  those names in `frontend/src`, which must return nothing.

What they leave open:

1. **No operation leaves Awaiting decision.** The EKO-5-03 draft (section 7) keeps "rescheduling
   after a deletion (EKO-5-04)" interim. Today's VIS-10 reschedule (`VisitStore._change`) never
   writes `awaiting_decision`, and its calendar step `queue_jobs(…, UPDATE, …)` selects only a
   record `pending` or `confirmed`; on a `deleted` record it queues nothing, and an update job
   that did reach a `deleted` record ends unsent (`_update_job`). The VIS-10 operations also
   accept a Planned visit, so they cannot be the decision (Story line 6).
2. **A visit has never had a second event record with jobs.** The claim orders jobs by their
   event record (`position`, "no earlier job of its record is left"); ADR-0006 *Background work*
   says "Jobs of one visit run one at a time, in the order they were queued", and the addendum of
   2026-12-07 "A visit's jobs are totally ordered". The two are the same while a visit has one
   record. A reschedule after a deletion is the first case of two.
3. **The prompt cannot be built from today's reads.** `VisitOut` names no owner ("No answer names
   a visit's owner", `backend/app/api/visits.py`), and a caller holding `rep` and `manager` reads
   other reps' Awaiting-decision visits.
4. **A rep's own Awaiting-decision visit whose customer was reassigned away after the visit
   ended** stays with the rep (`reassign_future_visits` moves only visits ending after the
   reassignment), but the rep's write on it is refused (customer condition, G-10 A). Nobody can
   decide it.
5. **Where a postponement lives** for "returns on every later visit" (Story line 4, G-1).

## Decision (proposed)

### 1. Two decision operations, each only on an Awaiting-decision visit (ADR-0003-C44; adds operations to its list; Q-A1 A, Q-A6 A)

- `POST /api/visits/{visit_id}/decision/reschedule`, body exactly the VIS-10 reschedule's
  (`start` and `end`, each a Europe/Warsaw date and `HH:MM`; any other key 422), and
  `POST /api/visits/{visit_id}/decision/cancel`, with no body, as the VIS-10 cancel. Both on the
  visits router, with the access-first route class; both answer the visit as `VisitOut`.
- Both are operations that change a visit named by identifier (ADR-0003-C44): they need `rep`,
  select the visit under `OwnedBy` the caller's subject with the customer condition for a caller
  holding `rep` without `manager`, in the statement that writes the row, and answer in C44's
  order. The state-dependent answers come last, on the row that statement selected: a visit that
  is not Awaiting decision (Planned, Held, Cancelled, or already decided) is answered 409
  `{"detail":"not awaiting decision"}` and nothing changes; for the reschedule only, an own
  visit of an archived customer is 409 `restore it first` (as VIS-10's reschedule).
- **Atomic condition.** The one `UPDATE` that writes the visit carries, besides the scope and the
  customer condition, `awaiting_decision` set and `cancelled` not set (and, for the reschedule,
  the active customer). Two decisions on one visit at once serialise on the visit row; the second
  sees the committed row, selects nothing and is answered 409. The visit's stored times are not
  judged against the clock (an Awaiting-decision visit is never Held). Whether the new times may
  lie in the past is the Story's G-5: under G-5 A they are accepted as the VIS-10 reschedule's
  are; under G-5 B a refusal judged on the injected clock is added to the body's answers, and
  this text gains that line before acceptance.
- **The reschedule decision writes** the new `starts_at` and `ends_at`, `moved` set, and
  `awaiting_decision` cleared. **The cancel decision writes** `cancelled` only, as the VIS-10
  cancel does; Cancelled outranks Awaiting decision in the reported state (addendum of
  2026-12-14). Neither writes the identifier, customer or owner.
- The VIS-10 edit, reschedule and cancel are unchanged, on an Awaiting-decision visit too.

### 2. The new event of a reschedule is a new event record (ADR-0006 *A new create uses a new identifier*, *The event record comes first*; fits; a recorded reading of *Background work*; Q-A2 A)

- In the reschedule decision's own transaction, after the visit row, a new event record is
  written for the visit — state `pending`, the visit's owner as the record's owner, an event
  identifier chosen as for every create (environment, visit, a random value new to this create) —
  with its create job, as a planned visit's are (`record_create`). The `deleted` record is left
  as it is. No update is queued for it and no job is queued for the `deleted` record.
- No schema change: `calendar_event.visit_id` is not unique, `event_id` is, and the record state
  `pending` and the job kind `create_event` exist. No migration.
- The worker's create of that record is the existing create path; *No second event* applies to
  its retries; the record counts once Google confirms it, and polling then compares it.
- **The cancel decision** queues what the VIS-10 cancel queues: a deletion for each record of the
  visit still removable. The `deleted` record is not removable, so nothing is sent for the
  deleted event.
- **Reading of "Jobs of one visit run one at a time" (not a deviation).** The order is kept per
  event record. A visit with a `deleted` record and a new record has two queues; a job of the
  `deleted` record sends nothing to Google when it runs (an update or a deletion of a `deleted`
  record is done unsent, a create of a record not `pending` is done), so the new record's jobs
  never run beside a request for the same event. A request already in flight on the old record
  when the deletion was recorded concerns an event Google holds deleted.
- The transfer-mark stop (addendum of 2026-12-07, ADR-0006-C38) applies to the new record's jobs
  as to any: a visit carrying a transfer mark, or whose record names another owner, gets nothing
  sent and is flagged, until EKO-5-06.

### 3. The prompt read: the caller's own Awaiting-decision visits (ADR-0003 addendum of 2026-12-02 as precedent; adds a rule; Q-A3 A, Q-A4 A)

- `GET /api/visits/awaiting-decision`, declared before `GET /api/visits/{visit_id}`, answers a
  `VisitList` (the existing `items` of `VisitOut`, no other field) in start order, the identifier
  breaking ties.
- It needs `rep`: a caller without it is answered 403 and the SPA asks only in a session holding
  `rep`. It writes no row.
- Its statement selects exactly the visits the caller could decide under section 1: under
  `OwnedBy` the caller's subject with the customer condition for a caller holding `rep` without
  `manager`, `awaiting_decision` set and `cancelled` not set. The selection is that of the
  decision's write; the visibility scope never takes its place. The customer values in each item
  follow the existing rule of the visit read (ADR-0003-C42).
- A visit outside that selection — another owner's, or the caller's own visit of a customer
  reassigned away (open item 4) — is in no prompt; it keeps the "decision" badge on the screens
  that show it (EKO-5-03). The visit nobody can decide is left to EKO-5-06.

### 4. The postponement lives in the open page's memory (ADR-0005 *The user's browser*; fits; Q-A5 A)

- A postponement is held by the single-page application in memory only, never in browser storage,
  a cookie, the URL or the history, and is never sent to the backend. It holds through navigation
  inside the application and ends when the page is reloaded, closed, or left for a login or a
  logout. ADR-0005 and ADR-0005-C12 are unchanged.

## Options considered

### Q-A1 — The shape of the decision operations

| Option | Cost | Closes off |
|---|---|---|
| **A. Two routes, `…/decision/reschedule` (the VIS-10 reschedule body) and `…/decision/cancel` (no body)** (recommended) | Two routes in every route registry; the bodies, validation and 422s are the VIS-10 pair's, reused. | Nothing. |
| B. One route `…/decision` with a discriminated body (`choice` plus times) | One route; a `oneOf` body in OpenAPI that the frontend contract check, the ADR-0003-C34 body walk and the 422 rules must all handle; a cancel carrying a times field is a new 422 edge. | Nothing; more to test. |
| C. The VIS-10 reschedule and cancel act as the decision on an Awaiting-decision visit | No new route; but they accept a Planned visit, so the "only in Awaiting decision" refusal (Story line 6) and a repeated decision's refusal cannot be had: a second reschedule after the first succeeds as a VIS-10 reschedule; the VIS-10 behaviour that EKO-4-02's tests and the EKO-5-03 row record changes. | Story line 6; VIS-10 unchanged. |

### Q-A2 — How the reschedule reaches Google

| Option | Cost | Closes off |
|---|---|---|
| **A. A new event record with its create, in the decision's transaction; the `deleted` record kept; job order read per record** (recommended) | A visit has two records; the reading of *Background work* is recorded here. | Nothing. |
| B. The `deleted` record set back to `pending` with a new identifier | One record per visit, but the record's synchronised and in-flight columns must be reset, the old identifier is lost from the record that names it, and a job left on that record would now act on the new event. | *The event record comes first*'s record-per-create meaning. |
| C. A partial unique index "one live record per visit" (expand migration) as a second guard against a double submit | A migration; the visit row already serialises decisions; EKO-5-06's reassignment needs an old and a new live record of one visit at once. | EKO-5-06's design. |

### Q-A3 — The source of the prompt

| Option | Cost | Closes off |
|---|---|---|
| **A. A new read, `rep` only, selecting the caller's own decidable Awaiting-decision visits** (recommended) | One route; one data function under `OwnedBy`; the route registries. | Nothing. |
| B. An "is mine" flag on every `VisitOut` | Every visit answer changes; the SPA must read the whole visit list on every page to find the prompt; a rep holding `manager` learns, per visit, which are its own — a value no visit answer carries today. | "No answer names a visit's owner" in its plain reading. |
| C. The SPA filters the visits it already reads by state | No backend change; a rep holding `manager` is prompted for another rep's visit (K-05 mutation a). | VIS-11's "no other user sees it". |

### Q-A4 — The rep's own Awaiting-decision visit of a customer reassigned away

| Option | Cost | Closes off |
|---|---|---|
| **A. The prompt read selects exactly what the decision may write; such a visit is in no prompt, keeps its badge, and is left to EKO-5-06** (recommended) | One visit kind stays undecided until EKO-5-06 (synthetic data only). | Nothing. |
| B. Prompt by owner alone | The rep is prompted, and each decision is refused 403: a prompt that can never be answered, on every page. | Nothing; a defect shipped. |
| C. The decision drops the customer condition for this case | Restates ADR-0003-C44 and C53 (G-10 A of EKO-3-07): the previous owner writes through a visit of a customer it no longer owns, and its reschedule creates an event in its own calendar for that customer. | G-10 A. |

### Q-A5 — Where a postponement lives (the Story's G-1 A, the Analyst's G-6 a)

| Option | Cost | Closes off |
|---|---|---|
| **A. The open page's memory: holds through navigation in the application, back on reload, in a new tab, and after logout and login** (recommended) | The prompt returns at each reload or new tab. | Nothing. |
| B. `sessionStorage` (or `localStorage`) holding the postponed visit identifiers, cleared at logout | A declared deviation from ADR-0005 *The user's browser* and a restatement of ADR-0005-C12 (its `grep` fails on the name); `sessionStorage` is per tab, so the Analyst's "and in other tabs" is not met by it, and `localStorage` outlives the browser session unless cleared, so mutation (b) of K-04 depends on a logout path the SPA does not always see (an expired session). | ADR-0005-C12 as written. |
| C. A postponement stored on the server against the session | A state-changing route, a table or column (expand migration, ADR-0005 classification), a retention rule with the session: the Story's G-1 B in cost, for G-1 A's meaning. | Nothing; a second Story's scope. |

### Q-A6 — The answers of a decision on a visit not in Awaiting decision; what the cancel decision writes

| Option | Cost | Closes off |
|---|---|---|
| **A. One 409 `not awaiting decision` for every such state; the cancel decision writes `cancelled` only** (recommended) | The SPA tells the cases apart by reading the visit again. | Nothing. |
| B. VIS-10's details (`visit cancelled`, `visit held`) plus a new one for Planned; the cancel decision also clears `awaiting_decision` | Three details to pin; a cancelled visit's earlier deletion in Google no longer visible in its row. | Nothing. |

## Addendum text — ADR-0006

> ### <acceptance date> — The owner's decision on a visit deleted in Google: reschedule creates a new event record, cancel sends nothing
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-5-04, Issue #378).
>
> **What it adds.** From this date:
>
> - **The way out of Awaiting decision** is the owner's decision (ADR-0003 addendum of
>   <acceptance date>): reschedule or cancel for good, each accepted only while the visit is
>   Awaiting decision and not cancelled, judged on the visit row in the transaction that writes
>   it. The interim "rescheduling after a deletion (EKO-5-04)" of the addendum of 2026-12-14 is
>   lifted.
> - **Reschedule.** The decision writes the new times, sets Moved and clears Awaiting decision.
>   In the same transaction, after the visit row, it writes a new event record of the visit
>   (`pending`, the visit's owner, a new event identifier chosen as for every create) and its
>   create job. The `deleted` record is kept unchanged and gets no job. No schema change.
> - **Cancel for good.** The decision makes the visit Cancelled and queues what a cancel queues;
>   the `deleted` record is not removable, so nothing is sent for the deleted event.
> - **Order of a visit's jobs (a reading, not a deviation).** "Jobs of one visit run one at a time,
>   in the order they were queued" holds per event record. A job of a `deleted` record sends
>   nothing when it runs, so a visit's new record never has a request beside one for the same
>   event.
> - The transfer-mark stop (addendum of 2026-12-07) applies to the new record's jobs.
>
> **New control ADR-0006-C44** (table below). This adds rules and restates none, so it is not a
> deviation. ADR-0006-C16's reschedule clause is carried by this task's tests; its reassignment
> and relink clauses stay with EKO-5-05 / EKO-5-06.
>
> **Why.** VIS-11 needs a way out of Awaiting decision; a deleted identifier cannot be used again
> (A-8). The human chose Q-A1..Q-A6 on Issue #378. Approved by the human at gate 1 of EKO-5-04 on
> <acceptance date>; the text is that of
> [`EKO-5-04-deletion-decision-adr0006-adr0003-addendum-draft-2026-12-15.md`](EKO-5-04-deletion-decision-adr0006-adr0003-addendum-draft-2026-12-15.md).

## Addendum text — ADR-0003

> ### <acceptance date> — The owner's decision on an Awaiting-decision visit; the prompt read narrowed to the caller's own decidable visits
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-5-04, Issue #378).
>
> **What it adds.** From this date:
>
> - The reschedule decision and the cancel decision are operations that change a visit named by
>   identifier (addendum of 2026-11-28): they need `rep`, select the visit under `OwnedBy` the
>   caller's subject with the customer condition for a caller holding `rep` without `manager`, in
>   the statement that writes the row, and answer in that addendum's order; their state answer,
>   last, is 409 `not awaiting decision` for a visit that is not Awaiting decision, and, for the
>   reschedule, 409 `restore it first` for an own visit of an archived customer.
> - The prompt read answers the visits the caller could decide: those selected by `OwnedBy` the
>   caller's subject with that customer condition, Awaiting decision and not cancelled, in start
>   order. The selection is the decision's write condition, never a visibility scope and never in
>   its place. It needs `rep` (403 otherwise; 401 without a session), writes no row, and carries no
>   count or trace of any other visit. No function is added to the closed system-read list or the
>   calendar-sync list.
>
> **New control ADR-0003-C57** (table below). ADR-0003-C44 applies to the two decisions as written
> ("for every operation that changes a visit named by identifier"); its "at this date" list gains
> them. This adds rules and restates none, so it is not a deviation. The session-exempt, role-free
> and non-CRM lists are unchanged.
>
> **Why.** VIS-11: only the owner sees the prompt and decides. A caller holding `rep` and `manager`
> reads other reps' visits, so the prompt cannot be the visibility scope; a visit the decision may
> not write must not be prompted. Approved by the human at gate 1 of EKO-5-04 on <acceptance
> date>; the text is that of
> [`EKO-5-04-deletion-decision-adr0006-adr0003-addendum-draft-2026-12-15.md`](EKO-5-04-deletion-decision-adr0006-adr0003-addendum-draft-2026-12-15.md).

## Controls

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C44 | Against the test double, with the worker running: a visit put into Awaiting decision by a deletion in the double and rescheduled by its owner's decision — also with times equal to the deleted event's, and after its original end — gets, once the worker drains, exactly one create under an identifier the double never held for that visit, with the marker and the environment key, and no request naming the old identifier; the old record is still `deleted` and the new one is confirmed; the next poll leaves the visit out of Awaiting decision; a cancel decision on such a visit gives zero requests for it; two decisions sent at once on one visit give one success and at most one create; a decision on a Planned, a Held, a Cancelled and an already decided visit is refused with the visit row, its event records and the job queue byte-equal and nothing at the double; a job left on the `deleted` record runs and sends nothing; a visit carrying a transfer mark gets its decision's create stopped and is flagged; after `alembic upgrade head` the schema equals that of the release before. |
| ADR-0003-C57 | Static and runtime: the two decision routes and the prompt read use the access-first route class and require `rep`; with Awaiting-decision visits of reps A and B stored, one of A on a customer reassigned to B after the visit ended, and a caller M holding `rep` and `manager` with one of its own: the prompt read answers each caller exactly its own Awaiting-decision, not cancelled visits that its decision could write, in start order then identifier, so M's answer holds only M's visit, and A's answer omits the visit of the reassigned customer; M's decisions on A's visit answer 403 `{"detail":"not permitted"}`, rep B's answer equals that for a visit identifier that exists nowhere, `manager`-only, administrator-only and role-less callers get 403 and a request without a session 401, each with every table byte-equal; a request value naming a subject, an owner or a state changes no answer; removing the owner condition from the prompt read's statement, replacing it with the visibility scope, or removing the Awaiting-decision condition from a decision's writing statement fails a test. |

## Open questions for gate 1

- **Q-A1, the decision operations.** A, recommended: two routes reusing the VIS-10 bodies. B: one
  route with a discriminated body. C: the VIS-10 routes act as the decision.
- **Q-A2, the new event.** A, recommended: a new event record and its create in the decision's
  transaction; job order read per record. B: the `deleted` record reused. C: a unique index.
- **Q-A3, the prompt source.** A, recommended: a new own-only read, `rep` only. B: an owner flag
  on every visit answer. C: the SPA filters by state.
- **Q-A4, the visit nobody can decide.** A, recommended: not prompted, badge kept, to EKO-5-06.
  B: prompted, decision refused. C: the customer condition dropped for it.
- **Q-A5, where a postponement lives.** A, recommended: the open page's memory. B: browser
  storage (ADR-0005 deviation). C: on the server against the session.
- **Q-A6, refusal answers and the cancel's writes.** A, recommended: one 409 `not awaiting
  decision`; the cancel writes `cancelled` only. B: VIS-10's details, the cancel clearing the
  state.
