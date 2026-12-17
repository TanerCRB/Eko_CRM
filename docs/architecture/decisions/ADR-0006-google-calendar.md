# ADR-0006 — Google Calendar integration: linking, tokens, event content, change detection and background work

**Status:** Accepted 2026-10-27
<!-- Only a human changes this to "Accepted <YYYY-MM-DD>". -->

## Context

Each visit is mirrored as an event in the owner's primary calendar in their private Gmail account
([`project-brief.md`](../../product/project-brief.md), VIS-1..VIS-11, PRH-1..PRH-3, section 5
*Google*). The EKO-5 tasks need a decided OAuth flow, token storage, event recognition, change
detection, conflict rule and retry before they can be built. The riskiest parts of the MVP are
here: testing-mode expiry and the user cap, deletions in Google going unnoticed (brief section 1),
and customer personal data leaving for accounts the company does not control. ADR-0001, ADR-0002,
ADR-0003, ADR-0004 and ADR-0005 forward duties to this decision. Each forwarded item is listed under
*Items forwarded to this decision*.

Nothing about Google's behaviour is proven in this repository. Every fact about Google that this
decision relies on is listed under *Assumptions about Google*, with what it rests on and what
happens if it turns out false.

## Decision

### Who links, and what linking is not

- A Google account is linked for the calendar only. Linking a Google account creates,
  authenticates and alters no account, and is not done through Keycloak's identity brokering
  (ADR-0003, *Accounts never depend on Google*). Keycloak has no Google identity provider; the
  Google OAuth client is the backend's own client, separate from the application's Keycloak client.
- Login works with no Google account linked (ACC-2). No page, operation or role requires a link.
  A staff member with no link works in the application, and their visits are flagged
  Unsynchronised (VIS-7) until they link.
- A link is made only by the staff member whose calendar it is, from their own application
  session. No one links, relinks or unlinks a calendar for another staff member, the manager and
  the administrator included. An account holding only `administrator` cannot link (ADR-0003:
  `administrator` grants no CRM data).
- Each staff member has at most one link. A link names the staff member by the Keycloak subject
  identifier only (ADR-0003, *Identifier the application stores*).
- The Google OAuth client code lives in `backend/app/integrations/`, not in `backend/app/auth/`:
  Google is an external system in the sense of ADR-0001, and `auth` must not depend on
  `integrations` (ADR-0003, *Layers*).

### OAuth flow and scope

- **Flow.** The OAuth 2.0 authorization code flow for a web server application, with PKCE, between
  the backend (a confidential client holding the Google OAuth client secret) and Google, requesting
  offline access so that Google issues a refresh token, and requesting consent at every link so a
  relink receives a new refresh token.
- **Scope.** Exactly one scope is requested:

  | Scope | Reason |
  |---|---|
  | `https://www.googleapis.com/auth/calendar.events.owned` | create, change, read and delete the app's events in the rep's own primary calendar (VIS-1, VIS-3, VIS-6, VIS-11); it reaches only events of calendars the rep owns, not calendars shared with the rep |

  No other scope is requested: not `openid`, `email` or `profile` (so Google returns no ID token and
  no e-mail address, and the application holds no staff e-mail address, ADR-0003 *Staff personal
  data*), and no scope reaching mail, contacts, drive or calendar settings. A grant that lacks this
  scope, or holds any other, is refused: its tokens are revoked at Google and not stored. If the
  task that builds linking (EKO-5-01) finds that Google does not offer this scope for the primary
  calendar of a private Gmail account, that task stops and the scope returns to the human as an
  addendum to this decision, before any other scope is requested.
- **Binding to the rep's own session.**
  1. The rep starts a link from their own application session with a state-changing request
     (ADR-0003's `Origin` check applies). The backend creates a **link transaction** server-side
     holding the OAuth `state`, the PKCE verifier, the subject of the session and the hash of that
     session's identifier. It holds no other personal data, is single use, and is deleted at
     completion, whether completion succeeds or is refused, and no later than 10 minutes after it
     was created.
  2. Google redirects the browser to the **callback path `https://<app-host>/google-link/callback`**,
     a route of the single-page application on the application's one origin (ADR-0004, *HTTPS
     exposure*). It is registered as the only authorised redirect URI of the shared environment's
     Google OAuth client. Developer environments register their own local address.
  3. The single-page application replaces its location at once, so that the authorization code
     and `state` stay neither in the address bar nor in the browser history, and sends them to the
     backend in the body of a same-origin, state-changing request carrying the session cookie.
  4. The backend completes the link only when that request's session is the session that started
     the transaction (same subject and same session-identifier hash) and the `state` equals the
     transaction's. Only then does it exchange the code, with the PKCE verifier and the client
     secret, and store the token for that subject. Otherwise it refuses, stores nothing and
     deletes the transaction. A second completion of one transaction is refused, because the
     transaction no longer exists.

  No backend endpoint is served without a session for linking: the callback is a static route of
  the single-page application, and the authorization code is useless without the PKCE verifier
  and the client secret, which never leave the backend. No access or refresh token is ever
  returned to the single-page application (ADR-0003).
- **Relinking a different Google account.** The application stores no identifier of the Google
  account (see *Token storage*). At every link and relink, before any change is sent or read, the
  backend lists, in the newly linked primary calendar, the live events carrying this environment's
  marker, and compares them with every confirmed event the application records for that owner
  (*Background work*, *A record counts once Google confirms it*), past and planned alike, in the
  calendar in use and in each calendar the owner left by confirming another account. Until the
  outcome below is settled, the link is held unused, no event counts as deleted, no visit state
  changes and no prompt is raised. A record whose create Google has not confirmed is neither
  compared nor read directly here; its create runs once the link is used.
  - When the list holds an event the application records in another owner's calendar, the link
    stays held unused whatever else is found, and no choice of the owner lifts the hold
    (*Ownership*).
  - When it finds confirmed events of a calendar the owner left and none of the calendar in use,
    that earlier calendar is the one linked again, and the link is used without the choice below:
    its records are tracked again, each removal recorded as not carried out for it is taken up
    again (*Removals not carried out*), each of its confirmed events not found is read directly by
    its identifier, as polling does, and the calendar just left is handled as under *Lost access*
    (*When the owner confirms another account*). A planned visit whose confirmed event that
    calendar holds keeps that event, brought up to date with the visit's latest data (*Read before
    write*); only a planned visit with no confirmed event there is created in it, with a new event
    identifier.
  - When it finds every confirmed event of the calendar in use, or the owner has no confirmed
    event at all (a first link included), the link is used, without the choice below.
  - When it finds some confirmed events of the calendar in use and not others, the link is used,
    and each confirmed event not found is read directly by its identifier, as polling does
    (*Change detection*).
  - When it finds none of them while the owner has some, the owner chooses one of three: relink
    the account they used before; confirm that this is the same calendar, after which each
    confirmed event not found is read directly by its identifier, as polling does, and a deletion
    found so counts under VIS-11; or confirm a new calendar, which is handled under *Lost access*
    (*When the owner confirms another account*).

### Testing mode and the path to Google verification

- The pilot runs the Google OAuth client in Google's **testing mode**, with the user type that
  admits private Gmail accounts. Two limits follow, and the decision accepts both for the pilot:
  - **The 7-day expiry.** A grant expires 7 days after it was given. On expiry the owner sees the
    VIS-8 reconnect notice, no visit state changes and no prompt is raised (PRH-3), pending changes
    are kept and synchronise after relinking, and the owner relinks at least once every 7 days.
  - **The cap of 100 test users.** Only Gmail accounts entered as test users in the Google Cloud
    project can grant access, and at most 100 can be entered. A rep whose account is not entered,
    or who is past the cap, cannot complete a link: Google refuses the consent, the application
    stores nothing, the application works for them as with no link, and their visits are
    Unsynchronised (VIS-7) until they link. The pilot has about ten users.
- **Verification path.** Production use needs Google's app verification of the OAuth client for
  the scope above: the company domain (`<company-domain>`) verified with Google, the application's
  home page and a privacy policy published under that domain, the scope's justification, and
  Google's review, which takes days to weeks. Verification ends both testing-mode limits.
- **When it closes.** The verification is carried out by the task for brief section 3, *Later*
  item 10, which must be planned and done before go-live, or earlier if the pilot needs more than
  testing mode allows (more than 100 test users, or the 7-day relink becoming unacceptable to the
  pilot). Until then every shared environment runs in testing mode.
- **Who holds the Google Cloud project.** The IT department holds the Google Cloud project and its
  OAuth client under a Google account the company controls, keeps the client secret's master copy
  (*Secrets*), and keeps the list of test users. That list holds the reps' private Gmail addresses
  in Google's console, outside this application; it is the IT department's own record, like its
  request system (ADR-0005, *Where personal data is held*), and its retention is not decided here.

### Token storage

- **What is stored.** For each link, in the application database through the `data` layer
  (ADR-0002), and nothing else:

  | Item | Category (ADR-0005) |
  |---|---|
  | the subject identifier of the staff member who linked | PD-S3 |
  | the Google refresh token, encrypted | PD-S3 |
  | the scope Google granted | not personal data |
  | the link state (linked; access lost; unlinked; held unused after a link or relink, or under *Ownership*) | PD-S3 |
  | the instants the link was made, last used successfully and lost | PD-S3 |

  Every item falls under an existing ADR-0005 category or is not personal data; no new category
  is created. The access token is never stored: the backend and the worker hold it in memory only, and obtain a
  new one from the refresh token when it expires. No Google account identifier, e-mail address,
  name or ID token is stored. A task that creates the link table names these categories for its
  columns (ADR-0005-C1).
- **Encryption.** The refresh token is encrypted at rest with authenticated encryption under the
  **Google token encryption key**, which is a separate key from ADR-0004's session-token encryption
  key. The key is held neither in the application database nor in any backup set: it reaches the
  `backend` and the worker only as an environment variable from the `backend` environment file
  (*Secrets*). The database and every backup set therefore hold only ciphertext.
- **When a stored token is deleted.**
  - at unlink by the owner; the backend also revokes the token at Google, and deletes it once
    Google confirms the revocation or answers that the grant is no longer valid; from the unlink
    on the link is never used, and a revocation request that fails is retried on the cadence of
    *Retry* until Google gives one of those answers, except as the bullet after this list says;
  - when Google refuses a refresh (the grant expired or was revoked) — the link state becomes
    "access lost";
  - when a refused or failed grant check makes a link unusable (*OAuth flow and scope*);
  - when the owner relinks: the new token replaces it.
- **A token that cannot be decrypted with the key in use** (after a key replacement, after a
  restore from a set taken before the last key replacement, or with a wrong key value) is not
  deleted: the link state becomes "access lost" and the owner relinks, which replaces the token.
  When the key value is corrected and the token decrypts again, the link works again, so a wrong
  key value loses no link for good. At unlink by the owner, a token that cannot be decrypted with
  the key in use is deleted at once and no revocation is sent, because none can be sent without
  the token in clear; the owner is told that the application could not withdraw its access and
  how to remove it in their Google account, with no customer value. This is safe: the ciphertext
  is of no use without a key value no longer in use; after a replacement on suspected compromise
  its grant was revoked first (*Secrets*); after any other replacement, a refresh of that grant
  also needs the client secret, which is rotated with the key and its old value deleted (A-18);
  with a wrong key value, the grant left at Google is the exposure option G-10 A already names
  for restored data, until the owner's own removal ends it; and in testing mode the grant expires
  7 days after it was given. Deleting the ciphertext only shortens the time it is kept.
- **Deactivated staff.** The application does not learn of a deactivation in Keycloak (ADR-0005,
  *Options considered*, G-8 B), so a deactivated staff member's link is not deleted on
  deactivation. It stays until it is unlinked, Google refuses it, or (in testing mode) it expires
  after 7 days. While it works, it lets the application remove that staff member's future events
  when their customers are reassigned (CUS-10) and carry out removals due under *Erasure*.
- **Link transactions** hold no personal data beyond the subject and the session hash, and are
  deleted as stated under *OAuth flow and scope*.

### Secrets

Both secrets follow ADR-0004 *Secret handling* as a class: master copy in the IT department's
password manager, never in the repository, an image, a `VITE_*` variable, the application database
or a backup set; a missing value stops its component.

| Secret | Used by | Kept on the server (besides the off-server master copy) | Delivered | Readers | Rotation |
|---|---|---|---|---|---|
| Google OAuth client secret | `backend` (code exchange at link, revocation at unlink), the worker (refresh) | `backend` environment file | environment variable, read in `settings.py` | IT department | regenerated in the Google Cloud project and set in the `backend` environment file together; restart of `backend` and the worker; every rotation ends by deleting the old secret in the Google Cloud project once `backend` and the worker run with the new one; on suspected compromise, when a holder leaves IT, and whenever the Google token encryption key is replaced on suspected compromise |
| Google token encryption key | `backend`, the worker | `backend` environment file | environment variable, read in `settings.py` | IT department | on suspected compromise and when a holder leaves IT; on suspected compromise, every grant whose token is on record is first revoked at Google while the key in use still decrypts it, and the Google OAuth client secret is rotated with it; replacing it makes every stored refresh token undecryptable, so every linked rep relinks — accepted for about ten users |

The worker reads the whole `backend` environment file, so it also holds the secrets of that file
it does not use (the session-token encryption key and the OIDC client secret); it runs the backend
image, so this opens no path the `backend` service does not already have.

A restore takes the Google token encryption key from its master copy like every other secret
(ADR-0004 restore step 2) and does not replace it, so restored links keep working; a link whose
grant was revoked since the backup is refused by Google at its first use and handled as lost
access. A link whose token was encrypted before a key replacement made after the backup set was
taken cannot be decrypted, and is handled as under *Token storage*: access lost, the token kept
until the owner relinks. This adds no step to ADR-0004's restore procedure.

### Background work

- **Mechanism.** Background work runs in one **`worker` service** started from the backend image,
  with a job queue held in the application database (PostgreSQL row locking with
  `SELECT … FOR UPDATE SKIP LOCKED`, and `LISTEN`/`NOTIFY` to wake the worker; ADR-0002 *Background
  work*). No message broker and no other image is added. The worker's code is Python inside
  `backend/`, under ADR-0001's layer rules, shipped in the backend image (ADR-0001 *Background
  work*). Its entry point is the module `backend/app/worker.py`, outside the layer directories as
  `backend/app/main.py` is, and it does not depend on `api` or `auth` (ADR-0003, *Layers*: only
  `api` and `main.py` depend on `auth`). That module is listed in
  [`architecture-sensitive-paths.md`](../architecture-sensitive-paths.md).
- **The worker and migrations.** The worker never runs `alembic upgrade head`, neither at start nor
  at any other time; it starts only after `migrate` has exited with success, as `backend` does; and
  at start it reads the database's Alembic revision and exits without working when that revision
  is not its code's head or a revision descending from it, so it never works on a schema older
  than its code (ADR-0004, *Migrations*). It publishes no port.
- **Within ADR-0004.** The worker is the further service ADR-0004 foresees (*Composition and
  placement*, *Background work*). It is recorded in ADR-0004's addendum of 2026-10-27. It uses the
  application database role, and its connection pool counts in that role's budget (ADR-0003-C19, "background jobs"). It is started and replaced with `backend` at every
  deployment, rollback and restore; at a restore it starts at ADR-0004 step 13, after ADR-0005's
  re-apply of erasures.
- **Jobs carry identifiers only.** A job names the visit, owner or link it concerns by record
  identifier, never by a customer field value, and reads the current data when it runs. Jobs of
  one visit run one at a time, in the order they were queued. A deletion job queued by an erasure
  counts, for this order, as a job of the visit whose event it deletes, so it runs only after
  every earlier job of that visit has ended, a request already sent included.
- **The event record comes first.** The record of an event (its identifier and the owner in whose
  calendar it is created) is written in the same transaction that queues its create, before the
  first attempt, so an event whose create was sent and never answered is still recorded, and
  erasure finds it.
- **A record counts once Google confirms it.** An event record counts as an event in its calendar
  only once Google has confirmed its create: answered it as created, or, after an "already exists"
  answer, shown it live with this environment's marker for that visit (*Retry*, *No second
  event*). Until then the record is pending, whether its create was never sent, is suspended, is
  waiting for its next retry step or was never answered: the link check (*Relinking a different
  Google account*) and polling neither compare it with the calendar nor read it directly, and it
  never counts as a deletion in Google. Its create runs under *Retry*, and erasure still deletes
  it (*Erasure and calendar events*, *How*).

