# EKO-5-02 K-07: the real-account mirroring run (2026-12-09)

**When and where.** The human carried out the application and Google Calendar steps on
2026-12-09, between 09:01Z and 09:35Z, on one local Windows host (Docker Engine 29.8.2). The
coordinator built and started the composition, read the database, the worker log and the Calendar
API, and simulated the unreachable case. Times below are UTC; the human's local time was UTC+1.

**Which code.** The development profile of the composition was built from `main` at
`39dd58b21ef363e51dde15949dc2b6f611497779`, the merge of PR #355 (Compose project
`eko-crm-9feb2658dae0`, `CALENDAR_ENVIRONMENT_ID=eko-dev`). The code under test equals the verified
commit `54fe7acab9777560bf12826d48dec3f84cd3a4af` plus cost-register rows only.

**What it used.**
- The human's Google Cloud project in **testing** mode with its Web OAuth client, the same as the
  EKO-5-01 run ([google-consent-2026-12-06.md](../EKO-5-01/google-consent-2026-12-06.md)). The
  client values reached the composition through an ignored `.env.eko-dev`, written as the
  [EKO-5-01 README](../EKO-5-01/README.md#the-local-environment-file-with-the-real-google-values)
  describes, and deleted after the run.
- `<calendar account>`: a consumer Gmail test user of that project. Its primary calendar holds no
  real appointments.
- `<customer inbox>`: a second synthetic Gmail account, entered as the customer's e-mail address.
- `<synthetic rep>`: the Keycloak account `eko502-rep` with the client role `rep` of
  `eko-backend`, created as in the EKO-5-01 README step 5a. Its password was local and deleted
  after the run.

**What this record leaves out.** It holds no e-mail address, account name, customer value, token,
client id or client secret. The Calendar API reads printed status codes, reason codes, field
presence, times, the `eko` marker, `updated` and `etag` only. Event ids appear as the first
characters of the visit id inside the marker.

## Result

| Step | What it shows | Result |
|---|---|---|
| U-1 | A visit saved with no link waits Unsynchronised and is sent once the owner links | **Yes**, after the Calendar API was enabled in the project (finding F-1) |
| C-1 | A create arrives with the decided fields, `private`, no attendee | **Yes** |
| M-1 | A move arrives as an update of the same event | **Yes** |
| N-1 | Google unreachable: the visit is saved at once, Unsynchronised, retried, then synchronised | **Yes** (simulated in the `worker` container only) |
| D-1 | A cancel deletes the event | **Yes** |
| T-1 | A hand-made twin in the same slot is never touched | **Yes**, across create, move, retry and delete |
| E-1 | No invitation or notification e-mail reaches either inbox | **Yes** |
| P-1 | Coordinator probes: chosen id refused when taken or deleted, marker filter, stale `If-Match` refused | **Yes** |

## U-1: unlinked, then linked (09:03Z–09:11Z)

1. With no link, the rep added a customer whose e-mail was `<customer inbox>`, and a visit V1.
   `POST /api/visits` answered 201 at 09:03:24Z. `visit_calendar_sync.unsynchronised` was `true`,
   `calendar_event.state` `pending`, and one `create_event` job waited with 0 attempts.
2. The rep linked `<calendar account>` at 09:04:21Z (`calendar_link`: `linked`, scope
   `https://www.googleapis.com/auth/calendar.events.owned`, token present). The waiting job ran at
   09:04:22Z, one second later (A-14).
3. **Google answered 403.** The worker logged `google calendar answered status 403, reason
   unrecognised` and `the create was rejected; ended`. A read-only probe gave the reason
   `accessNotConfigured`: the Google Calendar API was not enabled in the Cloud project. The
   EKO-5-01 run never called the Calendar API, so it did not show this. See finding F-1.
4. V1 stayed `unsynchronised = true`: the flag did not claim a write that never happened.
5. The human enabled the Calendar API in the project. Adding a note to V1 queued nothing, which is
   correct: notes are not event content. The human then moved V1 (`PUT /api/visits/{visit_id}` 200
   at 09:11:14.02Z). The update job, finding no confirmed create, retried the create with the same
   id (A-10): `event created` at 09:11:14.98Z, `calendar_event.state` `confirmed`, the flag
   `false`.

## C-1: the created event (read at 09:13Z)

| Field | Observed |
|---|---|
| `visibility` | `private` |
| attendees | 0 |
| `start` / `end` | `2026-12-10T11:00:00+01:00` / `2026-12-10T12:00:00+01:00`, the stored instants 10:00Z and 11:00Z (A-15) |
| `summary`, `location` | set |
| `description` | absent |
| `extendedProperties.private.eko` | `eko-dev:a56dcead-…` (the visit id) (A-9) |
| organizer | the calendar account itself |

The human confirmed in Google Calendar's own interface that V1 showed as private with no guests.

## T-1: the twin

At 09:13:24Z the human created "Twin" by hand in `<calendar account>`'s calendar in V1's slot, and
at 09:14:10Z added a location and a description to it in Google. From then on its `updated` was
`2026-12-09T09:14:10.931Z` and its `etag` `"3593615301863806"` at every read: after the move
(09:16Z), after the unreachable case (09:28Z), after the cancel (09:31Z) and at the end (09:43Z).
It has no `eko` marker, and the application never showed or changed it.

## M-1: the move (09:16Z)

The rep moved V1 to 14:00–15:00 local. The worker logged `event updated` at 09:16:36.84Z. Google
returned the new times, `visibility` `private`, 0 attendees, the same marker, and a new `updated`
of `09:16:36.315Z`. `updated` changed on every write in this run (09:11:14.427Z, 09:16:36.315Z,
09:30:45.969Z), the premise fix round 1 of the task rests on.

## N-1: Google unreachable (09:25Z–09:28Z)

The human could not take the host off the network, because other work was running on it. The
coordinator instead appended `127.0.0.1 www.googleapis.com oauth2.googleapis.com
accounts.google.com` to `/etc/hosts` inside the `worker` container only, at 09:25:54Z. The
backend, the database and the host kept their network. This proves the worker's handling of a
refused connection, not of a host outage or of a slow network.

1. The rep added visit V2. `POST /api/visits` answered 201 in 102 ms at 09:26:27Z: the save did
   not wait on Google. V2 was `unsynchronised = true`.
2. The worker logged `google unreachable: ConnectError` and `not confirmed at attempt 1` at
   09:26:28Z, then attempt 2 at 09:26:58Z. The next attempt was due at 09:27:58Z, a 30 s then 60 s
   cadence.
3. The coordinator restored the original hosts file at 09:27:08Z.
4. At the next due attempt the worker logged `event created` (09:28:00Z). V2 became
   `unsynchronised = false`, and Google held it `private`, with 0 attendees and its own marker.

## D-1: the cancel (09:30Z)

The rep cancelled V1. The worker logged `event deleted` at 09:30:46Z. `calendar_event.state`
became `deleted`, the flag stayed `false`, and the queue was empty. Google returned V1 only with
`showDeleted`, as `cancelled`. V2 and the twin were unchanged.

## E-1: no e-mail

At 09:35Z the human checked the inbox and spam folder of both `<calendar account>` and
`<customer inbox>`. Neither held an invitation, update, cancellation or any other mail from Google
about these events (A-11).

## P-1: coordinator probes (09:42Z)

Calendar API calls from inside the `worker` container, with the stored grant, before teardown:

| Probe | Answer |
|---|---|
| insert with V2's id (taken) | 409 `duplicate` (A-8) |
| insert with V1's id (deleted) | 409 `duplicate` (A-8) |
| read V1's id | 200, `status` `cancelled` (A-8) |
| `events.list` with `privateExtendedProperty=eko=eko-dev:<V2's visit id>` and `showDeleted` | 200, exactly one item, V2 (A-9) |
| PATCH of V2 with `If-Match: "1"` | 412 `failedPrecondition` (A-19) |
| V2's `etag` and `updated` after the probes | unchanged |

The adapter maps 409 to "exists" and 412 to "version refused" by status code, so both answers fit
it.

## Finding F-1: a Cloud project without the Calendar API ends the create

Google answers `403 accessNotConfigured` when the project has not enabled the Calendar API. The
reason is not in the adapter's known list, so the worker logs `reason unrecognised`, treats the
answer as a permanent rejection and ends the job. The visit correctly stays Unsynchronised, but
nothing sends it once the API is enabled: only a later change to the visit queues a new job. It is
an operator configuration error, not a data error. It is tracked in #357.

## Assumptions this record settles

For a consumer Gmail primary calendar and this client:
- **A-8:** a client-chosen id is accepted; a taken or deleted id is refused as `duplicate`; a
  deleted id reads back as `cancelled`.
- **A-9:** the private extended property is set through the API and `events.list` filters on it.
  Whether Google's "duplicate" copies it was not tried.
- **A-11:** with no attendee and `sendUpdates=none`, no mail reached either inbox for a create, a
  move or a delete.
- **A-15:** the instant written is the instant returned.
- **A-17:** `visibility` is stored and returned as `private`. That sharing hides the details was
  not tried: the calendar was shared with nobody.
- **A-19:** a PATCH with a stale `If-Match` is refused with 412, and one with the current `etag`
  succeeds.

## Not proven

- **Nothing about production.** This was a local run on one host, with one consumer Gmail account
  and one Google Cloud project in testing mode. Google Workspace accounts were not tried.
- The unreachable case was a refused connection inside the `worker` container, not a host outage,
  a timeout or a slow answer.
- A PATCH whose answer is lost was not reproduced.
- Rate limits, `dailyLimitExceeded` and Google's answers at other times were not observed.
- Whether a calendar shared with someone else hides a `private` event's details (A-17), and whether
  Google's "duplicate" copies private properties (A-9), were not tried.
- Every observation in Google Calendar's own interface and in the two inboxes rests on the human's
  confirmation.
