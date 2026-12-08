# EKO-5-02 — Mirroring app visits into the owner's calendar: the worker's visit read, the event record, the interim answers while reading back is unbuilt, and the held link — ADR-0006, ADR-0003 and ADR-0005 addendum draft — 2026-12-07

**Status:** Draft — scope approved at Gate 1 (human, 2026-12-07, all recommended options Q-A1..Q-A10); appended to the ADRs at gate 3
<!-- Only a human changes this status. The "Addendum text" sections below are appended to ADR-0006,
ADR-0003 and ADR-0005 as dated addenda (date = human acceptance) in this task's gate-3
documentation PR. This file is never itself appended to or edited inside an accepted text.
Numbering, as of 2026-12-07 on the head of PR #338 (3f9cead): ADR-0006 ends at C32 (C28..C32 from
the EKO-5-01 draft), ADR-0003 at C54, ADR-0005 at C27. The new controls are ADR-0006-C33..C38,
ADR-0003-C55 and ADR-0005-C28. If another addendum takes one of these numbers first, they are
renumbered and the substance is unchanged. -->

## Context

EKO-5-02 (Issue #329) mirrors app visits into the owner's primary Google calendar: create, update
and delete, with the Unsynchronised flag and the retry. The human answered C-1, C-2 and C-3 with A
on 2026-12-07. The texts below are written for the recommended option of every question in this
draft (Q-A1..Q-A9). The Story's G-1..G-4 and the Analyst's Q-1..Q-6 are separate gate-1 questions.

What the accepted decisions already settle:

- ADR-0006 *Background work*: "A job names the visit, owner or link it concerns by record
  identifier, never by a customer field value, and reads the current data when it runs. Jobs of
  one visit run one at a time, in the order they were queued." "The record of an event (its
  identifier and the owner in whose calendar it is created) is written in the same transaction
  that queues its create, before the first attempt."
- ADR-0006 *Event content*, *Recognising the application's events*, *Retry of Unsynchronised
  visits* (trigger, cadence, suspension, *No second event*, *Answers that end a job*, *Removals not
  carried out*) and *Logging*.
- ADR-0006 *Change detection*: "reads the queue at least every 10 seconds, so the first attempt
  starts no later than 15 seconds after the commit".
- ADR-0005 *Classifying columns*: every new column is named against a category. PD-C4 holds "the
  visit's customer and owner, its times, state and flags". ADR-0005 addendum of 2026-11-22: a
  column holding a staff subject ends in `_subject` and joins the reference set in the same
  release.
- The EKO-5-01 ADR-0006 addendum draft (approved at gate 1 of EKO-5-01, 2026-12-04), section 1:
  the provider-neutral interface "declares ... the event operations EKO-5-02 and EKO-5-03 fill in";
  section 4: "EKO-5-02 extends [the job queue's table] by expand migrations"; section 7: the
  polling reading "covers the jobs this task creates", and the 10-second read and the 15-second
  bound "still bind the visit jobs of EKO-5-02"; "held unused" is added "by an expand migration"
  by the task that builds the relink comparison.

What they leave open, or what the human's answers change:

1. **The worker cannot read a visit or its customer under ADR-0003 as it stands.** The addendum of
   2026-11-17: "Every `data` function that reads or changes rows of an owned table takes that
   scope as a required argument with no default". The addendum of 2026-11-22 allows, without a
   scope, only the closed system-read list, whose functions read "an owned table only to test
   whether a row refers to a subject" and return "no column of an owned table". It also says
   "`OwnedBy` and `AllRecords` stay built only from a caller value", and its *Why*: "The retention
   run has no caller, so it cannot hold a scope, and making one for it would make 'all records'
   obtainable without a caller." A visit job has no caller and must read the visit (owner, times,
   state, own address) and its customer (name, address, primary phone) when it runs (ADR-0006).
2. **Where the Unsynchronised flag lives, and who sets it when the owner has no working link.**
   The EKO-5-01 draft, section 6: every `data` function serving a request on the link table "takes
   the caller's subject". A manager's archive (EKO-4-06) cancels another rep's visits, so a
   request-time read of the owner's link would select a subject other than the caller's.
