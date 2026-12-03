# EKO-4-04 — Actions as owned records: the scope owner and the action's owner, creating an action from one's own note, who changes its status, who edits it, its status history, the names in an action answer, and the action subjects in the reference set — ADR-0003 and ADR-0005 addendum draft — 2026-12-01

**Status:** Draft — pending approval
<!-- Only a human changes this status. Each "Addendum text" section below is appended to its
decision (ADR-0003, ADR-0005) as a dated addendum (date = human acceptance) in this task's gate-3
documentation PR. This file is never itself appended to or edited inside an accepted text. -->

## Context

EKO-4-04 (Issue #312) adds the fourth owned record after the customer, the visit and the note: the
action, created from a note, with a status that moves through the glossary and a history of every
status change (ACT-1, ACT-2, ACT-3, ACC-4, ACC-5, ACC-6, ACC-8, PRH-4, PRH-6). The texts below are
written for the recommended option of every gate-1 question (G-1..G-12 of the Story and the
Analyst, Q-A..Q-F of this draft).

What the accepted decisions already settle:

- ADR-0003 addendum of 2026-11-17, *Where it is enforced*: "a later task adding an owned record
  names its tables and owner rule at its gate 1"; *Outside the scope means missing*: "A record
  outside the caller's scope is answered exactly as a well-formed identifier that exists nowhere".
- ADR-0003 addendum of 2026-11-26 (customers): "a state-dependent answer is given only inside the
  scope, judged on the row the scoped statement selected, in the transaction that writes it."
- ADR-0003 addendum of 2026-11-30 (notes): a note's owner is its customer's owner, by join;
  "Only a note's author changes it"; "the manager mark is set exactly when the token verified for
  that request held `manager` ... The mark is never an authority"; C33's create clause now reads
  "a create of a customer or a visit ...; the creation of a note is governed by ADR-0003-C45", so
  it does not speak of actions.
- ADR-0002 *Now, today, and Europe/Warsaw days*: "A **calendar date** with no time of day (an
  action's due date) is stored as `date`, interpreted as a Europe/Warsaw calendar date. A
  comparison with "today" (due today, overdue) compares it with the clock's Europe/Warsaw date".
- ADR-0005 PD-C3 holds "the action description (ACT-1)"; PD-C4 holds "the action's owner, author,
  due date and status; the author of each action status change (ACT-2)"; *What may appear in
  logs* never writes "action descriptions"; *Erasure* removes "every action created from those
  notes, with its description and its status changes".
- ADR-0005 addendum of 2026-11-22: "A column holding a staff subject is named with the suffix
  `_subject`, and the task that adds one adds it to the set in the same release and names it at
  its gate 1." Addendum of 2026-11-30: "**A staff display name appears only** in the manager's
  reps list, the caller's own session read and a note answer ... Adding an answer to this list is
  a gate-1 decision of the task that adds it, recorded here by addendum."

What they leave open:

1. **The action table's owner rule**, and the collision of words: ACT-1 gives an action an
   "owner" (the note's author, or the customer's owner when the manager creates it) that is not
   necessarily the owner deciding visibility.
2. **Who creates an action.** No control states "only from a note the caller wrote".
3. **Who changes an action's status.** ADR-0003-C41 governs customers, C44 visits, C46 notes. None
   states the split ACC-4, ACC-5 and PRH-6 give actions: the owner moves it, the manager only
   closes it.
4. **Who edits an action's description and due date** (G-2 A, G-9 A).
5. **The status history**: an owned table reached only through its action.
6. **Staff display names in a fourth kind of answer**, and staff subjects in the action answers.
7. **Three new `_subject` columns** for the reference set, and the classification of the columns
   PD-C3 and PD-C4 do not name.

## Decision (proposed)

### 1. The action and its history are owned tables; their scope owner is the customer's owner (ADR-0003; adds a rule; G-6 A)

- The action table and its status-history table are owned tables. The scope owner of an action,
  and of each of its history rows, is the owner of the action's customer
  (`customer.owner_subject` of `action.customer_id`), applied in the statement that reads or
  writes the row. Visibility is decided by that rule, never by the action's owner, its author or
  its note's author: a caller holding `rep` without `manager` reads the actions, and their
  history, of the customers it owns; a caller holding `manager` reads every action.
- **The action's owner (ACT-1) is a value of the record, stored in `action.owner_subject`.** It
  decides who changes the action (sections 3 and 4) and is shown; it never decides visibility.
  Where ADR-0003-C33 speaks of the caller that "does not own the record", for the action table
  it means the scope owner. Before reassignment (EKO-3-07) the two coincide for every action an
  operation can create; EKO-3-07 decides at its gate 1 what reassignment does to either.
- An action stores its note (`action.note_id`) and its customer (`action.customer_id`), both
  `NOT NULL`, each a foreign key with no cascading action. Its customer is its note's
  `customer_id`, taken from the note row the scoped statement selected, never from a request
  value. A history row stores its action (`NOT NULL`, foreign key, no cascading action).

### 2. Creating an action: only from a note the caller wrote (ADR-0003; adds a rule)

- The note is selected under the caller's note scope (ADR-0003-C45) together with the authorship
  condition (ADR-0003-C46's `author_subject` equal to the caller's subject). No role beyond a
  visibility scope is required, so a caller holding `manager` without `rep` creates from its own
  note.
- Answers in this order, each judged only when the ones before it passed: the access decision; the
  body alone (422); the note under the note scope (404 when it selects nothing); a note in that
  scope that the caller did not author (403 `not permitted`, for every caller). No customer or
  visit state refuses a create (G-5 A). The lookup and the insert run in one transaction; a
  refused create stores nothing.
- The new action's status is To do. Its author is the caller's subject. Its owner is the caller's
  subject when the token verified for that request does not hold `manager`, and the scope owner of
  the note's customer, read in the same transaction, when it does (ACT-1). Its manager mark is set
  exactly when that token held `manager`. None of owner, author, mark, status, creation instant or
  Overdue is ever a request value; a body naming one is a 422 unknown field.
- No history row is written at creation (G-11 A).

### 3. Changing an action's status: its owner moves it, a manager only closes it (ADR-0003; adds a rule; G-3 A, G-4 A, G-8 A)

- The action is selected under the caller's action scope (section 1). A caller whose subject is
  `action.owner_subject` may make every glossary transition, whatever its roles: ownership, not
  role, decides (the authorship precedent of ADR-0003-C46). A caller holding `manager` that is not
  the action's owner may make only a transition to Done or to Cancelled. Any other caller inside
  the scope is refused.
- Answers in this order, each judged only when the ones before it passed: the access decision; the
  body alone (422, an unknown status value included); the action under the action scope (404 when
  it selects nothing); a target status the caller may not set on that action (403
  `not permitted`); a transition the glossary does not allow from the stored status, a change to
  the same status included (409 with a fixed detail naming no value). The transition is judged
  against the status the writing statement finds, in that statement, so two interleaved changes
  never store a pair the glossary does not allow (G-8 A).
- An accepted change and its history row (from-status, to-status, the changer's subject, the
  changer's manager mark set exactly when the token held `manager`, the instant from the injected
  clock) are written in one transaction. A refused change writes neither. A change never alters
  the action's identifier, note, customer, owner, author, mark, creation instant, description or
  due date.
- The mark on a history row is never an authority, as for notes.

### 4. Editing an action: only a caller that is both its owner and its author (ADR-0003; adds a rule; G-2 A, G-9 A)

- An edit changes only the description and the due date. Answers in this order: the access
  decision; the body alone (422); the action under the action scope (404 when it selects nothing);
  an action in that scope whose `owner_subject` or `author_subject` is not the caller's subject
  (403 `not permitted`, for every caller). Both conditions and the scope are applied in the
  statement that writes the row. An edit writes no history row and changes no status.
- No delete operation exists for an action.

### 5. Overdue (ADR-0002; applies the existing rule)

- Overdue is computed on every read from the due date and the stored status against "today", the
  Europe/Warsaw date of the injected clock's instant (ADR-0002 *Now, today*). It is never stored,
  never a column and never a request value. Where the comparison is made in a statement, "today"
  is a bind parameter; no statement evaluates the database's date.

### 6. The names in an action answer (ADR-0003 and ADR-0005; adds to the closed list; Q-D A)

- An action answer carries its owner's and its author's display names, and a history row its
  changer's display name, each from the copy, read in the statement that applies the caller's
  action scope, or none when there is no copy or no name. An action answer tells the caller
  whether it is the action's owner and whether it is its author; a history row whether the
  caller made that change. No action or history answer carries a staff subject.

### 7. The action subjects in the reference set; classification (ADR-0005; adds items)

- The reference set is exactly `customer.owner_subject`, `visit.owner_subject`,
  `note.author_subject`, `action.owner_subject`, `action.author_subject` and
  `action_status_change.changer_subject`. ADR-0005-C21 holds for each. The retention's existing
  reference read reads the action and history tables as well; no function is added to the closed
  system-read list.
- The action description stays PD-C3. PD-C4 also holds an action's note and customer links, its
  creation instant and its manager mark, and a history row's from-status, to-status, instant and
  manager mark. No category is added, so no impact assessment is claimed.

## Options considered

### Q-A, the term "owner" on the action table

| Option | Cost | Closes off |
|---|---|---|
| **A. Scope owner = the customer's owner (by join, G-6 A); ACT-1's owner stored as `action.owner_subject`, stated never to decide visibility** (recommended) | One sentence reading C33's "own the record" for this table; the column shares its name with `customer.owner_subject` and `visit.owner_subject`, which do decide visibility, so the planted row (owner A on B's customer) is the only test that separates the two predicates before EKO-3-07. | Nothing the brief asks for. |
| B. Same rule, but ACT-1's owner stored under another name (for example `assignee_subject`) | The schema and the brief use two words for one thing; PD-C4 and the Story say "owner". | Nothing. |
| C. Scope owner = `action.owner_subject` (G-6 B), as visits (ADR-0003-C42) | After reassignment a closed action stays with its former owner and the customer's new owner does not read it. | One scope for a customer's notes and actions. |