### Event content: each field sent to Google

Within ADR-0005 *Data sent to Google*, an event the application writes holds exactly these fields,
and no other field is set:

| Google field | Value | Category (ADR-0005) | Why the sync needs it |
|---|---|---|---|
| `summary` | `Wizyta: <customer name>` | PD-C1 | VIS-3 title |
| `location` | the visit's own address if given, else the customer's address: street and number, postal code, post office or town, country; never the voivodeship or county | PD-C2 | VIS-3 location; opens Google Maps |
| `description` | one contact phone number, alone: the customer's phone marked primary; if no contact is marked primary, or the primary contact is an e-mail address, the description is empty and no phone is sent | PD-C2 | VIS-3 description |
| `start`, `end` | the visit's start and end, each as `dateTime` with `timeZone` `Europe/Warsaw` | PD-C4 | VIS-1, VIS-6 |
| `id` | an event identifier the application chooses for each create before its first attempt, derived from the visit's opaque record identifier, the environment identifier and a random value new to that create, and kept across that create's retries | not personal data beyond the visit identifier | a retried create produces no second event, and a later create never meets an identifier Google already holds (*Retry*) |
| `extendedProperties.private` | the marker: the environment identifier and the visit's opaque record identifier | not personal data beyond the visit identifier | recognises the application's own events (*Recognising the application's events*) |
| `visibility` | `private` | not personal data | people the rep shares the calendar with see the time slot, not the customer |

- **No attendee is ever set, and no notification or invitation is sent.** Every insert, update and
  delete is sent with notifications to guests switched off (`sendUpdates` `none`). The customer is
  never an attendee (VIS-3, PRH-1).
- **Never sent:** an e-mail address, the NIP, the foreign tax identifier, the note on a phone or an
  e-mail, note text, an action, the visit's state or flags, any other phone, and any other customer
  value (ADR-0005). No customer field value appears in the URL or query string of a request to
  Google: paths and query parameters carry only opaque identifiers.
- A customer with no address and a visit with no address give an event with no `location`.
- **What is read back.** Every request to Google asks only for the fields it needs (Google's
  partial-response field selection): `id`, `status`, `start`, `end`, `updated`, `etag` and the
  private extended properties, and on a list the page and paging fields. The application never reads back
  `summary`, `location`, `description`, attendees, or the creator's or organiser's e-mail address.

### Recognising the application's events

- Only each owner's primary calendar is read and written (VIS-1). No other calendar of the owner is
  read.
- **The marker.** An event is the application's own when its private extended properties carry
  this environment's identifier and a visit identifier. The environment identifier is
  configuration that differs per environment (pilot, production, each developer environment), so
  one Gmail calendar linked in two environments keeps each environment's events apart. A private
  extended property cannot be set by hand in Google Calendar's own interface.
- **An event without the marker is never imported, changed or deleted**, never appears in the
  application and never counts anywhere (VIS-2, PRH-2).
- **An event with the marker is synchronised**: the event whose identifier is the one the
  application stored for a visit is that visit's event, and its date, time, duration and deletion
  flow back under VIS-4 and *Change detection*.
- **A hand-made event is not recognised.** An event made by hand in Google with the same title,
  location and description as an application event carries no marker and is not recognised; title
  and description are never used to recognise an event.
- **Twins.** An event carrying the marker of a known visit whose identifier is not the one stored
  for that visit (a copy made in Google) is not that visit's event: it is never imported, changed
  or deleted, creates no visit and counts nowhere. A create retried after a lost response produces
  no twin, because the event identifier is fixed before the first attempt. The one exception is
  the erasure sweep (*Erasure and calendar events*, *Sweep by marker*): an erased visit's marked
  event whose identifier has the form the application chooses was created by the application, and
  the sweep deletes it.
- **Ownership.** An event is matched only to a visit whose event record names the same owner as
  the link whose calendar holds it. An event of another owner's visit found in a calendar (two staff
  members linking one Google account) is never changed or deleted through that calendar's link and
  counts nowhere. Such an event also holds that link unused: at a link or relink (*Relinking a
  different Google account*) and at every poll, a link whose calendar holds a live event carrying
  this environment's marker that the application records in another owner's calendar is no longer
  used, its owner's jobs are suspended (*Retry*), and its owner is told, with no customer value and
  no staff member named, until they unlink or relink another account. When a link is held so,
  every other link whose owner's recorded events were found in that calendar is held unused in the
  same way, and its owner is told in the same way, so the link that wrote them is held too. The
  hold sends nothing more into that calendar; events written there before it was found stay there.
  The erasure sweep is the one exception to the rule that another owner's visit's event is never
  deleted through that calendar's link (*Erasure and calendar events*, *Sweep by marker*).
- **An application event moved by the rep to another calendar** is absent from the primary
  calendar; it is handled as a deletion in Google (VIS-11).
- **Visit identifiers are never reused**, also after a restore from an earlier backup set, so an
  event's marker can never match a different visit. This binds the task that creates the visit
  table (EKO-4-01) and does not change ADR-0002.

### Change detection

- **App to Google: no later than about 1 minute.** A change to a visit writes its job in the same
  database transaction as the change. The worker is woken by `LISTEN`/`NOTIFY` and also reads the
  queue at least every 10 seconds, so the first attempt starts no later than 15 seconds after the
  commit, and the change is visible in Google no later than about 1 minute after it was saved,
  while Google is reachable and the owner's link works. Otherwise the visit is flagged
  Unsynchronised (*Retry*).
- **Google to app: no later than 5 minutes, or when a page is opened.**
  - **Polling.** For every owner with a working link, the worker reads the primary calendar at
    least every 2 minutes: it lists the live events carrying this environment's marker with the
    field selection above, compares them with the visits the application holds as synchronised in
    that calendar (their confirmed events, *A record counts once Google confirms it*), and applies
    changed date, time and duration (VIS-4, VIS-9). A confirmed event missing from the list is
    read directly by its identifier, and only a read that Google answered under a working link,
    stating the event deleted or absent, counts as a deletion in Google (VIS-11). A Google change is therefore visible in the application no later than 5 minutes
    after it was made.
  - **When a page is opened.** Opening a page of the application asks the backend to read the
    owner's own calendar at once, through the same job, at most once every 30 seconds per owner;
    the page shows the result when the read completes.
  - **When polling is unavailable** (Google unreachable, quota exhausted, a read failing): the
    5-minute bound is not met for that owner while it lasts; the application shows its last known
    data, no visit state changes and no prompt is raised, and the next cycle reads again. A failed
    or refused read never counts as a deletion.
- **No push notifications.** Google's push notifications are not used, so no public endpoint is
  served without a session and no notification channel needs renewing.
- **The application's own writes** are recognised by the `updated` instant Google returned for
  them and never count as Google changes; an event the application itself deleted never counts as
  a deletion in Google.
- **What does not flow back.** Title, location and description are not read back (*What is read
  back*), so changes to them in Google are ignored (VIS-4). A Google change the visit cannot hold
  (an all-day event, an end before its start) is not applied, and the application's own values are
  sent again.
- **Reassignment (CUS-10).** A future event moved to a new owner is deleted from the old owner's
  calendar and created in the new owner's with a new event identifier (*Retry*, *A new create
  uses a new identifier*). Until the deletion is carried out, the old event keeps its record,
  which names the old owner, and counts nowhere: it is no longer the visit's event, its changes in
  Google do not flow back, and it does not hold the old owner's link under *Ownership*, which
  concerns only an event the application records in another owner's calendar. The move itself is
  built by EKO-5-06.

### Conflict rule (VIS-5)

- When the same visit changes in the application and in Google before either change has been
  carried to the other side, **the later change wins**. Each change is compared by an instant: the
  application's change by the instant of its commit taken from the backend's clock
  (`backend/app/core/clock.py`, ADR-0002), Google's change by the event's `updated` instant. Both
  are compared as instants, so a change made in another time zone or across a daylight-saving
  change compares correctly.
- **Tie rule.** When the two instants are equal, the application's change wins and is sent to
  Google.
- **A deletion in Google** always puts the visit into Awaiting decision (VIS-11), whatever the
  instants: a later application change does not undo it. An application change made after the
  deletion stays on the visit, and rescheduling from the prompt creates the event with it.
- **A deletion or cancellation in the application** (VIS-10, CUS-9) is final against a Google
  change: the event is deleted in Google when the job runs.
