# EKO-5-01 — Linking a calendar: the provider-neutral interface, the link record, the link check and the revocation retry — ADR-0006 and ADR-0005 addendum draft — 2026-12-04

**Status:** Draft — pending approval
<!-- Only a human changes this status. The "Addendum text" sections below are appended to ADR-0006
and ADR-0005 as dated addenda (date = human acceptance) in this task's gate-3 documentation PR.
This file is never itself appended to or edited inside an accepted text.
Numbering: ADR-0006 ends at C26 in its accepted text. The new controls are ADR-0006-C28..C32.
Renumbered on 2026-12-05 (human decision) from C27..C31, because the EKO-3-07 addendum draft
of 2026-12-03, merged into main first, took ADR-0006-C27; the substance is unchanged.
This draft adds no ADR-0005 control: ADR-0005-C21 covers the reference-set change. -->

## Context

EKO-5-01 (Issue #328) lets a rep link, relink and unlink their own Google calendar, shows a
reconnect notice when the grant is lost, and puts every Google call behind a provider-neutral
calendar-provider interface with Google as its only implementation (human's answers C-1..C-4 of
2026-12-04). The texts below are written for the recommended option of every gate-1 question:
G-1..G-6 of the Story, Q-G1..Q-G3 of the Analyst, and Q-A1..Q-A7 of this draft.

What the accepted decisions already settle:

- ADR-0006 *Who links*: "A link is made only by the staff member whose calendar it is, from their
  own application session"; "Each staff member has at most one link"; "The Google OAuth client
  code lives in `backend/app/integrations/`".
- ADR-0006 *OAuth flow and scope*: the flow, the single scope, the link transaction, the callback
  route of the single-page application and the binding to the starting session.
- ADR-0006 *Token storage*: "For each link, in the application database through the `data` layer
  (ADR-0002), and nothing else", then five items: the subject identifier, the encrypted refresh
  token, the granted scope, the link state, and "the instants the link was made, last used
  successfully and lost". At unlink "a revocation request that fails is retried on the cadence of
  *Retry*"; "when the owner relinks: the new token replaces it".
- ADR-0006 *Background work*: "one `worker` service ... with a job queue held in the application
  database"; "A job names the visit, owner or link it concerns by record identifier".
- ADR-0006 *Change detection*: the worker reads each working link's calendar "at least every 2
  minutes". *Token storage*: "The access token is never stored: the backend and the worker hold it
  in memory only, and obtain a new one from the refresh token when it expires."
- ADR-0001 *Repository layout and layers*: `services/` "use cases; call domain, data and
  integrations"; `integrations/` "adapters to external systems"; `integrations` must not depend on
  `services`, `data`, `api` or `auth`.
- ADR-0003 addendum of 2026-11-17: "a later task adding an owned record names its tables and owner
  rule at its gate 1". ADR-0005 addendum of 2026-11-22: "A column holding a staff subject is named
  with the suffix `_subject`, and the task that adds one adds it to the set in the same release and
  names it at its gate 1."

What they leave open:

1. **Where the provider-neutral interface lives, and who may name the Google adapter.** ADR-0006
   says where Google code lives, not what services depend on. The layer table can only say what a
   layer must not depend on; it cannot say "only these two modules may import this package".
2. **Whether the link record names its provider.** *Token storage* closes the list ("and nothing
   else").
3. **A relink while a revocation is unconfirmed.** *Token storage* says both that a failed
   revocation is retried "until Google gives one of those answers" and that at relink "the new
   token replaces it". Each staff member has at most one link. When the old token is still
   awaiting revocation, the two bullets give opposite outcomes, and keeping both tokens needs a
   second token-bearing record that the list does not hold.
4. **Where the retry state of a revocation is kept.** On the link row it would be an item outside
   the list. In a job it is within *Background work*.
5. **How a lost grant is detected before polling exists.** The task sends no Calendar API request,
   so the only call that can reveal a revoked grant is a refresh. *Token storage* says the access
   token is obtained "when it expires".
6. **Whether the link tables are owned tables, and how their subject columns are named.**
7. **Who may link.** ADR-0006 forbids linking for another person and by an administrator-only
   account. It does not say that a `manager`-only account cannot link its own calendar (C-3 A).

## Decision (proposed)

### 1. The calendar-provider interface and the one composition rule (ADR-0006; adds a rule; G-5 A, G-6 A, Q-G1 A, Q-A1 A)

- Services, the worker's job code and the API depend on one provider-neutral calendar-provider
  interface. It declares link (authorization request and code exchange), refresh, revocation, and
  the event operations EKO-5-02 and EKO-5-03 fill in: create under a caller-chosen identifier,
  update conditional on a version, delete, read by identifier, and list marked events. Its types
  name no provider, host, scope string or provider field.
- The interface and its neutral value types live in `backend/app/integrations/`, outside the
  Google adapter. The Google adapter is the interface's only implementation and lives in its own
  package under `backend/app/integrations/`. Every Google host, scope string, field name and error
  reason code lives in that package and nowhere else under `backend/app/`.
- Only `backend/app/main.py` and `backend/app/worker.py` name the Google adapter, each to build
  the one provider and hand it inward. No other module under `backend/app/` imports the adapter or
  names its module path in a string, and no import path is ever taken from configuration or from
  a request.
- The running application offers exactly one provider, Google. Its configured provider name is
  read in `backend/app/core/settings.py` from a closed set holding only `google`; any other value
  stops `backend` and the worker at start. No request carries a provider. A test provider exists
  only in the tests' own wiring under `backend/tests/`.
- No row is added to the layer table: ADR-0001 already lets `services` depend on `integrations`,
  and `integrations` may not depend on `services`, `data`, `api` or `auth`. The composition rule
  above is enforced by a whole-tree static test (ADR-0006-C28), not by `scripts/layer-check.sh`.
- Every ADR-0006 rule (scope, marker, event content, change detection, conflict, retry, erasure,
  logging) binds the Google adapter and the code that calls it, whatever the interface hides.

### 2. The link record names no provider (ADR-0006; fits *Token storage* as written; C-1, Q-A2 A)

- The link record and the link transaction hold no provider name. *Token storage*'s list is
  unchanged. A later decision that adds a provider adds the column by an expand migration
  (ADR-0002) and the item by an addendum to this decision.

### 3. A relink waits for the confirmation of an earlier revocation (ADR-0006; adds a rule; Q-A3 A)

- After an unlink, until Google confirms the revocation of the unlinked token or answers that the
  grant is no longer valid, the owner's link is "unlinked" and still holds that token for the
  revocation only. A link or relink started by that owner in that time is refused, stores nothing
  and creates no link transaction. The owner is told to try again later, with no token, no Google
  message and no customer value.
- Once the revocation is confirmed, or Google answers that the grant is no longer valid, the
  token is deleted and the owner may link again.
- Each staff member therefore keeps at most one link record and at most one stored token, and the
  list of *Token storage* is unchanged.

### 4. The retry of a revocation is a job, and the link row holds no retry state (ADR-0006; within *Background work*; Q-A4 A)

- A revocation that fails at unlink is retried by the worker as a job of the job queue held in the
  application database (*Background work*). The job names the link by record identifier and holds
  its retry schedule. It holds no token, no Google message and no customer value. The worker reads
  the token from the link row when the job runs.
- This task creates the job queue's table. EKO-5-02 extends it by expand migrations. No retry
  attempt count, next-attempt instant or error is stored on the link row.
- The retry cadence is that of *Retry*: after 30 seconds, then with the wait doubling up to 15
  minutes, then every 15 minutes, and at least as long as Google asks after a rate-limit answer.

### 5. The link check before polling exists (ADR-0006; adds a rule; C-2 A)

- Until polling (*Change detection*) is built, the worker checks each link whose state is
  "linked" at least every 2 minutes by refreshing its access token at Google's token endpoint. A
  check is the only Google request it makes for a link. The access token it obtains is held in
  memory only and is not stored. "Obtain a new one from the refresh token when it expires"
  (*Token storage*) also covers a refresh made for this check.
- A refresh Google refuses as an invalid grant is lost access, as *Token storage* says: the link
  state becomes "access lost", the instant it was lost is set, and the token is deleted. A token
  the key in use cannot decrypt is handled as *Token storage* says: the link becomes "access
  lost" and the token is kept. Every other failure (Google unreachable, a server error, a rate
  limit) changes nothing, and the next check runs again.
- A successful check sets the instant the link was last used successfully. Links that are
  "unlinked", "access lost" or "held unused" are not checked, and a token awaiting revocation is
  used for the revocation only.
- No status read and no page load sends a request to Google.
- When polling is built, its read at least every 2 minutes also serves as this check.

### 6. The link tables are not owned tables; their subject columns refer to the staff member (ADR-0003 and ADR-0005; adds rules; Q-A5 A, Q-A6 A)

- The link table and the link-transaction table are not owned tables in the sense of the ADR-0003
  addendum of 2026-11-17, and no visibility scope applies to them. Every `data` function that
  serves a request on them takes the caller's subject as a required parameter with no default and
  applies it in its statement. A request value never sets or selects the subject. The worker's
  reads across links serve no request. No function is added to the closed system-read list.
- Link, relink and unlink need `rep`. An account holding `manager` without `rep`, or only
  `administrator`, is refused with 403 and nothing is stored. A caller holding `rep` and `manager`
  links only its own calendar. The status read needs `rep` in the same way (Q-G3 A). The
  operations are CRM-data class (ADR-0003 addendum of 2026-11-16) and none is marked non-CRM, so
  an administrator-only account is also refused by the CRM gate.
- Each table's subject column is named with the `_subject` suffix (proposed names:
  `calendar_link.owner_subject` and `calendar_link_transaction.owner_subject`). Each is added to the
  retention's reference set in the same release (ADR-0005-C21). A rep's display-name copy is
  therefore kept while that rep has a link record or a live link transaction.