### Q-B, a caller that can read an action but may not make the change

| Option | Cost | Closes off |
|---|---|---|
| **A. 403 `not permitted`, for every caller** (recommended; the precedent of ADR-0003-C46) | None: the caller reads that action. | Nothing. |
| B. The 404 of a missing action | Untrue for a caller that just listed the action; the SPA cannot tell "not yours" from "gone". | A truthful refusal; K-04's 403 contrasts. |

### Q-C, the order of the permission and the transition refusals

| Option | Cost | Closes off |
|---|---|---|
| **A. Permission (403) before the transition (409)** (recommended; the order of ADR-0003-C44) | A manager asking Done → To do is told 403, not 409. | Nothing. |
| B. Transition first | A manager is told the glossary refuses a move it could never make. | One answer order across owned records. |

### Q-D, staff display names in action answers

| Option | Cost | Closes off |
|---|---|---|
| **A. Owner, author and changer names, under the action scope, added to the closed list; a new control ADR-0005-C26** (recommended) | One marker per name in the K-05 and K-07 scenarios. | A later answer adding a name without a gate-1 decision. |
| B. Owner name only; author and changer shown by the manager mark and the "is the caller" flag | The SPA cannot say which manager made a change when there are two. | Nothing. |
| C. No names | The manager's Follow-ups owner column (G-12 A) cannot show whose action it is. | The Story's owner column. |

