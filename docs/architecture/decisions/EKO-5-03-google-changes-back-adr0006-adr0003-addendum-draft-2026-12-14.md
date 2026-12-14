# EKO-5-03 — Bringing Google-side changes back: polling, the environment filter, Awaiting decision, the page-open read, the interim answers lifted, and the calendar-sync writes — ADR-0006 and ADR-0003 addendum draft — 2026-12-14

**Status:** Draft — pending approval
<!-- Only a human changes this status. The two "Addendum text" sections below are appended to
ADR-0006 and ADR-0003 as dated addenda (date = human acceptance) in this task's gate-3
documentation PR. This file is never itself appended to or edited inside an accepted text.
Numbering, as of 2026-12-14 on the EKO-5-03 worktree (origin/main 9d16b38): the last control
appended to ADR-0006 is ADR-0006-C40 (addendum of 2026-12-10, EKO-5-08); the last control of
ADR-0003 is ADR-0003-C55 (addendum of 2026-12-07). No draft in this directory uses ADR-0006-C41
or ADR-0003-C56 or higher. The new controls are ADR-0006-C41..C43 and ADR-0003-C56. If another
addendum takes these numbers first, they are renumbered by the order of appending and the
substance is unchanged. -->

## Context

EKO-5-03 (Issue #377) builds the Google-to-application half of ADR-0006 *Change detection*:
polling, the page-open read, applying Google time changes, and detecting a deletion in Google as
Awaiting decision. The human answered C-1..C-5 with option A: EKO-5-03 writes Awaiting decision
and EKO-5-04 (#378) owns the prompt and the way out (C-1); only a Planned visit takes a Google
change (C-2); every read that reports a visit's state reports Awaiting decision (C-3); an edit
of an Awaiting-decision visit is accepted, keeps the state and sends nothing, and a cancel makes
it Cancelled (C-4); Awaiting decision stays after the end and never becomes Held (C-5).

What the accepted decisions already settle:

- ADR-0006 *Change detection*, *Polling*: "it lists the live events carrying this environment's
  marker with the field selection above, compares them with the visits the application holds as
  synchronised in that calendar (their confirmed events …), and applies changed date, time and
  duration (VIS-4, VIS-9). A confirmed event missing from the list is read directly by its
  identifier, and only a read that Google answered under a working link, stating the event
  deleted or absent, counts as a deletion in Google (VIS-11)."
- ADR-0006 *When a page is opened*: "Opening a page of the application asks the backend to read
  the owner's own calendar at once, through the same job, at most once every 30 seconds per
  owner; the page shows the result when the read completes."
- ADR-0006 *Conflict rule*, *Read before write*, the 2026-10-29 addendum (R-11) and the event
  record's columns of revision `0016` (`synced_starts_at`, `synced_ends_at`,
  `written_updated_at`, `sending_starts_at`, `sending_ends_at`): the last synchronised values and
  own-write recognition are already stored. The application's change instant is the commit of
  its job, written in the change's own transaction (`background_job.created_at`, from the
  backend's clock).
- ADR-0006 addendum of 2026-12-04, *The link check*: "Polling, once built, also serves as this
  check."
- ADR-0006 addendum of 2026-12-07: the interim answers stand "until EKO-5-03 / EKO-5-04 decide
  otherwise at their gate 1"; the relink hold until EKO-5-05 / EKO-5-06; the transfer mark is
  "read by no operation but a visit job's stop, until EKO-5-06".
- ADR-0004 addendum of 2026-11-26, *An expand step adding a record state*: a state column is
  added nullable or `NOT NULL` with a constant default, and the release before it answers a
  record in the new state as the state's default meaning.

What they leave open:

1. **The list filter cannot be expressed with today's marker.** The marker is one private
   extended property, `eko=<environment>:<visit>` (EKO-5-02, capabilities row "An event carries
   exactly the ADR-0006 *Event content* fields"). Google's `privateExtendedProperty` filter
   matches a property's whole value, so it can select one visit's events (the real-account record
   of 2026-12-09 filtered on `eko=eko-dev:<visit id>`) but not every event of one environment.
   "Lists the live events carrying this environment's marker" has no request that does it.
2. **An all-day event cannot be told apart.** The adapter reads an all-day `date` as its Warsaw
   midnight (`backend/app/integrations/google/provider.py`, `_instant`), so an all-day event is
   returned as a midnight-to-midnight timed event. *What does not flow back* requires it not to
   be applied. `ProviderEvent`'s fields are pinned by ADR-0006-C36.
3. **Which visits take a Google change.** *Conflict rule* says "A deletion in Google always puts
   the visit into Awaiting decision"; C-2 A limits every Google change, deletions included, to a
   Planned visit, and C-5 A keeps Awaiting decision past the end.
4. **The page-open read's API shape, guard and limit** are not fixed by any text. EKO-5-01's
   list of operations that need `rep` names link, relink, unlink and the status read only.
5. **The worker writes no owned row today.** The ADR-0003 addendum of 2026-12-07: "No function on
   the list writes an owned row", and "Adding any further function, or any further whole-table
   read, is a gate-1 decision." Applying a Google time change writes `visit.starts_at`, `ends_at`
   and `moved`; recording Awaiting decision writes the visit's state.
6. **Rules that bind polling once it exists, beyond this Story.** *Ownership* holds a link "at
   every poll" when it holds another owner's recorded event; *Events a restored database does not
   know* deletes orphans "at its owner's first read of the calendar after a restore"; the transfer
   mark is read by a visit job only. The Story builds none of the first two.
7. **The interim answers of 2026-12-07 are lifted for what this task builds (Definition of done
   line 10), and it must say which stay.**
8. **The visit answer's `state` gains a value.** The API-compatibility step (ADR-0004 addendum of
   2026-10-29) fails a response enum that gains a value; an SPA of the previous build open across
   the deploy fails closed on any answer holding the new value.

## Decision (proposed)

### 1. Awaiting decision is a stored state of the visit (ADR-0002, ADR-0004 addendum of 2026-11-26; fits; Q-A8 A)

- Revision `0017` (revises `0016`, expand only) adds `visit.awaiting_decision`, `NOT NULL` with
  the constant default `false`. No existing row is rewritten. ADR-0005 category: PD-C4 (the
  visit's state).
- The state reported is, in this order: Cancelled when the visit is cancelled; else Awaiting
  decision when the column is set, whatever the clock (C-5 A); else Held from the end instant on;
  else Planned.
- The release before `0017` answers an Awaiting-decision visit as Planned or Held (the state's
  default meaning). A rollback over it is announced with the rollback; the stored state is
  unchanged when this release serves again (ADR-0004-C38).
- When a deletion in Google is confirmed, the visit's event record leaves `confirmed` for the
  existing state `deleted`, so it is neither compared nor read directly again; no event-record
  state is added.

### 2. Only a Planned visit takes a Google change (ADR-0006 *Conflict rule*, *Change detection*; declared narrowing; C-2 A, C-5 A)

- A Google time change, a deletion in Google and the write-back of a time the visit cannot hold
  apply only to a visit that is Planned when the change is applied. A Held, Cancelled or
  Awaiting-decision visit takes none of them, and nothing is written to its event for it.
- *Conflict rule*'s "A deletion in Google always puts the visit into Awaiting decision (VIS-11),
  whatever the instants" reads "A deletion in Google puts a Planned visit into Awaiting decision
  (VIS-11), whatever the instants". A Cancelled visit is already final against a Google change.

### 3. The environment key on every event, and the list filter (ADR-0006 *Event content*, *Recognising the application's events*; adds a rule; Q-A1 A)

- From this release every create and update also writes a second private extended property
  holding this environment's identifier alone. The marker keeps both parts under its existing
  key, and matching keeps using it (marker, environment, stored identifier, owner). The new key
  carries no personal data and no customer value; the environment identifier is non-secret
  configuration (addendum of 2026-12-07).
- The list request of polling filters on that key with this environment's identifier, asks only
  for the read-back fields and the paging fields, and reads every page. A filter that Google does
  not apply is not trusted: matching alone decides what is the application's event (K-01).
- A confirmed event of a Planned visit written before this release lacks the key, so it is
  missing from the list and is read directly at each cycle until rewritten. The worker queues one
  update for each such event once (never a migration, as the addendum of 2026-12-07 did for visits
  planned before EKO-5-02). The update sends the values the application already holds.

### 4. An all-day event is told apart in the neutral interface (ADR-0006 addendum of 2026-12-04, *Interface*; restates ADR-0006-C36; Q-A2 A)

- `ProviderEvent` gains one field, appended last, telling an event whose start or end is a date
  without a time. The adapter sets it for a listed and for a directly read event; it raises no
  outcome for an all-day event. `list_events` keeps its recorded signature; it returns the live
  events of every page.
- A listed or read event that is all-day, or whose end is not after its start, is "a Google change
  the visit cannot hold" (*What does not flow back*): for a Planned visit it is not applied, and
  the application's own values are written to the event once, conditional on the version read.

### 5. Polling serves as the link check (ADR-0006 addendum of 2026-12-04, *The link check*; restates ADR-0006-C31; Q-7 A)

- Each poll of a "linked" link starts with the refresh the check made, so the poll is the check:
  a refresh refused as an invalid grant is lost access; a token that does not decrypt makes the
  link "access lost" and is kept; every other failure, at the refresh, the list or a direct read,
  changes no link and no visit; a successful poll sets the instant the link was last used
  successfully. No separate refresh-only check runs. The sentence "That refresh is the only
  Google request it makes for a link" ends with polling, as the addendum foresaw.
- Polling runs so that no poll delays a visit job's first attempt (ADR-0006-C33, C40) and a link
  whose requests hang does not delay another link's poll past its 2 minutes.

### 6. The page-open read (ADR-0006 *When a page is opened*; adds rules; G-3; Q-A3 A, Q-A4 A)

- A state-changing request of the caller's own session (ADR-0003's `Origin` check applies) asks
  for an immediate read of the caller's own calendar. It needs `rep`: an account without `rep` is
  answered 403 before its body is judged, nothing is stored and no request reaches Google. It is
  CRM-data class. Its body names no subject, owner, visit or provider; an unknown field is
  answered 422.
- The owner is the session's subject. The read is the poll of section 5, run by the worker
  ("through the same job"); the backend process sends no request to Google for it.
- At most one read is started per owner in any 30 seconds, whatever the number of sessions,
  tabs or devices. The limit is decided in the database, in one transaction that serialises
  concurrent requests of one owner; a limit held only in the SPA, or per session, does not meet
  it. A request inside the 30 seconds, or for an owner with no working link, starts nothing and is
  answered success, so the page does not fail.
- The answer holds no customer value, no event identifier and no Google message. The instant of
  the owner's last completed read is reported on the existing link-status read (the caller's own
  link only; the instant the link was last used successfully, PD-S3, already stored), and the
  page reads its visit data again when it advances.
