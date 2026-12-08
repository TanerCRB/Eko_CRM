# EKO-3-07 — Reassigning customers between reps: the owner a manager's request sets, the records that move with the customer, the calendar-transfer mark, what the old and the new owner read; ADR-0003-C37, C41, C42, C44, C45 and C46 restated — ADR-0003, ADR-0005 and ADR-0006 addendum draft — 2026-12-03

**Status:** Draft — pending approval
<!-- Only a human changes this status. Each "Addendum text" section below is appended to its
decision (ADR-0003, ADR-0005, ADR-0006) as a dated addendum (date = human acceptance) in this
task's gate-3 documentation PR. This file is never itself appended to or edited inside an accepted
text.
Numbering: ADR-0003-C50 is taken by the EKO-4-05 draft (Issue #313) and ADR-0003-C51 by the
EKO-4-06 draft (Issue #317), both not yet appended. This draft therefore names its new controls
ADR-0003-C52 and C53, ADR-0005-C27 and ADR-0006-C27. If the order of appending differs, the
numbers are set by that order, as decided for C43/C44 on 2026-11-29. -->

## Context

EKO-3-07 (Issue #318) realises CUS-10: the manager, and only the manager, reassigns one customer
or several to another rep; the customer, its future visits and its open actions move; past
visits, notes and closed actions keep their owner and author; future visits are marked for the
calendar move that EKO-5-06 builds (ACC-4, ACC-5, ACC-8, PRH-4, PRH-5, PRH-6). The human answered
C-1..C-4 of the Story with A on 2026-12-03. The texts below are written for the recommended
option of every gate-1 question: G-1..G-9 of the Story and the Analyst, and G-10, G-11 of this
draft.

What the accepted decisions already settle:

- ADR-0003 addendum of 2026-11-26 (customers): "A change never sets or alters the owner;
  changing it is reassignment (EKO-3-07)." Reassignment is forwarded here by name.
- ADR-0003 *Account lifecycle*: "The application deletes, changes and reassigns no data on
  deactivation". Reassignment is the manager's operation, never an effect of deactivation.
- ADR-0003 addendum of 2026-11-26 (visits): "EKO-3-07 decides at its gate 1 whether a past visit
  that keeps its original owner still shows" its customer's name and current address.
- ADR-0005 addendum of 2026-11-22: "'Deleted together with the last such record' is forwarded to
  the first task that ... changes the subject a column of the set holds (EKO-3-07, reassignment
  ...)"; "A column holding a staff subject is named with the suffix `_subject`, and the task that
  adds one adds it to the set in the same release and names it at its gate 1."
- ADR-0006 *Change detection*, *Reassignment (CUS-10)*: "A future event moved to a new owner is
  deleted from the old owner's calendar and created in the new owner's with a new event
  identifier ... The move itself is built by EKO-5-06." *Background work*: "Jobs carry
  identifiers only"; "The event record comes first". ADR-0006-C16: "a reassignment from A to B
  and back to A ... create[s] a live event under an identifier not used before for that visit".
- ADR-0002 *Now, today*: one injected clock; ADR-0002-C13 bars a database-evaluated current time.
  *Versioned migrations*: "Changes that would break the running version follow expand → deploy →
  contract."

What they leave open, or say against the Story as answered:

1. **The owner a request sets.** The addendum of 2026-11-17, *Owner*: "A request value never sets
   it" (the customer's owner). The addendum of 2026-11-26 (visits): "Its owner is
   `visit.owner_subject` ... a request value never sets it." The addendum of 2026-12-01: "No change
   alters an action's identifier, note, customer, owner, author, mark or creation instant."
   Reassignment sets all three owners from the target the manager names.
2. **Who may change customers by identifier.** ADR-0003-C41 (restated 2026-11-28) governs "every
   operation that changes a customer named by identifier (at this date: edit, archive and
   restore)" and has "a caller holding `rep` without `manager` change[] its own". CUS-10 refuses
   reassignment to every rep.
3. **The target's rep role.** The addendum of 2026-11-22: "The copy is never an authority. No
   caller value is built from it, and no role check, visibility scope, ownership decision or
   access answer reads it ... Its role item only selects the entries of the manager-only list of
   reps." ADR-0003-C37: "a copy rewritten in the database to the opposite `rep` item ... changes
   no answer of any operation for that subject". C-2 A needs the copy's `rep` item to accept or
   refuse a target, and the application holds no other trace of a subject's roles or enabled
   state (*Account lifecycle*: deactivation happens in Keycloak only).
4. **Reads after the move (C-4 A).** ADR-0003-C42 / addendum of 2026-11-26: "Visibility of a visit
   is decided by that column, never by its customer's owner"; the new owner could not read the
   old owner's past visits. Addendum of 2026-11-30 / ADR-0003-C45: note visibility is decided "by
   that rule, never by its author or its visit's owner"; the old owner could not read the notes
   it wrote on its past visits.
5. **Writes through retained records.** ADR-0003-C44 and C45 select a visit for a change or a
   visit note under `OwnedBy` the caller on `visit.owner_subject`, so after the move the old owner
   could still cancel its ended visit and write notes on it, on a customer it can no longer read.
6. **Where the transfer mark lives.** No job queue and no event record exist (EKO-5-02, EKO-5-06
   not built; the worker runs retention only). ADR-0006 puts the old owner of an event in its
   event record, which does not exist yet.
7. **One outcome and lock order** for a write spanning customers, visits, actions and the mark;
   the EKO-4-06 draft proposes the order for an archive (C51).

## Decision (proposed)

### 1. Who reassigns, and the answer order (ADR-0003; adds a rule; restates C41 — C-2 A, C-3 A, G-9 A)

- Reassignment is one operation on a list of 1 to 500 customer identifiers and one target
  subject; a single reassignment is a list of one. It needs `manager`. A caller without
  `manager` (a rep for its own customer included, an administrator-only and a role-less caller)
  is refused 403 `not permitted` before the body is read, with one answer whatever the body
  names, so a rep learns nothing about any identifier (ACC-8; the addendum of 2026-11-17, *Access
  first*).
- The answers come in this order, each judged only when the ones before it passed: the access
  decision; the `manager` requirement (403); the body alone (422: a malformed identifier, an empty
  list, more than 500 identifiers, an identifier named twice, a target outside the owner form of
  the addendum of 2026-11-20); the target (409 with one fixed detail for every refused target,
  repeating no submitted value); the customers under the caller's visibility scope (when any
  named identifier selects nothing, the answer equals the missing-customer answer for a
  well-formed identifier that exists nowhere, and nothing changes). A refused request changes
  nothing.
- **The target** is accepted only when the staff display-name copy of that subject records a last
  login whose token held `rep`. It is read in the transaction that writes, never before it. An
  unknown subject, a subject whose copy records no `rep`, and a subject holding `rep` in Keycloak
  that has never logged in are refused alike. The copy decides only which subject may receive
  customers; it never decides who may call any operation, what any caller reads, or any caller
  value.
- A customer whose owner already is the target is not written and gets no mark (G-3 A). A list
  whose every customer is already the target's succeeds and changes nothing.
- Reassigning an archived customer is allowed and leaves its archived state as it was (C-1 A).

### 2. What moves, in one transaction (ADR-0003; adds a rule — G-1 A, G-2 A)

- One instant, read once from the injected clock, is the cut-off. For each named customer whose
  owner is not the target, in the same transaction:
  - `customer.owner_subject` becomes the target; nothing else of the row (archived state,
    dataset key, contacts) is written;
  - every visit of that customer that is not cancelled and ends after the instant, whoever owns
    it, and whose owner is not the target, gets `owner_subject` = the target; nothing else of the
    visit row is written (state, times, own address, Moved flag, identifier stay);
  - every action of that customer in To do or In progress, whoever owns it, and whose owner is
    not the target, gets `owner_subject` = the target; nothing else of the action is written and
    no status-history row is written;
  - each visit written gets its transfer mark (section 4).
- Visits selected are selected by the customer, never by `owner_subject` = the customer's
  previous owner. Held visits, cancelled visits, Done and Cancelled actions, notes, the
  display-name copy and every other customer's records are not written. Nothing is deleted.
- The writes of every named customer, and the target check, are in one transaction held by a
  `data` function; the visit and action statements may be built by their own `data` modules as
  functions taking the open connection and a required scope that do not commit (the pattern of
  the EKO-4-06 draft, Q-B A). A failure of any statement leaves every row and mark as before; the
  same request sent again applies each effect once.
- **Locks** are taken in this order: the named customers' rows, in ascending identifier order;
  then their visit rows; then their action rows; inserts (the marks) last. This is the order of
  ADR-0003-C51 (EKO-4-06 draft) for the same record kinds, with the customers ordered among
  themselves so that two overlapping reassignments cannot deadlock. An archive, restore or edit of
  the same customer writes the customer row first, so it waits for a reassignment holding it, or
  the reassignment waits for it.
- No call to Google is made and no job is queued (none exists). When the job queue exists
  (EKO-5-02), the transfer is carried out by EKO-5-06 from the stored mark (section 4).

### 3. Reads and writes after the move (ADR-0003; restates C42, C44, C45, C46 — C-4 A, G-6 A, G-7 A, G-10 A, G-11 A)

- **Visits.** A caller holding `rep` without `manager` reads and lists a visit when it owns the
  visit or owns the visit's customer. The old owner therefore keeps reading its own past visits of
  the moved customer; the new owner reads every visit of it, the old owner's past visits included,
  in reads and in lists (G-11 A). Another visit answers as one that exists nowhere.
- **Customer values through a visit** (name, current address) are returned only when the caller's
  visibility scope holds the visit's customer, read in the same statement; otherwise the visit
  answer carries the customer identifier and no customer value (G-6 A).
- **Notes.** A caller holding `rep` without `manager` reads and lists a note when it owns the
  note's customer, or when it authored the note and the note is on a visit it owns (G-7 A). Notes
  it wrote on the customer itself, or on a visit that moved, are not readable to it after the move.
- **Writes stay with the customer's scope (G-10 A).** A change or cancel of a visit, a note on a
  visit, a note edit and an action create additionally need, for a caller holding `rep` without
  `manager`, that the record's customer is one it owns. A write naming a record the caller can read
  only through the branches above (the old owner's retained visit or note, or the new owner on the
  old owner's past visit) is answered 403 `{"detail":"not permitted"}` and changes nothing. A
  record the caller cannot read answers as before (missing). Callers holding `manager` are
  unchanged.
- Customers and actions keep their rules (C41, C47): visibility by the customer's owner. The old
  owner reads neither the moved customer nor any of its actions, closed ones it owns included.

### 4. The calendar-transfer mark (ADR-0006; adds a rule — G-4 A, G-4 refinement A)

- Each visit a reassignment writes gets a row in a new table `visit_calendar_transfer`, keyed by
  the visit's identifier (a foreign key to `visit.id` with no cascading action), holding
  `from_owner_subject` — the visit's `owner_subject` before the write — and the reassignment's
  instant. The new owner is not stored: it is the visit's current `owner_subject`, read when the
  transfer runs ("reads the current data when it runs", *Background work*).
- A visit already marked keeps its row unchanged at a later reassignment: the stored owner stays
  the one whose calendar would hold the event, and the latest owner is the visit's. After A→B→A
  the row stays, so EKO-5-06 creates the event under a new identifier, as ADR-0006-C16 requires.
- The mark carries no customer value. It is not a job and is not sent anywhere. No operation reads
  it in this task; no answer, log line or URL carries it. It is not an owned table: it is written
  only inside the reassignment's transaction, after the customer statement that applied the
  caller's scope selected the customer.
- What happens to a mark whose visit is moved, cancelled (by its owner or by an archive) or
  erased before the transfer runs, and whether the mark is replaced by a comparison of the event
  record's owner with the visit's owner once event records exist, is decided by EKO-5-06 at its
  gate 1.

### 5. Personal data (ADR-0005; adds items and decides a forward — G-8 A)

- `visit_calendar_transfer.from_owner_subject` joins the reference set, which reads exactly
  `customer.owner_subject`, `visit.owner_subject`, `note.author_subject`, `action.owner_subject`,
  `action.author_subject`, `action_status_change.changer_subject` and
  `visit_calendar_transfer.from_owner_subject` (plus any column the EKO-4-05 and EKO-4-06
  addenda add, if appended first). It is classified PD-C4 as `visit.owner_subject` is; the visit
  link and the instant are PD-C4. No category is added.
- **"Deleted together with the last such record"** (forwarded by the addendum of 2026-11-22): a
  reassignment deletes no display-name copy. A copy whose subject no column of the reference set
  holds any more after a reassignment falls under the 180-day bound of the existing retention run.
  The first clause of ADR-0005-C9 is read as concerning the deletion of the last referring record,
  which reassignment never does; it stays untested until the erasure feature.

## Options considered

### G-4, how the transfer mark persists

| Option | Cost | Closes off |
|---|---|---|
| **A. Own table keyed by visit identifier, holding the previous owner and the instant; the new owner read from the visit** (recommended) | One expand-only revision; one `_subject` column in the reference set; EKO-5-06 must read the table or replace it. A moved visit's row differs only in `owner_subject` (K-02). | Nothing; EKO-5-06 may fold it into event records. |
| B. Nullable columns on `visit` (previous owner, instant) | A second `_subject` column on the visit table; a moved visit's row differs in three columns; every visit read selects past it. | Keeping visit rows free of sync state. |
| C. Build ADR-0006's job queue now and queue a transfer job | Designs EKO-5-02's queue and event-record schema ahead of that task, without a consumer; a job "reads the current data when it runs", but the old owner lives in an event record that does not exist. | EKO-5-02 deciding its own queue schema. |
| D. Store nothing; EKO-5-06 derives the transfer from event record owner ≠ visit owner | Contradicts the Story's DoD line ("marked as due for transfer ... recording old owner and new owner"); no event records exist, so nothing is proven now. | Nothing technically; needs the PO to drop the DoD line and K-03. |

### G-4 refinement, a visit reassigned twice before the transfer

| Option | Cost | Closes off |
|---|---|---|
| **A. One row per visit, the first un-transferred previous owner kept** (recommended) | An insert that keeps an existing row. | Nothing; ADR-0006-C16's A→B→A case keeps its mark. |
| B. One row per reassignment, replayed in order by EKO-5-06 | EKO-5-06 replays deletions and creates in calendars that never held the event. | Nothing, but more work for every consumer. |

### G-5, what "active rep" means (C-2 A)

| Option | Cost | Closes off |
|---|---|---|
| **A. The copy's last-login `rep` item, read in the writing transaction; restate the "never an authority" sentence and C37 for target acceptance only** (recommended) | A declared deviation. A rep deactivated in Keycloak, or whose role was removed, stays a valid target until its next login or until its copy is deleted; stated in "does not prove". A rep who never logged in cannot receive customers. | Nothing. |
| B. Ask Keycloak's admin API whether the account is enabled and holds `rep` | An administrative credential to Keycloak in the backend, rejected in ADR-0003 *Staff display name* (option B) and *Administrator's permissions* (option C); a new ADR; reassignment fails while Keycloak is down. | Reassigning while Keycloak is unreachable. |
| C. Judge the target on its form only | Contradicts C-2 A as answered; a customer can land with a manager or a mistyped subject. | C-2 A. |

### G-6, what a past visit answer gives the old owner

| Option | Cost | Closes off |
|---|---|---|
| **A. The customer identifier only; no name or current address unless the caller's scope holds the customer** (recommended) | The SPA renders a visit without a customer name; the visit answer's customer name and address become absent for some callers, which the API-compatibility step may flag. | Nothing. |
| B. Name and current address, as C42's text reads today | The old owner keeps reading the customer's current name and address as the new owner edits them, against C-4 A ("the customer itself is not readable") and ACC-4. | C-4 A in full. |
| C. Name only | The name the new owner edits still reaches the old owner. | Same as B, smaller. |

### G-7, which of the old owner's notes stay readable

| Option | Cost | Closes off |
|---|---|---|
| **A. Notes it authored on visits it still owns** (recommended) | Notes it wrote on the customer itself, or on a visit that moved, become unreadable to it. | Nothing the Story asks ("through their own records"). |
| B. Every note it authored on the customer | Needs a list path that runs through no readable record (no such endpoint exists). | Nothing; more scope. |

### G-8, a display-name copy losing its last reference

| Option | Cost | Closes off |
|---|---|---|
| **A. Reassignment deletes no copy; the 180-day bound applies** (recommended) | A copy may outlive its last reference by up to 180 days after the last login. | Nothing. |
| B. Delete it in the reassignment's transaction | Puts a function of the closed system-read list on a request path, which the addendum of 2026-11-22 forbids ("reached from no module under `backend/app/api/`"): itself a deviation. | Nothing. |

### G-9, the bulk bound

| Option | Cost | Closes off |
|---|---|---|
| **A. 1 to 500 identifiers; above, empty or a duplicate is 422 and changes nothing** (recommended) | A rep's book above 500 customers needs two requests. 500 identifiers are about 20 KB, far inside the 2 MiB body limit; one transaction locks at most 500 customer rows and their open records. | Nothing. |
| B. No bound; a duplicate processed once | An unbounded lock set in one transaction; a duplicate hides a manager's selection error. | A bounded transaction. |

### G-10 (new), what the old owner may still write

| Option | Cost | Closes off |
|---|---|---|
| **A. Retained records are read-only for the old owner; writes on a customer's records need, for a rep, its customer in the rep's scope; a write on a readable record the caller may not write is 403 `not permitted`** (recommended) | Restates C44, C45 (visit-note create) and C46; the planted-row clauses of C44 and C45 ("rep A changes the planted visit") flip. | Nothing the brief asks. |
| B. Keep the accepted write rules | The old owner can cancel its ended visit and write notes on it on a customer it cannot read; the cancel changes the history the dashboard counts; its retained note needs a widened edit scope or answers 404 while readable. | Nothing. |

### G-11 (new), where the new owner reads the old owner's past visits

| Option | Cost | Closes off |
|---|---|---|
| **A. In every visit read and list: one predicate, the visit's owner or its customer's owner** (recommended) | The new owner's My day, agenda and five-day strip may show the old owner's ended visits of a moved customer (they carry no owner). | Nothing. |
| B. By identifier only; lists keep the visit's owner | The new owner reaches a past visit only from a note naming it; a past visit without notes is unreachable in the SPA ("the full history", C-4 A, is not readable in practice). | C-4 A in full. |

### The transfer mark as an owned table

| Option | Cost | Closes off |
|---|---|---|
| **A. Not an owned table; written only in the reassignment's scoped transaction; read by no operation** (recommended) | EKO-5-06's worker reads it without a caller, which is possible only because it is not owned. | Nothing. |
| B. An owned table | The worker cannot read it without a closed system-read entry; a scope on a table no request reads. | Nothing useful. |

## Addendum text — ADR-0003

> ### <acceptance date> — Reassigning customers: the owner a manager's request sets, the records that move, what the old and the new owner read and write; ADR-0003-C37, C41, C42, C44, C45 and C46 restated
>
> **Status:** Accepted <acceptance date>, as a declared deviation (gate 1 of EKO-3-07, Issue #318).
>
> **What it adds.** The addendum of 2026-11-26 on customers forwards the change of a customer's
> owner to reassignment (EKO-3-07). From this date:
>
> - Reassignment takes a list of 1 to 500 customer identifiers and one target subject, and needs
>   `manager`. Every other caller is refused 403 `not permitted` before the body is read, with one
>   answer whatever the body names. The answers come in this order: the access decision; the
>   `manager` requirement (403); the body alone (422: a malformed identifier, an empty list, more
>   than 500, an identifier named twice, a target outside the owner form); the target (409 with
>   one fixed detail for every refused target, repeating no submitted value); the customers under
>   the caller's visibility scope (any identifier selecting nothing gives the missing-customer
>   answer for a well-formed identifier that exists nowhere). A refused request changes nothing.
> - The target is accepted only when its display-name copy records a last login whose token held
>   `rep`, read in the transaction that writes.
> - For each named customer whose owner is not the target, with one instant read once from the
>   injected clock: the customer's owner becomes the target, and nothing else of the row is
>   written; every visit of that customer that is not cancelled, ends after the instant and is not
>   owned by the target gets the target as owner, and nothing else of the row is written; every
>   action of that customer in To do or In progress not owned by the target gets the target as
>   owner, and nothing else is written and no history row. The statements select by the customer,
>   never by a previous owner. Held and cancelled visits, Done and Cancelled actions, notes, the
>   display-name copy and every other customer's records are not written; nothing is deleted. A
>   customer already the target's is not written.
> - Every write of the request, the target check and each transfer mark (ADR-0006 addendum of the
>   same date) are one transaction held by a `data` function. Locks are taken in this order: the
>   named customers in ascending identifier order, their visits, their actions, then inserts.
> - A caller holding `rep` without `manager` reads and lists a visit when it owns the visit or
>   owns the visit's customer. A visit answer carries its customer's name and current address
>   only when the caller's visibility scope holds that customer, read in the same statement;
>   otherwise it carries the customer identifier alone.
> - A caller holding `rep` without `manager` reads and lists a note when it owns the note's
>   customer, or when it authored the note and the note is on a visit it owns.
> - A change or cancel of a visit, a note on a visit, a note edit and an action create also need,
>   for a caller holding `rep` without `manager`, that the record's customer is one it owns. A
>   write naming a record the caller can read but may not write by this rule is answered 403
>   `{"detail":"not permitted"}` and changes nothing.
> - The display-name copy decides which subject a reassignment accepts as the new owner, and
>   nothing else. It decides no caller value, role check, visibility scope or access answer of any
>   caller.
> - Where ADR-0003-C33 speaks of a caller that "does not own the record", for the visit table it
>   means a caller that neither owns the visit nor owns its customer, and for the note table a
>   caller outside the note rule above (as the addendum of 2026-12-01 reads it for actions).
> - The transfer-mark table is not an owned table. No function is added to the closed system-read
>   list. No operation is added to the session-exempt, role-free or non-CRM lists.
>
> **What it restates.**
>
> - The addendum of 2026-11-17, *Owner*: "A request value never sets it" reads "A request value
>   never sets it, except the target of a reassignment". The addendum of 2026-11-26 on visits:
>   "a request value never sets it" reads the same way, and "Visibility of a visit is decided by
>   that column, never by its customer's owner" reads "Visibility of a visit is decided by that
>   column and, for a caller holding `rep` without `manager`, also by its customer's owner". The
>   addendum of 2026-11-30: "never by its author or its visit's owner" reads "never by its visit's
>   owner, and by its author only for a note on a visit the author owns". The addendum of
>   2026-12-01: "No change alters an action's identifier, note, customer, owner, ..." reads "No
>   change other than a reassignment alters an action's owner; no change alters an action's
>   identifier, note, customer, author, mark or creation instant".
> - The addendum of 2026-11-22: "no role check, visibility scope, ownership decision or access
>   answer reads it ... Its role item only selects the entries of the manager-only list of reps"
>   reads "... Its role item only selects the entries of the manager-only list of reps and decides
>   which subject a reassignment accepts as the new owner".
> - ADR-0003-C37, C41, C42, C44, C45 and C46 are restated (table below).
>
> **New controls ADR-0003-C52 and C53** (table below). ADR-0003-C33, C47, C48, C49 and C51 are
> unchanged.
>
> **Why.** CUS-10 has the manager move a customer, its future visits and its open actions, which
> four accepted sentences forbid to any request. C-2 A needs a rep target, and the copy is the
> only trace of a subject's role the application holds; keeping it out of every caller's rights
> keeps the reason for "never an authority". C-4 A has the old owner read its own past visits and
> notes and the new owner the full history, which the visit and note visibility rules forbid. A
> rep writing on a customer it can no longer read would reopen what ACC-4 closes. One transaction
> and one lock order keep a bulk request all or nothing (C-3 A) and free of deadlocks with an
> archive. Restating accepted rules and controls is a declared deviation, following the addenda
> of 2026-11-20 (C33), 2026-11-22 (C35), 2026-11-26 (C33), 2026-11-28 (C41) and 2026-11-30 (C33).
> Approved by the human at gate 1 of EKO-3-07 on <acceptance date> (Issue #318).

## Addendum text — ADR-0005

> ### <acceptance date> — The transfer mark's subject in the reference set; a copy losing its last reference by reassignment
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-3-07, Issue #318).
>
> **What it adds.** From this date:
>
> - The reference set of the addendum of 2026-11-22 also holds
>   `visit_calendar_transfer.from_owner_subject`. ADR-0005-C21 holds for it. It is PD-C4, as
>   `visit.owner_subject` is; the transfer's visit link and instant are PD-C4. No category is
>   added.
> - A reassignment deletes no display-name copy. A copy whose subject no column of the reference
>   set holds after a reassignment is deleted no later than 180 days after the subject's last
>   login, by the existing retention run. "Deleted together with the last such record" concerns
>   the deletion of the last referring record, which a reassignment never makes; it is forwarded
>   to the erasure feature.
>
> **New control ADR-0005-C27.** This adds items and decides a forwarded question; it restates
> none, so it is not a deviation.
>
> **Why.** The addendum of 2026-11-22 forwards the reading to EKO-3-07 and has the task adding a
> `_subject` column name it. Deleting a copy at once would put a system read on a request path.

## Addendum text — ADR-0006

> ### <acceptance date> — The calendar-transfer mark written by a reassignment before the job queue exists
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-3-07, Issue #318).
>
> **What it adds.** *Reassignment (CUS-10)* forwards the move of events to EKO-5-06. From this
> date, until EKO-5-06 decides otherwise at its gate 1:
>
> - Each visit whose owner a reassignment changes gets, in the reassignment's transaction, one row
>   of `visit_calendar_transfer`: the visit's identifier (no cascading action), the owner before
>   the change (`from_owner_subject`) and the reassignment's instant. The new owner is the visit's
>   current owner, read when the transfer runs.
> - A visit already marked keeps its row at a later reassignment, so the stored owner stays the
>   one whose calendar would hold the event; after A→B→A the row stays.
> - The mark carries no customer value, is no job, is sent nowhere, and is read by no operation
>   until EKO-5-06. A reassignment makes no call to Google and queues nothing.
> - What a mark means once its visit is moved, cancelled or erased before the transfer, and
>   whether event records replace it, is decided by EKO-5-06.
>
> **New control ADR-0006-C27.** This adds a rule and restates none, so it is not a deviation.
>
> **Why.** ADR-0006 keeps an event's owner in its event record, and neither event records nor the
> queue exist. Without a stored mark, a reassignment made before EKO-5-02 leaves no trace of the
> calendar its future events would leave, and ADR-0006-C16's A→B→A case cannot be told from no
> reassignment.

## Controls

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C52 | Setup, with the injected clock fixed: rep A's customers X and Y, rep B's V and rep C's W; X holds visits starting later, under way, ending exactly at the instant, ending one microsecond after it, Held, cancelled with a later end, and Planned with Moved set, a future visit owned by C, actions in To do, In progress, Done and Cancelled, an action a manager created that A owns, and notes; rep D's and rep A's copies record `rep`, manager M's copy does not. Then: a reassignment of X to D by a caller holding `manager` without `rep`, and by one holding both, each on a fresh copy, makes `customer.owner_subject` of X equal to D with every other column of X and its contacts byte-equal; sets `owner_subject` = D on exactly the visits of X not cancelled and ending after the instant, every other column of them byte-equal; sets `owner_subject` = D on exactly the To do and In progress actions of X, every other column byte-equal and no history row added; leaves every other row of every owned table and of the copy table byte-equal, Y, V and W included; a bulk of X and Y does the same for each; the same request with X already D's changes no row; a rep (for X, for V and for a well-formed identifier that exists nowhere), an administrator-only and a role-less caller get 403 with equal status and body, and nothing changes; a target of M, of a subject with no copy and of a malformed subject is refused and nothing changes; a list with one identifier that exists nowhere, an empty list, 501 identifiers and a list naming X twice are refused and nothing changes; with a database error injected on the last write of a two-customer bulk and on its first visit write, the answer is an error, every row and mark is byte-equal, and the same request sent again applies each effect once; no outbound connection is opened; removing from the visit or action statement the condition on the customer, the instant or the status, or removing the `manager` requirement, fails a test. |
| ADR-0003-C53 | After rep A's customer X, holding A's ended visit P with A's note on P, a manager's note on P, A's note on X itself and a moved future visit F, is reassigned to rep B: A gets the missing answer for X, for X's note and action lists, for F and for each action of X; A reads and lists P with X's identifier and no customer name or address, and lists on P only its own note; B reads and lists P and F with X's name and address, and reads every note and action of X; a caller holding `manager` reads everything as before; A's cancel of P, A's note create on P, A's edit of its note on P and A's action create from it, and B's change of P and B's note create on P, each get 403 `{"detail":"not permitted"}` and change nothing; a rep naming another rep's visit or note it cannot read still gets the missing answer; removing the customer-owner branch from the visit read, the author branch from the note read, or the customer condition from a write fails a test. |
| ADR-0003-C37 (restated) | As ADR-0003-C37 of 2026-11-22, its last clause reading "a copy rewritten in the database to the opposite `rep` item, or to any role, changes no answer of any operation for that subject, its session read included, and changes no other answer except whether a reassignment accepts that subject as its target"; every other clause unchanged. |
| ADR-0003-C41 (restated) | As ADR-0003-C41 restated on 2026-11-28, its opening words reading "For every operation that changes a customer named by identifier (at this date: edit, archive and restore; reassignment is governed by ADR-0003-C52)"; every clause after them is unchanged. |
| ADR-0003-C42 (restated) | As ADR-0003-C42 of 2026-11-26 (with the clause on archiving as restated by the EKO-4-06 addendum, if appended first), its clause "every visit read and list answers a caller holding `rep` without `manager` exactly the visits whose `owner_subject` is its subject, a visit it owns on a customer another subject owns included" reading "... exactly the visits whose `owner_subject` is its subject or whose customer it owns, a visit it owns on a customer another subject owns included, and such a visit carries no customer name or address", and its clause "the stored owner is its subject whatever owner the request names" holding for every create; every other clause unchanged. |
| ADR-0003-C44 (restated) | As ADR-0003-C44 of 2026-11-28, its planted-visit clause reading "a caller holding `rep` without `manager` changes only visits whose `owner_subject` is its subject and whose customer it owns; on a visit it owns of a customer another subject owns, and on a visit of a customer it owns that another subject owns, it gets 403 `{"detail":"not permitted"}` and nothing changes"; every other clause unchanged. |
| ADR-0003-C45 (restated) | As ADR-0003-C45 of 2026-11-30, its read clause reading "every note read and list answers a caller holding `rep` without `manager` exactly the notes of the customers it owns, of every author, and the notes it authored on visits it owns" and its visit-note create clause also requiring that the caller owns the visit's customer, with 403 `{"detail":"not permitted"}` for a visit it can read but whose customer it does not own; every other clause unchanged. |
| ADR-0003-C46 (restated) | As ADR-0003-C46 of 2026-11-30, with the clause added: "the author of a note it can read only as the author of a note on a visit it owns, on a customer it does not own, gets 403 `{"detail":"not permitted"}` and the note is byte-equal"; every other clause unchanged. |
| ADR-0005-C27 | `visit_calendar_transfer.from_owner_subject` is in the reference set held in the code and in the test; a copy whose subject only that column holds is kept past 180 days after its last login; after a reassignment that leaves a subject with no referring record, its copy is byte-equal, and it is deleted by the retention run only once 180 days after its last login have passed. |
| ADR-0006-C27 | After a reassignment of a customer with future visits: each visit whose owner changed has exactly one transfer row naming it, its previous `owner_subject` and the instant, and no other visit has one; a second reassignment (A→B→C and A→B→A) leaves that row byte-equal; a reassignment to the current owner adds none; the transfer table has no column holding a customer value and its visit foreign key has no cascading action; no outbound connection is opened and nothing is queued. |

## Composition with EKO-4-06 (#317), whichever merges first

- **#317 first.** ADR-0003-C51 is accepted with the lock order "customer row, its visit rows, its
  action rows, then the history inserts" and "An operation writing more than one of these kinds in
  one transaction keeps this order". Section 2's order is that order (customers ordered among
  themselves; marks as the inserts); the appended text cites C51 instead of restating the order.
  The C42 restatement above is written over C42 as #317 left it (the two restate different
  clauses). New control numbers follow C51. #318's tests run the archived edge (C-1 A) through
  #317's real archive endpoint as well: the visits and actions it cancelled stay with the old
  owner, byte-equal, with no mark.
- **#318 first.** Section 2 states the lock order itself; #317's C51 then cites it. #317's
  "every other row byte-equal" fixture includes `visit_calendar_transfer`, and its case "a visit
  or action of X whose `owner_subject` is not X's owner" is also run on rows a real reassignment
  produced. A marked visit later cancelled by an archive keeps its mark (EKO-5-06 reads the
  visit's state).
- **Either order.** Both effects select by the customer and judge "future" with the same
  predicate (not cancelled, ends after the injected instant). An archive and a reassignment of the
  same customer serialize on the customer row. A visit or action created on the customer while
  either runs is not serialized (#317 Q-E; the Analyst's proposed *Out of scope* line 1).

## Open questions for gate 1

- **G-4** A, recommended: own table, previous owner and instant, new owner read from the visit. B:
  columns on `visit`. C: build the job queue now. D: store nothing (the PO drops the DoD line).
- **G-4 refinement** A, recommended: one row per visit, first previous owner kept. B: one row per
  reassignment.
- **G-5** A, recommended: the copy's `rep` item, a declared deviation. B: Keycloak admin API, a
  new decision. C: form only (contradicts C-2 A).
- **G-6** A, recommended: identifier only for a caller whose scope lacks the customer. B: name and
  current address. C: name only.
- **G-7** A, recommended: notes on visits it still owns. B: every note it authored.
- **G-8** A, recommended: no copy deleted; 180-day bound. B: delete at once (a deviation itself).
- **G-9** A, recommended: 1..500, duplicates and empty 422. B: no bound.
- **G-10** A, recommended: retained records read-only; 403 `not permitted` on readable records. B:
  keep the accepted write rules.
- **G-11** A, recommended: every visit read and list. B: by identifier only.
- **Accept this addendum text** (A, recommended), or reject it (B). If rejected, no accepted text
  lets any request set an owner, and CUS-10 cannot be built without contradicting four accepted
  sentences.
