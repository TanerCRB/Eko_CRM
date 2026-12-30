# EKO-4-12: read-backs decided before commit, and a note edit that waits for a reassignment (ADR-0003 addendum)

Date: 2026-12-30. Not yet copied into ADR-0003, which EKO-2-06 is changing at this date.
Issues: #297, #307, #255. Epic: #417.

## What changes

- **Read-backs.** A visit cancel, a customer edit, archive and restore, and a note edit decide on
  their read-back before they commit, as visit create and change do since EKO-4-08. A write whose
  read-back is empty is rolled back and answered 500. An archive rolls back its cancelled visits and
  actions with it.
- **Visit cancel.** A visit the call has just cancelled is read back by its identifier under the
  visit scope, without judging its customer's owner again. A cancel holds no customer lock (EKO-5-04,
  assumption A-03), so a reassignment can commit between the write and the read. The cancel used to be
  stored and answered 403 `not permitted`; it is now answered 200 with the cancelled visit. The
  customer is then shown to a rep by its identifier only, with no name or address, as an ordinary
  read shows it (ADR-0003-C42, C53); a caller holding `manager` still gets them. A cancel, a repeated
  one included, that is sent after the reassignment is still refused.
- **Cancel decision.** The owner's cancel decision on a visit awaiting decision (EKO-5-04) holds no
  customer lock either. It already decided on its read-back before the commit, but answered a rep
  with the name and address of a customer reassigned in between. It now shows that customer by its
  identifier only, as the cancel does. The reschedule decision and a visit's change lock the
  customer first, so no reassignment comes between their write and their read-back.
- **Note edit.** It locks the note's customer `FOR KEY SHARE` before the scoped `UPDATE`, as an
  action's edit does (ADR-0003-C54). A reassignment in flight is waited for and the edit then judged
  on what it committed; one that comes second waits for the edit. The edit used to be stored and
  answered 500 when a reassignment committed between its write and its read-back.
- **NIP reference (ADR-0003-C38, C40).** After a create or an edit is refused for a taken NIP, its
  transaction is rolled back and the reference is read in a new transaction on the same connection.
  The service still chooses the scope: every record for a caller holding `manager`, none for any
  other. The answers are unchanged; the 503 of a saturated pool is gone.

The lock order of ADR-0003-C51 and C52 is unchanged: the customer comes before the note.

## Decided by the human on 2026-12-30

- A cancel that wrote and then read nothing answers 500 and is rolled back, not 404.
- A note edit takes the customer lock.

## Control added to ADR-0003-C54

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C54 (extended) | The rule covers a note edit: sent while a reassignment of the note's customer is uncommitted, it completes after it and is answered as the same request sent after it: the missing note's 404, or 403 `not permitted` for the author's note on the author's own visit, which stays readable (ADR-0003-C53); the note is byte-equal. A reassignment sent after the edit's write waits for its commit. The edit does not wait for a reassignment of another customer. |

The lock also makes a note edit wait for an edit of the same customer that changes its NIP, as an
action's edit already does; neither locks what the other holds, so no deadlock follows.

## Tests

`backend/tests/runtime/eko412/`.
