# EKO-4-03 — Notes as owned records: the owner rule, who writes a note where, only its author edits it, the manager mark, the author's display name in a note answer, and the note author in the reference set — ADR-0003 and ADR-0005 addendum draft — 2026-11-30

**Status:** Draft — pending approval
<!-- Only a human changes this status. Each "Addendum text" section below is appended to its
decision (ADR-0003, ADR-0005) as a dated addendum (date = human acceptance) in this task's gate-3
documentation PR. This file is never itself appended to or edited inside an accepted text. -->

## Context

EKO-4-03 (Issue #296) adds the third owned record after the customer and the visit: the note
(NOT-1, NOT-2, VIS-12, ACC-4, ACC-5, ACC-6, PRH-6). A rep writes notes on its own visits, in any
state, and (gate-1 G-2 A) on its own customers; the manager writes notes on any customer but on no
visit (G-1 A); only the author edits a note, and only its text; a manager's note carries a mark
(G-7 A) and the author's display name (G-8 A). The note table is created by revision `0012` on
`0011`.

What the accepted decisions already settle:

- ADR-0003 addendum of 2026-11-17, *Where it is enforced*: "The owned tables at this date are the
  customer table and its contact table; a later task adding an owned record names its tables and
  owner rule at its gate 1." *Outside the scope means missing*: "A record outside the caller's
  scope is answered exactly as a well-formed identifier that exists nowhere".
- ADR-0003 *Roles*: "administrator grants no CRM data ... denied every API operation that reads or
  changes customers, visits, notes, actions or dashboards (HTTP 403)"; roles are read "only" from
  the token verified for the request.
- ADR-0003 addendum of 2026-11-26 (visits), ADR-0003-C42: visit visibility "is decided by that
  column [`visit.owner_subject`], never by its customer's owner"; addendum of 2026-11-28,
  ADR-0003-C44: a visit is changed only under `OwnedBy` the caller, for every caller, `manager`
  included, and a `rep`+`manager` caller naming another owner's visit is told 403 `not permitted`.
- ADR-0003 addendum of 2026-11-26 (customers): "The archived state is a value of the record, never
  part of a visibility scope."
- ADR-0003 addendum of 2026-11-22: the display-name copy "is never an authority ... Its role item
  only selects the entries of the manager-only list of reps." ADR-0003 *Staff personal data*: the
  copy is "kept after deactivation so attribution of past records stays readable"; "How names are
  rendered is decided by the tasks that display them."
- ADR-0005 PD-C3 holds "the note text (NOT-1, NOT-2)"; PD-C4 holds "the author of each note";
  *What may appear in logs* never writes note text; *Erasure* removes "every note on the customer or
  on its visits, of every author". ADR-0005 addendum of 2026-11-22: "A column holding a staff
  subject is named with the suffix `_subject`, and the task that adds one adds it to the set in the
  same release and names it at its gate 1." The set is, since 2026-11-26, exactly
  `customer.owner_subject` and `visit.owner_subject`.
- ADR-0002 *Polish text*: "Text is stored in Unicode NFC, normalised by the application before it
  is written". ADR-0003 addendum of 2026-11-17, gate-2 rules: "Each text field of a request model
  has a raw-length cap applied before trimming and Unicode normalisation".

What they leave open:

1. **The note's owner rule.** No text names the note table as owned or says whose scope reads a
   note. A note has an author, a customer and, for a visit note, a visit with its own owner.
2. **Who creates a note, and where.** ADR-0003-C33's create clause reads "a create stores the
   caller's subject as owner whatever owner the request names, and a caller holding `manager`
   without `rep` is refused and stores nothing". It is written for every owned record. NOT-2 has the
   manager, who may hold no `rep`, create notes; so the letter of C33 forbids what the brief
   requires as soon as the note table is owned.
3. **Who edits a note.** ADR-0003-C41 (restated 2026-11-28) governs customer changes by the
   visibility scope; C44 governs visit changes by the visit's owner. Neither states "only the
   author", which ACC-5 and PRH-6 require of notes, and neither says what a caller that can read a
   note but did not write it is told.
4. **The manager mark.** It must be true of the moment of writing, and no stored role may become an
   authority (the copy rule of 2026-11-22).
5. **A staff display name in a third kind of answer.** The verified capability EKO-3-08 K-06 shows a
   staff name only in the reps list and the own session read. No decision text closes that list or
   opens it; the note answer would be the first answer to show another person's name to a rep.
6. **The note author in the reference set**, and the classification of the note's columns that
   PD-C4 does not name (its creation instant, its mark).

## Decision (proposed)

### 1. The note table is owned; its owner is its customer's owner (ADR-0003; adds a rule)

- The note table is an owned table. A note's owner is the owner of its customer:
  `customer.owner_subject` of `note.customer_id`, applied by the statement that reads or writes the
  note. The note stores no owner column. Visibility of a note is decided by that rule, never by the
  note's author and never by its visit's owner (Q-A).
- A caller holding `rep` without `manager` reads exactly the notes of the customers it owns, of
  every author, a manager's note included; a caller holding `manager` reads every note.
- A visit's note list is reached only through a visit the caller may read under ADR-0003-C42; the
  notes it lists are those of that visit inside the caller's note scope.
- Every note stores its customer (`NOT NULL`), its author subject as received, its creation
  instant from the injected clock, and its manager mark; a visit note also stores its visit. The
  customer of a visit note is the visit's `customer_id`, taken from the visit row the scoped
  statement selected, never from a request value.
- A note answer carries no value of its visit other than the visit's identifier (Q-F): visit values
  reach a caller only through the visit operations of ADR-0003-C42.

### 2. Creating a note (ADR-0003; adds a rule; restates C33's create clause — a declared deviation)

- **On a visit** (NOT-1): needs `rep`. The visit is selected under `OwnedBy` the caller's subject
  for every caller, a caller holding `manager` included, as ADR-0003-C44 selects a visit to change;
  the visibility scope never decides which visit a note may be written on (ACC-5, gate-1 G-1 A).
  Answers in this order, each judged only when the ones before it passed: the access decision; the
  body alone (422); the `rep` requirement (403); the visit under the own-records scope (404 when it
  selects nothing); for a caller whose visibility scope is all records, a visit inside that scope
  but not its own (403 `not permitted`). No state-dependent refusal: a Planned, Held, cancelled or
  Moved visit and a visit of an archived customer take a note alike (NOT-1, G-5 A).
- **On a customer** (NOT-2, G-2 A): takes the visibility scope. A caller holding `manager`, with or
  without `rep`, writes on any customer; a caller holding `rep` without `manager` on a customer it
  owns. Answers: the access decision; the body (422); the visibility scope (403 for a caller it
  refuses); the customer under that scope (404 when it selects nothing). No state-dependent refusal
  (G-5 A).
- The author is the caller's subject, and the manager mark is set exactly when the token verified
  for that request held `manager` (G-7 A). Neither is ever a request value; a body naming an
  author, a customer, a visit, a mark or a time is a 422 unknown field. The lookup and the insert
  run in one transaction. A refused create stores nothing.
- **The mark is never an authority.** No role check, visibility scope, ownership or authorship
  decision or access answer reads it; it is shown, nothing else. The copy's `rep` item is never read
  for a note.
- **ADR-0003-C33's create clause** is restated to customers and visits (Q-C); note creation is
  governed by ADR-0003-C45.

### 3. Changing a note: only its author, only its text (ADR-0003; adds a rule)

- The one change of a note is the edit of its text. A change never sets or alters a note's
  identifier, customer, visit, author, creation instant or mark.
- Answers in this order: the access decision; the body alone (422); the visibility scope (403 for a
  caller it refuses); the note under the caller's note scope (404 when it selects nothing); a note
  inside that scope whose `author_subject` is not the caller's subject (403 `not permitted`, Q-B),
  for every caller, one holding `rep` without `manager` included, since it can read that note. The
  authorship condition and the scope are applied in the statement that writes the row.
- Authorship, not role, decides: an author edits its note whatever its roles have become, as long
  as the note is inside its scope. A caller holding `manager` edits its own notes and no other's
  (ACC-5, PRH-6).
- No delete operation exists for a note.

### 4. The author's display name in a note answer (ADR-0003 and ADR-0005; adds a rule)

- A note answer carries its author's display name as the copy holds it, or none when the author has
  no copy or the copy holds no name (G-8 A). The name is read with the note, by the statement that
  applies the caller's note scope, so a name reaches only a caller that may read that note.
- A note answer tells the caller whether it authored the note, computed from the caller value; it
  carries no staff subject identifier (Q-E).
- **The answers in which a staff display name appears are exactly** the manager's reps list, the
  caller's own session read and a note's author name. Adding an answer to this list is a gate-1
  decision of the task that adds it, recorded as an addendum to ADR-0005. A staff display name is
  never in a log record, an error body, a header or a URL (Q-D).

### 5. The note author in the reference set; classification (ADR-0005; adds items)

- The reference set is exactly `customer.owner_subject`, `visit.owner_subject` and
  `note.author_subject`. ADR-0005-C21 holds for each. The retention's existing reference read (the
  one function on the closed system-read list) reads the note table as well; no function is added to
  the list.