- Column categories: subject, encrypted token, link state and instants are PD-S3; the granted
  scope is not personal data; the link transaction's `state`, PKCE verifier and session hash are
  PD-S3 under *What may appear in logs* (never written). No category is added.

### 7. Two readings of the accepted text, recorded from the implementation (ADR-0006; human's implementation decisions 3 and 4 of 2026-12-04 on #328)

These two readings were decided by the human on 2026-12-04 on Issue #328, during implementation.
They were not decided at gate 1 or gate 2. They are recorded here so that the registry matches the
artifact.

- **The worker polls the job queue (decision 4).** *Background work* says the queue uses
  "`LISTEN`/`NOTIFY` to wake the worker". The accepted reading is that the worker polls the queue
  and `LISTEN`/`NOTIFY` is not built. The bound this gives: at most 60 seconds pass between a job
  falling due and the worker seeing it. A later task may add `NOTIFY` as a wake-up without
  changing the queue's contract: the job record, how a job names its record, and the retry
  schedule it holds. This reading covers the jobs this task creates. *Change detection*'s "reads
  the queue at least every 10 seconds" and its 15-second bound on the first attempt are unchanged
  and still bind the visit jobs of EKO-5-02.
- **The stored link state does not yet admit "held unused" (decision 3).** *Token storage* lists
  "held unused" among the link states. The constraint on the stored state admits only "linked",
  "access lost" and "unlinked" until the relink comparison is built (EKO-5-02/EKO-5-06, G-1 A).
  That task widens the constraint by an expand migration (ADR-0002). *Token storage*'s list of
  states is unchanged. This task's code never sets "held unused".

