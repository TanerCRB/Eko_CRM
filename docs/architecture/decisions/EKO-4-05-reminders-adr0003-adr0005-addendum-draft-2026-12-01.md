# EKO-4-05 — The reminders read: an action list narrowed to the caller's own due actions, its count, its entries as action answers, and nothing stored about a read — ADR-0003 and ADR-0005 addendum draft — 2026-12-01

**Status:** Draft — pending approval
<!-- Only a human changes this status. Each "Addendum text" section below is appended to its
decision (ADR-0003, ADR-0005) as a dated addendum (date = human acceptance) in this task's gate-3
documentation PR. This file is never itself appended to or edited inside an accepted text.
Precondition: these texts build on the EKO-4-04 addendum texts (ADR-0003-C47, C48, C49 and
ADR-0005-C26, file EKO-4-04-actions-adr0003-adr0005-addendum-draft-2026-12-01.md). Re-read
2026-12-03 against `main` at 4ef006b: those texts are appended to ADR-0003 and ADR-0005 as the
addenda of 2026-12-01 (ADR-0003 "Actions as owned records: ..."; ADR-0005 "The action subjects in
the reference set; ...") by EKO-4-04's gate-3 documentation PR #315, with their control numbers
unchanged and one dated gate-3 note in ADR-0005 (`action_status_change.position` added to PD-C4),
which this draft does not touch. These texts are appended after those, never before; "the
addendum of 2026-12-01" below names them. -->

## Context

EKO-4-05 (Issue #313) adds one read: after login the signed-in app shows a count and a list of the
caller's actions that are due today or earlier and are not Done or Cancelled (ACT-4; ACT-3, ACC-4,
ACC-5, ACC-6, ACC-8, PRH-4, PRH-5). It adds no table, no column and no write. The texts below are
written for the recommended option of every gate-1 question (G-1..G-7 of the Story and the Analyst,
Q-A..Q-C of this draft); G-1 A ("their actions" = the actions the caller owns or authored, inside
the action read scope) is the one that shapes them.

What the accepted decisions already settle:

- ADR-0003 addendum of 2026-11-17, *Where it is enforced*: "Every `data` function that reads or
  changes rows of an owned table takes that scope as a required argument with no default and
  applies it in the statement that selects by identifier."
- ADR-0003 addendum of 2026-11-20: "A list operation may take request values (a search term, an
  owner filter) that select records within the scope. The `data` function applies them in the same
  statement as the scope, joined by AND"; "A request value never becomes a visibility scope"; C33
  restated: "a list given a search or filter answers exactly the records of that set which the
  search or filter selects".
- ADR-0003 addendum of 2026-11-28, for a successful write: the answer "carries no count, flag or
  other trace" of records outside the caller's scope; "A trace of out-of-scope records (a count, a
  flag) would be the same disclosure in a smaller form."
- ADR-0003 *Roles*: an account holding only `administrator` "is denied every API operation that
  reads or changes customers, visits, notes, actions or dashboards (HTTP 403)".
- ADR-0002 *Now, today, and Europe/Warsaw days*: "A comparison with "today" (due today, overdue)
  compares it with the clock's Europe/Warsaw date, passed into the query as a parameter."
- ADR-0005 PD-C3 holds "the action description (ACT-1)"; *What may appear in logs* never writes
  "action descriptions"; *The user's browser*: the SPA "holds personal data only in the memory of
  an open page" and "Every API response carrying personal data is sent with
  `Cache-Control: no-store`" (ADR-0005-C12).
- The ADR-0003 and ADR-0005 addenda of 2026-12-01 (EKO-4-04, appended 2026-12-03): the action
  scope owner is "the owner of the action's customer (`customer.owner_subject` of
  `action.customer_id`)"; "The action's owner of ACT-1 is a value of the record,
  `action.owner_subject`; it decides who changes the action and never decides visibility";
  ADR-0003-C47 "every action read and list ... answers ... a caller holding `manager` every
  action"; ADR-0005: "Overdue is never stored", and "A staff display name also appears in an action
  answer, as the name of that action's owner and of its author". That Overdue is computed on every
  read against "today", and that "today" is a bind parameter wherever the comparison is made in a
  statement, is section 5 of the EKO-4-04 draft's *Decision*, which applies ADR-0002 *Now, today*;
  it is not in the appended text. EKO-4-04 computes Overdue in the application, not in a statement.

What they leave open:

1. **A list narrowed by the caller's own subject.** The 2026-11-20 rule speaks of request values.
   The reminders read narrows by a value taken from the caller (its subject compared with
   `action.owner_subject` and `action.author_subject`), and by the due rule. Read to the letter,
   C47's list clause ("a caller holding `manager` every action") fails on a `manager`-only caller
   whose reminders hold only what it owns or authored; and a selection on `action.owner_subject`
   sits beside the EKO-4-04 sentence that this column "never decides visibility". Nothing says
   which of the two is the scope and which the selection.