- The request instant is held in the job queue (a job naming the link by record identifier, as
  the revocation retry does), not on the link row, so *Token storage*'s list is unchanged. If a
  column is needed, it is added to the job queue's table by an expand migration and named PD-S3.

### 7. The interim answers of 2026-12-07: what is lifted and what stays (ADR-0006 addendum of 2026-12-07; restates ADR-0006-C34; G-2 A, Q-6 A)

- **Lifted, for a Planned visit:** a Google time change at an update job's read (*Read before
  write* applies, the later instant wins, a tie goes to the application); a cancelled or absent
  event at that read, and an update answered gone (the event is read directly, and only a read
  answered deleted or absent under a working link gives Awaiting decision); a refused version
  (the job goes back to the read); an "already exists" answer for a cancelled event (Awaiting
  decision).
- **Kept, as the reading of *No second event*:** an "already exists" answer for a live event that
  does not carry this visit's marker (a foreign or no marker) ends the job with nothing written
  and the visit flagged. *No second event* names only a live marked event and a cancelled one;
  this fills the gap and is no longer interim.
- **Kept for a visit that is not Planned when its update job runs:** a Google change or a deletion
  found by that job ends it with nothing written (section 2).
- **Unchanged and still interim:** the relink hold (until EKO-5-05 / EKO-5-06), the removals not
  carried out (notice and link-time take-up), and rescheduling after a deletion (EKO-5-04).