## Assumptions added to *Assumptions about Google* (unproven)

| # | Assumption | Rests on | Rule that depends on it |
|---|---|---|---|
| A-22 | Google's token endpoint accepts a refresh of one grant every 2 minutes (about 720 a day per grant, about 7,200 a day for ten reps) without throttling or ending the grant | Google's OAuth 2.0 documentation; no stated per-grant refresh limit | Section 5 |
| A-23 | Revoking a refresh token ends that user's whole grant to the client, tokens of an earlier consent included | Google's OAuth 2.0 documentation on token revocation | Section 3; *OAuth flow and scope* (a refused relink of the account already linked ends the working link, which the next check finds as lost access) |

## Options considered

### Q-A1, where the interface lives

| Option | Cost | Closes off |
|---|---|---|
| **A. A provider-neutral module under `backend/app/integrations/`, the Google adapter in its own package beside it** (recommended) | The split inside one layer is invisible to `scripts/layer-check.sh` and to ruff's per-layer bans, so a whole-tree static test (C28) carries it. | Nothing. |
| B. A port in `backend/app/domain/` | ADR-0001 says `domain` "knows no storage, transport or external system"; refresh, revocation, rate-limit waits and unreachable-provider answers are transport concerns, so the port stretches that line, or ADR-0001 needs an addendum. | Keeping `domain` free of external-system concepts. |