2. **A count beside a list.** The 2026-11-28 rule bounds traces in the answer of a write, not of a
   read. A count computed over another selection than the list is the disclosure that rule names.
3. **Whether a reminders entry is "an action answer"** for the closed list of ADR-0005-C26, or a
   new answer that the closed-list rule ("Adding an answer to this list is a gate-1 decision of the
   task that adds it, recorded here by addendum") requires to be recorded.
4. **Nothing stored about a read.** No text forbids a "seen", "dismissed" or "reminded" mark; ACT-4
   needs none, and one would be a new PD-C4 item and a write on a read path.

## Decision (proposed)

### 1. The reminders read is an action list narrowed to the caller's own due actions (ADR-0003; adds a rule)

- The reminders read applies the caller's action scope of the addendum of 2026-12-01 in its
  statement. Within that scope, joined by AND in the same statement, it selects the
  actions whose `owner_subject` or `author_subject` is the caller's subject, whose status is To do
  or In progress, and whose due date is set and is not after "today" (ADR-0002 *Now, today*: the
  Europe/Warsaw date of the injected clock's instant, a bind parameter). One "today" is taken for
  the whole read, and it is the one that decides each entry's Overdue.
- The owner-or-author condition is a selection within the scope, never a visibility scope: it is
  not an `OwnedBy` or `AllRecords` value, it never replaces or widens the action scope, and the
  EKO-4-04 rule that `action.owner_subject` never decides visibility stands. The caller's subject
  comes from the caller value only. No request value names, or changes, the owner, the author, the
  day or the status the read selects.
- The answer holds the selected actions and their count, the count being the number of those
  entries. It carries no count, flag or other trace of an action outside that selection. With
  nothing selected the answer is the same success with no entries and a count of zero.
- The read needs `rep` or `manager`, as every action operation: an administrator-only or role-less
  caller gets 403 and a request without a session 401. It is not on the session-exempt, role-free
  or non-CRM lists. It writes no row.

### 2. A reminders entry is an action answer; nothing is stored about a read (ADR-0005; records the gate-1 decision, adds no item)

- Each entry of the reminders answer is an action answer in the sense of the addendum of
  2026-12-01: the same fields, read under the same scope, for the same caller at
  the same instant. The closed list of answers carrying a staff display name is unchanged; no
  other answer is added to it.
- The reminders read stores nothing about having been read, shown, seen or dismissed: no column, no
  table, no row in the database, and nothing in the browser beyond the memory of the open page
  (*The user's browser*). No category or item is added.

## Options considered

### Q-A, a control for the reminders read

| Option | Cost | Closes off |
|---|---|---|
| **A. A new control ADR-0003-C50 for the reminders read; ADR-0003-C47 unchanged** (recommended) | One control and one scenario (EKO-4-05 K-03 already holds it: the planted row, the manager-only caller, the `rep`+`manager` caller). | Nothing. |
| B. No text; the read relies on ADR-0003-C47 and C33 restated on 2026-11-20 | No addendum. But C47's letter ("a caller holding `manager` every action") fails on the manager-only caller's narrowed answer, the 2026-11-20 rule speaks only of request values, and the owner-or-author predicate EKO-4-04 bars from visibility stands next to the scope with no text saying which is which: an evaluator must pick a reading, and K-03 M1/M5 have no decision behind them. | A decision-backed separation of scope and selection on this read. |
| C. Restate C47 inside the EKO-4-04 draft before #312 merges | Edits another task's draft that its gate 1 accepted for implementation; reopens #312's gate 1 and couples the two merges. | #312 merging on its own gate record. |
| D. Restate C47 in this addendum after EKO-4-04's is appended, a declared deviation | The `adr-deviation` label on #313 to restate a control days old, when an added control states the same without touching it. | Nothing. |

### Q-B, the ADR-0005 text

| Option | Cost | Closes off |
|---|---|---|
| **A. A short ADR-0005 addendum: the entries are action answers, the closed list unchanged, nothing stored about a read; no new control, ADR-0005-C26 covering the read as an action list** (recommended) | One dated paragraph. | Nothing. |
| B. No ADR-0005 text | Whether the reminders answer is an addition to the closed list stays unrecorded, though the closed-list rule asks each addition to be recorded; a later "seen" mark meets no written rule. | A recorded answer to the closed-list question. |

### Q-C, accept these addendum texts

A (recommended) accept; B reject. If rejected, the reminders read stands on C47's letter, which its
manager-only answer breaks, the scope/selection split is decided in code only, and a count or a
"seen" mark meets no written rule.

## Addendum text — ADR-0003

> ### <acceptance date> — The reminders read: an action list narrowed to the caller's own due actions
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-4-05, Issue #313).
>
> **What it adds.** The addendum of 2026-11-20 lets a list take request values that select records
> within the scope; the addendum of 2026-12-01 makes actions owned records whose scope owner is
> the customer's owner. From this date:
>
> - The reminders read applies the caller's action scope in its statement and, joined by AND in the
>   same statement, selects the actions whose `owner_subject` or `author_subject` is the caller's
>   subject, whose status is To do or In progress, and whose due date is set and not after "today"
>   of *Now, today, and Europe/Warsaw days* in ADR-0002, one value for the whole read, the same one
>   that decides each entry's Overdue.
> - The owner-or-author condition is a selection within the scope, never a visibility scope: it is
>   not an `OwnedBy` or `AllRecords` value and never replaces or widens the action scope;
>   `action.owner_subject` still never decides visibility. The caller's subject comes from the caller
>   value only; no request value names or changes the owner, author, day or status selected.
> - The answer holds the selected actions and their count, the number of those entries, and no
>   count, flag or other trace of any other action. With nothing selected it is the same success with
>   no entries and a count of zero.
> - The read needs `rep` or `manager`; administrator-only and role-less callers get 403, a request
>   without a session 401. It writes no row. No function is added to the closed system-read list.
>
> **New control ADR-0003-C50** (table below). This adds a rule and restates none, so it is not a
> deviation. ADR-0003-C33, C47, C48 and C49 are unchanged; the session-exempt, role-free and non-CRM
> lists are unchanged, and the reminders read is not marked non-CRM.
>
> **Why.** ACT-4 reminds a user of "their" actions: for a manager that is what it owns or created,
> not every action it may read (ACC-5), so the read narrows C47's scope by the caller's own subject.
> A subject comparison on `action.owner_subject` that stood in for the scope would show a rep the
> action it owns on another rep's customer, which EKO-4-04 keeps out of its reads; a count taken over
> another selection than the list is the trace the addendum of 2026-11-28 forbids. Approved by the
> human at gate 1 of EKO-4-05 on <acceptance date> (Issue #313).

## Addendum text — ADR-0005

> ### <acceptance date> — The reminders entries are action answers; nothing is stored about a read
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-4-05, Issue #313).
>
> **What it adds.** From this date:
>
> - Each entry of the reminders answer (ADR-0003 addendum of <acceptance date>) is an action answer
>   in the sense of the addendum of 2026-12-01, read under the caller's action scope. The closed list of answers carrying a staff display name is unchanged; ADR-0005-C26 holds
>   for the reminders read as an action list.
> - Nothing is stored about a reminders read having been made, shown, seen or dismissed, in the
>   database or in the browser beyond the memory of the open page. No category or item is added.
>
> **No new control.** This adds rules and restates none, so it is not a deviation. Every other rule
> and control of this decision is unchanged.
>
> **Why.** The closed-list rule asks the task that may add an answer to record at gate 1 whether it
> does. ACT-4 needs no read state; a "seen" mark would be a new PD-C4 item and a write on a read.
> Approved by the human at gate 1 of EKO-4-05 on <acceptance date> (Issue #313).

## Controls

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C50 | With customers, notes and actions of reps A and B stored, an action created by a caller holding `manager` without `rep` from its own note on A's customer (owner A), actions created by a caller holding `rep` and `manager` on its own customer and on B's customer (owner B), an action owned and authored by A planted on a customer B owns, and, for each, actions in each status, with no due date and due before, on and after the clock's Europe/Warsaw day: the reminders read answers each caller exactly the actions inside its action scope whose `owner_subject` or `author_subject` is its subject, whose status is To do or In progress and whose due day is not after that day, and a count equal to the number of those entries; the planted action is in no caller's answer; the `manager`-only caller's answer holds only the actions it owns or authored; rep A's answer equals (status, body, headers other than `Eko-Correlation-Id`) its answer in the same world without B's customers and actions; a request value naming a subject, an owner, an author, a day or a status changes neither the entries nor the count; each entry's Overdue equals that of the same action's by-identifier read at the same instant; administrator-only and role-less callers get 403 and a request without a session 401; every application table is byte-equal after any reminders read, successful or refused; removing the action scope from the reminders statement while keeping the owner-or-author condition, or dropping that condition while keeping the scope, fails a test. |

## Open questions for gate 1

- **Q-A, a control for the reminders read.** A, recommended: new ADR-0003-C50, C47 unchanged. B: no
  text, rely on C47 and C33 restated. C: restate C47 inside the EKO-4-04 draft before #312 merges.
  D: restate C47 here after EKO-4-04's text is appended, a declared deviation.
- **Q-B, the ADR-0005 text.** A, recommended: a short addendum, entries are action answers, nothing
  stored about a read, no new control. B: no text.
- **Q-C, accept these addendum texts** (A, recommended), or reject them (B).