### 8. Rules of polling this task does not build (declared interim deviations, until the named tasks decide at their gate 1; Q-A6 A)

- **Ownership at a poll (until EKO-5-05 / EKO-5-06):** an event this environment's marker names
  that the application records in another owner's calendar, found by a poll, counts nowhere and
  is never changed or deleted through that link, as *Ownership* says; it does not hold the link
  and raises no notice. This extends the link-time interim of 2026-12-07 to polls.
- **Orphans after a restore (until the restore and orphan task, Out of scope line 1):** an event
  carrying this environment's marker and a visit identifier the database does not hold is
  neither imported, changed nor deleted at any poll, and raises no notice.
- **The transfer mark:** "read by no operation but a visit job's stop, until EKO-5-06" reads "read
  by no operation but a visit job's stop and a poll's exclusion of the visit, until EKO-5-06". A
  marked visit, or one whose event record names another owner, takes no Google change and counts
  nowhere.

### 9. The calendar-sync list gains one read and two writes (ADR-0003 addendum of 2026-12-07; restates ADR-0003-C35; Q-A7 A)

- The closed calendar-sync list gains three functions, reached only from the worker's job code:
  - one read **by one owner's subject**, returning for each confirmed event record of that owner
    the visit identifier, its times, cancelled, Moved and Awaiting-decision state, and the
    record's synchronised and own-write columns; no customer value;
  - one write **by one visit's identifier**, under that visit's row lock and only while it is
    Planned: its start, end and Moved from a Google time change, with the record's last
    synchronised values in the same transaction (R-11);
  - one write **by one visit's identifier**, under that visit's row lock and only while it is
    Planned: Awaiting decision, with the record's state `deleted` in the same transaction.