### Q-E, the history table

| Option | Cost | Closes off |
|---|---|---|
| **A. A separate owned table `action_status_change`, reached only through its action** (recommended) | A second owned table in the ADR-0003-C35 check and a third subject column. | Nothing. |
| B. Only the latest change on the action row | ACT-2 asks for "each status change"; K-03 M3 shows the loss. | ACT-2. |

### Q-F, accept these addendum texts

A (recommended) accept; B reject. If rejected, the action table has no owner rule (ADR-0003-C35
cannot name it, and no task that persists actions fits the architecture), the owner/manager split
is decided in code only, three `_subject` columns break ADR-0005-C21, and every action answer
showing a name breaks ADR-0005-C25's closed list.

## Addendum text — ADR-0003

> ### <acceptance date> — Actions as owned records: the scope owner and the action's owner, creating an action from one's own note, its owner moves it and a manager only closes it, its owner-author edits it, its status history
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-4-04, Issue #312).
>
> **What it adds.** The addendum of 2026-11-17 has a later task adding an owned record name its
> tables and owner rule at its gate 1. From this date:
>
> - The action table and its status-history table `action_status_change` are owned tables. Their
>   scope owner is the owner of the action's customer (`customer.owner_subject` of
>   `action.customer_id`), applied in the statement that reads or writes the row; a history row is
>   reached only through its action. A caller holding `rep` without `manager` reads the actions
>   and history of the customers it owns; a caller holding `manager` reads every action. Where
>   ADR-0003-C33 speaks of a caller that "does not own the record", for these tables it means the
>   scope owner.
> - The action's owner of ACT-1 is a value of the record, `action.owner_subject`; it decides who
>   changes the action and never decides visibility. An action stores its note and its customer,
>   both `NOT NULL` with no cascading action; its customer is its note's, taken from the note row
>   the scoped statement selected.
> - An action is created only from a note the caller authored, selected under the caller's note
>   scope and the authorship condition. On a create the answers come in this order: the access
>   decision; the body alone (422); the note under the note scope (404 when it selects nothing); a
>   note in that scope the caller did not author (403 `not permitted`). No customer or visit state
>   refuses it. Its status is To do, its author the caller's subject, its owner the caller's
>   subject unless the token verified for that request held `manager`, and then the scope owner of
>   the note's customer; its mark is set exactly when that token held `manager`. None of these is
>   ever a request value. A refused create stores nothing; a create writes no history row.
> - The action's owner makes every glossary transition, whatever its roles; a caller holding
>   `manager` that is not its owner makes only Done and Cancelled; any other caller in the scope
>   is refused. On a status change the answers come in this order: the access decision; the body
>   alone (422); the action under the action scope (404); a target the caller may not set (403
>   `not permitted`); a transition the glossary does not allow from the stored status, the same
>   status included (409). The transition is judged in the statement that writes the status. An
>   accepted change and its history row (from, to, the changer's subject, its mark set exactly when
>   the token held `manager`, the clock's instant) are written in one transaction; a refused change
>   writes neither.
> - Only a caller that is both the action's owner and its author edits it, and only its
>   description and due date. On an edit the answers come in this order: the access decision; the
>   body alone (422); the action under the action scope (404); an action in that scope whose owner
>   or author is not the caller (403 `not permitted`). The conditions and the scope are applied in
>   the statement that writes the row. No operation deletes an action.
> - No change alters an action's identifier, note, customer, owner, author, mark or creation
>   instant. No mark is an authority. An action answer carries its owner's and author's display
>   names, a history row its changer's, read under the caller's action scope, or none; flags telling
>   the caller whether it is the owner, the author or the changer; never a staff subject.
> - No function is added to the closed system-read list.
>
> **New controls ADR-0003-C47, ADR-0003-C48 and ADR-0003-C49** (table below). This adds rules and
> restates none, so it is not a deviation. ADR-0003-C33, C41, C42, C44, C45 and C46 are unchanged;
> the session-exempt, role-free and non-CRM lists are unchanged, and no action operation is marked
> non-CRM.
>
> **Why.** ACC-4 gives a rep its own customers' actions; ACC-5 and PRH-6 let the manager create
> actions from its own notes and close any action but edit none of a rep's; ACT-1 makes the
> customer's owner the owner of a manager-created action and CUS-10 keeps that owner through a
> reassignment, so it is stored and cannot be the visibility rule. The customer rule (C41) would let
> the manager edit any action; the note rule (C46) would let no one but the author move it.
> Approved by the human at gate 1 of EKO-4-04 on <acceptance date> (Issue #312).

## Addendum text — ADR-0005

> ### <acceptance date> — The action subjects in the reference set; the items of an action; staff display names in an action answer
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-4-04, Issue #312).
>
> **What it adds.** From this date:
>
> - The reference set of the addendum of 2026-11-22 is exactly `customer.owner_subject`,
>   `visit.owner_subject`, `note.author_subject`, `action.owner_subject`, `action.author_subject`
>   and `action_status_change.changer_subject`. ADR-0005-C21 holds for each of them. The
>   retention's reference read reads the action and history tables; the closed system-read list is
>   unchanged.
> - The action description stays **PD-C3**. **PD-C4** also holds an action's note and customer
>   links, its creation instant and its manager mark, and a status change's from-status,
>   to-status, instant and manager mark. No category is added.
> - `action.note_id` and `action.customer_id` are `NOT NULL`, each a foreign key with no cascading
>   action, and `action_status_change.action_id` is `NOT NULL` with no cascading action, so erasure
>   finds every action and status change by its customer and its note (*Erasure*,
>   ADR-0005-C14). Overdue is never stored.
> - **A staff display name also appears** in an action answer, as the name of that action's owner
>   and of its author, and in a status-change answer, as the name of its changer, each read under
>   the caller's scope for that action. The rest of the closed list of the addendum of 2026-11-30
>   is unchanged.
>
> **New control ADR-0005-C26.** This adds items and rules and restates none, so it is not a
> deviation. Every other rule and control of this decision is unchanged.
>
> **Why.** The addendum of 2026-11-22 has the task that adds a `_subject` column name it at its
> gate 1; without it an owner's, author's or changer's name is deleted 180 days after the last
> login while its actions still show it. The addendum of 2026-11-30 closes the list of answers
> that show a staff name and makes each addition a gate-1 decision recorded here. Approved by the
> human at gate 1 of EKO-4-04 on <acceptance date> (Issue #312).

## Controls

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C47 | With customers, notes and actions of reps A and B stored, notes of a caller holding `manager` on A's customer, and an action owned by A planted on a customer B owns: every action read and list, and every history read, answers a caller holding `rep` without `manager` exactly the actions of the customers it owns, the planted action included for B and excluded for A, and a caller holding `manager` every action; another owner's action, or a note, customer or action list of another owner, named by identifier, answers equal to the same request on a well-formed identifier that exists nowhere (status, body, headers other than `Eko-Correlation-Id`); an action is created only from a note whose `author_subject` is the caller's subject inside its note scope: rep B naming A's note gets the missing-note answer, a caller holding `manager` naming A's note and rep A naming the manager's note on A's customer get 403 `{"detail":"not permitted"}`, and nothing is stored; a stored action's customer is its note's `customer_id`, its status To do, its `author_subject` the caller's subject, its `owner_subject` the caller's subject when the caller's token lacked `manager` and the customer's `owner_subject` when it held it, its mark set exactly when it held `manager`, and no history row exists for it; a body naming an owner, an author, a status, a mark, a time or Overdue is a 422 and stores nothing; a mark rewritten in the database changes no answer or refusal but the mark itself; administrator-only and role-less callers get 403 on every action operation; the action and `action_status_change` tables are owned tables of the ADR-0003-C35 check, none of their foreign keys has a cascading action, and removing the scope from the statement of the action read, the action list, the history read or the note lookup of a create fails a test. |
| ADR-0003-C48 | For a status change of an action named by identifier, on every pair of stored and target status: the action's owner, holding `rep`, `rep` and `manager`, or `manager` alone, has exactly the glossary transitions accepted; a caller holding `manager` that is not the owner has exactly To do → Done or Cancelled and In progress → Done or Cancelled accepted, and a target of To do or In progress answered 403 `{"detail":"not permitted"}`; a caller holding `rep` without `manager` that can read the action but does not own it gets 403 `{"detail":"not permitted"}`; a rep naming another owner's customer's action gets the missing-action answer; a transition outside the glossary, the same status included, is answered 409 with a fixed detail; after any refused change the action row and its history are byte-equal; each accepted change adds exactly one history row holding from-status, to-status, the caller's subject, a mark set exactly when the caller's token held `manager` and the clock's instant, and alters no other column of the action; of two interleaved changes from In progress to Done and to Cancelled, one is accepted and the other refused, and no history row holds a pair outside the glossary; the ownership and scope conditions and the stored status are applied in the statement that writes the row, so removing any of them from that statement alone, with any read that checks it kept, fails a test or is recorded as a redundant layer by QA. |
| ADR-0003-C49 | For the edit of an action named by identifier: a caller that is both its `owner_subject` and its `author_subject` changes its description and due date, and its identifier, note, customer, status, owner, author, mark, creation instant and history are byte-equal afterwards; a caller that can read the action and is not both, a caller holding `manager` on a rep's action, a rep on a manager-created action it owns and a caller holding `manager` on an action it authored included, gets 403 `{"detail":"not permitted"}` and the action is byte-equal; a rep naming another owner's customer's action gets the missing-action answer; a body naming anything but the description and the due date is a 422 and changes nothing; the conditions and the scope are applied in the statement that writes the row, so removing either from that statement alone fails a test or is recorded as a redundant layer by QA. |
| ADR-0005-C26 | With marker display names, in NFC and NFD, in the copies of an action's owner, its author and a status change's changer: across every action create, edit, status change, read, list and history read, successful and refused, by reps A and B, a caller holding `manager`, one holding `rep` and `manager`, an administrator-only and a role-less caller, each marker appears only as that name of that action or change in an answer to a caller whose scope holds the action, and in no other answer, error body, header, URL or in-process log record at DEBUG; a description marker in NFC and NFD appears only in that action's own answers; no action or history answer carries a staff subject; `action.owner_subject`, `action.author_subject` and `action_status_change.changer_subject` are in the reference set held in the code and in the test, and a copy whose subject only one of them holds is kept past 180 days after its last login; after `alembic upgrade head` no column of the action or history table holds Overdue. |

## Open questions for gate 1

- **Q-A, the term "owner".** A, recommended: scope owner = the customer's owner; ACT-1's owner in
  `action.owner_subject`, never visibility. B: another column name. C: visibility by
  `action.owner_subject` (equals G-6 B).
- **Q-B, a reader that may not make the change.** A, recommended: 403 `not permitted`. B: the
  missing-action 404.
- **Q-C, answer order.** A, recommended: permission before the transition. B: transition first.
- **Q-D, names in action answers.** A, recommended: owner, author and changer names, added to the
  closed list. B: owner only. C: none.
- **Q-E, the history.** A, recommended: a separate owned table. B: the latest change only (breaks
  ACT-2).
- **Q-F, accept these addendum texts** (A, recommended), or reject them (B).
