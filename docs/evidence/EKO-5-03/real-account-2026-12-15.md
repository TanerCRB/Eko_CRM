# EKO-5-03: the real-account run of Google-side changes (2026-12-15)

This record closes U-01 of [#377](https://github.com/TanerCRB/Eko_CRM/issues/377). The
*Definition of done* asked for a dated manual check against a real test account.

## When and where

The human carried out the application and Google Calendar steps on 2026-12-15, between 12:40Z and
13:24Z, on one local Windows host. The coordinator built and started the composition. It also read
the database, the worker and backend logs, and the Calendar API. Times below are UTC; the human's
local time was UTC+1.

## Which code

The development profile was built from `main` at `0d015e2e027aa01e0c2af5c2d3787cbffb81f4d5`, the
merge of [PR #386](https://github.com/TanerCRB/Eko_CRM/pull/386). Migration head: `0017`. Compose
project: `eko-crm-9feb2658dae0`. `CALENDAR_ENVIRONMENT_ID=eko-dev`. The code under test equals the
verified commit `c29f3fa48c3ddfe0aba41e04dbe7e8e773ee0d51` plus cost-register rows only.

## What it used

- **Google Cloud project.** The human's project, in **testing** mode, with its Web OAuth client.
  It is the same as in the EKO-5-01 and EKO-5-02 runs. The client values reached the composition
  through an ignored `.env.eko-dev` in the main checkout. The file was written as the
  [EKO-5-01 README](../EKO-5-01/README.md#the-local-environment-file-with-the-real-google-values)
  describes, and deleted after the run.
- **`<calendar account>`.** The consumer Gmail test user of the project. Its primary calendar holds
  no real appointments.
- **`<synthetic rep>`.** The Keycloak account `eko503-rep`, holding the client role `rep` of
  `eko-backend`. It was created by step 5a of the EKO-5-01 README. Its password was local and was
  deleted after the run.
- **Customer.** One synthetic customer.

The composition was stopped with its volumes removed (`down -v`), which also removed the stored
token.

## What this record leaves out

This record holds no e-mail address, account name, customer value, token, client id or client
secret. The Calendar API reads printed status codes, times, `updated`, `etag`, field presence and
the `eko` and `eko_env` keys only. Event identifiers appear as their first eight characters, and
visit identifiers as the first eight characters of the marker. The titles named below are the
synthetic ones the human typed.

## Result

| Step | What it shows | Result |
|---|---|---|
| L-1 | The rep links `<calendar account>` with scope `calendar.events.owned` | **Yes** (12:40:40Z) |
| C-1 | A visit saved in the application reaches Google with the marker `eko-dev:413bcf7d…` and `eko_env=eko-dev` | **Yes** (event `94nfvq1q…`, created 12:42:18Z) |
| G-1 | A time change made in Google reaches the visit, which is marked Moved ("Przełożona") | **Yes** (applied 12:49:40Z) |
| P-1 | Opening a visits page asks for an immediate read, and the change arrives without waiting for the next poll | **Yes** (request 12:49:39.39Z, change applied 12:49:40.72Z; deletion found 3 s after the request at 12:57:21.90Z) |
| D-1 | An event deleted in Google puts a Planned visit into Awaiting decision ("Oczekuje na decyzję"), with no action offered | **Yes** (12:57:24Z) |
| T-1 | Hand-made events (a timed twin, two all-day events) never reach the application, and the application writes nothing to them | **Yes** |
| F-1 | The poll's `events.list` filter on `eko_env` holds on the server side | **Yes** |
| W-1 | `timeMin` is accepted with a six-digit fractional second, is an exclusive lower bound on an event's end, and reads an all-day end at Europe/Warsaw midnight (A-18) | **Yes** |
| E-1 | No invitation or notification mail | **Not reported** by the human for this run (EKO-5-02 E-1 covers the write path, which this task does not change) |

## L-1, C-1: link and create (12:40Z–12:42Z)

1. The rep linked `<calendar account>`. Afterwards `calendar_link` held `linked`, the scope
   `https://www.googleapis.com/auth/calendar.events.owned`, and a token.
2. The rep added a synthetic customer and one visit for the next day. The worker logged
   `event created` at 12:42:18.52Z. `calendar_event.state` became `confirmed`.
3. The human saw the event in Google Calendar.

## G-1, P-1: a time change in Google (12:49Z)

1. In Google, the human moved the event to 2026-12-15 14:56–15:57 local time (13:56Z–14:57Z).
2. The human then opened a visits page. The backend logged
   `POST /api/calendar-link/read 200` at 12:49:39.39Z.
3. The `read_calendar` job was due at 12:49:39.34Z. The worker logged `a calendar poll applied 1
   changes and found 0 deletions` at 12:49:40.72Z.
4. The visit then held `starts_at 13:56Z`, `ends_at 14:57Z` and `moved = true`. The event record's
   `synced_starts_at` matched.
5. The application showed the badge "Przełożona".

Between 12:41Z and 12:49Z the backend answered ten page-open reads, all `200`.

## D-1: a deletion in Google (12:57Z)

1. The human deleted the same event in Google, then opened a visits page.
2. The read request came at 12:57:21.90Z. The worker logged `a calendar poll applied 0 changes and
   found 1 deletions` at 12:57:24.30Z.
3. The visit held `awaiting_decision = true` and `cancelled = false`. The event record became
   `deleted`.
4. The SPA showed "Oczekuje na decyzję" and offered no action. This is gate-1 decision G-1 A: the
   decision belongs to EKO-5-04. Only a note could be added.

## T-1, F-1, W-1: coordinator reads of the Calendar API

These were read-only calls from inside the `worker` container with the stored grant.

| Time | Query | Answer |
|---|---|---|
| 12:52:49Z | unfiltered, −2 d..+3 d | 200, 1 item: the visit's event, `eko=eko-dev:413bcf7d…`, `eko_env=eko-dev` |
| 12:52:49Z | the poll's query: `privateExtendedProperty=eko_env=eko-dev`, `timeMin` = now − 1 day with six fractional digits | 200, the same 1 item |
| 12:52:49Z | `privateExtendedProperty=eko_env=eko-other` | 200, 0 items |
| 13:05:45Z | unfiltered, after the human added "Twin" (16 Dec 10:00–11:00) and two all-day events by hand | 200, 3 items: Twin and both all-day events, none carrying `eko` or `eko_env` |
| 13:05:45Z | the poll's query | 200, 0 items: none of the hand-made events, and not the deleted event (no `showDeleted`) |
| 13:05:45Z | unfiltered, `maxResults=1` | 200, an empty first page with `nextPageToken`, and an empty second page with a token |

At 13:24:18Z the human had moved one all-day event to 14 Dec, so its end date was 15 Dec. The
unfiltered list then gave:

| `timeMin` | That all-day event |
|---|---|
| `2026-12-15T00:00:00+01:00` | excluded |
| `2026-12-14T23:59:59+01:00` | included |
| `2026-12-15T00:00:01+01:00` | excluded |
| `2026-12-15T00:00:00Z` | excluded |
| `2026-12-14T23:59:59Z` | excluded: its end is 2026-12-14T23:00Z |
| the poll's bound, now − 1 day (`2026-12-14T13:24:18.682832Z`) | included |

- The twin's `etag` was `"3594679607107998"` at 13:05Z and at 13:24Z. The application never
  wrote to it.
- `users/me/settings/timezone` answered `403`, because it is outside the granted scope. The Warsaw
  reading of the all-day end therefore rests on the boundary above, not on the calendar's setting.

## Assumptions this record settles

These hold for a consumer Gmail primary calendar, this client and scope `calendar.events.owned`.

- **ADR-0006 A-9, extended by EKO-5-03 to the second key `eko_env`.** The server-side filter holds:
  the poll's list returns only this environment's events. The Security Auditor asked what happens
  when Google ignores the filter (U-01). Google applied it, so the poll did not process the times
  or identifiers of other events in the window. The scope itself would let an unfiltered list see
  them.
- **A-18.** `timeMin` is an exclusive lower bound on an event's end, and an all-day end counts at
  Europe/Warsaw midnight of its end date. The poll's bound, sent with six fractional digits and an
  offset, is accepted.
- **Paging.** Google may return empty pages that carry `nextPageToken`. The application follows the
  tokens: the page size is 250 and the page count is bounded.

## What this record does not prove

- **Scope of the run.** One local host, one consumer Gmail account and one project in testing
  mode, after the merge. Nothing here covers production or Workspace accounts.
- **Polling cadence.** Both observed changes arrived through page-open reads. The 2-minute poll on
  its own was not timed on the real account.
- **One visit only.** The application's twin of the same slot, a reschedule while in Awaiting
  decision, the later-change-wins conflict, a Held visit and an impossible time were not tried
  against real Google; they rest on the test double.
- **No mail check.** The human did not report a mail check for this run.
- **Calendar view.** What the Google Calendar view showed rests on the human's eyes.
