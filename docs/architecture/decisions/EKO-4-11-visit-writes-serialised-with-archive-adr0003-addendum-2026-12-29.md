# EKO-4-11: visit writes serialised with an archive and a reassignment (ADR-0003 addendum draft)

Status: draft, 2026-12-29. Not yet copied into ADR-0003, which EKO-2-06 is changing at this date.
Issues: #391, #392, #393. Epic: #417.

## What changes

- **Visit create.** The clause of 2026-12-03 has every create that names a customer take
  `FOR KEY SHARE` on its row. For a visit create this is now `FOR SHARE`. `FOR KEY SHARE` does not
  conflict with an archive's `UPDATE` of a non-key column, so a visit could be stored for a customer
  whose archive committed at the same moment. An archive that comes first is now waited for, and the
  create answers 409 `restore it first`; an archive that comes second waits for the create and
  cancels the new visit. The create also waits for an edit or a restore of the customer in flight,
  and holds one back. The creates of notes and actions keep `FOR KEY SHARE`.
- **Visit edit and reschedule (VIS-10).** Both lock the visit's customer `FOR SHARE` before the
  writing `UPDATE`, as the reschedule decision has done since EKO-5-04. It matters for the edit of an
  ended visit Awaiting decision, which neither an archive nor a reassignment selects. After an
  archive the edit answers 409 `restore it first`, after a reassignment away 403 `not permitted`.
- **Worker create.** In the transaction that records a create as sent, before Google is called, the
  worker locks the visit's customer `FOR SHARE` and judges it. When the customer is archived, or its
  owner is not the visit's owner, nothing is sent: the job ends, the visit is flagged
  Unsynchronised, the event record stays unconfirmed, and the log names the job. This covers a
  create job and an update job whose create was never confirmed.
- **ADR-0003-C35, the closed calendar-sync read list.** It gains a seventh function, `create_sent`;
  the control is restated below. Extending the list is the human's decision at gate 2 of this task.

The lock order of ADR-0003-C51 and C52 is unchanged: customer, visits, then event records and jobs.
No lock is held while Google is called.

## Decided by the human on 2026-12-29

- The worker refuses whenever the customer's owner is not the visit's owner. A caller holding `rep`
  and `manager` who reschedules its own awaiting visit on another rep's customer therefore gets the
  saved visit, flagged Unsynchronised, and no event in Google.
- The flag and the log line are the record of a refusal. No reason is stored, and restoring the
  customer does not queue the create again. An ended visit cannot be changed any more unless it is
  Awaiting decision, so it normally stays without an event and flagged.

## Residual

- An archive or a reassignment that commits after the worker's check and before Google's answer is
  not seen by that create. For a visit still to come, the archive's deletion job removes the event;
  after a reassignment the event stays in the previous owner's calendar until EKO-5-06 (#380). An
  ended visit's event stays, as every ended visit's event does.
- A create sent earlier whose answer was lost may already have an event in Google. When its retry is
  refused, that event is neither confirmed nor removed: the record stays unconfirmed and the ended
  visit flagged. A visit cancelled by the archive still gets its deletion.
- A cancel and a cancel decision still take no customer lock (EKO-5-04, assumption A-03).

## Control restated

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C35 (restated) | As restated by the addendum of 2026-12-14, with: the calendar-sync list in the check holds exactly the six functions named there and `create_sent`, and equals the list held in the test; `create_sent` fails when it writes an owned row, reads without a filter on one visit's identifier, or names an owned column other than the visit's `id`, `customer_id` and `owner_subject` and the customer's `id`, `owner_subject` and `archived_at`; any other function of the list naming the customer's `owner_subject` fails. |

## Closes

The residual of the EKO-5-04 addendum that names #391 and #392.

## Tests

`backend/tests/runtime/eko411/`: each race on real PostgreSQL with one operation stopped inside its
transaction, the worker's refusals, and a check that the customer row is free during the Google call.

`backend/tests/runtime/eko407/`, K-01 (ADR-0003-C44): the restore it sends between a refused edit
or reschedule and the read of the reason can no longer commit there; it waits for the request's
lock. The test now sends it from a thread, checks that it waits, and keeps every earlier assertion.
Judging the reason without a second read of the customer stays in the code as a second guard, which
this test no longer reaches on its own.