### Q-A2, a provider name on the link record (C-1, G-6)

| Option | Cost | Closes off |
|---|---|---|
| **A. No provider column; the application offers one provider** (recommended) | A later provider adds a column by an expand migration and an addendum. | Nothing. |
| B. A provider column holding `google` | A sixth item in *Token storage*'s closed list: a declared deviation (`adr-deviation`), for a column whose value is the same in every row. | Nothing, but it adds a deviation with no use today. |

### Q-A3, a relink while a revocation is unconfirmed

| Option | Cost | Closes off |
|---|---|---|
| **A. The relink is refused until the earlier revocation is confirmed** (recommended) | A rep who unlinks while Google's revocation endpoint fails cannot relink until a retry succeeds, which can take up to 15 minutes after Google recovers. | Nothing. |
| B. The relink proceeds; the old token is kept for its revocation in a separate record | A second token-bearing record per rep beside the link: a declared deviation from *Token storage*. If the rep relinks the same Google account, the delayed revocation can end the new grant too (A-23), and the next check finds the new link lost. | One stored token per rep. |
| C. The relink replaces the old token and abandons its revocation | The grant stays at Google until it expires (7 days in testing mode) or the rep removes it: a declared deviation from "retried ... until Google gives one of those answers". | A revocation the application keeps trying to complete. |

### Q-A4, where the retry state of a revocation is kept

| Option | Cost | Closes off |
|---|---|---|
| **A. A job of the job queue that *Background work* decides, created by this task** (recommended) | The queue table's first shape is set before EKO-5-02's per-visit ordering needs are built; EKO-5-02 extends it by expand migrations. | Nothing. |
| B. A narrow revocation-retry table | Within *Background work* read loosely ("a job queue"); EKO-5-02 then builds the general queue and this table is folded in by a contract migration. | One queue. |
| C. Attempt count and next-attempt instant on the link row | Items outside *Token storage*'s closed list: a declared deviation. | Keeping the link record to its list. |

### Q-A5, the subject columns of the link tables

| Option | Cost | Closes off |
|---|---|---|
| **A. Both named with `_subject` and added to the reference set** (recommended) | A rep's display-name copy is kept while the rep has a link record. A leaver's "access lost" record keeps it until the leaver's link record is removed. | Nothing. |
| B. Named `subject` like the session table, and declared non-referring | The ADR-0005 naming rule gets an exception: a declared deviation. | Nothing. |

### Q-A6, owned tables

| Option | Cost | Closes off |
|---|---|---|
| **A. Not owned tables; every request-serving function takes the caller's subject** (recommended) | A rule enforced by K-03's tests, not by the ADR-0003-C35 check. | Nothing. |
| B. Owned tables under a visibility scope | A manager's all-records scope would reach every rep's link; the worker's check reads tokens across owners, which ADR-0003-C35 and the closed system-read list do not allow: a declared deviation. | The manager's view of a link state staying a decision of EKO-5-04. |

### Q-A7, accept this addendum text

A (recommended): accept. B: reject. If rejected, the interface and the composition rule bind only
this task's criteria and not EKO-5-02..EKO-5-06; *Token storage*'s two bullets conflict on every
relink during a pending revocation; and the link check's use of the refresh is unwritten.

## Addendum text — ADR-0006

