# EKO-4-06 — The effects of archiving a customer: its Planned visits and its open actions cancelled in the archive's transaction, selected by the customer; ADR-0003-C42 restated — ADR-0003 addendum draft — 2026-12-03

**Status:** Draft — pending approval
<!-- Only a human changes this status. The "Addendum text" section below is appended to ADR-0003
as a dated addendum (date = human acceptance) in this task's gate-3 documentation PR. This file is
never itself appended to or edited inside an accepted text.
Numbering: ADR-0003-C50 is used by the EKO-4-05 draft (Issue #313,
EKO-4-05-reminders-adr0003-adr0005-addendum-draft-2026-12-01.md), accepted at its gate 1 and not yet
appended. This draft therefore names its new control ADR-0003-C51 and assumes the EKO-4-05 text is
appended first. If the order differs, the number is set by the order of appending, as decided for
C43/C44 on 2026-11-29. -->

## Context

EKO-4-06 (Issue #317) applies CUS-9 to the records of an archived customer. Archiving sets its
future visits to Cancelled and its open actions to Cancelled. Its past visits, its notes and its
Done actions are kept, and no other customer's data changes (CUS-9, PRH-5; ACT-2, ACC-4, ACC-6,
ACC-8, PRH-4). Removal from Google is EKO-5-02. The texts below are written for the recommended
option of every gate-1 question: G-1..G-7 of the Story, A-1..A-4 of the Analyst, and Q-A..Q-F of
this draft.

What the accepted decisions already settle:

- ADR-0003 addendum of 2026-11-26 (customers): "Editing, archiving and restoring a customer take
  the visibility scope: a caller holding `manager` changes every customer, with or without `rep`";
  "a state-dependent answer is given only inside the scope, judged on the row the scoped statement
  selected, in the transaction that writes it". ADR-0003-C41 (restated 2026-11-28) governs "every
  operation that changes a customer named by identifier (at this date: edit, archive and restore)".
- ADR-0003 addendum of 2026-11-17, *Where it is enforced*: "Every `data` function that reads or
  changes rows of an owned table takes that scope as a required argument with no default and
  applies it in the statement that selects by identifier." ADR-0002-C4: only files under
  `backend/app/data/` name `sqlalchemy`.
- ADR-0003 addendum of 2026-11-28 (visit changes), ADR-0003-C44: "Every operation that changes a
  visit named by identifier (at this date: the change of its start, end and own address, the
  reschedule and the cancel) needs `rep`. The visit is selected under `OwnedBy` the caller's
  subject for every caller". "The cancelled state and the Moved flag are values of the record,
  never part of a scope."
