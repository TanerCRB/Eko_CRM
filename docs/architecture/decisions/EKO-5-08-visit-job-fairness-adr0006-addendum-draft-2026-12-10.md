# EKO-5-08 — A bound on the wait of due retries and old first attempts in the visit-job queue — ADR-0006 addendum draft — 2026-12-10

**Status:** Draft — pending approval
<!-- Only a human changes this status. The "Addendum text" section below is appended to ADR-0006
as a dated addendum (date = human acceptance) in this task's gate-3 documentation PR. This file is
never itself appended to or edited inside an accepted text.
Numbering, as of 2026-12-10 on the EKO-5-08 worktree (origin/main fac2470): the last control
appended to ADR-0006 is ADR-0006-C39 (addendum of 2026-12-09, EKO-5-07), and no draft in this
directory uses C40 or a higher ADR-0006 number. The new control is ADR-0006-C40. No assumption is
added. If another addendum takes C40 first, it is renumbered by the order of appending and the
substance is unchanged. -->

## Context

EKO-5-08 (Issue #354) follows two Low findings of the EKO-5-02 re-verification (#329, PR #355),
deferred by the human at gate 2 on 2026-12-08. One of them, Q-01, is a rule question:
`claim()` serves first attempts ahead of retries, the newest commit first (the human's decision
D-14 on #329, the R-02 fix for ADR-0006-C33). Under first-attempt inflow at or above the worker's
throughput, a due retry and the oldest first attempt of a burst have no upper bound on their wait.
The Product Owner fixed the bound at clarification C-1 (2026-12-10): one bound for both, sent no
later than 1 minute after the job became due or was committed, while the 15-second bound for a new
change (ADR-0006-C33) stays.

What the accepted decisions already settle:

- ADR-0006 *Change detection*: "the first attempt starts no later than 15 seconds after the
  commit, and the change is visible in Google no later than about 1 minute after it was saved,
  while Google is reachable and the owner's link works."
- ADR-0006 *Retry*, *Cadence*: "A failed job is retried after 30 seconds, then with the wait
  doubling up to 15 minutes, and then every 15 minutes for as long as the owner's link works."
- ADR-0006 *Background work*: "Jobs of one visit run one at a time, in the order they were
  queued."
- ADR-0006 addendum of 2026-12-07, *Cadence*: "The worker polls. It reads the queue for visit jobs
  at least every 10 seconds, and no link work delays a new visit job's first attempt past 15
  seconds after its commit."
- ADR-0006-C33: the 15-second first attempt "also while a link check, a revocation and another
  visit's request are each held at the test double for their full timeout".

What they leave open:

1. **No bound for a retry under load.** *Retry* fixes when a retry falls due, not how long a due
   retry may wait to be sent. The claim order of D-14 is an implementation decision on #329, not a
   rule of ADR-0006, so no accepted text fixes the order either.
2. **The two bounds conflict under overload, and nothing says which gives way.** Under inflow
   above throughput, no order sends every job within 15 seconds. Arrival order meets the 1-minute
   bound but puts a new change behind every waiting job (it breaks R-02's backlog case). Newest
   first meets 15 seconds for the newest change but leaves the oldest waiting without bound (Q-01).
   Any order that meets the 1-minute bound must, once a backlog older than some threshold exists,
   serve it before a new change; *Change detection*'s 15-second sentence has no such exception
   today. Choosing the order therefore narrows the reach of an accepted sentence, which is declared
   here, not done silently (as the addendum of 2026-12-07 does for its interim deviations).
3. **"Became due" has no stored meaning.** A job's due instant (`due_at`) is today the commit for
   a new change, the scheduled instant for a retry and for a re-queued removal, and the lease end
   while a job runs. A job suspended for an owner without a link keeps its commit instant after the
   first link (only jobs due later are moved to the link instant), and a job held behind its
   visit's earlier job keeps its commit instant after that job ends. A bound counted from those
   instants would have the worker serve a long-suspended backlog ahead of every new change.

## Decision (proposed)

### 1. Bound B: a due job is sent within 1 minute of becoming due (ADR-0006 *Retry*; new rule; C-1)

- Under first-attempt inflow above the worker's throughput, a retry that has become due and a
  first attempt, the oldest of a burst included, are each sent no later than 1 minute after they
  became due. "Sent" means the request left for Google, whatever Google answered.
- The bound holds only while the inflow above throughput has lasted no longer than the worker can
  catch up within the minute: for inflow λ and throughput μ, about 60·μ/(λ−μ) seconds (2 minutes at
  λ = 1.5μ). Beyond that no order meets it; raising throughput is a separate decision.
- It does not change which jobs may be taken: a job is still taken only when it is due, its owner
  has a working link, and no earlier job of its event record is left. The *Retry* cadence, the
  content sent and which jobs exist are unchanged.

### 2. When a job became due (G-B A; resolves open point 3)

- A visit job became due at the latest of:
  - its commit;
  - its scheduled instant (a retry step, `Retry-After`, a removal re-queued for 24 hours);
  - the link at which its owner's suspended jobs were resumed;
  - the end of the earlier job of its event record that held it;
  - for a create taken as created after "already exists", the instant it became the update.
- The worker holds this instant in the job's existing due instant. No column is added:
  - a link that resumes an owner's suspended jobs sets each of them to the link instant, not only
    those due later (removals not carried out keep their 24-hour instant, D-7 on #329);
  - when a job ends (confirmed, done, ended, or recorded as not carried out), the next job of its
    event record that is due earlier is set to that instant.

### 3. The claim order: aged jobs first, then the order of D-14 (Q-01; the Architect's mechanism)

- A claimable job that became due 30 seconds ago or more is taken before any other, the one that
  became due earliest first.
- Among the other claimable jobs the order of D-14 on #329 is unchanged: first attempts before
  retries, the newest commit first, then retries, the earliest due first.
- The order is a sort of the claimable jobs only. The conditions that make a job claimable
  (paragraph 1, last bullet) are the same set of conditions as before, and no ordering term may
  stand in for one of them.

### 4. Which bound gives way (declared narrowing of *Change detection*; G-A A)

- *Change detection*'s 15-second first attempt holds while no claimable job that became due 30
  seconds or more earlier is waiting. While such jobs wait, they are taken first, and a new change
  waits at most as long as the worker takes to work them off.
- In practice: a backlog that became due at one instant (a first link, a recovery after an outage)
  delays no new change while the worker can work it off within about 45 seconds (30 seconds of
  newest-first service plus the 15-second bound). Today no backlog of any size delays a new
  change's first attempt.
- ADR-0006-C33 is unchanged: its scenario has no such backlog. ADR-0006-C7 is unchanged.

### 5. The adoption log line (ADR-0006 *Logging*; fits, no text)

- R-06 changes the identifier a line names, from the event record's to the job's. *Logging*
  already allows "the job and record identifiers"; ADR-0005 *What may appear in logs* allows record
  identifiers. No rule changes.

## Options considered

### Q-A1 — Accept bound B with the narrowing of section 4

| Option | Cost | Closes off |
|---|---|---|
| **A. Addendum below: bound B, the reading of "became due", the claim order, the declared narrowing of *Change detection*'s 15-second sentence, new control C40** (recommended) | A new change can wait behind jobs that became due 30 seconds or more earlier, once a backlog exceeds about 45 seconds of the worker's work; today it never does. | Nothing: the threshold and the order are a later addendum away. |
| B. Bound B held by tests only, no addendum (the Story's G-1 B) | The order and the second bound stay implicit, as D-14's order is today; the next change to the claim has no rule to keep. | A recorded reason for the order. |
| C. Reject bound B: keep D-14's order | Q-01 stays open; a due retry has no bound under load. | The Story; it returns to the Product Owner. |

### Q-A2 — How "became due" is held

| Option | Cost | Closes off |
|---|---|---|
| **A. In the existing due instant: the resuming link sets every suspended job to the link instant, the end of a job sets its record's next job** (recommended) | Two more writes, both in transactions that already lock or write that record's jobs; the due instant then has one meaning for every waiting job. No migration. | Nothing. |
| B. Read at the claim: the later of the due instant and the owner's link instant (`calendar_link.linked_at`); a held job keeps its own commit | No new write, but the claim's sort reads a staff column (PD-S3) and a held job released after a long retry counts as old, so it goes ahead of new changes beyond section 4's statement. | One meaning of the due instant. |
| C. A new column for the instant | An expand migration and a model change for a value the existing column can hold. | Nothing, at a migration's cost. |

### Q-A3 — The ageing threshold

| Option | Cost | Closes off |
|---|---|---|
| **A. 30 seconds** (recommended) | A backlog larger than about 45 seconds of work delays a new change (section 4). Under the Story's overload (1.5× throughput for 60 seconds) the longest wait is about 30 seconds, half the bound. | Nothing. |
| B. 45 seconds | A backlog up to about 60 seconds of work delays no new change, but under the same overload the longest wait is about 45 seconds plus the poll and slot granularity, close to the bound on a slow runner. | Margin for bound B. |

### The order itself (not a gate question; recorded for the reason)

| Mechanism | Bound B under the Story's overload | 15 s behind a finite resumed backlog | Why not chosen / chosen |
|---|---|---|---|
| D-14 order (newest first) | fails: the oldest waits about 90 s | holds for any size | Q-01 itself |
| Arrival order (earliest due first) | holds: about 30 s | fails: about 19 s behind R-02's 50 jobs | breaks C33's R-02 case |
| One slot reserved for the oldest job | fails: a quarter of throughput gives the oldest about 120 s | holds | too little share at 4 slots |
| Earliest deadline (15 s for a new change, 60 s otherwise) | a retry due early in the window waits about 70 s (the overload lateness is shared) | holds up to about 60 s of work | needs a class of "new change" the job row cannot tell apart, and fails K-02 |
| **Ageing at 30 s, then D-14** | holds: about 30 s; tends to arrival order once overload persists, which is the best any order does | holds up to about 45 s of work | chosen |

## Addendum text — ADR-0006

> ### <acceptance date> — Visit jobs: a bound on the wait of a due job, and the claim order
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-5-08, Issue #354).
>
> **What it changes.** From this date:
>
> - **Bound B.** Under first-attempt inflow above the worker's throughput, a retry that has become
>   due and a first attempt, the oldest of a burst included, are each sent no later than 1 minute
>   after they became due. It holds while the inflow above throughput has lasted no longer than
>   the worker can catch up within the minute (about 60·μ/(λ−μ) seconds for inflow λ and throughput
>   μ). Beyond that no order meets it, and raising throughput is a separate decision.
> - **Became due.** A visit job became due at the latest of its commit, its scheduled instant (a
>   retry step, `Retry-After`, a removal re-queued for 24 hours), the link at which its owner's
>   suspended jobs were resumed, the end of the earlier job of its event record that held it, and,
>   for a create taken as created, the instant it became the update. The job's due instant holds
>   it: the resuming link sets every suspended job of the owner to the link instant (a removal not
>   carried out keeps its 24-hour instant), and the end of a job sets the next job of its event
>   record, when that one is due earlier, to the instant of the end. No column is added.
> - **Claim order.** A claimable job that became due 30 seconds ago or more is taken first, the
>   one that became due earliest first. The other claimable jobs keep the order decided on #329
>   (D-14): first attempts before retries, the newest commit first, then retries, the earliest due
>   first. A job is claimable exactly as before: due, its owner's link working, and no earlier job
>   of its event record left. The *Retry* cadence, what is sent and which jobs exist are unchanged.
> - **Which bound gives way (declared narrowing of *Change detection*).** The sentence "so the
>   first attempt starts no later than 15 seconds after the commit" reads "so the first attempt
>   starts no later than 15 seconds after the commit, while no claimable visit job that became due
>   30 seconds or more earlier is waiting". ADR-0006-C7 and C33 are unchanged.
>
> **New control ADR-0006-C40** (table below). This adds rules and narrows one accepted sentence,
> so it is a declared deviation. Every other rule and control is unchanged.
>
> **Why.** The EKO-5-02 re-verification found that a due retry, and the oldest first attempt of a
> burst, wait without bound while new changes keep arriving (QA's Q-01, follow-up #354). The
> Product Owner fixed the bound at 1 minute (C-1, 2026-12-10). No order can keep both that bound
> and a 15-second first attempt for every change under sustained overload; the 15-second sentence
> gives way only to jobs already 30 seconds overdue. Approved by the human at gate 1 of EKO-5-08 on
> <acceptance date>; the text is that of
> [`EKO-5-08-visit-job-fairness-adr0006-addendum-draft-2026-12-10.md`](EKO-5-08-visit-job-fairness-adr0006-addendum-draft-2026-12-10.md).

## Controls

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C40 | With the worker running against the test double slowed so that its measured throughput μ is about 2 jobs per second, and first attempts committed at 1.5μ or more for 60 seconds with at least a quarter of them unsent at the window's end: every retry that falls due in the window and every first attempt of the burst, the first committed included, reaches the double no later than 60 seconds after it became due; a retry due after the window is not sent before its due instant; at 0.75μ no more than 4 committed first attempts are unsent at the window's end; a visit committed after another owner's first link resumed 50 jobs committed 2 hours before that link is first attempted within 15 seconds of its commit; a visit's later job waiting longer than 60 seconds is not sent before its earlier job is confirmed or ended, and reaches the double within 60 seconds after that; a job of an owner without a working link is never sent, and reaches the double within 60 seconds of that owner's first link; the tests of ADR-0006-C9, C33 and C39 pass unchanged. |

## Open questions for gate 1

- **Q-A1, accept bound B with the narrowing.** A, recommended: the addendum above (declared
  narrowing of *Change detection*'s 15-second sentence; C40 added). B: tests only, no addendum.
  C: reject, which returns the Story to the Product Owner.
- **Q-A2, how "became due" is held.** A, recommended: in the existing due instant, written at the
  resuming link and at the end of a job. B: read at the claim from the link instant. C: a new
  column.
- **Q-A3, the ageing threshold.** A, recommended: 30 seconds. B: 45 seconds.