> ### <acceptance date> — Linking a calendar: the provider-neutral interface, the link record, the relink during a pending revocation, the revocation retry and the link check
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-5-01, Issue #328).
>
> **What it adds.** From this date:
>
> - **Interface.** Services, the worker's job code and the API reach Google only through one
>   provider-neutral calendar-provider interface (link, refresh, revocation, and the event
>   operations: create under a caller-chosen identifier, update conditional on a version, delete,
>   read by identifier, list marked events). The interface and its neutral types live in
>   `backend/app/integrations/`, outside the Google adapter. The Google adapter is its only
>   implementation, in its own package under `backend/app/integrations/`, and holds every Google
>   host, scope string, field name and error reason code. Only `backend/app/main.py` and
>   `backend/app/worker.py` name the adapter. No module imports it by a path taken from
>   configuration or a request. The configured provider name is read in `settings.py` from a
>   closed set holding only `google`; any other value stops `backend` and the worker at start. No
>   request carries a provider. Every rule of this decision binds the adapter and its callers.
> - **The link record names no provider.** *Token storage*'s list is unchanged.
> - **Relink during a pending revocation.** From an unlink until Google confirms the revocation
>   or answers that the grant is no longer valid, the owner's link is "unlinked" and holds the
>   token for the revocation only. A link or relink started by that owner in that time is
>   refused, stores nothing and creates no link transaction.
> - **The revocation retry is a job.** It names the link by record identifier and holds its retry
>   schedule, and no token, Google message or customer value. No retry state is stored on the
>   link row. This task creates the job queue's table.
> - **The link check.** Until polling is built, the worker refreshes the access token of each
>   "linked" link at least every 2 minutes. That refresh is the only Google request it makes for
>   a link, and the access token stays in memory. A refresh refused as an invalid grant is lost
>   access under *Token storage*. A token the key in use cannot decrypt makes the link "access
>   lost" and is kept. Every other failure changes nothing. A successful check sets the instant
>   the link was last used successfully. "Unlinked", "access lost" and "held unused" links are
>   not checked. No status read or page load sends a request to Google. Polling, once built,
>   also serves as this check.
> - **Who links.** Link, relink, unlink and the link-status read need `rep`. An account without
>   `rep` is refused with 403 and nothing is stored. The operations are CRM-data class.
> - **The link tables** are not owned tables. Every `data` function serving a request on them
>   takes the caller's subject as a required parameter with no default. No function is added to
>   the closed system-read list.
> - **Assumptions A-22 and A-23** are added to *Assumptions about Google* as the draft states them.
> - **Reading of *Background work*: the worker polls.** The worker polls the job queue, and
>   `LISTEN`/`NOTIFY` is not built. At most 60 seconds pass between a job falling due and the
>   worker seeing it. A later task may add `NOTIFY` as a wake-up without changing the queue's
>   contract. *Change detection*'s 10-second queue read and its 15-second bound on the first
>   attempt are unchanged and bind the visit jobs. Decided by the human on 2026-12-04 on Issue
>   #328 (implementation decision 4), not at gate 2.
> - **Reading of *Token storage*: "held unused" is not yet a stored state.** Until the relink
>   comparison is built, the constraint on the stored link state admits only "linked", "access
>   lost" and "unlinked". The task that builds the comparison widens it by an expand migration.
>   The list of states is unchanged. Decided by the human on 2026-12-04 on Issue #328
>   (implementation decision 3), not at gate 2.
>
> **New controls ADR-0006-C28..C32** (table below). This adds rules and restates none, so it is
> not a deviation. Every other rule and control of this decision is unchanged.
>
> **Why.** EKO-5-01 builds linking first and puts every Google call behind an interface that
> EKO-5-02..EKO-5-06 must reuse. The layer table cannot say which modules may import one package
> of a layer. *Token storage* gives opposite outcomes for a relink during a pending revocation,
> and its closed list leaves no room for retry state on the link row. Without polling, only a
> refresh can reveal a revoked grant. Approved by the human at gate 1 of EKO-5-01 on
> <acceptance date> (Issue #328); the text is that of
> [`EKO-5-01-calendar-link-adr0006-adr0005-addendum-draft-2026-12-04.md`](EKO-5-01-calendar-link-adr0006-adr0005-addendum-draft-2026-12-04.md).

## Addendum text — ADR-0005

> ### <acceptance date> — The link subjects in the reference set; the items of a link and a link transaction
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-5-01, Issue #328).
>
> **What it adds.** From this date:
>
> - The reference set of the addendum of 2026-11-22 also holds `calendar_link.owner_subject` and
>   `calendar_link_transaction.owner_subject`. ADR-0005-C21 holds for each of them. The
>   retention's reference read also reads these two tables. They are not owned tables, and the
>   closed system-read list is unchanged.
> - A link's subject, encrypted refresh token, state and instants are **PD-S3**. Its granted scope
>   is not personal data. A link transaction's subject, session hash, OAuth `state` and PKCE
>   verifier are **PD-S3**, and its `state`, verifier and session hash are never written to a log
>   (*What may appear in logs*). No category is added.
>
> This adds items and rules and restates none, so it is not a deviation. Every other rule and
> control of this decision is unchanged.
>
> **Why.** The addendum of 2026-11-22 has the task that adds a `_subject` column name it at its
> gate 1, and *Classifying columns* has each new column named against a category. Approved by the
> human at gate 1 of EKO-5-01 on <acceptance date> (Issue #328).

## Controls

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C28 | A static test reads every file under `backend/app/`: outside the Google adapter's package, `backend/app/main.py` and `backend/app/worker.py`, no module imports the adapter in any import form or names its module path in a string, and outside the adapter no module contains a Google host, the scope string or a Google field name; a fixture module with one planted violation of each kind fails, and the same lines inside the adapter pass. The link, status and unlink services and the worker's link check run end to end against a test provider injected in the tests' wiring, and no outbound connection is opened. |
| ADR-0006-C29 | A configured provider name other than `google`, empty included, stops `backend` and the worker at start, and `google` starts them; a link request carrying a `provider` field, `google` included, is answered 422; after `alembic upgrade head` the link table and the link-transaction table have no column naming a provider. |
| ADR-0006-C30 | Link start, completion, unlink and the status read answer 403 to an account holding `manager` without `rep` and to an administrator-only account, and store nothing; an account holding `rep` and `manager` links its own calendar; rep B's status answer is byte-equal (status, body, headers other than `Eko-Correlation-Id`) whether rep A has no link, a working link or a lost one; no operation accepts a subject in its request; the reference set held in the code and in the test holds both link subject columns. |
| ADR-0006-C31 | With the clock fixed, against the test double: each "linked" link is refreshed at least once in every 2 minutes; a refresh answered as an invalid grant makes the link "access lost", sets the instant it was lost and deletes the token; a server error, a rate limit and an unreachable double change no link; "unlinked", "access lost" and never-linked owners get no request; no status read sends a request to the double; the double records only token, refresh and revocation requests. |
| ADR-0006-C32 | Against the test double: an unlink whose revocation the double fails leaves the link "unlinked" with its token, and a job naming the link by identifier, holding no token, retries it after 30 seconds, doubling to 15 minutes, then every 15 minutes, until the double confirms or answers the grant invalid, when the token is deleted; while it waits, a link or relink by that owner is refused, stores nothing and creates no link transaction, and the token is sent in no request but the revocation; after the confirmation the owner links again; the link table holds no retry column. |

## Open questions for gate 1

- **Q-A1, where the interface lives.** A, recommended: a neutral module in `integrations`, the
  Google adapter in its own package. B: a port in `domain`.
- **Q-A2, a provider name on the link record (C-1, G-6).** A, recommended: none. B: a provider
  column, a declared deviation from *Token storage*.
- **Q-A3, a relink while a revocation is unconfirmed.** A, recommended: refused until confirmed.
  B: proceeds, with a separate pending-revocation record (deviation). C: abandons the revocation
  (deviation).
- **Q-A4, the revocation's retry state.** A, recommended: a job of the job queue, whose table this
  task creates. B: a narrow revocation-retry table. C: on the link row (deviation).
- **Q-A5, the link subject columns.** A, recommended: `_subject` names in the reference set. B:
  `subject` names, declared non-referring (deviation).
- **Q-A6, owned tables.** A, recommended: not owned; caller's subject required. B: owned
  (deviation from ADR-0003-C35).
- **Q-A7, accept this addendum text** (A, recommended), or reject it (B).