- No other function on the list writes an owned row; each write changes only the columns named.
  `OwnedBy` and `AllRecords` stay built only from a caller value.
- The page-open read is added to the operations that need `rep` (ADR-0006 addendum of
  2026-12-04, *Who links*).

### 10. The visit answer's state gains `awaiting_decision` (ADR-0004 addendum of 2026-10-29; a gate-1 acceptance, no text; Q-A5 A)

- Every visit answer (list, detail, My day, the customer's visits, the create and change answers)
  may carry `state` `awaiting_decision`. The SPA's typed client accepts exactly that value besides
  the three it knows and still fails closed on any other. The API-compatibility step's BREAKING
  items for this enum are accepted at gate 1, as EKO-3-07's were (G-6 A).

## Options considered

### Q-A1 — How polling lists this environment's events

| Option | Cost | Closes off |
|---|---|---|
| **A. A second private property holding the environment identifier; the list filters on it; events written earlier are rewritten once** (recommended) | One update per open event at release; *Event content* gains a key; A-9 for an environment-wide filter is unproven until the line-11 record. | Nothing. |
| B. List the whole primary calendar and match in the application | The adapter receives the identifier, status and times of every event of the rep's private calendar: staff personal data ADR-0005 does not list (the reason G-2 B lost); needs an ADR-0005 addendum and deviates from *Change detection*. | ADR-0005 unchanged. |
| C. One filtered list per confirmed event (its exact marker) | A request per tracked event per cycle (A-14 multiplied by the open visits); no environment-wide view, so *Ownership* at a poll can never be built on it. | A later poll-time Ownership hold. |

### Q-A2 — How an all-day event is told apart

| Option | Cost | Closes off |
|---|---|---|
| **A. One field appended to `ProviderEvent`; ADR-0006-C36 restated** (recommended) | The C36 static test is rewritten deliberately and named in the PR. | Nothing. |
| B. A new list method and type, `list_events` left unused | Two list paths; `read_event` still cannot tell all-day, so read before write still needs a change. | A single list contract. |
| C. The adapter returns an all-day event with its end not after its start | No type change, but a rule hidden in the adapter and a value that lies; a reversed timed range and an all-day day look alike. | Telling the two apart later. |

### Q-A3 — The page-open read's API shape

| Option | Cost | Closes off |
|---|---|---|
| **A. A new state-changing endpoint on the calendar-link router, `rep` only, empty body, the read run by the worker, the 30 s limit in the database** (recommended) | One route, one service function, one job kind (an expand CHECK widening). | Nothing. |
| B. An existing visit read triggers the read | A `GET` with a side effect, outside the `Origin` check; a manager's reads would trigger reads of the rep's calendar; the 30 s limit hidden in a read path. | ADR-0003's state change only on state-changing methods. |
| C. The backend calls Google inside the request | Not "through the same job"; a request-reached service writes owned rows through calendar-sync functions, against ADR-0003-C35; the request waits for Google. | ADR-0003-C35 unchanged. |

### Q-A4 — How the page learns the read completed

| Option | Cost | Closes off |
|---|---|---|
| **A. Answered at once; the instant of the last completed read on the link-status read; the SPA reads its visits again when it advances** (recommended) | A few status reads per page open; one field added to an existing answer. | Nothing. |
| B. The request is held until the read completes or 10 seconds pass | One server thread per open page while Google answers; request time tied to Google's. | Short requests. |
| C. The SPA reads again after a fixed delay | No completion signal; the page may show the old time; flaky tests. | "The page shows the result when the read completes". |

### Q-A5 — The response enum gaining `awaiting_decision`

| Option | Cost | Closes off |
|---|---|---|
| **A. Accept the BREAKING items at gate 1** (recommended) | An SPA of the previous build open across the deploy shows its failure state on a visit screen holding an Awaiting-decision visit until reloaded; about ten pilot users, synthetic data. | Nothing. |
| B. Two releases: the SPA accepting the value first, the backend sending it later | The task splits; the backend half waits a release. | Nothing. |
| C. A separate boolean beside an unchanged `state` | A previous SPA shows the visit as Planned or Held and offers move and remove (against C-3 and C-5 for it); the new SPA combines two fields. | One state field. |

### Q-A6 — Ownership and orphans at a poll

| Option | Cost | Closes off |
|---|---|---|
| **A. Declared interim (section 8) until EKO-5-05 / EKO-5-06 and the restore task** (recommended) | Two staff members linking one Google account keep writing into it until then; orphans after a restore stay in calendars; synthetic data only. | Nothing. |
| B. Build the poll-time hold (with the 2026-10-29 addendum's B-06 and R-02) and the orphan deletion now | Notices, a recorded-owner read and a held link state at polls: a second Story's scope. | The Story as answered. |

### Q-A7 — How the worker reads and writes visits

| Option | Cost | Closes off |
|---|---|---|
| **A. One by-owner read without customer values and two by-visit writes on the calendar-sync list; ADR-0003-C35 restated** (recommended) | A declared ADR-0003 deviation; the C35 static test widened deliberately. | Nothing. |
| B. `read_sync_visit` per record, plus the two writes | One query per event per poll, each reading the customer's name, address and phone for no purpose. | Data minimisation in the poll. |

### Q-A8 — Where Awaiting decision is stored

| Option | Cost | Closes off |
|---|---|---|
| **A. A column on the visit, `NOT NULL` default `false`** (recommended) | The worker writes an owned row (it must anyway for times). | Nothing. |
| B. A column on the per-visit flag record | The visit's state split over two tables; EKO-5-04's exit, a request-path write, then writes a table "set and cleared only by the worker". | One place for the visit's state. |

## Addendum text — ADR-0006

> ### <acceptance date> — Google changes back: polling, the environment key, all-day events, the page-open read, the interim answers lifted, and rules of polling still interim
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-5-03, Issue #377).
>
> **What it changes.** From this date:
>
> - **Only a Planned visit takes a Google change (declared narrowing of *Conflict rule*).** A
>   Google time change, a deletion in Google and the write-back of a time the visit cannot hold
>   apply only to a visit Planned when the change is applied. The sentence "A deletion in Google
>   always puts the visit into Awaiting decision (VIS-11), whatever the instants" reads "A
>   deletion in Google puts a Planned visit into Awaiting decision (VIS-11), whatever the
>   instants". Awaiting decision is a stored state of the visit; it outranks the clock, so it
>   never becomes Held, and Cancelled outranks it.
> - **The environment key.** Every create and update also writes a second private extended
>   property holding this environment's identifier alone. Polling's list filters on it, reads
>   every page and asks only for the read-back and paging fields; matching alone decides what is
>   the application's event. A confirmed event written before this date is rewritten once by an
>   update the worker queues, never by a migration.
> - **All-day events.** `ProviderEvent` gains one field, appended last, telling an event whose
>   start or end is a date without a time. Such an event, or one whose end is not after its start,
>   is a Google change the visit cannot hold.
> - **Polling serves as the link check.** Each poll of a "linked" link starts with the refresh the
>   check made and has the check's outcomes; a successful poll sets the instant the link was last
>   used successfully. No refresh-only check runs.
> - **The page-open read.** A state-changing request of the caller's own session, needing `rep`
>   (403 otherwise, nothing stored, no Google request), naming no subject, owner, visit or
>   provider (422 on an unknown field), asks the worker to poll the caller's own calendar. At most
>   one read starts per owner in any 30 seconds, decided in the database whatever the number of
>   sessions. A request inside the 30 seconds, or for an owner with no working link, starts
>   nothing and succeeds. The answer holds no customer value; the link-status read reports the
>   instant of the owner's last completed read. The request is held in the job queue, never on
>   the link row.
> - **Interim answers of 2026-12-07 lifted for a Planned visit:** a Google time change at an
>   update's read, a cancelled or absent event at that read and an update answered gone (read
>   directly; a read answered deleted or absent under a working link gives Awaiting decision), a
>   refused version (back to the read), and "already exists" for a cancelled event (Awaiting
>   decision). **Kept as the reading of *No second event*:** "already exists" for a live event
>   not carrying this visit's marker ends the job, nothing written, the visit flagged. **Kept for
>   a visit not Planned when its update job runs:** a Google change or deletion that job finds
>   ends it with nothing written.
> - **Interim, until EKO-5-05 / EKO-5-06 decide otherwise at their gate 1 (declared deviation
>   from *Ownership*):** another owner's recorded event found by a poll counts nowhere, is never
>   changed or deleted through that link, holds no link and raises no notice.
> - **Interim, until the restore and orphan task decides otherwise at its gate 1 (declared
>   deviation from *Events a restored database does not know*):** an orphan is neither imported,
>   changed nor deleted at any poll and raises no notice.
> - **The transfer mark** (addendum of 2026-12-03, as read by the addendum of 2026-12-07) is
>   "read by no operation but a visit job's stop and a poll's exclusion of the visit, until
>   EKO-5-06".
>
> **Restated controls ADR-0006-C31, C34, C36; new controls ADR-0006-C41..C43** (table below).
> This narrows one accepted sentence, declares two interim deviations and restates three
> controls, so it is a declared deviation. Every other rule and control is unchanged.
>
> **Why.** EKO-5-03 builds polling and Awaiting decision. Today's marker cannot be filtered per
> environment, the adapter reads an all-day event as a timed one, and C-2 A limits Google changes
> to Planned visits. The human chose C-1..C-5 A on Issue #377. Approved by the human at gate 1 of
> EKO-5-03 on <acceptance date>; the text is that of
> [`EKO-5-03-google-changes-back-adr0006-adr0003-addendum-draft-2026-12-14.md`](EKO-5-03-google-changes-back-adr0006-adr0003-addendum-draft-2026-12-14.md).

## Addendum text — ADR-0003

> ### <acceptance date> — The worker applies Google changes to visits; the page-open read needs `rep`
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-5-03, Issue #377).
>
> **What it restates.** The closed calendar-sync read list of the addendum of 2026-12-07 gains
> three functions, reached only from the worker's job code: one read by one owner's subject,
> returning for each confirmed event record of that owner the visit identifier, its times,
> cancelled, Moved and Awaiting-decision state and the record's synchronised and own-write
> columns, and no customer value; and two writes by one visit's identifier, each under that
> visit's row lock and only while the visit is Planned, one writing its start, end and Moved with
> the record's last synchronised values, the other writing Awaiting decision with the record's
> state `deleted`. The sentence "No function on the list writes an owned row" reads "No function
> on the list writes an owned row, except the two writes of the addendum of <acceptance date>,
> each writing only the columns it names". `OwnedBy` and `AllRecords` stay built only from a
> caller value. The page-open read needs `rep` and is CRM-data class. ADR-0003-C35 is restated,
> and ADR-0003-C56 is added.
>
> **Why.** Applying a Google time change and recording a deletion in Google write the visit with
> no caller. Restating an accepted rule and control is a declared deviation, following the
> addendum of 2026-11-22. Approved by the human at gate 1 of EKO-5-03 on <acceptance date>; the
> text is that of
> [`EKO-5-03-google-changes-back-adr0006-adr0003-addendum-draft-2026-12-14.md`](EKO-5-03-google-changes-back-adr0006-adr0003-addendum-draft-2026-12-14.md).

## Controls

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C31 (restated) | With the clock fixed, against the test double: each "linked" link gets a refresh and a filtered list of its calendar at least once in every 2 minutes; a refresh answered as an invalid grant makes the link "access lost", sets the instant it was lost and deletes the token; a server error, a rate limit and an unreachable double, at the refresh, the list or a direct read, change no link and no visit; "unlinked", "access lost", "held unused" and never-linked owners get no request; no status read sends a request to the double; a successful poll sets the instant the link was last used successfully. |
| ADR-0006-C34 (restated) | Against the test double: an "already exists" answer for a live event carrying a foreign or no marker gives zero writes, the job ended, the visit flagged, every other visit column and the visit's notes and actions byte-equal, and no Awaiting decision; the same for a visit Held or Cancelled when its update job meets a Google time change or a deletion; a delete answered absent after a sent and unanswered create reads again at the next retry step and deletes an event that appears. |
| ADR-0006-C36 (restated) | Event operations answered conflict, precondition failed, not found or gone, and a refusal that is neither a rate limit nor a project-level answer raise the four neutral outcomes; an event operation answered `403 accessNotConfigured` raises the outcome of an unavailable provider; a refresh and a revocation given the same answers raise what they raised at `3f9cead`; the signatures of `CalendarProvider` and its existing types equal those recorded from `3f9cead`, except that `ProviderEvent` ends with exactly one added field telling an all-day event; an all-day event listed or read raises no outcome and is returned with that field set. |
| ADR-0006-C41 | Against the test double: every list request names the environment-key filter with this environment's identifier and a field selection without `summary`, `location`, `description`, attendees, creator or organiser, and reads every page; every create and update body holds the environment key; with the double returning events the filter excludes (unmarked, another environment's, a twin, another owner's), none is applied, changed or deleted; a confirmed event written without the key is rewritten once and then found by the list. |
| ADR-0006-C42 | Against the running backend and worker: the page-open request answers 403 to an account without `rep` and to an administrator-only account, with no request at the double and nothing stored; 422 to a body naming any field; from two sessions of one owner, two requests within 30 seconds, and two at the same instant, start one read, and a request at 30 seconds starts a second; rep B's request reads only with B's grant; an owner with no working link gets success and no request at the double; the answer holds no customer value and no event identifier. |
| ADR-0006-C43 | Against the test double: a Held, a Cancelled and an Awaiting-decision visit changed in the double by a new time, an all-day value and a deletion are byte-equal afterwards and nothing reaches the double for them; the same visit with its end one second after "now" takes the change; an Awaiting-decision visit whose end has passed reports Awaiting decision, not Held; after `alembic upgrade head` `visit.awaiting_decision` is `NOT NULL` with the constant default `false`. |
| ADR-0003-C35 (restated) | As restated by the addendum of 2026-12-07, with: the calendar-sync list in the check holds exactly `read_sync_visit`, `end_stopped_jobs`, `queue_unmirrored_visits` and the three functions of the addendum of <acceptance date>, and equals the list held in the test; a calendar-sync function that writes an owned row fails unless it is one of the two named writes, and either of them writing a column beyond those it names fails; the by-owner read returning a customer column fails; a function of the list imported by a module under `backend/app/api/` or `backend/app/auth/` or by a request-reached service fails. |
| ADR-0003-C56 | Static and runtime: the page-open route uses the access-first route class, requires `rep`, takes the owner from the session only, and is reached by no other route; a planted route without the `rep` requirement fails. |

## Open questions for gate 1

- **Q-A1, the list filter.** A, recommended: an environment key on every event, the list filtered
  on it, earlier events rewritten once. B: list the whole calendar (ADR-0005 addendum). C: one
  filtered list per tracked event.
- **Q-A2, all-day events.** A, recommended: one field appended to `ProviderEvent`, C36 restated.
  B: a new list method and type. C: the adapter encodes all-day as a reversed range.
- **Q-A3, the page-open read's shape (G-3).** A, recommended: a new state-changing endpoint,
  `rep` only, the read run by the worker, the 30 s limit in the database. B: an existing read
  triggers it. C: the backend calls Google in the request.
- **Q-A4, the completion signal.** A, recommended: answered at once; the last completed read on
  the link-status read. B: the request held until the read completes. C: a fixed delay.
- **Q-A5, the BREAKING enum items.** A, recommended: accepted at gate 1. B: two releases. C: a
  separate boolean.
- **Q-A6, Ownership and orphans at a poll.** A, recommended: declared interim. B: built now.
- **Q-A7, the worker's reads and writes of visits.** A, recommended: one by-owner read and two
  by-visit writes on the calendar-sync list, C35 restated. B: `read_sync_visit` per record.
- **Q-A8, where Awaiting decision is stored.** A, recommended: a column on the visit. B: a column
  on the per-visit flag record.
