# EKO-5-01 G-3: the real-Google consent run (2026-12-06)

The run followed the procedure in [README](README.md#g-3-the-real-google-consent-run-recorded).

**When and where.** The human carried out the browser steps on 2026-12-06, between about 20:05Z
and 20:40Z, on one local Windows host. The coordinator read the database and the logs.

**Which code.** The composition was built from commit `f4f92009bcc77e4a4a8f772145a7739a90f2b85b`
(Compose project `eko-crm-00dfed0fe7cb`). Its code equals the verified commit
`49ec25b861609dd5d07089b62f409e4a8d7efbdc`. This record was written at
`12edf4a5ab41b0dad8c535ab90d5acb59bb750c8`.

**What it used.**
- The human's Google Cloud project in **testing** mode, with its Web OAuth client. The redirect URI
  is `https://localhost:8443/google-link/callback`. The OAuth app is called "Eko CRM (dev)".
- `<test account>`: a consumer (private) Gmail account that is a test user of that project. Its
  primary calendar holds no real appointments.
- `<synthetic rep>`: the Keycloak account `eko501-rep`, which holds the client role `rep` of
  `eko-backend` (README step 5a).

**What this record leaves out.** It holds no e-mail address, account name, token, authorization
code, `state`, client id or client secret. No event was read, created, changed or deleted.

`link_row` is the README's query:
`SELECT state, granted_scope, token IS NOT NULL, linked_at, last_used_at, lost_at FROM calendar_link`.
It runs as the PostgreSQL superuser and selects no subject and no token value.

## Result

| Step | What it shows | Result |
|---|---|---|
| G3-1 | Consent grants exactly `calendar.events.owned` | **Yes.** This settles ADR-0006 *Scope* / A-4 (below). |
| G3-2 | Relink issues a new refresh token | **Yes** |
| G3-3 | Unlink revokes the grant at Google | **Yes** |
| G3-4 | A revoked grant reaches the "reconnect" notice | **Yes.** The loss was detected within 2 minutes. |

## G3-1: consent grants exactly `calendar.events.owned` (around 20:07Z)

The human signed in at `https://localhost:8443/` as `<synthetic rep>` and started the link from
the Google Calendar screen. On Google's consent screen, signed in as `<test account>`, Google
showed the following. The account line is omitted.

> Jeśli zezwolisz na taki dostęp, aplikacja Eko CRM (dev) będzie miała takie uprawnienia:
> Wyświetlanie, tworzenie, zmienianie i usuwanie wydarzeń w kalendarzach Google, które są Twoją
> własnością.

English translation: "If you allow this access, the app Eko CRM (dev) will have these
permissions: View, create, change and delete events in Google calendars that you own."

Google also showed its standard notice for an app in testing, and its trust and privacy-policy
notice. The app has no policy links. The screen listed **only that one permission**: no profile,
no e-mail and no other calendar scope.

After approval:

| Observation | Result |
|---|---|
| `POST /api/calendar-link/start`, `POST /api/calendar-link/complete` | 200, 200 |
| `link_row` | `linked\|https://www.googleapis.com/auth/calendar.events.owned\|t\|2026-12-06 20:07:35.843788+00\|\|` |
| `calendar_link_transaction` rows | 0. The transaction was consumed. |
| Stored token | ciphertext only, 155 octets. The value was not read. |
| `backend` log lines for the run | request routes and status codes only |

**ADR-0006 *Scope* / A-4 is settled for a private Gmail primary calendar.**
- Google offers `https://www.googleapis.com/auth/calendar.events.owned`.
- The consent screen listed only that permission.
- Google granted exactly that scope; the stored `granted_scope` equals it.

The stop condition of ADR-0006 *Scope* therefore does not fire, and no ADR-0006 addendum is needed
for the scope.

## G3-2: relink issues a new refresh token (around 20:18Z)

1. The README's `digest_step before` printed `stored`. That is a SHA-256 digest of the decrypted
   refresh token, computed and kept inside the `backend` container and never printed.
2. The human relinked from the Google Calendar screen and consented again as `<test account>`.
3. `digest_step after` printed **`different`**.
4. `link_row` showed one row: `linked`, scope `https://www.googleapis.com/auth/calendar.events.owned`,
   token present, `linked_at` `2026-12-06 20:18:55.642327+00`. That is later than the
   20:07:35 of G3-1.
5. `calendar_link_transaction` held 0 rows. Start and complete had answered 200 twice in total
   (G3-1 and G3-2).

## G3-3: unlink revokes the grant at Google

1. The human unlinked from the Google Calendar screen. `DELETE /api/calendar-link` answered 200,
   with access `withdrawn`.
2. The SPA showed: "Rozłączono Kalendarz Google. Dostęp w Google został cofnięty." In English:
   "Google Calendar disconnected. Access at Google has been revoked."
3. `calendar_link` held 0 rows, and `background_job` held 0 rows. The revocation was confirmed
   within the request, so no retry job was queued.
4. The human checked the Google account's connections page as `<test account>`: the app was **no
   longer listed**.

## G3-4: a revoked grant reaches the "reconnect" notice (K-04)

1. The human linked again. `linked_at` was `2026-12-06 20:32:45.436338+00`.
2. Between 20:32:45 and 20:34:25, the human revoked the app's access on the Google account's
   connections page, signed in as `<test account>`.
3. The `worker` logged:
   - at 2026-12-06T20:34:25.585Z, `google refused the grant: status 400, invalid_grant`;
   - then `a link's grant was refused at its check; access lost`.

   Neither line holds a value.
4. `link_row` then showed `access_lost|https://www.googleapis.com/auth/calendar.events.owned|f|2026-12-06 20:32:45.436338+00||2026-12-06 20:34:25.450072+00`.
   - The token was deleted (ADR-0006-C4).
   - The lost instant was set at most 100 s after linking. The revocation happened after linking,
     so the loss was detected within 2 minutes of it.
5. The SPA's notice read: "Połącz ponownie Kalendarz Google". Its body: "Dostęp Eko CRM do Twojego
   Kalendarza Google wygasł lub został cofnięty. Twoje wizyty, notatki i zadania pozostały bez
   zmian." In English: "Reconnect Google Calendar. Eko CRM's access to your Google Calendar has
   expired or been revoked. Your visits, notes and tasks are unchanged." It holds no value.
6. The human confirmed the notice appeared on every routed page and again after a reload. It
   disappeared after a relink.
7. The composition's state after the run, re-read for this record: one row
   `linked|https://www.googleapis.com/auth/calendar.events.owned|t|2026-12-06 20:38:44.806268+00||`,
   with 0 `background_job` rows and 0 `calendar_link_transaction` rows. That is the relink that
   cleared the notice.

## Not proven

- This was a local run on one host. It proves nothing about a shared environment or production.
- It used one consumer Gmail account and one Google Cloud project. Google Workspace accounts and
  other account types were not tried.
- Google's answers at other times are not proven, and neither are its rate limits or the load of
  the 100-second refresh check (A-22).
- The 7-day expiry of a testing-mode grant (ADR-0006 *Testing mode*) was not observed. G3-4
  showed the same `invalid_grant` answer to a refresh after a manual revocation, which is the path
  an expired grant takes (ADR-0006 A-6). The expiry itself was not seen.
- That revocation ends the whole grant (A-23) was shown only for this account and this client.
- Every step that needed a person's eyes (the consent screen, the connections page, the notice on
  every page) rests on the human's confirmation. No automated test ran it.