- PD-C4 also holds a note's customer and visit links, its creation instant and its manager mark.
  The note text is PD-C3. No category is added, so no impact assessment is claimed.
- The note's link to its visit has no cascading action, so nothing in the schema deletes a note
  with a visit (VIS-12); its link to its customer is `NOT NULL` with no cascading action, so erasure
  finds every note by customer (ADR-0005-C14).

## Options considered

### Q-A, the note's owner rule

| Option | Cost | Closes off |
|---|---|---|
| **A. The customer's owner, applied by join; no owner column on the note** (recommended) | One join in every note statement. Diverges from a visit's owner only after reassignment (EKO-3-07), which then decides whether a former owner keeps reading its past notes; a planted row (a visit of rep A on rep B's customer) is the only test that separates the two now. | Nothing the brief asks for: ACC-4 reads "their own customers ... notes", and CUS-10 moves the customer, keeping only the author. |
| B. An `owner_subject` column on the note, copied from the customer at write time | A second `_subject` column in the reference set; every reassignment must rewrite past notes, or a note's owner drifts from its customer's. | A note visible to a customer's new owner without a rewrite. |
| C. A visit note follows its visit's owner, a customer note its customer's owner | Two rules for one table; a manager note and a rep note on one customer can fall under different reps. | One answer to "whose notes are these". |

### Q-B, a caller that can read a note but did not write it, editing it

| Option | Cost | Closes off |
|---|---|---|
| **A. 403 `not permitted`, for every caller** (recommended) | A rep is told 403 for a note on its own customer it did not write; this discloses nothing, because it reads that note. | Nothing. |
| B. The 404 of a missing note | One statement; but the answer is untrue for a caller that just listed the note, and the SPA cannot tell "not yours" from "gone". | A truthful refusal; the K-03 contrast as written. |

### Q-C, ADR-0003-C33's create clause

| Option | Cost | Closes off |
|---|---|---|
| **A. Restate it to customers and visits, a declared deviation; C45 governs note creation** (recommended) | The `adr-deviation` label on #296; one restated row. | Nothing. |
| B. Leave C33 as written | No label. | NOT-2 for a manager without `rep`: an evaluator reading C33 must fail every manager note, one reading C45 must fail C33. |

### Q-D, where a staff display name may appear

| Option | Cost | Closes off |
|---|---|---|
| **A. A closed list in ADR-0005 (reps list, own session read, note author), checked by ADR-0005-C25** (recommended) | One more marker in this task's K-02 and K-06 scenarios. The EKO-3-08 K-06 test stays unedited; its capability row is qualified at gate 3. | A later answer adding a name without a gate-1 decision. |
| B. No decision text; only the capability row is qualified at gate 3 | Nothing to build. | Nothing, but the next answer that shows a name widens the exposure without any rule to break. |

### Q-E, how a note answer tells "yours"

| Option | Cost | Closes off |
|---|---|---|
| **A. A flag computed from the caller value; no subject in the answer** (recommended) | The answer differs per caller for one note. | Comparing subjects in the SPA. |
| B. The author's subject in the answer, compared by the SPA with the session subject | A staff identifier (PD-S3) in every note answer, the manager's included, to every rep. | Nothing, but widens what a rep learns about staff. |

### Q-F, visit values in a note answer

| Option | Cost | Closes off |
|---|---|---|
| **A. The visit's identifier only** (recommended) | The customer view shows a visit note's visit from the visit operations, a second read. | Nothing. |
| B. The visit's start (and state) in the note answer | Visit values leave through an answer scoped by the note rule, not by ADR-0003-C42; after reassignment they would reach a caller that cannot read the visit. | Keeping one scope per value. |

## Addendum text — ADR-0003

> ### <acceptance date> — Notes as owned records: the owner rule, creating a note, only its author changes it, the manager mark; ADR-0003-C33 restated
>
> **Status:** Accepted <acceptance date>, as a declared deviation (gate 1 of EKO-4-03, Issue #296).
>
> **What it adds.** The addendum of 2026-11-17 has a later task adding an owned record name its
> tables and owner rule at its gate 1. From this date:
>
> - The note table is an owned table. A note's owner is the owner of its customer
>   (`customer.owner_subject` of `note.customer_id`), applied in the statement that reads or writes
>   the note; the note stores no owner. Visibility of a note is decided by that rule, never by its
>   author or its visit's owner: a caller holding `rep` without `manager` reads the notes of the
>   customers it owns, of every author; a caller holding `manager` reads every note. A visit's
>   notes are listed only through a visit the caller may read (ADR-0003-C42). A note answer carries
>   no value of its visit but the visit's identifier.
> - A note on a visit needs `rep`; the visit is selected under `OwnedBy` the caller's subject for
>   every caller, a caller holding `manager` included. A note on a customer takes the visibility
>   scope: a caller holding `manager`, with or without `rep`, writes on any customer, a caller
>   holding `rep` without `manager` on its own. No visit or customer state refuses a note. The
>   customer of a visit note is the visit's. On a create the answers come in this order: the access
>   decision; the body alone (422); the `rep` requirement for a visit note (403); the visit under the
>   own-records scope, or the customer under the visibility scope (404 when it selects nothing); for
>   a caller whose visibility scope is all records, a visit inside that scope but not its own (403
>   `not permitted`). A refused create stores nothing.
> - The author is the caller's subject; the manager mark is set exactly when the token verified for
>   that request held `manager`. Neither is ever a request value. The mark is never an authority: no
>   role check, scope, authorship decision or access answer reads it.
> - Only a note's author changes it, and only its text. On a change the answers come in this order:
>   the access decision; the body alone (422); the note under the caller's note scope (404 when it
>   selects nothing); a note in that scope that the caller did not author (403 `not permitted`, for
>   every caller). The authorship condition and the scope are applied in the statement that writes
>   the row. A change never alters a note's identifier, customer, visit, author, creation instant or
>   mark.
> - A note answer carries its author's display name from the copy, read under the caller's note
>   scope, or none; and whether the caller authored it; never a staff subject. The copy stays never
>   an authority.
> - No function is added to the closed system-read list.
>
> **What it restates.** ADR-0003-C33's clause "a create stores the caller's subject as owner
> whatever owner the request names, and a caller holding `manager` without `rep` is refused and
> stores nothing" reads "a create of a customer or a visit stores the caller's subject as owner
> whatever owner the request names, and a caller holding `manager` without `rep` is refused and
> stores nothing; the creation of a note is governed by ADR-0003-C45". The rest of C33, as restated
> on 2026-11-20 and 2026-11-26, is unchanged.
>
> **New controls ADR-0003-C45 and ADR-0003-C46** (table below). Every other rule and control of
> this decision is unchanged; ADR-0003-C41, C42 and C44 are unchanged; the session-exempt,
> role-free and non-CRM lists are unchanged, and no note operation is marked non-CRM.
>
> **Why.** ACC-4 gives a rep its own customers' notes, ACC-5 and NOT-2 give the manager every note
> and a note on any customer but no write on a rep's visit, and ACC-5 and PRH-6 let only the author
> edit a note; the customer rule (C41) would let the manager edit any note, the visit rule (C44)
> would forbid every manager note. A mark worked out later from roles would follow the author's
> current roles, which ADR-0003 reads only from each request's token. C33's create clause covers
> every owned record, so without the restatement it contradicts NOT-2 on every manager note.
> Restating an accepted control is a declared deviation, following the addenda of 2026-11-20
> (C33), 2026-11-26 (C33) and 2026-11-28 (C41). Approved by the human at gate 1 of EKO-4-03 on
> <acceptance date> (Issue #296).

## Addendum text — ADR-0005

> ### <acceptance date> — The note author in the reference set; the items of a note; where a staff display name may appear
>
> **Status:** Accepted <acceptance date> (gate 1 of EKO-4-03, Issue #296).
>
> **What it adds.** From this date:
>
> - The reference set of the addendum of 2026-11-22 is exactly `customer.owner_subject`,
>   `visit.owner_subject` and `note.author_subject`. ADR-0005-C21 holds for each of them. The
>   retention's reference read reads the note table; the closed system-read list is unchanged.
> - **PD-C4** also holds a note's customer and visit links, its creation instant and its manager
>   mark. The note text stays PD-C3. No category is added.
> - `note.customer_id` is `NOT NULL`, with a foreign key to the customer and no cascading action;
>   `note.visit_id` is nullable, with a foreign key to the visit and no cascading action. A note
>   holds no copy of a customer or visit value.
> - **A staff display name appears only** in the manager's reps list, the caller's own session read
>   and a note answer as the name of that note's author, read under the caller's scope for that
>   note. It is never in a log record, an error body, a header or a URL. Adding an answer to this
>   list is a gate-1 decision of the task that adds it, recorded here by addendum.
>
> **New control ADR-0005-C25.** This adds items and rules and restates none, so it is not a
> deviation. Every other rule and control of this decision is unchanged.
>
> **Why.** The addendum of 2026-11-22 has the task that adds a `_subject` column name it at its
> gate 1; without it the author's name is deleted 180 days after its last login while its notes
> still show it. *Classifying columns* has each new column named against an item. A name shown to a
> rep is staff personal data leaving through an answer; until now only a verified capability, not a
> rule, bounded where it may go. Approved by the human at gate 1 of EKO-4-03 on <acceptance date>
> (Issue #296).

## Controls

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C45 | With customers, visits and notes of reps A and B stored, notes of a caller holding `manager` on A's customer, and a visit of rep A planted on a customer rep B owns, with a note on it: every note read and list answers a caller holding `rep` without `manager` exactly the notes of the customers it owns, of every author, the manager's notes on them included, and a caller holding `manager` every note; B lists the planted note and no note list answers it to A; another owner's customer or visit named in a note list, or another owner's customer's note named by identifier, answers equal to the same request on a well-formed identifier that exists nowhere (status, body, headers other than `Eko-Correlation-Id`); a note on a visit is created only by a caller holding `rep` on a visit whose `owner_subject` is its subject: a rep naming another owner's visit gets the missing-visit answer, a caller holding `rep` and `manager` naming it gets 403 `{"detail":"not permitted"}`, a caller holding `manager` without `rep` gets 403, and nothing is stored; a note on a customer is created by a caller holding `rep` on a customer it owns and by a caller holding `manager`, with or without `rep`, on any customer, and a rep naming another owner's customer gets the missing-customer answer and nothing is stored; a note on a Planned, Held, cancelled or Moved visit and on an archived customer is stored as any other; every stored note's customer is the named visit's `customer_id`, its `author_subject` the caller's subject, and its mark set exactly when the caller's verified token held `manager`; a body naming an author, a customer, a visit, a mark or a time is a 422 and stores nothing; a mark rewritten in the database changes no answer but the mark itself; administrator-only and role-less callers get 403 on every note operation; the note table is an owned table of the ADR-0003-C35 check, neither foreign key of the note table has a cascading action, and removing the scope from the statement of the note read, the note list, or the visit or customer lookup of a create fails a test. |
| ADR-0003-C46 | For the edit of a note named by identifier: its author changes its text, a caller holding `manager` editing its own note and a caller that has since lost `manager` editing its own note inside its scope included, and the note's identifier, customer, visit, `author_subject`, creation instant and mark are byte-equal afterwards; a caller that can read the note but did not author it gets 403 `{"detail":"not permitted"}` and the note is byte-equal, for a caller holding `manager` on a rep's note, a caller holding `rep` and `manager` on another's note, and a rep on a manager's note on its own customer; a rep naming a note of another owner's customer gets an answer equal to the same request on a well-formed note identifier that exists nowhere, and that note is byte-equal; a body naming anything but the text is a 422 and changes nothing; a body failing validation gets its 422 whoever authored the note; every other note row is byte-equal after any edit; the authorship condition is applied in the statement that writes the row, so removing it from that statement alone, with any read that checks it kept, fails a test or is recorded as a redundant layer by QA. |
| ADR-0003-C33 (restated) | As ADR-0003-C33 restated on 2026-11-26, its create clause reading "a create of a customer or a visit stores the caller's subject as owner whatever owner the request names, and a caller holding `manager` without `rep` is refused and stores nothing; the creation of a note is governed by ADR-0003-C45"; every other clause unchanged. |
| ADR-0005-C25 | With a marker display name, in NFC and NFD, in the copy of a note's author: across every note create, edit, read and list, successful and refused, by reps A and B, a caller holding `manager`, one holding `rep` and `manager`, an administrator-only and a role-less caller, the marker appears only as the author name of that note in an answer to a caller whose scope holds the note, and in no other answer, error body, header, URL or in-process log record at DEBUG; an author with no copy, or a copy holding no name, gives that note's answer no name; no note answer carries a staff subject; rewriting the copy's `rep` item changes no note answer; `note.author_subject` is in the reference set held in the code and in the test. |

## Open questions for gate 1

- **Q-A, the note's owner rule.** A, recommended: the customer's owner, by join. B: an owner
  column copied at write time. C: visit notes by the visit's owner, customer notes by the
  customer's.
- **Q-B, a reader that is not the author editing a note.** A, recommended: 403 `not permitted` for
  every caller. B: the missing-note 404.
- **Q-C, ADR-0003-C33's create clause.** A, recommended: restated to customers and visits, a
  declared deviation (label `adr-deviation` on #296). B: left as written, in conflict with NOT-2.
- **Q-D, where a staff display name may appear** (under G-8 A). A, recommended: a closed list in
  ADR-0005 and ADR-0005-C25. B: no rule; the capability row only.
- **Q-E, "yours" in a note answer.** A, recommended: a flag from the caller value, no subject. B:
  the author's subject.
- **Q-F, visit values in a note answer.** A, recommended: the visit's identifier only. B: its start
  and state too.
- **Q-G, accept these addendum texts** (A, recommended), or reject them (B). If rejected, the note
  table has no owner rule (ADR-0003-C35 cannot name it), the manager's notes break C33's letter,
  authorship is decided in code only, and the author's display name is deleted 180 days after the
  author's last login while notes still show it.
