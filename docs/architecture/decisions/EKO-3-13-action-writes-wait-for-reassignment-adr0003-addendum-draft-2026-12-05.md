# EKO-3-13 — A status change or edit of an action waits for a reassignment of its customer and judges the owner on the committed row — ADR-0003 addendum draft — 2026-12-05

**Status:** Draft — pending approval
<!-- Only a human changes this status. The "Addendum text" section below is appended to ADR-0003
as a dated addendum (date = human acceptance) in this task's gate-3 documentation PR. This file is
never itself appended to or edited inside an accepted text.
Numbering: the last control appended to ADR-0003 is ADR-0003-C53 (addendum of 2026-12-03 on
reassignment). No other draft in this directory uses C54 at this date. If another task's addendum
is appended first, the number is set by the order of appending, as decided for C43/C44 on
2026-11-29, and this file keeps its printed number. -->

## Context

EKO-3-13 (Issue #330) closes the Reviewer's R-01 at `f848a96` on #318: a rep's reopen of a Done or
Cancelled action, run while a reassignment of the action's customer holds that customer, commits
against the snapshot in which the rep still owned the customer. The action ends open, owned by the
previous rep, on a customer the new rep owns. C-1 A of the Story extends the fix to the edit of an
action. The texts below are written for G-1 as recommended here (a rule added by its own addendum
with a new control, not a restatement) and for G-3 A of the Analyst (a caller holding `rep` and
`manager` is out of scope).

What the accepted decisions already settle:

- ADR-0003 addendum of 2026-12-03 (reassignment): the reassignment holds its customers `FOR UPDATE`
  ("A reassignment and an archive, restore or edit of the same customer therefore meet first on the
  customer row, and one waits for the other"), moves exactly the To do and In progress actions, and
  leaves Done and Cancelled actions with their owner (ADR-0003-C52).
- The same addendum, for creates only: "A create that names a customer ... takes `FOR KEY SHARE` on
  that customer's row before it judges the customer's owner, in the transaction that inserts the
  record, so a concurrent reassignment, which holds the row `FOR UPDATE`, cannot interleave with it
  ... the owner is judged on the committed row." Its *Why*: "a create that judged the previous owner
  without a lock could commit ... an open action with the previous rep."
- ADR-0003-C47 and C48: an action's visibility is its customer's owner; "a rep naming another owner's
  customer's action gets the missing-action answer"; "the ownership and scope conditions and the
  stored status are applied in the statement that writes the row". ADR-0003-C49 says the same for
  the edit.
- ADR-0003-C51: "Locks are taken in this order: the customer row, its visit rows, its action rows,
  then the history inserts. An operation writing more than one of these kinds in one transaction
  keeps this order."
- The addendum of 2026-12-01 as restated on 2026-12-03: "no change alters an action's identifier,
  note, customer, ...". An action's customer never changes.

What they leave open:

1. Whether a status change or an edit judges the customer's owner on the committed row. C48 and C49
   place the conditions in the writing statement, but that statement reads the customer through its
   own snapshot and takes no lock that conflicts with the reassignment's `FOR UPDATE`. The clause
   on `FOR KEY SHARE` names creates only.
2. Where the customer lock of such a write sits in C51's order.

## Decision (proposed)

### 1. A status change and an edit of an action wait for a reassignment of its customer (ADR-0003; adds a rule, restates none; G-1, C-1 A, G-3 A)

- A status change and an edit of an action named by identifier take `FOR KEY SHARE` on the row of
  that action's customer, for every caller, before the statement that judges the scope, the owner
  and the stored status, in the transaction that writes the action. A reassignment holding that row
  `FOR UPDATE` makes the write wait; the writing statement then judges the owner on the committed
  row.
- The customer to lock is found from the action's identifier alone. Because an action's customer
  never changes, that lookup decides which row is locked and nothing else. It decides no answer.
  The answer is decided by the scoped writing statement, as ADR-0003-C48 and C49 require. An
  identifier that names no action takes no lock and is answered as today.
- A caller holding `rep` without `manager` whose action's customer has moved away from it, before or
  during its write, gets the missing-action answer and nothing is written.
- The customer lock is the first lock of the write, so the write keeps the order of ADR-0003-C51:
  the customer row, then the action row, then the history insert.
- A caller holding `manager` reads every customer. For that caller the wait changes no answer.
  ADR-0003-C48 is unchanged: an action's owner holding `rep` and `manager` keeps the glossary
  transitions on an action of a customer it no longer owns (G-3 A, out of scope of EKO-3-13).
- No route, request or answer changes. No function is added to the closed system-read list. No
  operation is added to the session-exempt, role-free or non-CRM lists. ADR-0003-C47, C48, C49,
  C51, C52 and C53 and the clause of 2026-12-03 on creates are unchanged.

## Options considered

### G-1, how the rule is recorded

| Option | Cost | Closes off |
|---|---|---|
| A (the Story's). No addendum at gate 1; the clause of 2026-12-03 on creates is widened at gate 3 to name the status change and the edit; no new control | The clause of 2026-12-03 is now in an accepted, appended addendum. The EKO-3-07 precedent widened a text that was first appended at that task's own gate 3. Here the widening would rewrite accepted text, which needs a dated addendum. The registry records rewording an accepted rule as a declared deviation (addenda of 2026-11-20 .. 2026-12-03), so A needs `adr-deviation` anyway. The race tests would trace to no control row, as the create race tests already do (capability row of the creates clause). | Nothing. |
| **B'. This addendum: a rule added beside the clause on creates, restating nothing, with new control ADR-0003-C54; not a deviation, no `adr-deviation` label** (recommended) | One draft approved at gate 1 and appended at gate 3. One control row that the K-01..K-04 race and scope tests trace to. | Nothing. |
| B (the Story's). The same addendum, marked as a deviation with `adr-deviation` | A label the registry's convention does not call for: an addendum that adds rules and restates none "is not a deviation" (addenda of 2026-12-01, 2026-12-02). | Nothing. |

### G-3, a caller holding `rep` and `manager` reopening its own Done action after its customer moved

| Option | Cost | Closes off |
|---|---|---|
| **A. Out of scope; ADR-0003-C48 unchanged** (recommended, the Analyst's) | The forbidden state stays reachable without a race, for a caller that holds both roles and still owns a Done or Cancelled action on a customer reassigned away from it. A manager can close it. Recorded as an Out of scope line with a closing condition. | Nothing; B can be taken by a later task. |
| B. In scope: such a reopen is refused, or gives the action the customer's owner | ADR-0003-C48's accepted criterion ("the action's owner, holding `rep`, `rep` and `manager`, or `manager` alone, has exactly the glossary transitions accepted") must be restated. Re-owning also restates "No change other than a reassignment alters an action's owner" (addendum of 2026-12-01 as restated 2026-12-03) and C48's "alters no other column". Either is a declared deviation with `adr-deviation` on #330, and a product rule on what ACC-5 lets a manager-rep do. The customer lock alone does not close it: that caller's scope is all records. The `manager`-alone owner has the same shape. | Nothing. |

### Accept this addendum text

A (recommended) accept; B reject. If rejected, no accepted text says whether a status change or
an edit judges the customer's owner on the committed row, and the R-01 fix is a rule held only by
code and tests.

## Addendum text — ADR-0003

> ### <acceptance date> — A status change or edit of an action waits for a reassignment of its customer
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-3-13, Issue #330).
>
> **What it adds.** The addendum of 2026-12-03 on reassignment has a create that names a customer
> take `FOR KEY SHARE` on that customer's row. ADR-0003-C48 and C49 apply the scope and the owner
> in the statement that writes an action. From this date:
>
> - A status change and an edit of an action named by identifier take `FOR KEY SHARE` on the row
>   of that action's customer, for every caller, before the statement that judges the scope, the
>   owner and the stored status, in the transaction that writes the action. A reassignment, which
>   holds the row `FOR UPDATE`, makes the write wait, and the owner is judged on the committed row.
> - The customer is found from the action's identifier alone. An action's customer never changes,
>   so that lookup decides only which row is locked, never an answer. The answer is decided by the
>   scoped writing statement, as ADR-0003-C48 and C49 require. An identifier that names no action
>   takes no lock.
> - A caller holding `rep` without `manager` whose action's customer has moved away from it gets
>   the missing-action answer, and nothing is written.
> - The customer lock is the write's first lock, in the order of ADR-0003-C51.
> - For a caller holding `manager` the wait changes no answer; ADR-0003-C48 is unchanged.
> - No route, request or answer changes. No function is added to the closed system-read list. No
>   operation is added to the session-exempt, role-free or non-CRM lists.
>
> **New control ADR-0003-C54** (table below). This adds a rule and restates none, so it is not a
> deviation. ADR-0003-C47, C48, C49, C51, C52 and C53 and the clause of 2026-12-03 on creates are
> unchanged.
>
> **Why.** CUS-10 and ADR-0003-C52 leave a Done or Cancelled action with its owner when its customer
> moves. A reopen or an edit that judged the customer's owner on a snapshot taken before the move
> committed could leave an open action with the previous rep on the new owner's customer, outside
> every reminders answer (ADR-0003-C50), which the new owner may not change and only a manager may
> close (the Reviewer's R-01 at `f848a96` on #318). The addendum of 2026-12-03 closed the same shape
> for creates. Approved by the human at gate 1 of EKO-3-13 on <acceptance date> (Issue #330); the
> text is that of
> [`EKO-3-13-action-writes-wait-for-reassignment-adr0003-addendum-draft-2026-12-05.md`](EKO-3-13-action-writes-wait-for-reassignment-adr0003-addendum-draft-2026-12-05.md).

## Controls

Identifier and acceptance criterion only.

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C54 | Setup: rep A's customers X and Y; on X a future visit, and a Done, a Cancelled and a To do action that A owns and authored. While a reassignment of X to rep B holds X uncommitted (after its writes, and separately before its action statement), rep A's status change of the Done and of the Cancelled action to To do and to In progress, its status change of the To do action to In progress, and its edit of each action, sent after the reassignment took X and completed after it commits, are each answered equal to the same request on a well-formed identifier that exists nowhere (status, body, headers other than `Eko-Correlation-Id`); afterwards every action of X and its history are byte-equal to their state right after the reassignment, and no action of X in To do or In progress is owned by A; the same requests while the reassignment holds Y instead are accepted without waiting; no request is answered 5xx or ends in a deadlock (SQLSTATE 40P01), and no status change or edit adds a transfer mark or opens an outbound connection; the C51 archive tests and the C52 reassignment tests pass unchanged; taking the customer lock after the action statement, taking it on the action row instead, or judging the scope or the owner on values read before the lock was granted, fails a test. |

## Open questions for gate 1

- **G-1, how the rule is recorded.** B', recommended: this addendum, a rule added with new control
  ADR-0003-C54, not a deviation. A: widen the accepted clause on creates at gate 3, which is a
  restatement (a declared deviation) and leaves the tests with no control. B: as B' with the
  `adr-deviation` label.
- **G-3, a caller holding `rep` and `manager`.** A, recommended: out of scope, C48 unchanged, this
  draft as written. B: in scope, which restates ADR-0003-C48 (and for re-owning the owner-change
  clause), a declared deviation; this draft would then be rewritten before gate 1 is closed.
- **Accept this addendum text** (A, recommended), or reject it (B).
