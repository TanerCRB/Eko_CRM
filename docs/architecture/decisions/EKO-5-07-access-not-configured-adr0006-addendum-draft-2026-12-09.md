# EKO-5-07 — A Google answer that the project has no Calendar API is retried, not ended — ADR-0006 addendum draft — 2026-12-09

**Status:** Draft — pending approval
<!-- Only a human changes this status. The "Addendum text" section below is appended to ADR-0006
as a dated addendum (date = human acceptance) in this task's gate-3 documentation PR. This file is
never itself appended to or edited inside an accepted text.
Numbering, as of 2026-12-09 on main at 7033f25: the last control appended to ADR-0006 is
ADR-0006-C38 (addendum of 2026-12-07, EKO-5-02), and no draft in this directory uses C39 or a
higher ADR-0006 number. The last assumption is A-23 (addendum of 2026-12-04). The new control is
ADR-0006-C39 and the new assumption A-24. If another addendum takes one of these numbers first,
they are renumbered by the order of appending and the substance is unchanged. -->

## Context

EKO-5-07 (Issue #357) follows finding F-1 of the EKO-5-02 real-account run
([`docs/evidence/EKO-5-02/real-account-2026-12-09.md`](../../evidence/EKO-5-02/real-account-2026-12-09.md)):
a Google Cloud project without the Calendar API enabled answers a create `403` with the reason
`accessNotConfigured`. The adapter maps every `403` that is not a rate limit to the neutral
outcome "rejected", the worker ends the job, and once the API is enabled nothing sends the visit
until a later change to it queues a new job. The human answered on 2026-12-09: C-1 A (retry such
an answer on the *Retry* cadence), C-2 A (only `accessNotConfigured`), C-3 A (the log names the
reason), C-4 A (no bound while the owner's link works).

What the accepted decisions already settle:

- ADR-0006 *Retry of Unsynchronised visits*, *Trigger*: a visit is flagged when "Google is
  unreachable or answers with an error". *Cadence*: "A failed job is retried after 30 seconds,
  then with the wait doubling up to 15 minutes, and then every 15 minutes for as long as the
  owner's link works."
- ADR-0006 *Answers that end a job*, first sentence: "A job is not retried when Google's answer
  shows that a retry cannot succeed."
- ADR-0006 *Logging*: the worker "may log the HTTP status, Google's error reason code, the job and
  record identifiers and the subject", never a body or the message of a Google error.
- ADR-0006 addendum of 2026-12-04, *Interface*: the Google adapter "holds every Google host,
  scope string, field name and error reason code"; services and the worker's job code reach Google
  only through the provider-neutral interface.
- ADR-0006 addendum of 2026-12-07, *Provider outcomes*: event operations add "already exists",
  "version refused", "gone" and "rejected"; "No existing signature or outcome changes".

What they leave open, or what C-1 A changes:

1. **The catch-all of *Answers that end a job* covers this answer.** "Any other refusal of the
   request itself (Google rejecting a value, or refusing that one event) ends the job". A
   project-level `403` refuses every request of the project, not one value or one event, and a
   retry succeeds once the operator enables the API, so the first sentence of the section points
   the other way. The two readings conflict, and EKO-5-02 built the catch-all reading, which four
   accepted controls state in so many words: ADR-0006-C19 ("an update answered with another
   non-rate-limit refusal ends"), C25 ("a refusal that is not a rate limit, is recorded as not
   carried out"), C36 ("a non-rate-limit refusal raise[s] the four neutral outcomes") and C37 ("a
   non-rate-limit answer is recorded as not carried out"). C-1 A therefore narrows an accepted rule
   and restates four accepted controls. Following the addendum of 2026-12-07 ("Restating an
   accepted rule and control is a declared deviation"), this is declared, not done silently.
2. **A deletion** (cancellation, archiving) answered so is today recorded as not carried out and
   taken up every 24 hours (addendum of 2026-12-07, ADR-0006-C37). Under C-1 A it is retried on the
   *Retry* cadence like a create or an update, and is not recorded as not carried out.
3. **Where the classification lives.** The reason string is Google's, so under the addendum of
   2026-12-04 it may appear only in the adapter. The worker already retries an unavailable
   provider on the *Retry* cadence (`ProviderUnavailable`). Mapping the answer to that existing
   outcome inside the adapter needs no new neutral outcome, no interface change and no change of
   the worker's job code.
4. **No assumption covers it.** A-13 rests the telling apart of a rate limit on Google's reason
   code. Nothing in *Assumptions about Google* says that a project without the API answers with a
   distinct reason, or that the same request succeeds once the API is enabled. The run of
   2026-12-09 observed both, for one project: the `403 accessNotConfigured` (U-1 step 3), and the
   create with the same identifier accepted after the API was enabled (U-1 step 5).

## Decision (proposed)

### 1. A project-level answer is retried on the *Retry* cadence (ADR-0006; narrows *Answers that end a job*, declared; C-1 A, C-4 A)

- A **project-level answer** is a refusal by Google that says the application's Google Cloud
  project cannot use the Calendar API, not that a value or one event is refused. The only
  project-level answer is `403` with the reason `accessNotConfigured` (C-2 A).
- An event operation (create, update, the read before an update or before a deletion, deletion)
  answered with a project-level answer does not end its job. The job is retried on the cadence of
  *Retry*, with no bound while the owner's link works, the visit stays flagged Unsynchronised, and
  nothing is recorded as not carried out. A retried create keeps its event identifier (*No second
  event*).
- The job keeps its place in the order of its visit's jobs, as every retried job does
  (*Background work*). Another visit's jobs and another owner's jobs are not held back by it.
- Every other refusal that is not a rate limit is unchanged: it ends the job, and a removal ended
  so is recorded as not carried out.
- Adding a further reason to the project-level answers is a gate-1 decision of the task that
  adds it, on the first real-account observation of that reason, as an addendum to this decision.

### 2. The adapter classifies; the worker is unchanged (ADR-0006 addendum of 2026-12-04, *Interface*; fits)

- The Google adapter maps a project-level answer of an event operation to the neutral outcome of
  an unavailable provider. The reason string appears in no module outside the adapter's package.
- No neutral outcome is added and no signature of the interface changes. The "rejected" outcome
  of the addendum of 2026-12-07 reads "a refusal that cannot succeed on retry, a rate limit and a
  project-level answer excluded".
- Link, refresh and revocation keep their mapping (ADR-0006-C31, C32 unchanged).

### 3. The log names the reason (ADR-0006 *Logging*; fits; C-3 A)

- `accessNotConfigured` joins the closed list of reason codes the adapter logs as received. The
  line holds the status and the reason only, as today: no body, no message, no customer value.

## Options considered

### Q-A1 — Accept the narrowing of *Answers that end a job* (C-1 A)

| Option | Cost | Closes off |
|---|---|---|
| **A. Addendum below: a declared narrowing, with C19, C25, C36 and C37 restated and C39 added** (recommended) | One request and one token refresh per stuck job every 15 minutes while the project is misconfigured (A-14, A-22 budget); a misconfigured project is visible only in the log. | Nothing: further reasons can be added by addendum. |
| B. Reject: keep the text, end the job (the PO's C-1 B or C) | A visit stays unsent after the operator's fix until someone edits it; C-1 B also needs a re-queue mechanism and an operator channel ADR-0006 does not have. | The self-healing after a configuration fix. |

### Q-A2 — Where the classification lives

| Option | Cost | Closes off |
|---|---|---|
| **A. In the adapter, mapped to the existing unavailable-provider outcome** (recommended) | The worker's log line for the retry says "not confirmed", like any outage; the reason is named only by the adapter's line. | Nothing. |
| B. A new neutral outcome (for example "provider not configured") raised by the adapter and handled in the worker | An additive interface change and new worker code for a behaviour identical to A under C-4 A. | Nothing, but adds surface with no behaviour gained. |
| C. In the worker, by reason string | Against the addendum of 2026-12-04 (the adapter holds every error reason code): a deviation. | One place for Google's vocabulary. |

## Addendum text — ADR-0006

> ### <acceptance date> — A project without the Calendar API: the answer is retried, not ended
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-5-07, Issue #357).
>
> **What it changes.** From this date:
>
> - **Project-level answer.** A refusal saying the application's Google Cloud project cannot use
>   the Calendar API is a project-level answer. The only one is `403` with the reason
>   `accessNotConfigured`. A further reason is added only by an addendum, on its first real-account
>   observation.
> - **Retried, not ended (declared narrowing of *Answers that end a job*).** An event operation
>   answered with a project-level answer is retried on the cadence of *Retry*, with no bound while
>   the owner's link works. The visit stays flagged, the job keeps its place in its visit's order,
>   a retried create keeps its event identifier, and a deletion is not recorded as not carried out.
>   The sentence "Any other refusal of the request itself (Google rejecting a value, or refusing
>   that one event) ends the job" reads "Any other refusal of the request itself (Google rejecting
>   a value, or refusing that one event), a project-level answer excluded, ends the job".
> - **Where it is classified.** The Google adapter maps a project-level answer of an event
>   operation to the neutral outcome of an unavailable provider. The reason string appears nowhere
>   outside the adapter. No neutral outcome is added and no interface signature changes. "Rejected"
>   (addendum of 2026-12-07) reads "a refusal that cannot succeed on retry, a rate limit and a
>   project-level answer excluded". Link, refresh and revocation keep their mapping.
> - **Logging.** The adapter logs `accessNotConfigured` by name. Nothing else logged changes.
> - **Assumption A-24** is added to *Assumptions about Google* (below).
>
> **Restated controls ADR-0006-C19, C25, C36, C37; new control ADR-0006-C39** (table below). This
> narrows one accepted rule and restates four controls, so it is a declared deviation. Every other
> rule and control is unchanged.
>
> **Why.** The EKO-5-02 real-account run of 2026-12-09 found that a project without the Calendar
> API answers `403 accessNotConfigured`, which ended a visit's job for good (F-1). That is an
> operator's configuration error, which a retry fixes once the API is enabled. The human chose
> C-1 A, C-2 A, C-3 A and C-4 A on 2026-12-09 (Issue #357). Approved by the human at gate 1 of
> EKO-5-07 on <acceptance date>; the text is that of
> [`EKO-5-07-access-not-configured-adr0006-addendum-draft-2026-12-09.md`](EKO-5-07-access-not-configured-adr0006-addendum-draft-2026-12-09.md).
>
> **Assumption A-24**, added to *Assumptions about Google*:
>
> | # | Assumption | Rests on | Rule that depends on it |
> |---|---|---|---|
> | A-24 | A Google Cloud project that has not enabled the Calendar API answers every Calendar API request `403` with the reason `accessNotConfigured`, told apart from other refusals by that reason code, and the same request, the same client-chosen identifier included, succeeds once the API is enabled | the real-account record of 2026-12-09 (U-1 steps 3 and 5), one project in testing mode; Google's Calendar API error reference | *Answers that end a job* as narrowed by this addendum |

## Controls

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C19 (restated) | Against the test double: an update answered "not found" or "gone" is not retried, the event is read directly and the deletion counts under VIS-11, and a later create of that visit runs; an update answered with another refusal that is neither a rate limit nor a project-level answer ends, the visit stays Unsynchronised, and the next job of that visit runs. |
| ADR-0006-C25 (restated) | Against the test double: a deletion for an erasure, a cancellation, an archiving and a reassignment, each answered with a refusal that is neither a rate limit nor a project-level answer, is recorded as not carried out, shown to the calendar's owner and the manager with no customer value, taken up again at the next relink and after 24 hours, and no longer shown once the double accepts it. |
| ADR-0006-C36 (restated) | Event operations answered conflict, precondition failed, not found or gone, and a refusal that is neither a rate limit nor a project-level answer raise the four neutral outcomes; an event operation answered `403 accessNotConfigured` raises the outcome of an unavailable provider; a refresh and a revocation given the same answers raise what they raised at `3f9cead`; the signatures of `CalendarProvider` and its existing types equal those recorded from `3f9cead`. |
| ADR-0006-C37 (restated) | A deletion for a cancellation and for an archiving refused with an answer that is neither a rate limit nor a project-level answer is recorded as not carried out, queued again every 24 hours while the link works, and cleared once the double accepts it or answers absent; the visit stays flagged until then. |
| ADR-0006-C39 | Against the test double: a create, an update (answered so at its read and at its write) and a deletion answered `403 accessNotConfigured` are not ended, are retried after 30 seconds doubling to 15 minutes and then every 15 minutes, keep the visit flagged, keep the create's event identifier, and record no removal as not carried out; once the double answers success, the job's next retry step sends it with the same event identifier, exactly one event exists, the record is confirmed and the flag cleared, with no change to the visit; the log line names `accessNotConfigured` and holds no response body, error message or customer value; a `403` with `forbidden`, `forbiddenForNonOrganizer` or `insufficientPermissions` and a `400` still end the job (a deletion recorded as not carried out) and the visit's later jobs run; a rate limit is still retried as asked; a job so retried holds back no other visit's and no other owner's jobs; the adapter's set of project-level reasons is exactly `{accessNotConfigured}`; the string `accessNotConfigured` appears in no module under `backend/app/` outside the Google adapter's package. |

## Open questions for gate 1

- **Q-A1, accept the narrowing.** A, recommended: the addendum above (declared deviation; C19,
  C25, C36, C37 restated, C39 and A-24 added). B: reject it, which brings back C-1 B or C and a
  rewritten Definition of done.
- **Q-A2, where the classification lives.** A, recommended: in the adapter, mapped to the
  existing unavailable-provider outcome. B: a new neutral outcome. C: in the worker (deviation
  from the addendum of 2026-12-04).