- **Read before write.** Every update job first reads the visit's event by its identifier, with
  the field selection of *What is read back*, and applies this rule to what it reads before it
  writes. When the event carries a Google change (its start or end differs from the values the
  application last wrote to it, and its `updated` instant is not the application's own write)
  later than the application's change, the Google date, time and duration win and are applied to
  the visit (VIS-4, VIS-9), and the job writes only the values Google does not own. A change in
  Google to any other field (the title, a reminder, the colour) moves `updated` but is not a Google
  change for this rule, as it is not for polling (*What does not flow back*). Otherwise the job
  writes, conditional on the event version it read (the event's `etag`); a write Google refuses because the event changed since that read goes back to
  the read. Jobs suspended while access was lost run only after a first read of the owner's
  calendar at the link or relink (*Retry*).

### Retry of Unsynchronised visits (VIS-7)

- **Trigger.** A visit is flagged Unsynchronised when its change cannot be carried to Google: the
  owner has no working link, Google is unreachable or answers with an error, or the change is not
  confirmed by Google within 1 minute of the commit. The flag is cleared when Google confirms the
  visit's latest change.
- **Cadence.** A failed job is retried after 30 seconds, then with the wait doubling up to 15
  minutes, and then every 15 minutes for as long as the owner's link works. When Google answers
  that a rate limit is exceeded, the next attempt waits at least as long as Google asks.
- **While access is lost or the owner has no link** (expired, revoked, unlinked, never linked, or
  held unused after a relink), the owner's jobs are suspended, never discarded; no visit state
  changes and no prompt is raised (VIS-8, PRH-3). They run in order once the owner links or
  relinks, with the visits' latest data. Before they run, the worker reads the owner's calendar
  once as polling does, so a Google change made during the loss is compared under *Conflict rule*
  (*Read before write*). A link held unused under *Relinking a different Google account* or
  *Ownership* suspends its owner's jobs in the same way.
- **No second event.** A retried create uses the event identifier fixed before the first attempt;
  when Google answers that the identifier already exists, the job reads that event: when it is
  live and carries this environment's marker for that visit, it is taken as created; when it is
  cancelled, the earlier attempt reached Google and the event was deleted since, which counts as
  a deletion in Google (VIS-11). A retried create therefore produces no second event.
- **A new create uses a new identifier.** Every create other than a retry of the same create
  (rescheduling after a deletion in Google, a reassignment to a new owner, the creation in a new
  calendar after a confirmed relink, and any later create for the same visit) chooses a new event
  identifier (*Event content*), so it never meets an identifier Google already holds (A-8).
  Because the identifier carries the environment identifier, two environments never choose the
  same identifier for one visit.
- **Answers that end a job.** A job is not retried when Google's answer shows that a retry cannot
  succeed. An update answered that the event is deleted or absent ends, and the event is read
  directly by its identifier as polling does, so a deletion in Google counts under VIS-11
  (*Change detection*). A deletion answered that the event is already deleted or absent is done,
  except as *Erasure and calendar events* says for an unanswered create. Any other refusal of the
  request itself (Google rejecting a value, or refusing that one event) ends the job; the visit
  stays flagged Unsynchronised until a later job of the visit is confirmed, and Google's error
  reason code is logged (*Logging*). A removal ended this way (a deletion for a cancellation, an
  archiving, a reassignment or an erasure, the erasure sweep included) is recorded as not carried
  out (*Removals not carried out*). A rate-limit answer is retried as above, and a refused refresh
  is lost access (*Token storage*). An ended job never holds back the later jobs of its visit.
- **Removals not carried out.** A removal recorded as not carried out keeps its event record and
  the calendar it is due in. Until it is carried out, it is shown to the owner of that calendar
  and to the manager, as the date and time of the event and the owner's name, with no customer
  value, so that the event can also be deleted by hand. It is taken up again, as a new deletion job
  of that event, at each link or relink of that calendar and at least every 24 hours while its
  link works, and is carried out once Google confirms the deletion or answers that the event is
  deleted or absent. A removal recorded as not carried out for a calendar the owner left (*When
  the owner confirms another account*) is taken up again only when that calendar is linked again
  (*Relinking a different Google account*), and is never sent to another calendar.

### Erasure and calendar events

- **What erasure does in Google.** Erasing a customer (ADR-0005, *Erasure*) deletes from Google
  every application event of every visit of that customer, past and future events alike, in the
  calendar of every owner the event was created in — the current owner's, and the original owner's
  for past visits kept under CUS-10 — including any event whose deletion was still pending from a
  reassignment or an archiving. The application keeps, for each event it created, the owner in
  whose calendar the event lives until it is deleted there, so that erasure can reach it. CUS-9
  archiving removes only future events; erasure removes the past ones too.
- **How.** The erasure transaction queues one deletion job per such event, naming the event
  identifier and the calendar's owner only; the visits are stripped as ADR-0005 says. Each such job
  runs only after every earlier job of that event's visit has ended (*Background work*). A deletion
  that Google answers as already deleted or absent counts as done, except after a create of that
  identifier that Google never answered: then the job reads the event again at its next retry
  step (*Retry*), deletes it if it is there, and counts as done only when that read also finds it
  deleted or absent.
- **Sweep by marker.** The erasure transaction also queues, for each visit of the erased customer
  and in the calendar of each staff member who has a link, one deletion job that lists the live
  events carrying this environment's marker for that visit (A-9) and deletes every one whose
  identifier has the form the application chooses, whether or not the database records that
  identifier, so an event the application created after the backup set a restore used is reached
  too. Every event identifier the application chooses begins with a part derived from the
  environment identifier and the visit identifier alone, so the application can tell, for a given
  visit, whether an identifier is one it chose for it; an identifier Google gives to an event
  copied or made in Google has no such part (A-21). This sweep is the one exception to *Twins* and
  to *Ownership*: it deletes such an event in whichever calendar holds it, and nothing else. Like
  every deletion job queued by an erasure, it counts as a job of its visit for the order of
  *Background work*, and while that staff member's access is lost it waits, suspended, as *The
  owner's access lost* says.
- **In-flight sync.** A job of the erased customer's visit that is queued or running when the
  erasure commits sends none of the customer's data afterwards: it reads the stripped visit when it
  runs and sends nothing for it, and a request already sent when the erasure commits is followed by
  the deletion job of that event, which runs after it.
- **The owner's access lost.** A deletion due while the owner's access is lost waits, suspended,
  and is carried out at relink, unless the owner confirms another account, when it is recorded as
  not carried out (*Lost access*, *When the owner confirms another account*).
- **The re-apply at restore.** ADR-0005's re-apply carries out each erasure again on the restored
  application database, after `migrate` at ADR-0004 restore step 12 and before `backend` and the
  worker start at step 13 (ADR-0005, *Re-apply at restore*). The re-apply queues the same deletion
  jobs for every event the restored database records for the erased customers' visits, and the
  same sweep by marker for each of those visits (*Sweep by marker*). No sync of
  restored data runs before the re-apply: the worker starts only after it. A deletion of an event
  the original erasure already removed counts as done.
- **Events a restored database does not know.** An event carrying this environment's marker whose
  visit identifier the database does not hold (an event created after the backup set a restore used) is an **orphan**. At its owner's first read of
  the calendar after a restore, each orphan is deleted from Google, and the owner sees a notice
  listing the date and time of each removed event, and no customer value, so that they can plan
  those visits again. An orphan is the application's own event, so PRH-2 does not protect it; a twin
  of an orphan is never touched.
- **What erasure cannot reach.** A copy of an event made in Google (a twin) is not the
  application's event and is never deleted (PRH-2); its identifier is the one Google gave it, so
  the sweep by marker does not reach it either, and a customer's name in it stays in the rep's
  calendar.

### Lost access

For each kind of loss, no visit state changes and no reschedule prompt is raised (VIS-8, PRH-3),
no event counts as deleted in Google, and the owner sees the reconnect notice until they relink:

| Kind | Events already in Google | Removals due during the loss (cancellations, archiving, reassignment, erasure) |
|---|---|---|
| **Expired** (the 7-day testing-mode expiry, or another expiry Google applies) | left as they are | kept, suspended, carried out at relink |
| **Revoked** (by the rep in their Google account, or by Google) | left as they are | kept, suspended, carried out at relink |
| **Unlinked** (by the rep in the application) | left as they are; unlinking deletes no event (VIS-8) | kept, suspended, carried out at relink |

- **When relink never comes** (for example a rep who leaves the company and never relinks), the
  events in that rep's calendar, past and future, keep the customers' names, addresses and phones,
  and removals due there are never carried out. This decision does not accept that residual: it is
  a question for the GDPR impact assessment (ADR-0005, *Forward references*, on private Gmail
  calendars), which may require an offboarding removal while the
  link still works. Until then every environment holds only synthetic customer data (ADR-0005).
- **When the owner confirms another account** (*Relinking a different Google account*), every
  event the application records in that owner's earlier calendar is left there, out of reach: it
  is no longer tracked and never counts as deleted, and every removal due for it (a cancellation,
  an archiving, a reassignment or an erasure, due before the confirmation or after it) is recorded
  as not carried out and is never sent to the new calendar. The records of the earlier calendar
  are kept, tied to it, together with every removal recorded as not carried out for it, and are
  taken up again if that calendar is linked again (*Relinking a different Google account*,
  *Removals not carried out*). The events of the owner's planned
  visits are then created in the new calendar, each with a new event identifier (*Retry*). As
  with a calendar never relinked, the customers' names, addresses and phones left in the earlier
  account are not settled by this decision: they are a question for the GDPR impact assessment
  (ADR-0005, *Forward references*, on private Gmail calendars).
- A relink to a different Google account is otherwise handled under *OAuth flow and scope*.

### Logging

Within ADR-0005 *What may appear in logs*, which already forbids Google tokens and customer field
values in every log: the backend and the worker never log a Google request or response body, an
authorization code, the OAuth `state` or PKCE verifier, or the message of a Google error. They may
log the HTTP status, Google's error reason code, the job and record identifiers and the subject.

### Changes to accepted decisions

This decision changes no accepted decision: not ADR-0001, ADR-0002, ADR-0003, ADR-0004 or ADR-0005,
by edit. It adds one addendum foreseen by an accepted decision: the `worker` service is recorded in
ADR-0004's addendum of 2026-10-27, as ADR-0004 *Composition and placement* (*Background work*)
requires of ADR-0006, and no other change is made to ADR-0004. It works within ADR-0001's single backend
language and image and its layer rules, ADR-0002's database-backed queue and instants, ADR-0003's
backend session, `Origin` check, Keycloak without identity providers and the rule that the
application holds no staff e-mail address, ADR-0004's one origin, secret rules, migration rules and
restore steps, and ADR-0005's rule on data sent to Google, its categories, its logging rules and
its re-apply. No deviation from an accepted decision is proposed.

### Items forwarded to this decision

Line numbers are those of each source as accepted (task base 4273cb3).

| Source | Line | What it forwards | Decided in |
|---|---|---|---|
| ADR-0001 | l.126 | Google Calendar adapters in `integrations` | *Who links, and what linking is not*; *Event content* |
| ADR-0001 | l.172-176 | the background-work mechanism | *Background work* |
| ADR-0001 | l.185 | the Google Calendar integration and the background-work mechanism | this whole decision; *Background work* |
| ADR-0002 | l.123 | whether background work uses the database-backed job queue | *Background work* |
| ADR-0002 | l.136 | storage and encryption of Google tokens; the background-work mechanism | *Token storage*; *Background work* |
| ADR-0003 | l.269 (sentence l.269-270) | linking a Google account for the calendar, outside Keycloak | *Who links, and what linking is not*; *OAuth flow and scope* |
| ADR-0003 | l.318 | Google account linking, outside Keycloak | *Who links, and what linking is not*; *OAuth flow and scope* |
| ADR-0004 | l.61-64 | the background-work mechanism; a worker service and its addendum | *Background work* |
| ADR-0004 | l.200 | the Google OAuth client secret and the Google token encryption key | *Secrets* |
| ADR-0004 | l.562-563 | the background-work mechanism and any worker service; the Google secrets; the Google callback path on `<app-host>` | *Background work*; *Secrets*; *OAuth flow and scope* |
| ADR-0004 | l.585-586 | the same, as a forward reference to EKO-1-05 | *Background work*; *Secrets*; *OAuth flow and scope* |
| ADR-0005 | l.304 (bullet l.301-304) | what erasure does to app-created events, past ones included; what happens when the owner's Google access is lost | *Erasure and calendar events*; *Lost access* |
| ADR-0005 | l.375 (sentence l.374-375) | what the re-apply at restore does to app-created events | *Erasure and calendar events* |
| ADR-0005 | l.446-448 | the list of each field sent; how Google tokens are stored; erasure and the re-apply, past events included | *Event content*; *Token storage*; *Erasure and calendar events* |
| ADR-0005 | l.523-525 | the same, as a forward reference to EKO-1-05 | *Event content*; *Token storage*; *Erasure and calendar events* |

### Assumptions about Google (unproven)

None of these is proven in this repository. Each rests on the roles' knowledge of Google's public
documentation and policy, not on a test. Integration tests against a Google test double (EKO-5)
prove the application's side only; Google's side is proven only by a dated manual check against a
real test account, and by the pilot. A task that finds an assumption false stops and the affected
rule returns to the human as an addendum to this decision.

| # | Assumption | Rests on | Rule that depends on it |
|---|---|---|---|
| A-1 | In testing mode, a grant for a non-basic scope expires 7 days after it was given | brief section 5 and section 8; Google's OAuth documentation on refresh-token expiry | *Testing mode* |
| A-2 | Testing mode admits at most 100 test users, entered by their Google account in the project | brief section 5; Google's consent-screen documentation | *Testing mode* |
| A-3 | Private Gmail accounts need the external user type; the internal type needs a Workspace organisation | Google's consent-screen documentation | *Testing mode* |
| A-4 | `calendar.events.owned` exists and covers events of the rep's primary calendar; it, and `calendar.events`, are sensitive, not restricted, scopes, so verification needs no third-party security assessment | Google's list of Calendar API scopes and its verification policy | *OAuth flow and scope*, *Verification path* |
| A-5 | Verification needs a verified domain, a home page and privacy policy under it, a scope justification and Google's review of days to weeks, and it ends both testing-mode limits | brief section 5; Google's verification documentation | *Verification path* |
| A-6 | The web server flow supports PKCE, offline access with a refresh token, a refresh token issued again when consent is requested, a token response naming the granted scopes, a revocation endpoint, and `invalid_grant` on a refused refresh; granular consent may grant fewer scopes than asked | Google's OAuth 2.0 documentation for web server applications | *OAuth flow and scope*, *Token storage* |
| A-7 | Without `openid`, `email` or `profile`, Google returns no ID token and no e-mail address | Google's OpenID Connect documentation | *OAuth flow and scope* |
| A-8 | An event can be inserted with an identifier the client chooses, within the characters and length Google allows for one; inserting an existing identifier is refused as a conflict; a deleted event's identifier cannot be used again, and reading it shows the event cancelled | Calendar API `events.insert` reference | *Event content*, *Retry*, *Conflict rule* |
| A-9 | Private extended properties are set through the API, cannot be set in Google Calendar's own interface, and can be filtered on in `events.list`; whether Google's "duplicate" copies them is unknown | Calendar API extended-properties guide | *Recognising the application's events*; *Erasure and calendar events* (*Sweep by marker*) |
| A-10 | Partial-response field selection limits the fields Google returns, the creator's and organiser's e-mail address included | Google APIs' standard `fields` parameter | *What is read back* |
| A-11 | With no attendee and `sendUpdates` `none`, Google sends no invitation or notification to anyone | Calendar API `events.insert`/`update`/`delete` reference | *Event content* |
| A-12 | An event's `updated` is the instant of its last change, returned also in the response to the application's own write | Calendar API event resource | *Change detection*, *Conflict rule* |
| A-13 | Reading a deleted event by its identifier answers that it is cancelled or absent; an event moved to another calendar is absent from the primary calendar; an update of a deleted event is answered as not found or gone, and a rate-limit refusal is told apart from other refusals by Google's reason code | Calendar API `events.get`, `events.update` and `events.move` reference; Calendar API error reference | *Change detection*, *Retry* |
| A-14 | The project's default Calendar API quota and per-user rate limits hold about ten owners read every 2 minutes (about 7,200 list requests a day, plus writes and direct reads), and an exceeded limit is answered with a rate-limit error that may name a wait | Calendar API quota documentation | *Change detection*, *Retry* |
| A-15 | `dateTime` with `timeZone` `Europe/Warsaw` is stored and returned as the same instant | Calendar API event resource | *Event content* |
| A-16 | An SPA route under `<app-host>` can be registered as the OAuth client's authorised redirect URI, and developer environments can register a local address | Google's OAuth client configuration documentation | *OAuth flow and scope* |
| A-17 | An event's `private` visibility hides its details from people the calendar is shared with | Calendar API event resource | *Event content* |
| A-18 | Rotating the client secret in the Google Cloud project allows the new and old secret for a short overlap, or else costs a short loss of sync; an old secret deleted in the project no longer refreshes any grant | Google Cloud console documentation | *Secrets* |
| A-19 | An event update can be made conditional on the event's `etag`, and Google refuses it when the event changed since that version | Calendar API reference; Google APIs' ETag support | *Conflict rule* (*Read before write*) |
| A-20 | A create request Google did not answer has taken effect, if it ever does, by the time of the next retry step (at least 30 seconds later) | none beyond general experience of HTTP APIs; not documented by Google | *Erasure and calendar events* (*How*) |
| A-21 | An event identifier the client chooses is stored and returned unchanged; an event copied or made in Google's own interface gets an identifier Google chooses, which in practice never begins with the part the application derives for a visit | Calendar API `events.insert` reference on client-chosen identifiers | *Erasure and calendar events* (*Sweep by marker*) |

## Options considered

At gate 1 (2026-10-27) the human chose option A in every table below; the chosen option is the
one in *Decision*. The other rows are the alternatives considered, and their cost and what they
close off are why they lost.

### Change detection (G-2)

| Option | Cost | Closes off |
|---|---|---|
| **A. Polling every 2 minutes, filtered to marked events, with a direct read of each missing tracked event** (chosen at gate 1, 2026-10-27) | More requests than a change stream; relies on A-9, A-13, A-14. | Nothing: B or C can be added later by addendum. |
| B. Polling with Google's incremental change stream (sync token) | The stream cannot be filtered by marker, so the adapter receives every changed event of the rep's private calendar (its identifier, status and times, even with field selection): staff personal data ADR-0005 does not list, needing an ADR-0005 addendum. | Keeping ADR-0005 unchanged in this task. |
| C. Push notifications, with polling as fallback | A public backend endpoint served without a session for Google's calls, which ADR-0003's 401 rule does not except; notification channels to renew; the stream of B behind it. | Keeping every backend endpoint behind a session. |

### Background mechanism (G-3)

| Option | Cost | Closes off |
|---|---|---|
| **A. A `worker` service from the backend image, with a queue in PostgreSQL** (chosen at gate 1, 2026-10-27) | One more service and an ADR-0004 addendum (foreseen by ADR-0004); its connections in the application role's budget. | Nothing. |
| B. A scheduler inside the `backend` web process | No new service; the jobs stop at every `backend` restart and replacement, and several web workers each run the scheduler unless they lock in the database. | Running sync independently of the web process. |
| C. A message broker (for example Redis or RabbitMQ) | A new image and service beyond ADR-0004's foresight, and a second state store to back up: a deviation from ADR-0004. | Keeping ADR-0004's composition and backup scope. |

### Callback and session binding (G-4)

| Option | Cost | Closes off |
|---|---|---|
| **A. Redirect to an SPA route; completion by an authenticated same-origin request bound to the starting session** (chosen at gate 1, 2026-10-27) | The authorization code passes through the page's JavaScript and location (removed at once; useless without the server-held verifier and secret). | Nothing. |
| B. A backend callback served without a session, bound by a `SameSite=Lax` link-transaction cookie, parking the code; completion as in A | A second session-less backend endpoint beside the login callback, which ADR-0003's 401 rule does not except: needs the human's ruling or an ADR-0003 addendum. | Keeping every non-login backend endpoint behind a session. |
| C. A backend callback that completes the link on the link-transaction cookie alone | As B, and the grant is bound only to the subject recorded at the start, not to a live session at completion. | As B. |

The session cookie is `SameSite=Strict` (ADR-0003), so the browser does not send it on Google's
cross-site redirect; every option needs a second step or a second cookie.

### Scope (G-5)

| Option | Cost | Closes off |
|---|---|---|
| **A. `calendar.events.owned`, with a stop if EKO-5-01 finds it unavailable** (chosen at gate 1, 2026-10-27) | Relies on A-4 for a narrower, newer scope. | Nothing. |
| B. `calendar.events` | Reaches events of every calendar the rep can access, shared calendars included. | The narrower grant. |

### Conflict rule (G-6)

| Option | Cost | Closes off |
|---|---|---|
| **A. Later change wins by instant; a tie goes to the application; a Google deletion always becomes Awaiting decision; an application cancellation is final** (chosen at gate 1, 2026-10-27) | None. | Nothing. |
| B. As A, but a tie goes to Google | None. | The application as the side of record on a tie. |
| C. Later wins also against deletions | A later app edit silently undoes a deletion in Google. | Brief section 1: no deletion in Google goes unnoticed. |

### Erasure in Google (G-7)

| Option | Cost | Closes off |
|---|---|---|
| **A. Delete every event of the customer's visits, past and future, in every owner's calendar** (chosen at gate 1, 2026-10-27) | Reps lose the past entries from their calendars. | Nothing. |
| B. Keep the events but replace title, location and description with neutral text | A further update per event; times stay in the rep's calendar. | Nothing, but every event of the customer stays as a trace. |

### Orphans after a restore (G-8)

| Option | Cost | Closes off |
|---|---|---|
| **A. Deleted from Google at the owner's first read after the restore; the owner told the dates and times** (chosen at gate 1, 2026-10-27) | Reps lose the calendar entries of the visits the restore lost. | Nothing. |
| B. Left in Google, never touched | None. | Erasure of those events: no later erasure can find them. |

### Never-relinked calendars (G-9)

| Option | Cost | Closes off |
|---|---|---|
| **A. The residual named for the GDPR impact assessment; nothing more now** (chosen at gate 1, 2026-10-27) | Customer data stays in a leaver's calendar; acceptable only while data is synthetic. | Nothing: B stays possible. |
| B. An offboarding removal of a leaver's events while the link works, started by the manager | A new feature in EKO-5; past events vanish from a leaver's calendar. | Nothing. |

### Google token key at a restore (G-10)

| Option | Cost | Closes off |
|---|---|---|
| **A. Taken from its master copy, not replaced** (chosen at gate 1, 2026-10-27) | A stolen backup set and the key together give the refresh tokens of its time. | Nothing. |
| B. Replaced at every restore | Every rep relinks after a restore; a new restore step, so an ADR-0004 addendum. | Keeping ADR-0004's restore steps unchanged. |

### Event visibility (G-11)

| Option | Cost | Closes off |
|---|---|---|
| **A. `private`** (chosen at gate 1, 2026-10-27) | People the rep shares the calendar with see only a busy slot. | Nothing. |
| B. The calendar's default | Customer names visible to anyone the rep shares the calendar with. | Nothing. |

### Relinking a different account (G-12)

| Option | Cost | Closes off |
|---|---|---|
| **A. Check the newly linked calendar for the owner's events before use** (chosen at gate 1, 2026-10-27) | One filtered list of the calendar's marked events at each link and relink, compared with every event recorded for the owner, past ones included; when none is found, the owner's choice decides (fix round 1, 2026-10-27: the gate-1 text read "a few direct reads at each relink; an owner with no planned synchronised visit is not checked"). | Nothing. |
| B. Store a keyed hash of the Google account's primary-calendar identifier | The identifier is the rep's Google e-mail address; a value derived from it sits against ADR-0003's "no staff e-mail address" and ADR-0005's rule that a derived value has its source's category. | Keeping ADR-0003 unchanged. |
| C. No check | A relink to another account makes every event look deleted: a mass of Awaiting-decision prompts. | Brief section 1's reliability of the deletion signal. |

### Classification of what the link stores (Q-2)

| Option | Cost | Closes off |
|---|---|---|
| **A. Every stored item under an existing ADR-0005 category or "not personal data"; a task that finds an item fitting none stops and returns it to the human as an ADR-0005 addendum** (chosen at gate 1, 2026-10-27) | No Google account identifier can be stored (G-12 B is excluded). | Nothing. |
| B. An ADR-0005 addendum allowed in this task | A second accepted decision changed in this task, reviewed for personal data alongside this one. | Checking byte for byte that this task changes ADR-0005 in no way. |

### The contact phone in the event (Q-3)

| Option | Cost | Closes off |
|---|---|---|
| **A. The phone marked primary; no phone when none is primary or the primary contact is an e-mail address** (chosen at gate 1, 2026-10-27) | Some events carry no phone. | Nothing. |
| B. The phone marked primary, else the first phone entered | Which phone reaches Google depends on entry order; more customers' phones in accounts the company does not control. | Nothing. |

### Where orphans after a restore are decided (Q-4)

| Option | Cost | Closes off |
|---|---|---|
| **A. In this decision, as part of what the re-apply at restore does** (chosen at gate 1, 2026-10-27) | None beyond G-8. | Nothing. |
| B. Out of scope, forwarded to EKO-1-08 (#36) | Customer data in orphans escapes erasure until that task decides it. | Nothing, but the risk stays open with no rule. |

## Controls

Identifier and acceptance criterion only.

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C1 | A test of linking: the authorization request names exactly the decided scope and no `openid`, `email` or `profile`; a completion from a session other than the one that started the transaction, or with another `state`, is refused and stores nothing; a second completion of one transaction is refused; a grant holding any other scope or lacking the scope is refused and its token revoked; a link transaction older than 10 minutes is refused. |
| ADR-0006-C2 | A test: a staff member with no link logs in and uses the application; their visits are saved and flagged Unsynchronised. |
| ADR-0006-C3 | A test of storage: the link table holds the refresh token only as ciphertext, no access token, no Google account identifier or e-mail address; the Google token encryption key is read only from the environment and appears in no table and in no backup set; with the key replaced, every link becomes "access lost" and its token is kept; with the original key value back, every such link works again; a relink replaces the kept token. |
| ADR-0006-C4 | A test: at unlink the link is never used again, a revocation request reaches the test double, and the token is deleted only once the double confirms the revocation or answers the grant invalid; a revocation the double fails is retried; a stored token is deleted at a refused refresh; at unlink, a token the key in use cannot decrypt is deleted, no revocation request reaches the double, and the owner's notice holds no customer value. |
| ADR-0006-C5 | Against the Google test double, every insert and update body holds only the fields of *Event content*, no attendee, and `sendUpdates` `none`; the description holds only the primary phone, or nothing when none is primary or the primary contact is an e-mail; no request URL or query string holds a customer field value; every request names a field selection without `summary`, `location`, `description`, attendees, creator or organiser. |
| ADR-0006-C6 | Against the test double: an event without the marker, an event with another environment's marker, a twin carrying a known visit's marker, and another owner's event are never changed, deleted or imported, and count nowhere; an event carrying the marker and the stored identifier is synchronised; a hand-made event with an application event's title, location and description is not recognised. |
| ADR-0006-C7 | With the clock fixed, against the test double: an application change reaches the double no later than 60 seconds after its commit; a change in the double is applied no later than 5 minutes after it, and at once when a page is opened; a failed or refused read changes no visit; the application's own write does not set Moved. |
| ADR-0006-C8 | A test of VIS-5: of two changes before either is carried over, the later instant wins; equal instants give the application's change; a Google deletion gives Awaiting decision also when an application change is later; an application cancellation deletes the event also when the Google change is later. |
| ADR-0006-C9 | A test of retry: a failed create is retried with the stated cadence and produces one event when the first attempt succeeded at Google with a lost response; jobs of an owner whose access is lost are kept and run in order at relink; no visit state changes and no prompt is raised while access is lost. |
| ADR-0006-C10 | Once erasure exists: erasing a customer queues the deletion of every event of its visits, past and future, in every owner's calendar it lives in; a job of that customer's visit queued before the commit sends no customer value; the re-apply at restore queues the same deletions; a deletion answered "already deleted" counts as done. |
| ADR-0006-C11 | A test of a restore from an earlier database: an event carrying this environment's marker and an unknown visit identifier is deleted at the owner's first read, and the owner's notice lists its date and time and no customer value. |
| ADR-0006-C12 | A test of relink to another account: when the new calendar holds none of the owner's recorded events, past and planned, the link is held unused, no visit state changes and no prompt is raised until the owner chooses; an owner whose recorded events are all past is checked too; choosing "same calendar" makes each recorded event the double reports deleted count under VIS-11; when some recorded events are found, the ones not found are read directly; only confirmed events are compared; relinking a calendar the owner left by confirming another account is used with no choice offered, takes its records up again and creates no second event for a planned visit whose event it holds. |
| ADR-0006-C13 | In the rendered composition (once the ADR-0004 addendum adds it), the `worker` service uses the backend image, its command and entrypoint contain no `alembic upgrade`, it depends on `migrate` with condition `service_completed_successfully`, and it publishes no port; a test starts the worker against a database at an older revision than its code's head and it exits non-zero without working and without changing the schema. |
| ADR-0006-C14 | A test makes the test double answer errors whose messages carry a marker value; the marker, the authorization code, the `state` and every token appear in no log line of `backend` or the worker. |
| ADR-0006-C15 | Manual `<YYYY-MM-DD>`: against a real Google test account in testing mode, linking with the decided scope works, an application event appears with the decided content, no notification reaches any address, a deletion in Google becomes Awaiting decision within 5 minutes, and the grant's expiry after 7 days shows the reconnect notice with no visit state change. |
| ADR-0006-C16 | Against the test double: rescheduling after a deletion in the double, a reassignment from A to B and back to A, and a confirmed relink each create a live event under an identifier not used before for that visit; a create answered "already exists" for a cancelled event gives Awaiting decision, not "created"; two environments create events for one visit identifier under different identifiers. |
| ADR-0006-C17 | Against the test double: the event record exists before the first create attempt; an erasure committed while that visit's create is unanswered or running queues a deletion that runs only after that job has ended; a deletion answered "absent" after an unanswered create reads the event again at the next retry step and deletes it when it appears. |
| ADR-0006-C18 | With the clock fixed, against the test double: an update job reads the event first; a Google change later than the application's change wins and is not overwritten, also for a change made while access was lost and replayed at relink; a conditional write the double refuses for a changed `etag` goes back to the read; an event whose title or reminder alone changed in the double, with start and end as the application last wrote them, does not win over the application's change, also when its `updated` instant is later. |
| ADR-0006-C19 | Against the test double: an update answered "not found" or "gone" is not retried, the event is read directly and the deletion counts under VIS-11, and a later create of that visit runs; an update answered with another non-rate-limit refusal ends, the visit stays Unsynchronised, and the next job of that visit runs. |
| ADR-0006-C20 | Against the test double: a link or relink whose calendar holds a marked event recorded in another owner's calendar is held unused, no choice lifts the hold, and the owner's notice holds no customer value and names no staff member; the same holds when such an event first appears at a poll; when the hold falls on one link, every other link whose owner's recorded events were found in that calendar is held too, the link that linked it first included; a reassignment from A to B leaves A's link working, and the old event in A's calendar is deleted through it and never applied to the visit. |
| ADR-0006-C21 | A test of a confirmed relink to another account: no event of the earlier calendar counts as deleted, no removal due for one is sent to the new calendar, each such removal is recorded as not carried out, and the planned visits' events are created in the new calendar; when the earlier account is then linked again, each removal recorded as not carried out for it is carried out there, and no planned visit gets a second event in it. |
| ADR-0006-C22 | A test of key replacement on suspected compromise: every grant on record is revoked at the test double before the key value changes. |
| ADR-0006-C23 | Manual `<YYYY-MM-DD>`: in the Google Cloud project, after a client-secret rotation that deleted the old secret, a refresh with the old secret is refused (A-18). |
| ADR-0006-C24 | Against the test double: a staff member whose only records are creates not yet confirmed (never sent, suspended, or never answered) links for the first time and the link is used with no choice offered; at a relink after lost access, a visit whose create was suspended is neither read directly nor counted as deleted, and its create then runs; a create waiting for its next retry step is not read directly by a poll and gives no Awaiting decision. |
| ADR-0006-C25 | Against the test double: a deletion for an erasure, a cancellation, an archiving and a reassignment, each answered with a refusal that is not a rate limit, is recorded as not carried out, shown to the calendar's owner and the manager with no customer value, taken up again at the next relink and after 24 hours, and no longer shown once the double accepts it. |
| ADR-0006-C26 | Against the test double: after a restore from a set taken before an event was created for a visit the restored database holds, erasing that visit's customer deletes that event in the calendar of each linked staff member, the re-apply at restore does the same, and an event carrying the same marker under an identifier the double chose is not deleted. |

## Addenda

<!-- A change to an accepted decision is a dated addendum with a reason, never an edit of the text
above. -->

### 2026-10-29 — Close the EKO-1-05 synchronization exceptions

**Addendum status:** Draft — scope approved at Gate 1; pending QA document-check evidence and final human acceptance.

**What it changes.** This addendum resolves EKO-1-05/R-11, R-15, R-16, R-17, R-18, B-06 and
Q-01. It changes no OAuth scope, Google field, calendar, data category or user-visible product
rule. It restates the ordering and record-keeping rules that let the existing change detection,
Ownership, erasure, sweep and removal rules coexist.

- **R-11 -- a Google time change remains the last synchronised time change.** For *Conflict rule*
  and *Read before write*, the event record holds the last synchronised `start` and `end`: the
  values last confirmed by the application after an application write, or last applied from a
  Google time change. Polling, the first read at link or relink, and the read before a write update
  those values when they apply a Google time change. A later Google edit that changes another field
  only does not make the already-applied Google time change look new again. The comparison in
  *Read before write* is with these last synchronised values, not only with values last written by
  the application.

- **R-15 and R-16 -- erasure is not indefinitely blocked by loss of access or Ownership.** An
  erasure deletion and a sweep by marker remain ordered after a request already sent for the same
  visit, but a suspended sweep does not hold a later job of that visit. While a calendar link works,
  these erasure removals run even when its ordinary synchronisation jobs are suspended by
  *Ownership*. While its link is unavailable, or a deletion or sweep cannot be carried out, the
  removal is recorded as not carried out and that job ends; it is taken up under *Removals not
  carried out* when that same calendar is linked again or its link works. It is never sent to a
  different calendar. This is limited to erasure removals of application-generated events and does
  not make an ordinary cross-owner event writable through another owner's link. **R-01:** an event
  discovered only from its marker and identifier prefix is never deleted automatically. It is
  recorded as unresolved pending validated provenance as an application-generated event; marker and
  prefix alone are not that validation. This provenance must be validated before any real-data use.

- **R-17 -- a pending create remains assigned to the calendar in which it began.** When an owner
  confirms a different calendar, every pending create record remains tied to the earlier calendar,
  with its chosen event identifier and any outstanding removal. It is neither discarded nor treated
  as an event in the new calendar. A planned visit may receive a new create in the confirmed new
  calendar only under a new identifier; the earlier pending record remains a tracked potential
  event and is read and removed only if the earlier calendar is linked again. It never becomes an
  untracked twin or a candidate for synchronisation in the new calendar.

- **R-18 -- a failed sweep has a removal record.** A sweep removal recorded as not carried out has
  a record distinct from an event record. It names only the visit identifier, environment marker,
  calendar owner, chosen identifier prefix, any identifier returned by the list, the date and time
  needed for the existing notice, and the removal state. It carries no customer field value. The
  record supplies the existing owner-and-manager notice and the same-calendar take-up rule of
  *Removals not carried out*; it is cleared only after Google confirms deletion or answers that the
  event is deleted or absent.

- **B-06 -- a moved event cannot freeze another rep's usable link.** Before an event recorded for
  another owner can impose or continue an *Ownership* hold on the calendar where it is found, the
  application reads the event in its recorded owner's calendar. If that read confirms it absent or
  deleted, it is handled as the existing Google deletion under VIS-11 and does not hold the other
  owner's link. If it remains live in its recorded owner's calendar, the existing Ownership hold
  still applies. **R-02:** if the recorded-owner calendar read fails, the candidate enters
  non-blocking pending ownership verification: the candidate event is not altered, verification is
  retried, and an operational notice with no customer value is issued. No link-wide Ownership hold,
  including the hold propagated to other links, is imposed until that read succeeds. In either case
  the cross-owner event is never synchronised or changed through the
  calendar where it was found, except for the erasure rule above.

- **Q-01 -- the sweep's identifier prefix is explicit.** The `id` field in *Event content* begins
  with an application-generated prefix composed solely from an encoding of the environment
  identifier and the visit's opaque identifier, followed by a delimiter and the create-specific
  random value. The prefix is preserved across retries of that create, differs for another visit or
  environment, and is restricted to the characters and length Google accepts. The sweep by marker
  deletes an event only when its marker names that visit and environment and its identifier begins
  with that prefix; a Google-generated identifier does not satisfy that condition.

**Required document check.** Before this addendum can be accepted, QA adds
`tests/doc-checks/EKO-1-16.sh`. Its contrasts must fail if: an Ownership hold blocks or hides an
erasure removal; a lost-access sweep blocks a later job; an already-applied Google time change is
reverted after a later non-time Google edit; a confirmed calendar switch discards or misassigns a
pending create; a failed sweep lacks a take-up record or notice; a moved event holds another rep's
  link after its recorded-calendar deletion is confirmed; or the `id` rule omits the
  application-generated prefix or allows the sweep beyond that prefix and marker. It must also fail
  if an event found only by marker and prefix is automatically deleted rather than recorded unresolved
  pending validated provenance before real-data use, or if a failed recorded-owner read alters the
  candidate, skips retry or its no-customer-value operational notice, or imposes a link-wide
  Ownership hold before the read succeeds. The check is

Every other rule and control of this decision is unchanged.

**Why.** The seven recorded exceptions show that the accepted rules leave an erased customer's data
without a bounded recovery path, can reverse a Google time move already applied to the visit, or
can suspend an unrelated rep's work. The resolutions retain the existing primary-calendar-only
scope, marker, field list, notifications, access-loss handling and synthetic-data restriction. They

### 2026-12-03 — The calendar-transfer mark written by a reassignment before the job queue exists

**Status:** Accepted 2026-12-03 (gate 1 of EKO-3-07, Issue #318).

**What it adds.** *Reassignment (CUS-10)* forwards the move of events to EKO-5-06. From this
date, until EKO-5-06 decides otherwise at its gate 1:

- Each visit whose owner a reassignment changes gets, in the reassignment's transaction, one row
  of `visit_calendar_transfer`: the visit's identifier (no cascading action), the owner before
  the change (`from_owner_subject`) and the reassignment's instant. The new owner is the visit's
  current owner, read when the transfer runs.
- A visit already marked keeps its row at a later reassignment, so the stored owner stays the
  one whose calendar would hold the event; after A→B→A the row stays.
- The mark carries no customer value, is no job, is sent nowhere, and is read by no operation
  until EKO-5-06. A reassignment makes no call to Google and queues nothing.
- What a mark means once its visit is moved, cancelled or erased before the transfer, and
  whether event records replace it, is decided by EKO-5-06.

**New control ADR-0006-C27** (table below). This adds a rule and restates none, so it is not a
deviation. Every other rule and control of this decision is unchanged.

**Why.** ADR-0006 keeps an event's owner in its event record, and neither event records nor the
queue exist. Without a stored mark, a reassignment made before EKO-5-02 leaves no trace of the
calendar its future events would leave, and ADR-0006-C16's A→B→A case cannot be told from no
reassignment. Approved by the human at gate 1 of EKO-3-07 on 2026-12-03 (Issue #318: every
recommendation accepted, G-4 A and its refinement A among them); the text is that of
[`EKO-3-07-reassignment-adr0003-adr0005-adr0006-addendum-draft-2026-12-03.md`](EKO-3-07-reassignment-adr0003-adr0005-adr0006-addendum-draft-2026-12-03.md).

**ADR-0006-C27.**

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C27 | After a reassignment of a customer with future visits: each visit whose owner changed has exactly one transfer row naming it, its previous `owner_subject` and the instant, and no other visit has one; a second reassignment (A→B→C and A→B→A) leaves that row byte-equal; a reassignment to the current owner adds none; the transfer table has no column holding a customer value and its visit foreign key has no cascading action; no outbound connection is opened and nothing is queued. |

### 2026-12-04 — Linking a calendar: the provider-neutral interface, the link record, the relink during a pending revocation, the revocation retry and the link check

**Status:** Accepted 2026-12-04 (gate 1 of EKO-5-01, Issue #328).

**What it adds.** From this date:

- **Interface.** Services, the worker's job code and the API reach Google only through one
  provider-neutral calendar-provider interface (link, refresh, revocation, and the event
  operations: create under a caller-chosen identifier, update conditional on a version, delete,
  read by identifier, list marked events). The interface and its neutral types live in
  `backend/app/integrations/`, outside the Google adapter. The Google adapter is its only
  implementation, in its own package under `backend/app/integrations/`, and holds every Google
  host, scope string, field name and error reason code. Only `backend/app/main.py` and
  `backend/app/worker.py` name the adapter. No module imports it by a path taken from
  configuration or a request. The configured provider name is read in `settings.py` from a
  closed set holding only `google`; any other value stops `backend` and the worker at start. No
  request carries a provider. Every rule of this decision binds the adapter and its callers.
- **The link record names no provider.** *Token storage*'s list is unchanged.
- **Relink during a pending revocation.** From an unlink until Google confirms the revocation
  or answers that the grant is no longer valid, the owner's link is "unlinked" and holds the
  token for the revocation only. A link or relink started by that owner in that time is
  refused, stores nothing and creates no link transaction.
- **The revocation retry is a job.** It names the link by record identifier and holds its retry
  schedule, and no token, Google message or customer value. No retry state is stored on the
  link row. This task creates the job queue's table.
- **The link check.** Until polling is built, the worker refreshes the access token of each
  "linked" link at least every 2 minutes. That refresh is the only Google request it makes for
  a link, and the access token stays in memory. A refresh refused as an invalid grant is lost
  access under *Token storage*. A token the key in use cannot decrypt makes the link "access
  lost" and is kept. Every other failure changes nothing. A successful check sets the instant
  the link was last used successfully. "Unlinked", "access lost" and "held unused" links are
  not checked. No status read or page load sends a request to Google. Polling, once built,
  also serves as this check.
- **Who links.** Link, relink, unlink and the link-status read need `rep`. An account without
  `rep` is refused with 403 and nothing is stored. The operations are CRM-data class.
- **The link tables** are not owned tables. Every `data` function serving a request on them
  takes the caller's subject as a required parameter with no default. No function is added to
  the closed system-read list.
- **Assumptions A-22 and A-23** are added to *Assumptions about Google* as the draft states them.
- **Reading of *Background work*: the worker polls.** The worker polls the job queue, and
  `LISTEN`/`NOTIFY` is not built. At most 60 seconds pass between a job falling due and the
  worker seeing it. A later task may add `NOTIFY` as a wake-up without changing the queue's
  contract. *Change detection*'s 10-second queue read and its 15-second bound on the first
  attempt are unchanged and bind the visit jobs. Decided by the human on 2026-12-04 on Issue
  #328 (implementation decision 4), not at gate 2.
- **Reading of *Token storage*: "held unused" is not yet a stored state.** Until the relink
  comparison is built, the constraint on the stored link state admits only "linked", "access
  lost" and "unlinked". The task that builds the comparison widens it by an expand migration.
  The list of states is unchanged. Decided by the human on 2026-12-04 on Issue #328
  (implementation decision 3), not at gate 2.

**New controls ADR-0006-C28..C32** (table below). This adds rules and restates none, so it is
not a deviation. Every other rule and control of this decision is unchanged.

**Numbering.** This addendum is appended after the addendum of 2026-12-03 on the calendar-transfer
mark (ADR-0006-C27), whose gate-3 documentation PR was merged first. Its controls were drafted as
C27..C31 and renumbered C28..C32 by the human's decision of 2026-12-05 on Issue #328, with the
substance unchanged; the EKO-5-01 code and tests cite C28..C32.

**Why.** EKO-5-01 builds linking first and puts every Google call behind an interface that
EKO-5-02..EKO-5-06 must reuse. The layer table cannot say which modules may import one package
of a layer. *Token storage* gives opposite outcomes for a relink during a pending revocation,
and its closed list leaves no room for retry state on the link row. Without polling, only a
refresh can reveal a revoked grant. Approved by the human at gate 1 of EKO-5-01 on 2026-12-04
(Issue #328: every recommendation accepted, Q-A1..Q-A7 A among them). The two readings above
were decided by the human on 2026-12-04 as implementation decisions 3 and 4 on Issue #328, and
written into the draft in fix round 1 at the human's decision of 2026-12-05 (the Invariant
Guardian's S-01 at `087b63d`). The text is that of
[`EKO-5-01-calendar-link-adr0006-adr0005-addendum-draft-2026-12-04.md`](EKO-5-01-calendar-link-adr0006-adr0005-addendum-draft-2026-12-04.md).

**ADR-0006-C28..C32.**

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C28 | A static test reads every file under `backend/app/`: outside the Google adapter's package, `backend/app/main.py` and `backend/app/worker.py`, no module imports the adapter in any import form or names its module path in a string, and outside the adapter no module contains a Google host, the scope string or a Google field name; a fixture module with one planted violation of each kind fails, and the same lines inside the adapter pass. The link, status and unlink services and the worker's link check run end to end against a test provider injected in the tests' wiring, and no outbound connection is opened. |
| ADR-0006-C29 | A configured provider name other than `google`, empty included, stops `backend` and the worker at start, and `google` starts them; a link request carrying a `provider` field, `google` included, is answered 422; after `alembic upgrade head` the link table and the link-transaction table have no column naming a provider. |
| ADR-0006-C30 | Link start, completion, unlink and the status read answer 403 to an account holding `manager` without `rep` and to an administrator-only account, and store nothing; an account holding `rep` and `manager` links its own calendar; rep B's status answer is byte-equal (status, body, headers other than `Eko-Correlation-Id`) whether rep A has no link, a working link or a lost one; no operation accepts a subject in its request; the reference set held in the code and in the test holds both link subject columns. |
| ADR-0006-C31 | With the clock fixed, against the test double: each "linked" link is refreshed at least once in every 2 minutes; a refresh answered as an invalid grant makes the link "access lost", sets the instant it was lost and deletes the token; a server error, a rate limit and an unreachable double change no link; "unlinked", "access lost" and never-linked owners get no request; no status read sends a request to the double; the double records only token, refresh and revocation requests. |
| ADR-0006-C32 | Against the test double: an unlink whose revocation the double fails leaves the link "unlinked" with its token, and a job naming the link by identifier, holding no token, retries it after 30 seconds, doubling to 15 minutes, then every 15 minutes, until the double confirms or answers the grant invalid, when the token is deleted; while it waits, a link or relink by that owner is refused, stores nothing and creates no link transaction, and the token is sent in no request but the revocation; after the confirmation the owner links again; the link table holds no retry column. |

**Assumptions A-22 and A-23**, added to *Assumptions about Google* (unproven):

| # | Assumption | Rests on | Rule that depends on it |
|---|---|---|---|
| A-22 | Google's token endpoint accepts a refresh of one grant every 2 minutes (about 720 a day per grant, about 7,200 a day for ten reps) without throttling or ending the grant | Google's OAuth 2.0 documentation; no stated per-grant refresh limit | *The link check* (this addendum) |
| A-23 | Revoking a refresh token ends that user's whole grant to the client, tokens of an earlier consent included | Google's OAuth 2.0 documentation on token revocation | *Relink during a pending revocation* (this addendum); *OAuth flow and scope* (a refused relink of the account already linked ends the working link, which the next check finds as lost access) |

### 2026-12-07 — Mirroring app visits: visit jobs, the event record, the flag, the interim answers, the relink hold, removals not carried out, and the transfer mark as a stop

**Status:** Accepted 2026-12-07 (gate 1 of EKO-5-02, Issue #329).

**What it adds.** From this date:

- **Visit jobs** are `create_event`, `update_event` and `delete_event` rows of the job queue.
  Each names its event record, holds no customer value or event content, and reads the current
  visit when it runs. A visit's jobs are totally ordered and run one at a time.
- **Cadence.** The worker polls. It reads the queue for visit jobs at least every 10 seconds,
  and no link work delays a new visit job's first attempt past 15 seconds after its commit.
  `LISTEN`/`NOTIFY` is not built.
- **The flag** lives in a per-visit record outside the owned tables, set and cleared only by the
  worker, and returned by the visit's scoped read. It clears only when a job of the visit is
  confirmed and no later job of the visit is queued.
- **Provider outcomes.** Event operations add "already exists", "version refused", "gone" and
  "rejected". No existing signature or outcome changes, and link operations keep their mapping.
- **Interim, until EKO-5-03 / EKO-5-04 decide otherwise at their gate 1 (declared deviation from
  *Read before write*, *Answers that end a job* and *No second event*):** a Google time change, a
  cancelled or absent event, a refused version, or an "already exists" answer for a cancelled or
  foreign-marked event ends the job with nothing written, the visit flagged and nothing else on
  the visit changed. No Google change is applied, and nothing counts under VIS-11. A deletion
  answered deleted or absent is done, except after a sent and unanswered create, which is read
  again at the next retry step.
- **Interim, until EKO-5-05 / EKO-5-06 (declared deviation from *Relinking a different Google
  account* and *Ownership*):** a link whose owner has no confirmed event is used at once, with no
  list, and the owner's suspended jobs run in order. A link whose owner has a confirmed event is
  stored "held unused", and its owner's jobs stay suspended. The link-state CHECK admits
  `held_unused`. The status read reports it as `held`. In testing mode this stops an owner's
  mirroring at their first relink after a confirmed event. That is accepted for synthetic data
  only.
- **Interim (declared deviation from *Removals not carried out*, notice and link-time take-up):
  the notice until the P2 Google Calendar screen task; the take-up at link time until the relink
  hold is lifted (EKO-5-05 / EKO-5-06):** a refused removal for a cancellation or an archiving is
  recorded and taken up every 24 hours. No notice is shown.
- **The transfer mark** (addendum of 2026-12-03) is read by a visit job only to stop it: a marked
  visit, or one whose event record names another owner, gets nothing sent and is flagged. Its
  sentence "read by no operation until EKO-5-06" reads "read by no operation but a visit job's
  stop, until EKO-5-06".
- **Visits planned before the release of EKO-5-02** are queued once by the worker, never by a
  migration (the Analyst's Q-3 A).
- **The environment identifier** is a required, non-secret, stable calendar setting.

**New controls ADR-0006-C33..C38** (table below). Three bullets are declared interim deviations.
The rest adds rules. Every other rule and control is unchanged.

**Numbering.** This addendum is appended after the addendum of 2026-12-04 on linking a calendar
(ADR-0006-C28..C32), whose gate-3 documentation PR was merged first. It keeps the numbers
ADR-0006-C33..C38 that the draft, the EKO-5-02 code and its tests use.

**Corrections before acceptance into this text.** The bullet on removals not carried out is the
draft's text as corrected by the human's decisions D-7, D-10 and D-11 of 2026-12-08 on Issue #329:
such a removal is retried every 24 hours only, the deviation covers both the notice and the
link-time take-up, and the two parts end at different tasks. ADR-0006-C37 carries the same
correction.

**Why.** EKO-5-02 mirrors visits before reading back, the deletion prompt and the relink
comparison exist. The human chose C-1 A, C-2 A and C-3 A on 2026-12-07 (Issue #329). Approved by
the human at gate 1 of EKO-5-02 on 2026-12-07 (Issue #329: every recommendation accepted, Q-A1..Q-A10
A among them, decisions D-1..D-4); the text is that of
[`EKO-5-02-visit-mirroring-adr0006-adr0003-adr0005-addendum-draft-2026-12-07.md`](EKO-5-02-visit-mirroring-adr0006-adr0003-adr0005-addendum-draft-2026-12-07.md).

**ADR-0006-C33..C38.**

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C33 | With the worker running, a visit job committed just after a pass is first attempted no later than 15 seconds after the commit, also while a link check, a revocation and another visit's request are each held at the test double for their full timeout. |
| ADR-0006-C34 | Against the test double, for each interim case of the addendum (Google time change, cancelled, absent, refused version, "already exists" with a cancelled, foreign-marked or unmarked event): zero writes, the job ended, the visit flagged, every other visit column and the visit's notes and actions byte-equal, and no Awaiting decision; a delete answered absent after a sent and unanswered create reads again at the next retry step and deletes an event that appears. |
| ADR-0006-C35 | A link completed by an owner with no confirmed event record runs that owner's suspended jobs in queue order with the latest data; one completed by an owner with a confirmed event record is stored `held_unused`, is not refreshed by the link check, reads `held` on the status read, and sends nothing; the link-state CHECK admits exactly `linked`, `access_lost`, `unlinked` and `held_unused`. |
| ADR-0006-C36 | Event operations answered conflict, precondition failed, not found or gone, and a non-rate-limit refusal raise the four neutral outcomes; a refresh and a revocation given the same answers raise what they raised at `3f9cead`; the signatures of `CalendarProvider` and its existing types equal those recorded from `3f9cead`. |
| ADR-0006-C37 | A deletion for a cancellation and for an archiving refused with a non-rate-limit answer is recorded as not carried out, queued again every 24 hours while the link works, and cleared once the double accepts it or answers absent; the visit stays flagged until then. |
| ADR-0006-C38 | A visit with a `visit_calendar_transfer` row, and a visit whose event record names an owner other than the visit's, gets no request to any calendar from any visit job and is flagged; the transfer table is byte-equal after every visit job; no module other than the visit-job code reads it. |

**Assumptions about Google checked by the real-account record of 2026-12-09.** The human's run
against a Google Cloud project in testing mode, with one synthetic consumer Gmail account and a
second synthetic inbox, on a composition built from `39dd58b` (the merge of PR #355), is recorded
in [`docs/evidence/EKO-5-02/real-account-2026-12-09.md`](../../evidence/EKO-5-02/real-account-2026-12-09.md).
It shows, for that account and that client only, and nothing about production:

| # | Status after the record | What the record shows |
|---|---|---|
| A-8 | holds for this account | an event inserted under a client-chosen identifier; the same identifier, taken or deleted, refused `409 duplicate`; a deleted identifier read back as `cancelled` |
| A-9 | partly holds | the private extended property set through the API and filtered on in `events.list`; whether Google's "duplicate" copies it was not tried |
| A-11 | holds for this account | with no attendee and `sendUpdates=none`, no invitation, update or cancellation mail reached either inbox for a create, a move and a delete |
| A-15 | holds for this account | the instants written were the instants returned (`+01:00` for the `Europe/Warsaw` zone) |
| A-17 | partly holds | `visibility` stored and returned as `private`; that sharing hides the details was not tried, since the calendar was shared with nobody |
| A-19 | holds for this account | a PATCH with a stale `If-Match` refused `412`; one with the current `etag` applied; `updated` changed on every write |

The run also found that a Cloud project without the Calendar API enabled answers
`403 accessNotConfigured`, which ends a visit job for good (finding F-1, follow-up #357). No
assumption was found false, so this record changes no rule.

### 2026-12-09 — A project without the Calendar API: the answer is retried, not ended

**Status:** Accepted 2026-12-09 (gate 1 of EKO-5-07, Issue #357).

**What it changes.** From this date:

- **Project-level answer.** A refusal saying the application's Google Cloud project cannot use
  the Calendar API is a project-level answer. The only one is `403` with the reason
  `accessNotConfigured`. A further reason is added only by an addendum, on its first real-account
  observation.
- **Retried, not ended (declared narrowing of *Answers that end a job*).** An event operation
  answered with a project-level answer is retried on the cadence of *Retry*, with no bound while
  the owner's link works. The visit stays flagged, the job keeps its place in its visit's order,
  a retried create keeps its event identifier, and a deletion is not recorded as not carried out.
  The sentence "Any other refusal of the request itself (Google rejecting a value, or refusing
  that one event) ends the job" reads "Any other refusal of the request itself (Google rejecting
  a value, or refusing that one event), a project-level answer excluded, ends the job".
- **Where it is classified.** The Google adapter maps a project-level answer of an event
  operation to the neutral outcome of an unavailable provider. The reason string appears nowhere
  outside the adapter. No neutral outcome is added and no interface signature changes. "Rejected"
  (addendum of 2026-12-07) reads "a refusal that cannot succeed on retry, a rate limit and a
  project-level answer excluded". Link, refresh and revocation keep their mapping.
- **Logging.** The adapter logs `accessNotConfigured` by name. Nothing else logged changes.
- **Assumption A-24** is added to *Assumptions about Google* (below).

**Restated controls ADR-0006-C19, C25, C36, C37; new control ADR-0006-C39** (table below). This
narrows one accepted rule and restates four controls, so it is a declared deviation. Every other
rule and control is unchanged.

**Why.** The EKO-5-02 real-account run of 2026-12-09 found that a project without the Calendar
API answers `403 accessNotConfigured`, which ended a visit's job for good (F-1). That is an
operator's configuration error, which a retry fixes once the API is enabled. The human chose
C-1 A, C-2 A, C-3 A and C-4 A on 2026-12-09 (Issue #357). Approved by the human at gate 1 of
EKO-5-07 on 2026-12-09; the text is that of
[`EKO-5-07-access-not-configured-adr0006-addendum-draft-2026-12-09.md`](EKO-5-07-access-not-configured-adr0006-addendum-draft-2026-12-09.md).

**Assumption A-24**, added to *Assumptions about Google*:

| # | Assumption | Rests on | Rule that depends on it |
|---|---|---|---|
| A-24 | A Google Cloud project that has not enabled the Calendar API answers every Calendar API request `403` with the reason `accessNotConfigured`, told apart from other refusals by that reason code, and the same request, the same client-chosen identifier included, succeeds once the API is enabled | the real-account record of 2026-12-09 (U-1 steps 3 and 5), one project in testing mode; Google's Calendar API error reference | *Answers that end a job* as narrowed by this addendum |

**Cost, corrected before acceptance into the text.** The draft's Q-A1 option counted one
request and one token refresh per stuck job every 15 minutes as within the A-14 and A-22
budget. The Reviewer's R-01 and the Security Auditor's B-01 (EKO-5-07, at `9a143ce`) showed
that this is not a per-grant budget: every attempt sends two Google requests, a token refresh
and the call, so while a project stays misconfigured the traffic of one grant is linear in its
number of stuck jobs (for example about 3,840 of each a day for a rep with 40 open visits, where
A-22 assumes about 720 refreshes a day per grant), with no bound and no signal but the log
line. The human accepted that cost at gate 2 of EKO-5-07 on 2026-12-09, with no code change; a
per-grant limit is not decided here.

**Restated controls ADR-0006-C19, C25, C36, C37 and new control ADR-0006-C39.**

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C19 (restated) | Against the test double: an update answered "not found" or "gone" is not retried, the event is read directly and the deletion counts under VIS-11, and a later create of that visit runs; an update answered with another refusal that is neither a rate limit nor a project-level answer ends, the visit stays Unsynchronised, and the next job of that visit runs. |
| ADR-0006-C25 (restated) | Against the test double: a deletion for an erasure, a cancellation, an archiving and a reassignment, each answered with a refusal that is neither a rate limit nor a project-level answer, is recorded as not carried out, shown to the calendar's owner and the manager with no customer value, taken up again at the next relink and after 24 hours, and no longer shown once the double accepts it. |
| ADR-0006-C36 (restated) | Event operations answered conflict, precondition failed, not found or gone, and a refusal that is neither a rate limit nor a project-level answer raise the four neutral outcomes; an event operation answered `403 accessNotConfigured` raises the outcome of an unavailable provider; a refresh and a revocation given the same answers raise what they raised at `3f9cead`; the signatures of `CalendarProvider` and its existing types equal those recorded from `3f9cead`. |
| ADR-0006-C37 (restated) | A deletion for a cancellation and for an archiving refused with an answer that is neither a rate limit nor a project-level answer is recorded as not carried out, queued again every 24 hours while the link works, and cleared once the double accepts it or answers absent; the visit stays flagged until then. |
| ADR-0006-C39 | Against the test double: a create, an update (answered so at its read and at its write) and a deletion answered `403 accessNotConfigured` are not ended, are retried after 30 seconds doubling to 15 minutes and then every 15 minutes, keep the visit flagged, keep the create's event identifier, and record no removal as not carried out; once the double answers success, the job's next retry step sends it with the same event identifier, exactly one event exists, the record is confirmed and the flag cleared, with no change to the visit; the log line names `accessNotConfigured` and holds no response body, error message or customer value; a `403` with `forbidden`, `forbiddenForNonOrganizer` or `insufficientPermissions` and a `400` still end the job (a deletion recorded as not carried out) and the visit's later jobs run; a rate limit is still retried as asked; a job so retried holds back no other visit's and no other owner's jobs; the adapter's set of project-level reasons is exactly `{accessNotConfigured}`; the string `accessNotConfigured` appears in no module under `backend/app/` outside the Google adapter's package. |

### 2026-12-10 — Visit jobs: a bound on the wait of a due job, and the claim order

**Status:** Accepted 2026-12-10 (gate 1 of EKO-5-08, Issue #354).

**What it changes.** From this date:

- **Bound B.** Under first-attempt inflow above the worker's throughput, a retry that has become
  due and a first attempt, the oldest of a burst included, are each sent no later than 1 minute
  after they became due. It holds while the inflow above throughput has lasted no longer than
  the worker can catch up within the minute (about 60·μ/(λ−μ) seconds for inflow λ and throughput
  μ). Beyond that no order meets it, and raising throughput is a separate decision.
- **Became due.** A visit job became due at the latest of its commit, its scheduled instant (a
  retry step, `Retry-After`, a removal re-queued for 24 hours), the link or restore at which its
  owner's suspended jobs were resumed, the end of the earlier job of its event record that held
  it, and, for a create taken as created, the instant it became the update. A job due later that
  a link makes due at once became due at that link. The job's due instant holds it, and no column
  is added. It is written at these moments:
  - **A link stored `linked` whose owner's previous link row was not `linked` with a token** (a
    first link, or a relink after lost access or of a link held unused) sets every visit job of
    the owner to the link instant, those due later included.
  - **A relink of a working link** (the previous link row `linked` with a token) sets only the
    owner's jobs due later than the link to the link instant. A job already due keeps its
    instant, as before this addendum.
  - **A restore of a lost link by the worker** sets only the owner's jobs due before the restore
    instant, those that fell due while the link was lost, to the restore instant. A retry
    scheduled after the restore keeps its own instant, and no other owner's job changes.
  - In each of these three cases, the jobs of an event record whose removal was not carried out
    keep their 24-hour instant.
  - **The end of a job** (written, deleted, done, ended, or recorded as not carried out) sets the
    next job of its event record, when that one is due earlier, to the instant of the end.
- **Claim order.** A claimable job that became due 30 seconds ago or more is taken first, the
  one that became due earliest first. The other claimable jobs keep the order decided on #329
  (D-14): first attempts before retries, the newest commit first, then retries, the earliest due
  first. A job is claimable exactly as before: due, its owner's link working, and no earlier job
  of its event record left. The *Retry* cadence, what is sent and which jobs exist are unchanged.
- **Which bound gives way (declared narrowing of *Change detection*).** The sentence "so the
  first attempt starts no later than 15 seconds after the commit" reads "so the first attempt
  starts no later than 15 seconds after the commit, while no claimable visit job that became due
  30 seconds or more earlier is waiting". ADR-0006-C7 and C33 are unchanged.

**New control ADR-0006-C40** (table below). This adds rules and narrows one accepted sentence,
so it is a declared deviation. Every other rule and control is unchanged.

**Corrections before acceptance into this text.** The *Became due* bullet is the draft's text as
corrected by the human's acceptance of assumptions A-05, A-07 and A-08 at gate 2 of EKO-5-08 on
2026-12-12 (Issue #354, the "Amended at gate 2" lines of criteria K-04 and K-05), and by the merged
code of PR #368. The draft had every resuming link set every suspended job of the owner to the
link instant, and named no restore. A restore moves only the jobs that fell due while the link was
lost (A-07). A relink counts as a first link unless the previous link row was `linked` with a
token, and a relink of a working link moves only later jobs (A-08). Every end of a job releases
the next job of its event record (A-05, which the draft already stated). The draft's "latest of"
did not cover a job due later that a link makes due at once, which the link rule of the addendum
of 2026-12-07 already did. ADR-0006-C40 carries the same correction. The other assumptions
accepted at gate 2 (A-01..A-04, A-06) fix how the tests produce their cases and change no rule
here.

**Why.** The EKO-5-02 re-verification found that a due retry, and the oldest first attempt of a
burst, wait without bound while new changes keep arriving (QA's Q-01, follow-up #354). The
Product Owner fixed the bound at 1 minute (C-1, 2026-12-10). No order can keep both that bound
and a 15-second first attempt for every change under sustained overload; the 15-second sentence
gives way only to jobs already 30 seconds overdue. The human chose Q-A1 A, Q-A2 A and Q-A3 A on
2026-12-10 (Issue #354). Approved by the human at gate 1 of EKO-5-08 on 2026-12-10; the text is
that of
[`EKO-5-08-visit-job-fairness-adr0006-addendum-draft-2026-12-10.md`](EKO-5-08-visit-job-fairness-adr0006-addendum-draft-2026-12-10.md),
as corrected above.

**New control ADR-0006-C40.**

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C40 | With the worker running against the test double slowed so that its measured throughput μ is about 2 jobs per second, and first attempts committed at 1.5μ or more for 60 seconds with at least a quarter of them unsent at the window's end: every retry that falls due in the window and every first attempt of the burst, the first committed included, reaches the double no later than 60 seconds after it became due; a retry due after the window is not sent before its due instant; at 0.75μ no more than 4 committed first attempts are unsent at the window's end; a visit committed after another owner's first link resumed 50 jobs committed 2 hours before that link is first attempted within 15 seconds of its commit; a visit's later job waiting longer than 60 seconds is not sent before its earlier job is confirmed or ended, and reaches the double within 60 seconds after that; a job of an owner without a working link is never sent, and reaches the double within 60 seconds of that owner's first link; a relink after lost access and a relink of a link held unused make every job of the owner due at the relink, a relink of a working link keeps the instants of jobs already due, and a first link keeps a removal not carried out at its 24-hour instant; a restore of a lost link makes the owner's jobs due before it due at the restore, while a retry due after the restore and another owner's overdue job keep their instants; the tests of ADR-0006-C9, C33 and C39 pass unchanged. |

### 2026-12-14 — Google changes back: polling, the environment key, all-day events, the page-open read, the interim answers lifted, and rules of polling still interim

**Status:** Accepted 2026-12-14 (gate 1 of EKO-5-03, Issue #377). Amended at gate 2 of EKO-5-03
on 2026-12-15 (below).

**What it changes.** From this date:

- **Only a Planned visit takes a Google change (declared narrowing of *Conflict rule*).** A
  Google time change, a deletion in Google and the write-back of a time the visit cannot hold
  apply only to a visit Planned when the change is applied: not cancelled, not Awaiting decision,
  and ending after the instant of the poll or job that applies it. The sentence "A deletion in
  Google always puts the visit into Awaiting decision (VIS-11), whatever the instants" reads "A
  deletion in Google puts a Planned visit into Awaiting decision (VIS-11), whatever the
  instants".
- **Awaiting decision is a stored state of the visit.** Revision `0017` (expand only) adds
  `visit.awaiting_decision`, `NOT NULL` with the constant default `false` (PD-C4). The state
  reported is Cancelled when the visit is cancelled, else Awaiting decision whatever the clock,
  else Held from the end instant on, else Planned: it never becomes Held, and Cancelled outranks
  it. A confirmed deletion moves the visit's event record to the existing state `deleted`, so it
  is neither compared nor read directly again. Every visit answer may carry `state`
  `awaiting_decision`; the SPA's typed client accepts exactly that value besides the three it
  knew and still fails closed on any other. An edit of an Awaiting-decision visit is accepted,
  keeps the state and sends nothing to Google; a cancel makes it Cancelled.
- **The environment key.** Every create and update also writes a second private extended
  property, `eko_env`, holding this environment's identifier alone, beside the marker, which keeps
  its key; matching keeps using the marker. Polling's list filters on that key and on the event's
  end, after the poll's own instant less one day, reads every page of that window and asks only
  for the read-back and paging fields; matching alone decides what is the application's event: a
  listed event is a visit's event only when its identifier is the one stored for a confirmed
  event record of the calendar's own owner and it carries that visit's marker in this
  environment. A confirmed event of a Planned visit outside the window is a confirmed event
  missing from the list (*Polling*) and is read directly; each such read ends in a deletion, a
  visit no longer Planned, or one write that brings the event into the window. A confirmed event
  written before this date is rewritten once by an update the worker queues, never by a
  migration.
- **The list window.** The lower bound is the poll's instant, taken from the worker's injected
  clock (the page-open read included), less 24 hours, never the adapter's or the wall clock. It
  is sent to Google as `timeMin`, RFC 3339 with an explicit offset, the same value on every page,
  and is exclusive: Google returns the events whose end is after it. An all-day event's end is
  read at midnight of its end date in the calendar's time zone (Europe/Warsaw for the calendar
  observed on 2026-12-15, below). There is no upper bound. The list asks for pages of 250 events
  and follows every `nextPageToken`, an empty page carrying one included, up to 200 pages; a
  longer list, or a list answered "not found" or refused, is a failed read.
- **All-day events.** `ProviderEvent` gains one field, appended last, telling an event whose
  start or end is a date without a time; the adapter sets it on a listed and on a directly read
  event and raises no outcome for it. Such an event, or one whose end is not after its start, is
  a Google change the visit cannot hold. `list_events` gains one required keyword-only parameter,
  appended last: the instant after which a listed event ends; a naive instant is refused.
- **Polling serves as the link check.** Each "linked" link holding a token is polled no later
  than 100 seconds after the later of its last successful poll and its last attempt in the
  worker process (a new link first at link time plus 100 seconds), and at once when its owner's
  page-open read is waiting. Polls of different links run side by side, apart from the visit
  jobs. Each poll starts with the refresh the check made and has the check's outcomes; a grant
  refused as invalid at the refresh, the list or a direct read is lost access, and every other
  failure changes no link and no visit. A poll is completed when the refresh, the list and every
  direct read it made were answered; a completed poll sets the instant the link was last used
  successfully to the instant the poll started. No refresh-only check runs.
- **What a poll applies.** For a Planned visit, a start or end in Google that differs from the
  record's last synchronised values, and is neither the application's own write (recognised by
  its `updated` instant) nor the times of an update of the application still in flight, is a
  Google time change. It is applied unless an update of the record committed at or after Google's
  `updated` instant is queued (the later change wins, a tie goes to the application). A start
  change sets Moved; an end-only change does not. The write goes ahead only while the event
  record still holds the values the poll or job compared; otherwise it writes nothing, and the
  outcome of the update in flight decides. A time the visit cannot hold is written back by one
  update job, conditional on the version it reads, queued only while no job of the record is
  left.
- **The page-open read.** A state-changing request of the caller's own session, needing `rep`
  (403 otherwise, nothing stored, no Google request), naming no subject, owner, visit or
  provider (422 on an unknown field), asks the worker to poll the caller's own calendar. At most
  one read starts per owner in any 30 seconds, decided in the database whatever the number of
  sessions. A request inside the 30 seconds, or for an owner with no working link, starts
  nothing and succeeds. The answer holds no customer value; the link-status read reports the
  instant of the owner's last completed read. The request is held in the job queue, never on
  the link row. As built:
  - the request is `POST /api/calendar-link/read` with an empty object as its body. In one
    transaction that locks the owner's link row (and writes nothing to it), an owner whose link
    is "linked" with a token and who made no request in the last 30 seconds gets a
    `read_calendar` job naming the link by record identifier;
  - the answer is `{"started": true, "requested_at": <this request's instant>}` for a new
    request, `{"started": false, "requested_at": <the standing request's instant>}` within 30
    seconds of an earlier request of the same owner from any session, and `{"started": false}`,
    with no `requested_at`, without a working link;
  - the worker carries a waiting request out with the link's next poll, whatever that poll's
    outcome; a failed poll consumes it. The job row stays, no longer due, until 30 seconds after
    its request, as the instant of the owner's last request; the row of a link deleted meanwhile
    is left in place, at most one per removed link;
  - the status read `GET /api/calendar-link` carries `last_read_at`, the instant the link was
    last used successfully, absent (not null) until the first completed poll since the link was
    made. The read asked for is done once `last_read_at` is at or after `requested_at`. The SPA
    sends the request only when its link status for this arrival is `linked`, reads the status
    again every 2 seconds at most 15 times, reads its visits again once `last_read_at` reaches
    `requested_at`, waits for nothing on `{"started": false}` without `requested_at`, and treats
    `{"started": true}` without it as a client failure.
- **Interim answers of 2026-12-07 lifted for a Planned visit:** a Google time change at an
  update's read, a cancelled or absent event at that read and an update answered gone (read
  directly; a read answered deleted or absent under a working link gives Awaiting decision), a
  refused version (back to the read, at most three reads in one attempt, then the *Retry*
  cadence), and "already exists" for a cancelled event (Awaiting decision). A job that finds the
  deletion clears the visit's Unsynchronised flag. **Kept as the reading of *No second event*:**
  "already exists" for a live event not carrying this visit's marker ends the job, nothing
  written, the visit flagged. **Kept for a visit not Planned when its update job runs:** a Google
  change or deletion that job finds ends it with nothing written.
- **Interim, until EKO-5-05 / EKO-5-06 decide otherwise at their gate 1 (declared deviation
  from *Ownership*):** another owner's recorded event found by a poll counts nowhere, is never
  changed or deleted through that link, holds no link and raises no notice.
- **Interim, until the restore and orphan task decides otherwise at its gate 1 (declared
  deviation from *Events a restored database does not know*):** an orphan is neither imported,
  changed nor deleted at any poll and raises no notice.
- **The transfer mark** (addendum of 2026-12-03, as read by the addendum of 2026-12-07) is
  "read by no operation but a visit job's stop, a poll's exclusion of the visit and the
  condition of the two by-visit writes of the ADR-0003 addendum of 2026-12-14, until EKO-5-06".
  A visit marked, or owned by another subject than its event record names, takes no Google
  change: judged at the poll's or the update job's read, and again by the write under the
  visit's row lock.

**Amended at gate 2 of EKO-5-03 (2026-12-15).** The human decided these after verification
(Security Auditor finding S-01, Reviewer finding R-03): the owner and the transfer mark judged
again under the visit's row lock, and the list bounded below by the event's end. They narrow what
is read and restate no further accepted text. The human also accepted at gate 2 the developers'
assumptions recorded under the criteria of Issue #377; where they fix behaviour, the text above
follows them (*Corrections before acceptance into this text*).

**Restated controls ADR-0006-C31, C34, C36; new controls ADR-0006-C41..C43** (table below).
This narrows one accepted sentence, declares two interim deviations and restates three
controls, so it is a declared deviation. Every other rule and control is unchanged.

**Numbering.** This addendum is appended after the addendum of 2026-12-10 on visit-job fairness
(ADR-0006-C40). It keeps the numbers ADR-0006-C41..C43 that the draft, the EKO-5-03 code and its
tests use.

**Corrections before acceptance into this text.** The draft's addendum text, as amended on
2026-12-14, is corrected here to follow the merged code of PR #386 and the assumptions the human
accepted at gate 2 on 2026-12-15 (Issue #377, the "Amended at gate 2" lines; the developers'
assumption numbers below are those lines', not this decision's *Assumptions about Google*):

- the stored state, its order and the enum value (draft sections 1 and 10) are stated here, not
  only in the draft;
- the environment key is named (`eko_env`); the list's page size, page limit and the answer to a
  refused list are stated; `timeMin` is exclusive, and an all-day end counts at midnight of its
  end date in the calendar's zone, as the backend's assumption A-18 assumed and the record of
  2026-12-15 observed;
- the cadence is 100 seconds, held per worker process, a new link first polled at link time plus
  100 seconds (A-04); a completed poll is one whose refresh, list and direct reads were all
  answered (A-07); a refused grant at the list or a direct read is lost access, as at the
  refresh (A-11); the instant last used successfully is the start of the completed poll;
- the draft said that matching alone decides; it is stated how: a listed event under the stored
  identifier that carries another environment's marker is left alone (A-06);
- a Google change applies only while the record still holds the compared values, and a poll that
  loses to an update in flight writes nothing (A-16); a job that met such a write retries on the
  existing cadence (A-09); Moved is set by a start change only;
- the write-back of a time the visit cannot hold, and the once-only rewrite, are not queued while
  another job of the record is left (A-12); the rewrite is held once per worker process in memory
  and repeats, idempotently, after a restart (A-13); no rewrite follows a change applied whose
  end is at or before the poll's instant (A-17);
- a refused version is read again at most three times in one attempt (A-08); a job that finds a
  deletion clears the flag (A-10);
- the page-open read's route, answer shape with `requested_at` (A-02 with A-15), the link-row lock
  that serialises one owner's requests, the consumption of a request by a failed poll (A-05), the
  rows of deleted links (A-14), `last_read_at` absent until the first completed read (A-03), and
  the SPA's side (frontend assumptions A-01..A-04, A-06, A-07, and A-03 with the Reviewer's R-02).

ADR-0006-C42 carries the answer shape. Every other control row is the draft's, as amended on
2026-12-14.

**Residual risks accepted at gate 2.**

- A record outside the list window whose queued job ends with nothing written is read directly
  at each poll, about one read every 2 minutes and no write, until the worker restarts, because
  its rewrite is held once per process.
- ADR-0003-C35 does not see a write to the transfer table statically; ADR-0006-C43 holds at
  runtime that the two by-visit writes leave the transfer mark byte-equal.
- The calendar's time zone cannot be read under `calendar.events.owned` (below), so the reading of
  an all-day end at Warsaw midnight rests on the one account observed. For a calendar in another
  zone, the window's edge for an all-day event moves by that zone's offset; such an event is then
  listed, or read directly once, and in both cases is a time the visit cannot hold.

**Why.** EKO-5-03 builds polling and Awaiting decision. Today's marker cannot be filtered per
environment, the adapter reads an all-day event as a timed one, and C-2 A limits Google changes
to Planned visits. The human chose C-1..C-5 A on Issue #377. Approved by the human at gate 1 of
EKO-5-03 on 2026-12-14; the amendments of 2026-12-14 and the assumptions were approved at gate 2
on 2026-12-15. The text is that of
[`EKO-5-03-google-changes-back-adr0006-adr0003-addendum-draft-2026-12-14.md`](EKO-5-03-google-changes-back-adr0006-adr0003-addendum-draft-2026-12-14.md),
as corrected above.

**Assumptions about Google checked by the real-account record of 2026-12-15.** The human's run
against one synthetic consumer Gmail primary calendar with the scope `calendar.events.owned` is
recorded in
[`docs/evidence/EKO-5-03/real-account-2026-12-15.md`](../../evidence/EKO-5-03/real-account-2026-12-15.md).
It shows, for that account only, and nothing about production:

| # | Status after the record | What the record shows |
|---|---|---|
| A-9 | holds for this account, the filter on one environment included | `events.list` with `privateExtendedProperty=eko_env=eko-dev` returned only the application's events; hand-made events visible to an unfiltered list under the same scope (a timed twin and two all-day events) were not returned; `eko_env=eko-other` returned none. Whether Google's "duplicate" copies the property was not tried |
| A-13 | partly holds | a deletion in Google put the visit into Awaiting decision three seconds after a page-open read, so the direct read answered deleted or absent; an event moved to another calendar and an update of a deleted event were not tried |
| the list window (amendment R-03; no numbered assumption) | holds for this account | `timeMin` with a six-digit fractional second and an offset was accepted, as an exclusive lower bound on the event's end: an all-day event dated 14 December (end date 15 December) was excluded at `2026-12-15T00:00:00+01:00` and at `2026-12-14T23:59:59Z`, and included at `2026-12-14T23:59:59+01:00`, so its end is read at Europe/Warsaw midnight |
| paging (no numbered assumption) | holds for this account | with `maxResults=1` Google returned empty pages carrying `nextPageToken`; the application follows every token |
| change detection (A-12, VIS-6) | consistent with the record, not isolated | a time change made in Google reached the visit, Moved set, at the poll that followed a page-open read one second earlier; the hand-made twin's `etag` stayed unchanged |
| the calendar's time zone | cannot be read | `users/me/settings/timezone` answered `403` under this scope, as *OAuth flow and scope* expects of a scope reaching no calendar settings |

No assumption was found false, so this record changes no rule.

**Restated controls ADR-0006-C31, C34, C36 and new controls ADR-0006-C41..C43.**

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C31 (restated) | With the clock fixed, against the test double: each "linked" link gets a refresh and a filtered list of its calendar at least once in every 2 minutes; a refresh answered as an invalid grant makes the link "access lost", sets the instant it was lost and deletes the token; a server error, a rate limit and an unreachable double, at the refresh, the list or a direct read, change no link and no visit; "unlinked", "access lost", "held unused" and never-linked owners get no request; no status read sends a request to the double; a successful poll sets the instant the link was last used successfully. |
| ADR-0006-C34 (restated) | Against the test double: an "already exists" answer for a live event carrying a foreign or no marker gives zero writes, the job ended, the visit flagged, every other visit column and the visit's notes and actions byte-equal, and no Awaiting decision; the same for a visit Held or Cancelled when its update job meets a Google time change or a deletion; a delete answered absent after a sent and unanswered create reads again at the next retry step and deletes an event that appears. |
| ADR-0006-C36 (restated) | Event operations answered conflict, precondition failed, not found or gone, and a refusal that is neither a rate limit nor a project-level answer raise the four neutral outcomes; an event operation answered `403 accessNotConfigured` raises the outcome of an unavailable provider; a refresh and a revocation given the same answers raise what they raised at `3f9cead`; the signatures of `CalendarProvider` and its existing types equal those recorded from `3f9cead`, except that `ProviderEvent` ends with exactly one added field telling an all-day event and `list_events` ends with exactly one added parameter, required (no default) and keyword-only, the instant after which a listed event ends; an all-day event listed or read raises no outcome and is returned with that field set. |
| ADR-0006-C41 | Against the test double, with the clock fixed: every list request, on every page, names the environment-key filter with this environment's identifier, the lower bound on the event's end equal to the fixed instant less one day, and a field selection without `summary`, `location`, `description`, attendees, creator or organiser, and every page of the window is read; every create and update body holds the environment key; with the double returning events the filter excludes (unmarked, another environment's, a twin, another owner's), none is applied, changed or deleted; a confirmed event written without the key is rewritten once and then found by the list; over three consecutive polls, an event of a Planned visit moved in the double to end two days before the instant is read directly exactly once, its change applied and no update sent for it, an event of a Planned visit inside the window is never read directly, and an event of a Held visit that ended three days before reaches no request. |
| ADR-0006-C42 | Against the running backend and worker: the page-open request answers 403 to an account without `rep` and to an administrator-only account, with no request at the double and nothing stored; 422 to a body naming any field; from two sessions of one owner, two requests within 30 seconds, and two at the same instant, start one read, and a request at 30 seconds starts a second; rep B's request reads only with B's grant; an owner with no working link gets success and no request at the double; the answer is `started` with, while a request stands, `requested_at` (the standing request's instant inside the 30 seconds), and holds no customer value and no event identifier. |
| ADR-0006-C43 | Against the test double: a Held, a Cancelled and an Awaiting-decision visit changed in the double by a new time, an all-day value and a deletion are byte-equal afterwards and nothing reaches the double for them; the same visit with its end one second after "now" takes the change; an Awaiting-decision visit whose end has passed reports Awaiting decision, not Held; after `alembic upgrade head` `visit.awaiting_decision` is `NOT NULL` with the constant default `false`; a Planned visit reassigned to another owner after the poll's (and, separately, the update job's) read and before its write, and a Planned visit carrying a transfer mark while its owner equals its record's owner again (A to B to A), each given a Google time change and a deletion, are byte-equal afterwards together with their event record and transfer mark, and nothing reaches the double for them. |

### 2026-12-15 — The owner's decision on a visit deleted in Google: reschedule creates a new event record, cancel sends nothing

**Status:** Accepted 2026-12-15 (gate 1 of EKO-5-04, Issue #378). Amended at gate 2 of EKO-5-04
on 2026-12-15 and 2026-12-16 (below).

**What it adds.** From this date:

- **The way out of Awaiting decision** is the owner's decision (ADR-0003 addendum of 2026-12-15):
  reschedule or cancel for good, each accepted only while the visit is Awaiting decision and not
  cancelled, judged on the visit row in the transaction that writes it. The interim "rescheduling
  after a deletion (EKO-5-04)" of the addendum of 2026-12-14 is lifted.
- **Reschedule.** The decision writes the new times, sets Moved and clears Awaiting decision.
  In the same transaction, after the visit row, it writes a new event record of the visit
  (`pending`, the visit's owner, a new event identifier chosen as for every create) and its
  create job. The `deleted` record is kept unchanged and gets no job. No schema change. New times
  in the past are accepted, as the VIS-10 reschedule's are (G-5 A); the visit's stored times are
  not judged against the clock.
- **Cancel for good.** The decision makes the visit Cancelled and queues what a cancel queues;
  the `deleted` record is not removable, so nothing is sent for the deleted event.
- **Order of a visit's jobs (a reading, not a deviation).** "Jobs of one visit run one at a time,
  in the order they were queued" holds per event record. A job of a `deleted` record sends
  nothing when it runs, so a visit's new record never has a request beside one for the same
  event.
- The transfer-mark stop (addendum of 2026-12-07) applies to the new record's jobs.

**As built** (merged code of PR #390):

- The decisions are `VisitStore.decide_reschedule` and `VisitStore.decide_cancel` in
  `backend/app/data/visits.py`. The reschedule writes the new record with
  `calendar_events.record_create` under the identifier `new_event_id` chooses, and never queues
  an update; the cancel calls `calendar_events.queue_jobs` with the deletion kind, whose removable
  states exclude `deleted`.
- In `backend/app/services/calendar_sync.py` an update job on a `deleted` record ends unsent and
  a deletion job on a `deleted` record ends done; these are the guards the reading of the job
  order rests on.
- An owner with no working link at the decision gets the decision accepted and the visit flagged
  Unsynchronised, and nothing reaches Google; when the suspended create runs belongs to EKO-5-05.

**Amended at gate 2 of EKO-5-04 (2026-12-15, 2026-12-16).** The human decided these after
verification (Reviewer finding R-01, Invariant Guardian finding G-01, Issue #378 C-16..C-18):

- **The reschedule decision is serialised with an archive or a reassignment of the customer.**
  Before its writing statement it locks the visit's customer row `FOR SHARE` (ADR-0003 addendum
  of 2026-12-15, *Amended at gate 2*). Without the lock, an ended visit of a customer archived or
  reassigned away during the decision could become Planned and its create reach Google.
- **The cancel decision takes no customer lock** (backend assumption A-03, accepted): a cancel
  racing a reassignment of the customer may land for the previous owner; nothing is sent to
  Google, because the `deleted` record is not removable.
- G-01 asked for a test of the clause "a job left on the `deleted` record runs and sends nothing"
  with two records; the task added it. Neither changes this text.

They restate no accepted text.

**New control ADR-0006-C44** (table below). This adds rules and restates none, so it is not a
deviation. ADR-0006-C16's reschedule clause is carried by this task's tests; its reassignment
and relink clauses stay with EKO-5-05 / EKO-5-06.

**Numbering.** This addendum is appended after the addendum of 2026-12-14 (ADR-0006-C41..C43).
It keeps the number ADR-0006-C44 that the draft, the EKO-5-04 code and its tests use.

**Corrections before acceptance into this text.** The draft's addendum text is followed, with:
G-5 A (new times in the past accepted) stated, as the draft required before acceptance; the
"As built" paragraph naming the merged functions and the no-link case (the K-02 edge of
Issue #378); and the gate-2 amendment above. The control row is the draft's.

**Residual risks accepted at gate 2.**

- No worker-side check refuses a create for a visit whose customer is archived or reassigned away;
  the protection is the reschedule decision's customer lock only (follow-up
  [#393](https://github.com/TanerCRB/Eko_CRM/issues/393)).
- The reverse race order (the decision takes the lock first, an archive or a reassignment commits
  after) rests on reasoning and the serial tests, not on a race test.
- Nothing of this addendum has run against real Google: Google's `409 duplicate` for a reused
  identifier (A-8) was not reached, because the database's unique event identifier refuses the
  reuse before any request.

**Why.** VIS-11 needs a way out of Awaiting decision; a deleted identifier cannot be used again
(A-8). The human chose Q-A1..Q-A6 A on Issue #378 (C-10..C-15). Approved by the human at gate 1
of EKO-5-04 on 2026-12-15; the amendment and the assumptions were approved at gate 2 on
2026-12-15 and 2026-12-16. The text is that of
[`EKO-5-04-deletion-decision-adr0006-adr0003-addendum-draft-2026-12-15.md`](EKO-5-04-deletion-decision-adr0006-adr0003-addendum-draft-2026-12-15.md),
as corrected above.

**New control ADR-0006-C44.**

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C44 | Against the test double, with the worker running: a visit put into Awaiting decision by a deletion in the double and rescheduled by its owner's decision — also with times equal to the deleted event's, and after its original end — gets, once the worker drains, exactly one create under an identifier the double never held for that visit, with the marker and the environment key, and no request naming the old identifier; the old record is still `deleted` and the new one is confirmed; the next poll leaves the visit out of Awaiting decision; a cancel decision on such a visit gives zero requests for it; two decisions sent at once on one visit give one success and at most one create; a decision on a Planned, a Held, a Cancelled and an already decided visit is refused with the visit row, its event records and the job queue byte-equal and nothing at the double; a job left on the `deleted` record runs and sends nothing; a visit carrying a transfer mark gets its decision's create stopped and is flagged; after `alembic upgrade head` the schema equals that of the release before. |

### 2026-12-16 — Lost access and the relink of the same account: the relink comparison as a job, its outcomes, the replay, and the interim answers that stay

**Status:** Accepted 2026-12-16 (gate 1 of EKO-5-05, Issue #379). Amended at gate 2 of EKO-5-05
on 2026-12-16 (below).

**What it changes.** From this date:

- **The relink comparison is built (the interim relink hold of the addendum of 2026-12-07 is
  lifted for the branches below).** A link completed by an owner with a confirmed event record
  is stored "held unused" and, in the same transaction, gets one `compare_link` job naming it by
  record identifier, due at once. The job holds no token, provider message or customer value. A
  relink replaces it, an unlink deletes it, and a link has at most one. The completion makes no
  list or event request. Revision `0018` (expand only) widens the job-kind CHECK to admit
  `compare_link`. No column and no link state is added; *Token storage* is unchanged. The job's
  instants are PD-S3, as a `read_calendar` job's are.
- **What is compared.** Every event record of the owner whose create Google confirmed and that
  still holds an event there (`confirmed`, `removal_not_carried_out`), whatever the visit's
  state, past included. A pending record is neither compared nor read directly. A listed event is
  found only under the record's stored identifier, carrying that visit's marker in this
  environment. Another owner's recorded event is never found, changed or deleted, holds no link
  and raises no notice. The list is that of polling (the environment key, the read-back fields,
  every page up to 200), with a lower bound on the event's end fixed before any event the
  application can have written. A failed list, a list answered "not found" and a list failing
  after its first page are failures, never "none found".
- **Every record found, or some found: the link is used.** The worker first does a poll's work on
  the comparison's own list for the owner's Planned visits (a Google time change applied under
  *Conflict rule*; each unlisted record of a Planned visit read directly once; only "deleted or
  absent" under the grant gives Awaiting decision; a failed direct read changes nothing). Then,
  in one transaction conditional on the link still holding the token the comparison used and the
  state "held unused", the link is stored `linked` and the owner's visit jobs are made due at
  that instant, as the addendum of 2026-12-10 says for a link whose previous row was not
  `linked` with a token. "The link instant" there, and "at the relink" in ADR-0006-C40, read for
  such a link as the instant of this transaction. No job of the owner is claimable before it.
- **None found while the owner has some: the link stays "held unused"** (declared deviation from
  *Relinking a different Google account*, kept until EKO-5-09 decides otherwise at its gate 1).
  The job is deleted, and no further request is made until the owner relinks or unlinks, except
  as the start-up queueing below allows. No visit state changes, no prompt is raised, the jobs
  stay suspended, and nothing is deleted or sent. An owner every one of whose records is absent
  from the relinked calendar is held so, also when it is the same account. This includes the case
  where the rep deleted every event during the loss, and the case where every record was written
  before the environment key existed and was never rewritten.
- **Failure.** A failed refresh or list leaves the link "held unused" with its job, which is
  retried after 30 seconds, doubling to 15 minutes, then every 15 minutes, and waits at least as
  long as a rate-limit answer asks. After a list that found some records, a failed direct read
  leaves that event for the next poll, and the link is used. A grant refused as invalid at the
  refresh, the list or a direct read is lost access: the link becomes "access lost", its token
  and its job are deleted, and nothing else changes. A relink or an unlink before the outcome is
  written discards that outcome.
- **Removals not carried out:** at the outcome "used", each of the owner's removals recorded as
  not carried out is made due at that instant. The 2026-12-10 sentence "In each of these three
  cases, the jobs of an event record whose removal was not carried out keep their 24-hour
  instant" reads "… keep their 24-hour instant, except at the outcome of a relink comparison that
  uses the link, which makes them due at once". The link-time take-up part of the interim of
  2026-12-07 is lifted. Its notice part stays until the P2 Google Calendar screen task.
- **Answered forward items.** The suspended create of a reschedule decided during the loss
  (addendum of 2026-12-15) runs with the owner's other resumed jobs, in queue order, once the
  comparison uses the link.
- **Interim answers that stay.** The *Ownership* hold, at a link or relink and at polls, stays
  as the addenda of 2026-12-07 and 2026-12-14 answer it. Their "until EKO-5-05 / EKO-5-06" reads
  "until EKO-5-06". The owner's choice of three when none is found, the earlier calendar relinked
  again, and a confirmed new account (the rest of ADR-0006-C12, C16's relink clause and C21) stay
  with EKO-5-09. The interim relink hold of the addendum of 2026-12-07 therefore reads: "a link
  whose relink comparison found none of its owner's confirmed records stays "held unused" …,
  until EKO-5-09".
- The status read and the completion answer keep their four values; a link whose comparison is
  pending reads `held`.
- **Assumption A-25** is added to *Assumptions about Google* (below).

**Ends of earlier interim clauses, as moved by this addendum** (each earlier text stays as
written; this list says how it reads from this date):

| Earlier text | Its end as written | Reads from this date |
|---|---|---|
| Addendum of 2026-12-07, the relink hold (*Relinking a different Google account*) | until EKO-5-05 / EKO-5-06 | lifted where the comparison finds some or all records; "none found" held until EKO-5-09 |
| Addendum of 2026-12-07, the relink hold (*Ownership* part) | until EKO-5-05 / EKO-5-06 | until EKO-5-06 |
| Addendum of 2026-12-07, removals not carried out, link-time take-up | until the relink hold is lifted (EKO-5-05 / EKO-5-06) | lifted (*Removals not carried out* above); the notice part unchanged |
| Addendum of 2026-12-14, another owner's recorded event at a poll | until EKO-5-05 / EKO-5-06 decide otherwise at their gate 1 | until EKO-5-06 decides otherwise at its gate 1 |
| Addendum of 2026-12-15, when the suspended create of a decision runs | belongs to EKO-5-05 | answered above (*Answered forward items*) |
| Addendum of 2026-12-15, ADR-0006-C16's relink and reassignment clauses | stay with EKO-5-05 / EKO-5-06 | the relink clause with EKO-5-09, the reassignment clause with EKO-5-06 |

**Amended at gate 2 of EKO-5-05 (2026-12-16).** The human decided these after verification
(the Undecidable item raised by QA, the Invariant Guardian and the Reviewer as U-01, and Reviewer
finding R-01 at `561ef26`; Issue #379 C-14..C-16, with K-01 and K-05 amended):

- **A relink of a working link by an owner with a confirmed event record (C-14).** Such a link
  is stored "held unused" with its comparison job like any other relink of that owner; its
  outcome "used" makes every job of the owner due at that instant, those already due included,
  as for a link whose previous row was not `linked` with a token. The rule of the addendum of
  2026-12-10 that a relink of a working link moves only later jobs holds for an owner with no
  confirmed event record.
- **Links held without a comparison job (C-15, read through C-16).** At each worker start,
  before its first pass, the worker's comparison loop queues one comparison job, due at once, for
  every link held unused with a token and no such job (links held before revision 0018, or after
  a downgrade and upgrade), at most one per link; a link left held by "none found" therefore gets
  one more marker-filtered list, and nothing else, per worker start, and no further request
  between starts until its owner relinks or unlinks.

They narrow the reading of the text above and restate ADR-0006-C35 and C45 (the table below
carries them).

**Restated controls ADR-0006-C31 and C35; new controls ADR-0006-C45 and C46** (table below).
This lifts parts of two declared interim deviations and keeps their remainder under new end
tasks. It restates two controls and one sentence of the addendum of 2026-12-10, so it is a
declared deviation. Every other rule and control is unchanged.

**Numbering.** This addendum is appended after the addendum of 2026-12-15 (ADR-0006-C44). No
other addendum or draft took ADR-0006-C45, C46 or A-25, so it keeps the numbers that the draft,
the EKO-5-05 code and its tests use.

**Corrections before acceptance into this text.** The draft's addendum text is followed, with:
the acceptance date filled in; Q-A6 A applied (the conditional markers on the removals bullet and
in ADR-0006-C46 dropped); the "none found" bullet pointing to the start-up queueing; the list of
moved interim ends; and the gate-2 amendment above, carried into ADR-0006-C35 and C45. No
developer assumption is folded into this text: those listed in PR #398 for the human (backend
A-01..A-08, frontend A-01) carry no recorded decision at the merge, so the lease, the fixed
floor's value, the loop's wake interval and the instants the code chose are the code's, not this
decision's.

**Residual risks known at the merge.**

- A-25 is unproven: no real-account run of a same-account relink was recorded for EKO-5-05, so
  every outcome above is shown against the test double's account model only.
- The at-most-one-job guarantee of the start-up queueing against a relink committing inside its
  locking statement rests on PostgreSQL's READ COMMITTED semantics; the recheck that guards it
  survives its own removal, because the other filter covers every scenario a test can drive.
  Several workers starting at once are not tested.
- A worker that restarts often lists each link held by "none found" once per restart.

**Why.** In testing mode the interim hold stops an owner's mirroring at their first relink after
a confirmed event, that is every 7 days. VIS-8 and PRH-3 need the pending changes to synchronise
after a relink of the same account, with no hidden deletion prompt. The Product Owner chose C-1 A
and C-2 A on 2026-12-16 (Issue #379). Approved by the human at gate 1 of EKO-5-05 on 2026-12-16
(C-3..C-13); the amendment was decided at gate 2 on 2026-12-16 (C-14..C-16). The text is that of
[`EKO-5-05-relink-comparison-adr0006-addendum-draft-2026-12-16.md`](EKO-5-05-relink-comparison-adr0006-addendum-draft-2026-12-16.md),
as corrected above.

**Assumption A-25**, added to *Assumptions about Google* (unproven):

| # | Assumption | Rests on | Rule that depends on it |
|---|---|---|---|
| A-25 | A new consent of the same Google account to the same OAuth client (a relink after expiry, revocation or unlink) reaches the same primary calendar, and the events the application inserted under an earlier grant are listed and read under the new grant with the same identifiers and private extended properties | Google's OAuth 2.0 and Calendar API documentation (a grant authorises the client for the user's data, not for a copy); the EKO-5-01 record shows only that a relink issues a new refresh token | *Relinking a different Google account* as built by this addendum: a relink of the same account is used only if it holds |

**Restated controls ADR-0006-C31 and C35; new controls ADR-0006-C45 and C46.**

| Control | Acceptance criterion |
|---|---|
| ADR-0006-C31 (restated) | With the clock fixed, against the test double: each "linked" link gets a refresh and a filtered list of its calendar at least once in every 2 minutes; a refresh answered as an invalid grant makes the link "access lost", sets the instant it was lost and deletes the token; a server error, a rate limit and an unreachable double, at the refresh, the list or a direct read, change no link and no visit; "unlinked", "access lost" and never-linked owners get no request, and a "held unused" link gets none but its relink comparison's (ADR-0006-C35 as restated); no status read sends a request to the double; a successful poll sets the instant the link was last used successfully. |
| ADR-0006-C35 (restated) | A link completed by an owner with no confirmed event record runs that owner's suspended jobs in queue order with the latest data; one completed by an owner with a confirmed event record is stored `held_unused` with exactly one `compare_link` job naming it, reads `held` on the status read, is not polled, and sends no write and no request but its comparison's refresh, list and direct reads until the comparison stores it `linked`; one whose comparison found none of its owner's confirmed records stays `held_unused`, has no job and gets no further request until the next worker start; at each worker start, before the first pass, every `held_unused` link with a token and no `compare_link` job gets exactly one, so a link held by "none found" gets one list and nothing else per worker start, and a relink or an unlink around that queueing leaves at most one job; the completion sends no list or event request; the link-state CHECK admits exactly `linked`, `access_lost`, `unlinked` and `held_unused`, and after `alembic upgrade head` the job-kind CHECK admits `compare_link` besides the kinds it admitted at revision `0017`, and no column is added to the link or job table. |
| ADR-0006-C45 | Against the test double, with the worker running and a relink reaching the same account's calendar under a new grant: an owner whose confirmed events, past ones included and spread over more than one list page, are all listed gets `held` from the completion, no write before the comparison's list, a list whose lower bound on the event's end is the fixed floor, and then `linked` on the status read; with some listed and others not, each unlisted record of a Planned visit is read directly exactly once, one deleted in the double gives its visit Awaiting decision and one live changes nothing, and an unlisted record of a visit not Planned gets no request; a pending record is neither compared nor read directly; a relink to an account holding none of the owner's confirmed records (an empty calendar, only twins, only another environment's events, only another owner's events) stays `held_unused` after exactly one list, with no direct read, no write, no visit change and no Awaiting decision over several poll intervals; another owner's recorded event in the relinked calendar neither counts as found nor holds the link, and it, that owner's link row and jobs are byte-equal afterwards; a list answered with a server error, hanging, failing after its first page or answered "not found" leaves the link `held_unused` with every visit byte-equal, and the job is retried at 30 seconds doubling to 15 minutes and completes when the double answers; a direct read that fails after a list that found some leaves that visit unchanged and the link `linked`; a grant refused at the comparison makes the link `access_lost` with its token and job deleted; a relink and an unlink committed during the comparison each discard its outcome; a relink of a still-working link by an owner with a confirmed event record is held until its comparison, and its outcome "used" makes every job of the owner due at the outcome's instant, those already due included; the job row holds no token, provider message or customer value; no log line of the comparison holds a customer value, an event identifier or a token. |
| ADR-0006-C46 | Against the test double, with the clock fixed, for a loss by a refused refresh and, separately, by an unlink, followed by a same-account relink that the comparison uses: while access is lost no request for the owner reaches the double and every visit, note, action and customer row is byte-equal; after the relink the owner's suspended jobs reach the double in queue order with the visits' latest data, the first of them after the comparison's list; a Google time change made during the loss later than the application's change wins and no write carries the application's times, an earlier one loses, and a tie goes to the application; a create suspended or never answered during the loss is created exactly once, is never read directly and gives no Awaiting decision, a reschedule decided during the loss included; a cancellation and an archiving made during the loss delete their events; every visit has at most one live marked event; each removal recorded as not carried out for the owner is attempted at the outcome, not after 24 hours; every event of the earlier link not touched by a replayed job is byte-equal; another owner's link rows (linked, lost and held), jobs, due instants and calendar are unchanged; the tests of ADR-0006-C9, C24 (first link) and C40 pass unchanged. |
