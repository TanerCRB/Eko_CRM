# EKO-5-06: calendar events move on a reassignment (ADR-0006 and ADR-0003 addendum)

Date: 2027-01-01. Approved at gate 1 of EKO-5-06 (#380). Not yet copied into ADR-0006 and ADR-0003.
Issue: #380. Epic: #418.

## What changes

- **The move.** A reassignment queues, in its own transaction, the deletion of each moved visit's
  event from the previous owner's calendar and the create of a new event, under an identifier not
  used before, in the new owner's (ADR-0006 *Reassignment (CUS-10)*, *A new create uses a new
  identifier*). The request calls no provider. The visit is neither Moved nor Cancelled by it.
- **Each half waits on its own calendar.** A previous owner without access does not hold back the
  create. A new owner without a calendar does not hold back the deletion.
- **Due for removal.** An event record with a deletion queued is no longer the visit's event: no
  create or update is sent for it, a change or deletion of it in the calendar counts nowhere, and a
  later cancel queues no second deletion. This is read from the job queue. The record's owner does
  not decide it: after A to B to A the old record's owner is the visit's owner again.
- **A create never sent.** If nothing was ever handed to the previous owner's calendar, the record
  becomes "deleted" and its jobs are removed. No deletion is queued.
- **Awaiting decision.** A visit in this state gets no event at the move. The new owner's
  reschedule decision creates it, as before.
- **Marks.** A reassignment writes no row of `visit_calendar_transfer` any more. Once per start the
  worker carries out each row left and deletes it, judging the visit as it is then: a visit whose
  event is in its present owner's calendar gets an update, a cancelled one only a deletion, an
  ended one no create. The table stays.

## Decided by the human on 2027-01-01

- The visit stays Unsynchronised until both the deletion and the create are carried out. A new
  owner can therefore see the flag because of a calendar only the previous owner can relink.
  A create or a sent update of the visit's present event that was refused for good also keeps the
  flag: a deletion carried out later does not clear it.
- The *Ownership* hold (ADR-0006-C20) is not built here. Its interim answer stays until #446.

## Controls

| Control | Reads from this date |
|---|---|
| ADR-0006-C16, reassignment clause | carried by `backend/tests/runtime/eko506/` |
| ADR-0006-C27 | replaced: a reassignment writes no transfer row; for each moved visit it queues the deletion of the previous owner's event and a create for the new owner, and opens no outbound connection |
| ADR-0006-C38, the transfer-mark half | replaced: no create or update is sent for a record due for removal |
| ADR-0003-C35 | the closed calendar-sync list gains `move_marked_visits`, a worker sweep that writes no owned row and returns a count |

The sentences "until EKO-5-06" about the transfer mark in the ADR-0006 addenda of 2026-12-03,
2026-12-07 and 2026-12-14 end here.

## Known limits

- A time change made in Google shortly before the reassignment and not yet read by a poll is lost:
  the old event counts nowhere from the reassignment on (ADR-0006 *Reassignment (CUS-10)*).
- A job of the previous owner already waiting for its retry runs before the deletion, so the old
  event can stay up to 15 minutes longer.
- If the previous owner never links a calendar again, the deletion waits for good and the old event,
  with the customer's name, address and phone, stays in that calendar. Nothing can remove it
  without the previous owner's grant. The visit stays Unsynchronised.
- A visit already ended at the reassignment is not moved. An update of its event still waiting then
  can write the new owner's customer data into the previous owner's calendar. This is older than
  EKO-5-06 and is tracked in #447.
- No column says that the present event's last write was refused for good. In rare cases, while the
  old event's deletion still waits, the flag can be cleared too early or stay set (#448).