- ADR-0003 addendum of 2026-12-01 (actions), ADR-0003-C48: "a caller holding `manager` that is not
  its owner makes only Done and Cancelled"; "The transition is judged in the statement that writes
  the status. An accepted change and its history row (from, to, the changer's subject, its mark set
  exactly when the token held `manager`, the clock's instant) are written in one transaction".
- ADR-0006 *Change detection*: "A change to a visit writes its job in the same database transaction
  as the change." *Answers that end a job* and *Erasure and calendar events* already list
  "an archiving" among the removals from an owner's calendar, and say "CUS-9 archiving removes only
  future events".
- ADR-0005 *Archiving*: archiving "keeps all of its personal data, in every place that holds it".
  PD-C4 holds "the author of each action status change (ACT-2)".
- ADR-0002 *Now, today*: one injected clock. ADR-0002-C13 bars any database-evaluated current time.

What they leave open:

1. **Who may change records as an effect of a customer archive.** C44 decides who changes a visit
   *named by identifier* (only its owner, and the manager is refused). C48 decides who changes the
   status of an action *named by identifier*. Neither speaks of a write that selects a customer's
   records by the customer. Brief ACC-5 says the manager "cannot ... cancel another user's visits".
   CUS-9 and the EKO-3-05 decision that the manager archives any customer make the manager's
   archive cancel a rep's visits. No accepted text says which rule governs.
2. **Which records the effects select, and under which scope.** For a visit, the visibility rule
   is its own `owner_subject` (C42). For an action, it is its customer's owner (C47). The effects
   follow the customer.
3. **One outcome.** No accepted text says where a write spanning the customer, visit, action and
   history tables keeps its one transaction, or in what order it locks them.
4. **ADR-0003-C42's letter.** Its row reads "archiving a customer changes no visit list". From
   this task's release, archiving changes the state shown in the visit lists for that customer's
   Planned visits. An evaluator reading C42 to the letter must fail CUS-9.

## Decision (proposed)

### 1. An archive cancels the customer's Planned visits and open actions, in its own transaction (ADR-0003; adds a rule; G-1 A, G-2 A, G-3 A, G-4 A, G-7 A)

- The effects follow the customer's move from active to archived. That move is the result of the
  archive's scoped statement (addendum of 2026-11-26) in the same transaction, never a read made
  before it. A repeat archive, a refused archive (missing, 403, 401) and a restore write no visit,
  action or status-history row.
- In that transaction the archive:
  - sets `cancelled` on every visit of that customer that is not cancelled and whose end is after
    the archive instant (Planned at that instant, a visit under way included), and writes nothing
    else of the visit row;
  - sets every action of that customer in To do or In progress to Cancelled. The status is judged
    in the statement that writes it (C48's rule).
  - for each action it cancels, writes one status-history row: from the status that statement
    replaced, to Cancelled, the archiving caller's subject as changer, the mark set exactly when the
    token verified for that request held `manager`, and the archive instant.
- Held and cancelled visits, Done and Cancelled actions, notes and the records of every other
  customer are not written.
- One instant, from the injected clock, read once, serves as the archived state's instant, the
  cut-off between Planned and Held, and each history row's instant.
- The archive's row locks are taken in this order: the customer row, then that customer's visit
  rows, then its action rows, and its history rows are inserted last. An operation that writes
  more than one of these record kinds in one transaction takes their locks in the same order.
- Everything the archive writes, and its read-back, is in one transaction, held by the `data`
  function that writes the archived state. A failure of any statement leaves the customer active
  and every visit, action and history row as before.
- Nothing is deleted, no note is written, and no visit's identifier, customer, owner, times, own
  address or Moved flag is changed. No action's identifier, note, customer, owner, author, mark,
  creation instant, description or due date is changed. When a job queue exists (EKO-5-02),
  ADR-0006 *Change detection* puts each cancelled visit's job into this same transaction. Until
  then, nothing is queued or sent. A restore still writes only the archived state, and reopens
  nothing.

### 2. The effects select the customer's records, under the archive's scope, not the visit or action owner rules (ADR-0003; adds a rule; Q-A A, Q-C A)

- Each effect statement selects records by the identifier of the customer the archive's statement
  archived. It applies the caller's visibility scope to that customer's owner in the same
  statement. It never applies `visit.owner_subject`, `action.owner_subject`, the own-records
  scope of C44 or the owner condition of C48. A caller holding `manager`, with or without `rep`,
  therefore cancels the Planned visits and open actions of any customer it archives, including
  those a rep owns. A caller holding `rep` without `manager` cancels those of the customers it owns.
- ADR-0003-C44 continues to govern every operation that changes a visit named by identifier, and
  ADR-0003-C48 every status change of an action named by identifier. Both are unchanged. A
  caller holding `manager` still cannot move, reschedule or cancel a rep's visit by naming it. The
  cancellations made by an archive are governed by ADR-0003-C51 alone.
- No function is added to the closed system-read list. No operation is added or marked non-CRM.

### 3. ADR-0003-C42 restated: archiving adds and removes no visit, and its cancellations are read as any other (ADR-0003; restates a control — a declared deviation; Q-D A)

ADR-0003-C42's clause "archiving a customer changes no visit list" reads "archiving a customer
adds no visit to and removes no visit from any visit read or list; a visit it cancels
(ADR-0003-C51) is read and listed as a cancelled visit". The rest of C42 is unchanged.

## Options considered

### Q-A, the manager's archive and a rep's visits (ACC-5 against CUS-9)

| Option | Cost | Closes off |
|---|---|---|
| **A. The archive's effects follow the customer: a manager's archive cancels a rep's Planned visits and closes its open actions; C44 and C48 stay the rules for operations naming one record; new control C51** (recommended) | ACC-5's visit sentence is read as being about operations on one visit, not about CUS-9's effect. When EKO-5-02 lands, a manager's archive removes events from a rep's calendar. ADR-0006 already provides for this ("a deletion for ... an archiving"). | Nothing CUS-9 asks for. |
| B. A manager's archive is refused (409) while the customer has a Planned visit that the manager does not own | The manager cannot archive a rep's customer until the rep cancels its visits. This goes against EKO-3-05 C-2 A (the manager archives any customer) and needs a new refusal answer and its disclosure rule (ACC-8). | The manager's archive as built in EKO-3-05. |
| C. A manager's archive cancels the actions but leaves other owners' visits Planned | CUS-9 ("future visits are cancelled") does not hold for a manager's archive. Planned visits of an archived customer stay on My day and in the counts. | CUS-9 for manager archives. |

### Q-B, where the one transaction lives (G-4 A)

| Option | Cost | Closes off |
|---|---|---|
| **A. In the `data` function that writes the archived state. The visit and action statements may be built by their own `data` modules as functions that take the open connection and a required scope and do not commit. The existing per-identifier store methods stay as they are** (recommended) | One `data` function writes four tables. The visit and action modules' "only module that reads or writes" docstrings hold only if their statements are built there. | Nothing. |
| B. A unit of work opened by the service and passed to the three stores | `services` may not name `sqlalchemy` (ADR-0002-C4), so `data` needs a new transaction-handle type, and every store method needs a connection-taking form. This is a new pattern for one use. | One owner of transactions per store. |
| C. A database trigger on `customer.archived_at` | The changer's subject and mark, and the injected instant, are not available to a trigger without session variables. The rule moves into a migration (ADR-0002), outside the `data` scope check (ADR-0003-C35), and the database clock tempts (ADR-0002-C13). | Tests of the rule in the application. |

### Q-C, whose records the effects select

| Option | Cost | Closes off |
|---|---|---|
| **A. Every record of the archived customer, whoever is its visit or action owner** (recommended) | Records owned by someone other than the customer's owner are cancelled too. Before EKO-3-07 only planted rows have that property. CUS-10 moves future visits and open actions to the new owner, so after it too a Planned visit or open action normally has the customer's owner. | Nothing. |
| B. Only records whose `owner_subject` is the customer's owner | A drifted record of an archived customer stays Planned or open, against CUS-9. This adds a second predicate whose only test is a planted row. | CUS-9 for drifted records. |

### Q-D, ADR-0003-C42's clause "archiving a customer changes no visit list"

| Option | Cost | Closes off |
|---|---|---|
| **A. Restate the clause as section 3 says, a declared deviation** (recommended) | The `adr-deviation` label on #317, and one restated row carried by the restatement check of `backend/tests/static/test_eko110_k07_changeset.py`. | Nothing. |
| B. Leave the letter and read "changes no visit list" as membership only | Two accepted controls disagree on every archive of a customer with a Planned visit. An evaluator reading C42 must fail CUS-9. | Nothing. |

### Q-E, a visit planned while its customer is being archived

| Option | Cost | Closes off |
|---|---|---|
| **A. Out of scope, recorded as a follow-up Issue** (recommended; the Analyst's proposed line) | The EKO-4-01 create reads the customer's archived state without a lock, and its foreign-key check takes a lock that does not conflict with the archive's update. A create that read the customer as active can therefore commit a Planned visit after the archive's visit statement ran. The owner can still cancel it (EKO-4-02). | Nothing; it can be closed later without a schema change. |
| B. Close it here: the create's customer lookup takes a lock that conflicts with the archive's customer update | This changes the EKO-4-01 create statement (ADR-0003-C42's area), adds an interleaving test, and widens this task's scope. | Nothing. |

### Q-F, accept this addendum text

A (recommended) accept; B reject. If rejected, no accepted text says who changes a rep's visit as
the effect of a manager's archive. C44's owner-only rule and CUS-9 are then decided against each
other in code. The one-transaction rule and the lock order are unwritten. C42's letter fails on
every archive of a customer with a Planned visit.

## Addendum text — ADR-0003

> ### <acceptance date> — The effects of archiving a customer: its Planned visits and open actions cancelled in the archive's transaction, selected by the customer; ADR-0003-C42 restated
>
> **Status:** Accepted <acceptance date>, as a declared deviation (gate 1 of EKO-4-06, Issue #317).
>
> **What it adds.** The addendum of 2026-11-26 on customers decides who archives a customer. The
> addenda of 2026-11-28 and 2026-12-01 decide who changes a visit or an action named by
> identifier. None decides the writes that CUS-9 attaches to an archive. From this date:
>
> - When an archive moves a customer from active to archived, the same transaction makes these
>   writes. The move is judged by the result of the archive's scoped statement in that
>   transaction.
>   - Every visit of that customer that is not cancelled and ends after the archive instant gets
>     `cancelled` set, and nothing else of the visit row is written.
>   - Every action of that customer in To do or In progress is set to Cancelled. The status is
>     judged in the statement that writes it.
>   - Each of those actions gets one status-history row: from the replaced status, to Cancelled,
>     the archiving caller's subject, the mark set exactly when the token verified for that
>     request held `manager`, and the archive instant.
> - A repeat archive, a refused archive and a restore write no visit, action or history row.
> - One instant from the injected clock serves as the archived state, the Planned cut-off and
>   every history row's instant.
> - Held and cancelled visits, Done and Cancelled actions, notes and every other customer's
>   records are not written. Nothing is deleted.
> - The effect statements select by the archived customer's identifier and apply the caller's
>   visibility scope to that customer's owner. They never apply a visit's or an action's
>   `owner_subject`, the own-records scope of ADR-0003-C44 or the owner condition of ADR-0003-C48.
>   A caller holding `manager` cancels the Planned visits and open actions of any customer it
>   archives. ADR-0003-C44 and C48 still govern every operation naming one visit or one action,
>   and are unchanged.
> - The archived state, the effects and the read-back are written in one transaction, held by
>   the `data` function that writes the archived state. A failure of any part leaves the customer
>   active and every visit, action and history row as before.
> - Locks are taken in this order: the customer row, its visit rows, its action rows, then the
>   history inserts. An operation writing more than one of these kinds in one transaction keeps
>   this order.
> - No function is added to the closed system-read list.
>
> **What it restates.** ADR-0003-C42's clause "archiving a customer changes no visit list" reads
> "archiving a customer adds no visit to and removes no visit from any visit read or list; a visit
> it cancels (ADR-0003-C51) is read and listed as a cancelled visit". The rest of C42 is unchanged.
>
> **New control ADR-0003-C51** (table below). ADR-0003-C41, C44, C47, C48 and C49 are unchanged.
> The session-exempt, role-free and non-CRM lists are unchanged.
>
> **Why.** CUS-9 cancels a customer's future visits and open actions when it is archived. The
> manager archives any customer (EKO-3-05), and ACC-6 attributes a manager's status change to the
> manager. Applying C44's owner-only rule to the effect would leave a manager-archived customer
> with Planned visits. Taking the visit's own owner as the selection would let a drifted record
> escape CUS-9. Writing the effects outside the archive's transaction would leave an archived
> customer with open work and make a retry a no-op. ADR-0006 already requires a visit change and
> its job in one transaction. C42's letter fails on every such archive. Restating an accepted
> control is a declared deviation, following the addenda of 2026-11-20 (C33), 2026-11-22 (C35),
> 2026-11-26 (C33), 2026-11-28 (C41) and 2026-11-30 (C33). Approved by the human at gate 1 of
> EKO-4-06 on <acceptance date> (Issue #317).

## Controls

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C51 | Setup: with the injected clock fixed, rep A's customer X holds visits starting later, under way, ending exactly at the instant, ending one microsecond after it, Held, and cancelled earlier (one of them Moved), and actions in To do, In progress, Done and Cancelled. Rep A's customer W and rep B's customer V hold the same. Then: an archive of X by rep A, by a caller holding `manager` without `rep`, and by one holding both, each on a fresh copy, sets `cancelled` on exactly the visits of X that were not cancelled and end after the instant, with every other column of those rows byte-equal; it sets exactly the To do and In progress actions of X to Cancelled, each with exactly one new history row holding its previous status, the caller's subject, a mark set exactly when the caller's token held `manager`, and the instant equal to X's `archived_at`; every other row of every owned table is byte-equal, W's and V's included; a visit or action of X whose `owner_subject` is not X's owner is cancelled in the same way; rep B's archive of X answers equal to the same request on a well-formed identifier that exists nowhere (status, body, headers other than `Eko-Correlation-Id`) and changes no row; administrator-only and role-less callers get 403 and change no row; a repeat archive and a restore change no visit, action or history row; with a database error injected on the archive's last write, and on its visit write, the answer is an error, X reads active and every row is byte-equal, and the same archive sent again applies every effect once; removing from the effect statements the condition on the archived customer, the dependence on the archive statement's result, or the instant, fails a test. |
| ADR-0003-C42 (restated) | As ADR-0003-C42 of 2026-11-26, its clause "archiving a customer changes no visit list" reading "archiving a customer adds no visit to and removes no visit from any visit read or list; a visit it cancels (ADR-0003-C51) is read and listed as a cancelled visit"; every other clause unchanged. |

## Open questions for gate 1

- **Q-A, the manager's archive and a rep's visits.** A, recommended: the effects follow the
  customer; C44 and C48 unchanged for single-record operations; new C51. B: refuse the manager's
  archive while another owner's Planned visit exists. C: the manager's archive leaves others'
  visits Planned.
- **Q-B, where the one transaction lives.** A, recommended: in the `data` function writing the
  archived state, with non-committing, scope-taking statement builders in the visit and action
  modules. B: a unit of work opened by the service. C: a database trigger.
- **Q-C, whose records.** A, recommended: every record of the archived customer. B: only those
  whose `owner_subject` is the customer's owner.
- **Q-D, C42's letter.** A, recommended: restate the clause, a declared deviation (label
  `adr-deviation` on #317). B: leave it.
- **Q-E, a visit planned during the archive.** A, recommended: out of scope, a follow-up Issue. B:
  close it here by locking the customer in the EKO-4-01 create.
- **Q-F, accept this addendum text** (A, recommended), or reject it (B).