3. **C-2 A departs from four accepted rules** while reading back (EKO-5-03) and the deletion
   prompt (EKO-5-04) are unbuilt: *Read before write* ("the Google date, time and duration win and
   are applied to the visit"; a refused write "goes back to the read"), *Answers that end a job*
   (an update answered deleted or absent "counts under VIS-11"), and *No second event* (an "already
   exists" answer showing the event cancelled "counts as a deletion in Google (VIS-11)"). A
   deviation that is not recorded lets the registry drift from the artifact.
4. **C-3 A departs from *Relinking a different Google account* and *Ownership*.** ADR-0006: "At
   every link and relink, before any change is sent or read, the backend lists, in the newly linked
   primary calendar, the live events carrying this environment's marker". C-3 A uses a first link
   with no confirmed event without that list, and keeps a relink by an owner with a confirmed
   event held, with no comparison and no choice. How the hold is stored is open (EKO-5-01 section
   7). In testing mode every grant expires after 7 days (*Testing mode*), so every owner relinks
   at least weekly. Under C-3 A, mirroring therefore stops for an owner at their first relink after
   their first confirmed event, and stays stopped until EKO-5-05 / EKO-5-06.
5. **The polling reading of EKO-5-01 does not cover visit jobs.** *Background work* says the
   worker is woken by `LISTEN`/`NOTIFY`, and EKO-5-01 section 7 records that reading only for the
   link jobs.
6. **A refused deletion for a cancellation or an archiving** must be "recorded as not carried out",
   "shown to the owner of that calendar and to the manager" and "taken up again ... at each link or
   relink of that calendar and at least every 24 hours" (*Removals not carried out*). The Story
   defers the notice only under its erasure line, and has no screen.
7. **The transfer mark.** The ADR-0006 addendum of 2026-12-03: the mark "is read by no operation
   until EKO-5-06". The Analyst's Q-4 A ("a visit carrying an EKO-3-07 transfer mark ... sends
   nothing") needs a job to read it.
8. **The visits planned before the release (the Analyst's Q-3 A)** cannot be queued by a
   migration: the event identifier needs the environment identifier, and `migrate` never receives
   the calendar settings (`backend/app/core/settings.py`, `CalendarSettings`: "`migrate` never
   receives these").

## Decision (proposed)

### 1. The worker's visit read: a closed calendar-sync read list (ADR-0003; restates C35, a declared deviation; Q-A1 A)

- The closed system-read list of the addendum of 2026-11-22 is joined by a second closed list, the
  **calendar-sync read list**. It holds three functions: `read_sync_visit`, `end_stopped_jobs` and
  `queue_unmirrored_visits`. The allowed columns are what *Event content* and the job's own rules
  need: the visit's owner, start, end, own address and cancelled state, whether its customer is
  archived, and the customer's name, address (street and number, postal code, post office or town,
  country) and the phone of its primary contact. No function on the list writes a row of an owned
  table or takes a visibility scope.
- `read_sync_visit` reads, by the identifier of one visit named by a job's event record, only the
  allowed columns.
- Two whole-table reads are permitted, by name only: `end_stopped_jobs` (joins every event record
  to its visit's owner and transfer mark, and ends the stopped jobs) and `queue_unmirrored_visits`
  (scans every open planned visit at the release, Q-A9, and queues their jobs). Each reads only the
  allowed columns, writes no owned row, and returns only a count or identifiers. No row content
  leaves the function.
- It is reached only from the worker's job code. A listed function imported by a module under
  `backend/app/api/` or `backend/app/auth/`, or by a service a request reaches, fails ADR-0003-C35.
- No `OwnedBy` or `AllRecords` is built for the worker. Every other function on an owned table is
  unchanged.
- Adding a function to the list, or another whole-table read to it, is a gate-1 decision of the
  task that adds it, on the Architect's impact map, as for the system-read list.

### 2. The flag and the event record live outside the owned tables (ADR-0006, ADR-0005; Q-A2 A, Q-A3 A)

- The Unsynchronised flag of a visit is held in a per-visit record outside the visit table
  (proposed `visit_calendar_sync`). It is not an owned table. A visit's read and list return the
  flag through the visit's own scoped statement. A visit with no such record is not flagged.
- The event record (proposed `calendar_event`) is not an owned table and serves no request. The
  visit's `data` functions write it in the transaction that changes the visit, and the worker
  reads and changes it.
- A visit write never reads the link table. The worker sets the flag when it finds that a job's
  owner has no working link, when Google fails or refuses the job, and when a job is not
  confirmed within 1 minute of its commit. It clears the flag only when it confirms a job of the
  visit and no later job of that visit is queued.
- Column names and categories are those of *Schema and categories* below. A column outside that
  list returns to the Architect before it is added.

### 3. The interim answers while reading back is unbuilt (ADR-0006; declared deviation, interim; C-2 A, Q-A4 A)

Until EKO-5-03 builds reading back and EKO-5-04 the deletion prompt, and only then lifted by their
gate 1:

- An update job reads the event first. When the read shows the start or end differing from the
  last synchronised values while `updated` is not the application's own write, shows the event
  cancelled, or finds it absent, the job writes nothing and ends. The visit stays flagged, and no
  other field of the visit changes. No Google change is applied to the visit, and nothing counts
  under VIS-11.
- A conditional write refused because the version changed since the read ends the job in the same
  way. It does not go back to the read.
- A retried create answered "already exists" whose event is cancelled ends the job in the same way.
  The record stays pending. An event that is live but carries a foreign marker or no marker is left
  untouched, and the job ends in the same way.
- A deletion answered deleted or absent counts as done (Q-6 A), except after a create of that
  identifier that was sent and never answered. Then the job reads the event again at its next
  retry step, deletes it if it is there, and counts as done only when that read also finds it
  deleted or absent. This is the *Answers that end a job* exception, which applies to every
  deletion and not only to an erasure.
- Every other accepted rule of *Conflict rule* is unchanged. An application cancellation stays
  final against a Google change.

### 4. Links used without the relink comparison (ADR-0006; declared deviation, interim; C-3 A, Q-A5 A)

Until EKO-5-05 / EKO-5-06 build the comparison and the *Ownership* hold:

- When a link is completed and its owner has no confirmed event record, the link is used at once.
  The owner's suspended jobs then run in queue order with the visits' latest data. No list of the
  calendar is made, and *Ownership* is not checked.
- When a link is completed and its owner has at least one confirmed event record, the link is
  stored as **"held unused"**. The link-state CHECK is widened by an expand migration (EKO-5-01
  section 7). A held link is not checked (EKO-5-01 section 5). The owner's jobs stay suspended,
  their visits stay flagged, and nothing is sent.
- The link-status read reports a held link as a new status value `held`. The single-page
  application's contract types and shell notice gain that value. The wording is decided in this
  task's frontend part.
- **Stated consequence.** In testing mode an owner relinks at least every 7 days. From that relink
  on, until EKO-5-05 / EKO-5-06, none of that owner's changes reach Google. This is accepted for
  the synthetic-data pilot only.

### 5. Visit jobs and the worker's cadence (ADR-0006; extends the EKO-5-01 reading; Q-A6 A)

- The visit jobs are rows of the job queue created by EKO-5-01. Their kinds are `create_event`,
  `update_event` and `delete_event`. Each names its event record by identifier, and holds no
  customer value, event content or provider message.
- Each job reads the current visit and event record when it runs. A job whose operation no longer
  applies (a create for a visit cancelled before the create was sent; a delete of an event never
  sent) sends nothing and ends.
- The order of one visit's jobs is total, ties at one instant included. A job does not start while
  an earlier job of the same visit is unended.
- The worker polls the queue, and `LISTEN`/`NOTIFY` is not built. EKO-5-01's reading extends to
  the visit jobs on these terms: the worker reads the queue for visit jobs at least every 10
  seconds, whatever the link jobs' wait (at most 60 seconds), and the 15-second bound on the first
  attempt holds. The time a pass spends on link checks, revocations and other visits' requests
  never delays the first attempt of a newly committed visit job past 15 seconds.
- The retry cadence and the rate-limit wait are those of *Retry* (`retry_wait` of EKO-5-01).

### 6. Additive provider outcomes (ADR-0006; fits the EKO-5-01 section 1 as written; C-1 A)

- The interface gains four neutral outcomes for event operations: "already exists", "version
  refused", "gone" (deleted or absent) and "rejected" (a refusal that cannot succeed on retry, a
  rate limit excluded). `read_event` is implemented. No existing signature, type or outcome
  changes.
- Only event operations raise the new outcomes. Link, refresh and revocation keep their mapping
  (`GrantRefused`, `ProviderUnavailable`), so ADR-0006-C31 and C32 are unchanged.
- `list_events` stays unimplemented (EKO-5-03), unless the human reopens C-3.

### 7. Removals not carried out: recorded and taken up, notice deferred (ADR-0006; declared deviation, interim; Q-A7 A)

- A deletion for a cancellation or an archiving that Google refuses (not a rate limit) is
  recorded as not carried out on its event record. It is taken up again as a new `delete_event`
  job every 24 hours while the link works. It is
  carried out once Google confirms the deletion or answers that the event is deleted or absent.
- Showing it to the owner and the manager is deferred to the Google Calendar screen task (P2). Until
  then the visit stays flagged, and no notice exists.
- The declared deviation from *Removals not carried out* covers two parts: the notice to the owner
  and the manager, and the take-up "at each link or relink of that calendar". Under C-3 A a removal
  not carried out implies a confirmed event record, so every later link is stored `held_unused`
  and no take-up happens at link time. The notice part is interim until the Google Calendar
  screen task (P2); the link-time take-up part is interim until the relink hold is lifted
  (EKO-5-05 / EKO-5-06).

### 8. The transfer mark is read as a stop, and only as a stop (ADR-0006 addendum of 2026-12-03; changes one sentence, declared; Q-A8 A)

- A visit job reads whether its visit has a `visit_calendar_transfer` row. If it has one, or if
  the event record's owner is not the visit's current owner, the job sends nothing to any calendar
  and ends, and the visit is flagged. Nothing else reads the mark. The mark is never written,
  deleted or acted on, and its meaning stays EKO-5-06's.

### 9. Visits planned before the release are queued by the worker, not by a migration (ADR-0006, ADR-0004; Q-A9 A, applies only under the Analyst's Q-3 A)

- After its revision check, the worker queues, once and idempotently, a create (event record and
  job in one transaction) for each visit that is not cancelled, has not ended, and has no event
  record. It does so through the calendar-sync read list. No migration writes an event record or
  a job.

### 10. The environment identifier (ADR-0006 *Recognising the application's events*; fits)

- The environment identifier is a required calendar setting of `backend` and the worker, read in
  `settings.py`. It is not a secret, it differs per environment, and it is stable. Changing it
  makes every existing event unrecognised. The event identifier keeps the prefix form of the
  ADR-0006 addendum of 2026-10-29 (Q-01).

## Schema and categories (ADR-0005-C1; proposed names)

Migration `0016`, `down_revision = "0015"` (PR #338). Expand only: two new tables, and two CHECK
constraints widened. The previous release (EKO-5-01) writes only `revoke_link` and the three old
link states, so it runs on the new schema unchanged.

| Column | Category (ADR-0005) |
|---|---|
| `calendar_event.id` | not personal data (opaque identifier) |
| `calendar_event.visit_id` (to `visit`, no cascading action) | PD-C4 (the record's visit link) |
| `calendar_event.owner_subject` | PD-C4; `_subject` suffix; joins the reference set (ADR-0005-C21) |
| `calendar_event.event_id` | not personal data beyond the visit identifier (ADR-0006 *Event content*, `id`) |
| `calendar_event.state` (`pending`, `confirmed`, `deleted`, `removal_not_carried_out`) | PD-C4 (a flag of the visit's event) |
| `calendar_event.create_sent_at` | PD-C4 |
| `calendar_event.confirmed_at` | PD-C4 |
| `calendar_event.synced_starts_at`, `calendar_event.synced_ends_at` | PD-C4 (the last synchronised times, ADR-0006 addendum of 2026-10-29, R-11) |
| `calendar_event.written_updated_at` (the `updated` instant Google returned for the application's last write) | PD-C4 |
| `calendar_event.created_at` | PD-C4 |
| `visit_calendar_sync.visit_id` (primary key, to `visit`, no cascading action) | PD-C4 |
| `visit_calendar_sync.unsynchronised` | PD-C4 ("the visit's ... flags") |
| `background_job.kind` widened by `create_event`, `update_event`, `delete_event` | not personal data |
| `background_job.record_id` (now also an event record's identifier) | not personal data |
| a per-visit order column, if one is added | not personal data |
| `background_job.due_at`, `background_job.created_at` | PD-S3 for link jobs, as before; PD-C4 for visit jobs (instants of a visit change and its retries) |
| `calendar_link.state` widened by `held_unused` | PD-S3 (unchanged category) |

No column holds a customer field value, event content or a provider message. No category is added.

## Options considered

### Q-A1 — How the worker reads a visit and its customer

| Option | Cost | Closes off |
|---|---|---|
| **A. A closed calendar-sync read list, reached only from the worker's job code; ADR-0003-C35 restated** (recommended) | A declared deviation restating C35; a second closed list in the check. | Nothing. |
| B. The worker builds `OwnedBy(<record owner>)` | A deviation from "built only from a caller value"; the worker gets the owner's whole scope, every table, not the event fields. | Scopes as a caller-only concept. |
| C. Event content captured at queue time into the job | Against ADR-0006 "jobs carry identifiers only ... reads the current data when it runs", and puts customer values in job rows (ADR-0005, K-03 M-EKO-5-02-20); a stale copy is sent after two quick edits. | Latest-data catch-up (VIS-7). |

### Q-A2 — Where the flag lives

| Option | Cost | Closes off |
|---|---|---|
| **A. A per-visit record outside the owned tables, joined into the visit's scoped read** (recommended) | One more table. | Nothing. |
| B. A column on `visit` | The worker writes an owned table: Q-A1 widens from a read to a write; `visit` is altered (expand, constant default). | A read-only worker exception. |

### Q-A3 — Who sets the flag when the owner has no working link

| Option | Cost | Closes off |
|---|---|---|
| **A. The worker, at its next pass (within 15 s)** (recommended) | The write's own answer shows the flag as stored before the worker's pass; K-04 reads it after the pass. | Nothing. |
| B. The visit write, in its transaction | Reads the link table for a subject other than the caller's on a manager's archive: an addition to EKO-5-01 section 6. | The link tables read only under the caller's subject. |

### Q-A4 — Recording C-2 A

| Option | Cost | Closes off |
|---|---|---|
| **A. Record section 3 as a declared interim deviation, lifted by EKO-5-03 / EKO-5-04 at their gate 1** (recommended) | A Google change or deletion leaves the visit flagged until those tasks. | Nothing. |
| B. Leave it unrecorded | A silent deviation: the code contradicts *Read before write*, *Answers that end a job* and *No second event*. | Registry fidelity. |

### Q-A5 — How the relink hold is stored and shown (C-3 A)

| Option | Cost | Closes off |
|---|---|---|
| **A. Stored "held unused"; status read answers `held`; the SPA's contract type and shell notice gain it** (recommended) | An expand migration on `calendar_link.state`; a frontend change (type, notice wording) in this task. | Nothing. |
| B. Stored "held unused"; status read answers `linked` | No frontend change; the rep reads "linked" while nothing reaches Google. | Telling the rep. |
| C. No stored state; the worker infers the hold from instants | Against *Token storage* ("held unused" is a link state) and EKO-5-01 section 5 (the held link would still be refreshed): a deviation. | One place that says a link is held. |
| D. Reopen C-3: build the "every confirmed event found, so the link is used" branch now (list marked events; *Ownership* still deferred) | Implements `list_events` here; the "none found" choice stays EKO-5-05. | Nothing; it removes the 7-day stop. |

### Q-A6 — The worker's wake-up for visit jobs

| Option | Cost | Closes off |
|---|---|---|
| **A. Polling, with the visit-job read at least every 10 s; `NOTIFY` not built** (recommended) | Up to 10 s of idle latency; a pass must be bounded so link work cannot starve visit jobs. | Nothing: `NOTIFY` can be added later. |
| B. `LISTEN`/`NOTIFY` as *Background work* states | A held listening connection in the role's budget (ADR-0003-C19); more worker code. | Nothing. |

### Q-A7 — Removals not carried out (cancellation, archiving)

| Option | Cost | Closes off |
|---|---|---|
| **A. Recorded and taken up; the notice deferred to the P2 Google Calendar screen task** (recommended) | A refused removal is invisible to the owner and manager until then. | Nothing. |
| B. Also the notice now (API and screen) | A frontend part and a Polish wording decision. | Nothing. |
| C. Nothing recorded; the job ends and the visit stays flagged | An event with customer data may stay in a rep's calendar with no take-up: a deviation from *Removals not carried out*. | Bounded removal. |

### Q-A8 — Reading the transfer mark (the Analyst's Q-4 A)

| Option | Cost | Closes off |
|---|---|---|
| **A. A job reads the mark only as a stop, and also stops on a record owner unlike the visit owner** (recommended) | One sentence of the accepted addendum of 2026-12-03 changes, declared. | Nothing. |
| B. Compare the record owner with the visit owner only; the mark is unread | After A→B→A the event in A's calendar is updated, although the addendum leaves it "no longer the visit's event" until EKO-5-06. | EKO-5-06's A→B→A meaning. |
| C. The Analyst's Q-4 B: create in the new owner's calendar now | Builds half of *Reassignment (CUS-10)* without the deletion in the old calendar: a deviation. | EKO-5-06's scope. |

### Q-A9 — How visits planned before the release are queued (only under the Analyst's Q-3 A)

| Option | Cost | Closes off |
|---|---|---|
| **A. A one-off, idempotent queueing by the worker after its revision check** (recommended) | Runs under Q-A1's list. | Nothing. |
| B. A data migration | `migrate` holds no environment identifier, so no event identifier can be chosen: not possible without giving `migrate` calendar settings (ADR-0004 change). | Keeping `migrate` free of calendar settings. |

## Addendum text — ADR-0006

> ### <acceptance date> — Mirroring app visits: visit jobs, the event record, the flag, the interim answers, the relink hold, removals not carried out, and the transfer mark as a stop
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-5-02, Issue #329).
>
> **What it adds.** From this date:
>
> - **Visit jobs** are `create_event`, `update_event` and `delete_event` rows of the job queue.
>   Each names its event record, holds no customer value or event content, and reads the current
>   visit when it runs. A visit's jobs are totally ordered and run one at a time.
> - **Cadence.** The worker polls. It reads the queue for visit jobs at least every 10 seconds,
>   and no link work delays a new visit job's first attempt past 15 seconds after its commit.
>   `LISTEN`/`NOTIFY` is not built.
> - **The flag** lives in a per-visit record outside the owned tables, set and cleared only by the
>   worker, and returned by the visit's scoped read. It clears only when a job of the visit is
>   confirmed and no later job of the visit is queued.
> - **Provider outcomes.** Event operations add "already exists", "version refused", "gone" and
>   "rejected". No existing signature or outcome changes, and link operations keep their mapping.
> - **Interim, until EKO-5-03 / EKO-5-04 decide otherwise at their gate 1 (declared deviation from
>   *Read before write*, *Answers that end a job* and *No second event*):** a Google time change, a
>   cancelled or absent event, a refused version, or an "already exists" answer for a cancelled or
>   foreign-marked event ends the job with nothing written, the visit flagged and nothing else on
>   the visit changed. No Google change is applied, and nothing counts under VIS-11. A deletion
>   answered deleted or absent is done, except after a sent and unanswered create, which is read
>   again at the next retry step.
> - **Interim, until EKO-5-05 / EKO-5-06 (declared deviation from *Relinking a different Google
>   account* and *Ownership*):** a link whose owner has no confirmed event is used at once, with no
>   list, and the owner's suspended jobs run in order. A link whose owner has a confirmed event is
>   stored "held unused", and its owner's jobs stay suspended. The link-state CHECK admits
>   `held_unused`. The status read reports it as `held`. In testing mode this stops an owner's
>   mirroring at their first relink after a confirmed event. That is accepted for synthetic data
>   only.
> - **Interim (declared deviation from *Removals not carried out*, notice and link-time take-up):
>   the notice until the P2 Google Calendar screen task; the take-up at link time until the relink
>   hold is lifted (EKO-5-05 / EKO-5-06):** a refused removal for a cancellation or an archiving is recorded
>   and taken up every 24 hours. No notice is shown.
> - **The transfer mark** (addendum of 2026-12-03) is read by a visit job only to stop it: a marked
>   visit, or one whose event record names another owner, gets nothing sent and is flagged. Its
>   sentence "read by no operation until EKO-5-06" reads "read by no operation but a visit job's
>   stop, until EKO-5-06".
> - **Visits planned before <release>** are queued once by the worker, never by a migration
>   (only under the Analyst's Q-3 A).
> - **The environment identifier** is a required, non-secret, stable calendar setting.
>
> **New controls ADR-0006-C33..C38** (table below). Three bullets are declared interim deviations.
> The rest adds rules. Every other rule and control is unchanged.
>
> **Why.** EKO-5-02 mirrors visits before reading back, the deletion prompt and the relink
> comparison exist. The human chose C-1 A, C-2 A and C-3 A on 2026-12-07 (Issue #329). Approved by
> the human at gate 1 of EKO-5-02 on <acceptance date>; the text is that of
> [`EKO-5-02-visit-mirroring-adr0006-adr0003-adr0005-addendum-draft-2026-12-07.md`](EKO-5-02-visit-mirroring-adr0006-adr0003-adr0005-addendum-draft-2026-12-07.md).

## Addendum text — ADR-0003

> ### <acceptance date> — The calendar-sync read list
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-5-02, Issue #329).
>
> **What it restates.** The addendum of 2026-11-22's exception "except a function on the closed
> system-read list" reads "except a function on the closed system-read list or on the closed
> calendar-sync read list". The calendar-sync read list holds three functions. `read_sync_visit`
> reads, by one visit's identifier, only the visit's owner, times, own address and cancelled
> state, its customer's archived state, name, address and primary-contact phone (the allowed
> columns). Two whole-table reads are permitted, by name only: `end_stopped_jobs` and
> `queue_unmirrored_visits`. Each reads only the allowed columns, writes no owned row, and returns
> only a count or identifiers, with no row content leaving the function. No function on the list
> writes an owned row or takes a scope. Adding any further function, or any further whole-table
> read, is a gate-1 decision. A function on the list is reached only from the worker's job code, never from a module under
> `backend/app/api/` or `backend/app/auth/` or from a service a request reaches. `OwnedBy` and
> `AllRecords` stay built only from a caller value. The event record and the per-visit flag record
> are not owned tables. ADR-0003-C35 is restated, and ADR-0003-C55 is added.
>
> **Why.** ADR-0006 has a job read the current data with no caller. Restating an accepted rule
> and control is a declared deviation, following the addendum of 2026-11-22.

## Addendum text — ADR-0005

> ### <acceptance date> — The event record's subject in the reference set; the items of an event record, the flag and visit jobs
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-5-02, Issue #329).
>
> **What it adds.** The reference set also holds `calendar_event.owner_subject`, and
> ADR-0005-C21 holds for it. **PD-C4** also holds an event record's visit link, owner, state and
> instants, and the visit's Unsynchronised flag. The event identifier is not personal data beyond
> the visit identifier. The job queue's instants are PD-C4 for visit jobs. No category is added.
> No column of these tables holds a customer field value. **New control ADR-0005-C28.**

## Controls

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C35 (restated) | Every function under `backend/app/data/` that reads or changes rows of an owned table takes a visibility scope as a required parameter with no default, or is on the closed system-read list or the closed calendar-sync read list held in the check; each list in the check equals the list held in the test; a fixture function on an owned table with none fails; a system-read function returning a column of an owned table fails; a calendar-sync function that writes an owned row, or returns a column outside its stated set, fails; a calendar-sync function that reads a whole table fails unless it is `end_stopped_jobs` or `queue_unmirrored_visits`; a function on the calendar-sync list beyond `read_sync_visit`, `end_stopped_jobs` and `queue_unmirrored_visits` fails; `end_stopped_jobs` or `queue_unmirrored_visits` returning anything but a count or identifiers fails (carrier: `backend/tests/static/test_eko502_adr0003_c35_calendar_sync_list.py`); a function of either list imported by a module under `backend/app/api/` or `backend/app/auth/` or by a request-reached service fails; no module outside `backend/app/data/` refers to an owned table. |
| ADR-0003-C55 | After `alembic upgrade head`, neither the event record table nor the per-visit flag table is in the owned-table set of the check; the worker's job code builds no `OwnedBy` or `AllRecords`; a planted `OwnedBy(...)` in the worker's job code fails. |
| ADR-0005-C28 | `calendar_event.owner_subject` is in the reference set held in the code and in the test; a copy whose subject only that column holds is kept past 180 days after its last login; a whole-table dump of the event record, flag and job tables holds none of a planted customer name, address, phone, e-mail or NIP. |
| ADR-0006-C33 | With the worker running, a visit job committed just after a pass is first attempted no later than 15 seconds after the commit, also while a link check, a revocation and another visit's request are each held at the test double for their full timeout. |
| ADR-0006-C34 | Against the test double, for each interim case of the addendum (Google time change, cancelled, absent, refused version, "already exists" with a cancelled, foreign-marked or unmarked event): zero writes, the job ended, the visit flagged, every other visit column and the visit's notes and actions byte-equal, and no Awaiting decision; a delete answered absent after a sent and unanswered create reads again at the next retry step and deletes an event that appears. |
| ADR-0006-C35 | A link completed by an owner with no confirmed event record runs that owner's suspended jobs in queue order with the latest data; one completed by an owner with a confirmed event record is stored `held_unused`, is not refreshed by the link check, reads `held` on the status read, and sends nothing; the link-state CHECK admits exactly `linked`, `access_lost`, `unlinked` and `held_unused`. |
| ADR-0006-C36 | Event operations answered conflict, precondition failed, not found or gone, and a non-rate-limit refusal raise the four neutral outcomes; a refresh and a revocation given the same answers raise what they raised at 3f9cead; the signatures of `CalendarProvider` and its existing types equal those recorded from 3f9cead. |
| ADR-0006-C37 | A deletion for a cancellation and for an archiving refused with a non-rate-limit answer is recorded as not carried out, queued again every 24 hours while the link works, and cleared once the double accepts it or answers absent; the visit stays flagged until then. |
| ADR-0006-C38 | A visit with a `visit_calendar_transfer` row, and a visit whose event record names an owner other than the visit's, gets no request to any calendar from any visit job and is flagged; the transfer table is byte-equal after every visit job; no module other than the visit-job code reads it. |

## Open questions for gate 1

- **Q-A1, the worker's visit read.** A, recommended: a closed calendar-sync read list (restates
  ADR-0003-C35, declared deviation). B: `OwnedBy` built for the worker (deviation). C: content
  captured at queue time (against ADR-0006 and ADR-0005).
- **Q-A2, where the flag lives.** A, recommended: a per-visit record outside the owned tables. B: a
  column on `visit`.
- **Q-A3, who flags an unlinked owner's change.** A, recommended: the worker within 15 s. B: the
  write itself (extends EKO-5-01 section 6).
- **Q-A4, recording C-2 A.** A, recommended: a declared interim deviation. B: unrecorded.
- **Q-A5, the relink hold (C-3 A).** A, recommended: stored, status `held`, frontend gains it. B:
  stored, status `linked`. C: inferred (deviation). D: reopen C-3 and build the "all found" branch.
  The 7-day consequence holds under A, B and C.
- **Q-A6, wake-up.** A, recommended: polling at least every 10 s for visit jobs. B: `NOTIFY`.
- **Q-A7, removals not carried out.** A, recommended: recorded and taken up, notice deferred. B:
  with the notice now. C: nothing recorded (deviation).
- **Q-A8, the transfer mark.** A, recommended: read only as a stop (one sentence of the 2026-12-03
  addendum changes). B: owner comparison only. C: create in the new owner's calendar.
- **Q-A9, visits before the release (only under the Analyst's Q-3 A).** A, recommended: queued by
  the worker. B: a data migration (not possible without an ADR-0004 change).
- **Q-A10, accept this addendum text** (A, recommended), or reject it (B). If it is rejected, the
  worker cannot read a visit under ADR-0003, and C-2 A and C-3 A stand as silent deviations.

## Corrections

- **2026-12-08 (human decision D-7, recorded on Issue #329).** Q-A7's consequence said a removal
  not carried out is taken up again at each link and every 24 hours. Under C-3 A a link whose owner
  has a confirmed event record is stored `held_unused`, and a removal not carried out implies such
  a record, so the link-time take-up can never happen. Section 7, the ADR-0006 addendum text and
  ADR-0006-C37 now say such a removal is retried every 24 hours only. Nothing else changed.
- **2026-12-08 (human decision D-10, recorded on Issue #329).** The declared deviation from
  ADR-0006 *Removals not carried out* is widened from "notice only" to "notice and link-time
  take-up" in the ADR-0006 addendum text, and section 7 now states both parts. Nothing else
  changed.
- **2026-12-08 (human decision D-11, recorded on Issue #329; option A).** The interim end dates of
  that deviation are split: the notice is interim until the P2 Google Calendar screen task, and the
  link-time take-up until the relink hold is lifted (EKO-5-05 / EKO-5-06). The ADR-0006 addendum
  bullet and section 7 state both dates. Nothing else changed.
- **2026-12-08 (human decision D-15, recorded on Issue #329; Invariant Guardian finding S-01).**
  The calendar-sync read list said every function on it reads by one visit's identifier, but two
  of its three functions read whole tables. Section 1 and the ADR-0003 addendum text now name
  `read_sync_visit`, `end_stopped_jobs` and `queue_unmirrored_visits`. They keep the per-visit
  rule for `read_sync_visit` and permit the two whole-table reads by name only. Those reads take
  only the allowed columns, write no owned row, and return only a count or identifiers. Any further
  function or whole-table read stays a gate-1 decision. Nothing else changed.
- **2026-12-08 (human decision D-16, recorded on Issue #329).** The restated ADR-0003-C35 control
  gains a clause. It fails a calendar-sync function that reads a whole table unless it is
  `end_stopped_jobs` or `queue_unmirrored_visits`. It fails any function on the list beyond the
  three named ones. It fails either named whole-table function returning anything but a count or
  identifiers. Its carrier is `backend/tests/static/test_eko502_adr0003_c35_calendar_sync_list.py`.
  Nothing else changed.
