# ADR-0003 — Identity server, browser session, roles and account lifecycle

**Status:** Accepted 2026-10-23
<!-- Only a human changes this to "Accepted <YYYY-MM-DD>". -->

## Context

ADR-0001 (Constraint 2) delegates authentication to an external identity server over OpenID
Connect, keeps no password store in the application, and has the backend accept a caller's identity
and roles only as asserted by that server, verified on every request. It forwards to this decision
the product, where the identity server stores its data, the browser flow, how the roles are
carried, deactivation and password reset; ADR-0002 forwards whether the identity server shares the
PostgreSQL server. The brief ([`project-brief.md`](../../product/project-brief.md)) fixes the rules
this decision must meet: section 2 (roles rep, manager, administrator; one person may hold two;
the administrator sees no CRM data), section 5 (own accounts independent of Google, no
self-registration, password reset by e-mail from the identity server through a company SMTP
mailbox that does not exist yet; on-premises, containerised) and ACC-1 to ACC-3. No product task
in EKO-2 fits the architecture until this is decided. The administrator's permissions in Keycloak,
the network exposure of Keycloak's pages, the hand-over of temporary passwords and who may change a
staff member's name follow the human's decisions of 2026-10-23 on the verification findings of
EKO-1-02.

## Decision

### Identity server product

The identity server is **Keycloak**, run as its official container image. Every reference to the
image names a full version (`<major>.<minor>.<patch>`) or a digest, never a floating tag such as
`latest` or a bare major; the version first used is chosen by the walking skeleton (EKO-1-06)
among releases whose documentation lists PostgreSQL 18 as a supported database, and is recorded as
an addendum to this decision. If no such release exists when EKO-1-06 runs, that task stops and
the storage choice below returns to the human as an addendum to this decision, before any Keycloak
container is added. Every later image change that crosses a major version is recorded as an
addendum.

The application uses **one Keycloak realm**. Its configuration (clients, roles, client scopes,
token lifespans, registration and reset settings, SMTP settings without credentials) is kept as a
versioned realm export in the repository under `identity/`, and an environment's realm is created
from it; a realm setting changed only in a console is a defect. Credentials (SMTP password, client
secrets) never appear in that export (secret handling: ADR-0004). The export holds **no staff
account**: it has no `users` entries and no separate user files, so no username, e-mail address,
password hash or one-time-password secret of a staff member is in the repository. Every
secret-bearing field in it (client secrets, the SMTP password) is absent or an environment
placeholder replaced at import, never the mask string Keycloak writes in place of a secret.

### Identity server storage

Keycloak stores its data in **its own database on the same PostgreSQL 18 server** as the
application database (ADR-0002), under its own database role. Keycloak shares the application's
PostgreSQL server; it does not share the application's database. The application's database role
has no privilege on Keycloak's database and Keycloak's role none on the application's. Keycloak
never runs on its embedded development database outside a developer's machine. ADR-0002's collation and
schema rules (ICU `pl-PL`, Alembic, the controls ADR-0002-C1 to C15) govern the application
database only; Keycloak manages its own schema. Both databases are covered by the same backup and
restore (ADR-0004).

Keycloak cannot use up the shared server's connections: Keycloak's database role and the
application's database role each carry a connection limit (`CONNECTION LIMIT`), Keycloak's
connection pool maximum (`db-pool-max-size`) is set no higher than its role's limit, the
application's connections at their most (backend workers × (pool size + overflow), plus background
jobs, plus a migration run) stay within its role's limit, and the two
limits together stay below `max_connections` minus the connections reserved for superusers. The
values are set by the walking skeleton (EKO-1-06) within the composition decided by ADR-0004.

### Browser flow: backend session, no token in the browser

The browser flow is a **backend session**: the backend is the only OpenID Connect client the
browser deals with (a backend-for-frontend), and the single-page application holds no token.

- Login and password reset happen only on Keycloak's pages. Login is the authorization code flow
  with PKCE between the backend (a confidential client) and Keycloak. The user types the password **only on Keycloak's pages**; no backend endpoint receives
  it (ADR-0001-C6). The direct-access (resource-owner password) grant is disabled on every client
  of the realm.
- The tokens Keycloak issues are held **server-side** by the backend, in the application database
  (through the `data` layer, ADR-0002), encrypted with a key read through
  `backend/app/core/settings.py` (key handling: ADR-0004). When logged in, the browser holds only an
  opaque, random session identifier in a cookie named with the `__Host-` prefix and marked
  `HttpOnly`, `Secure` and `SameSite=Strict`
  (and, between the start of a login and its callback, the login-transaction cookie below); the
  database stores only a hash of that identifier. No access, refresh or ID token is ever returned to
  the single-page application or readable by its JavaScript.
- **Login transaction.** Starting a login creates a login transaction (the OIDC `state`, the
  `nonce` and the PKCE verifier) stored server-side and bound to the browser by a separate cookie
  named with the `__Host-` prefix and marked `HttpOnly`, `Secure` and `SameSite=Lax`, valid for at most 10 minutes and holding only a
  random transaction identifier. `Lax` is required because the callback from Keycloak is a top-level
  navigation that is cross-site whenever Keycloak's pages are on another site (ADR-0004). The
  callback is refused, and creates no session, unless it arrives with that cookie and a `state`
  equal to the transaction's; the transaction and its cookie are deleted at the callback, whether it
  succeeds or is refused.
- **New identifier at login.** A successful login always creates a new session with a new random
  identifier. A session identifier the browser presented before the login is never reused, and the
  earlier session it names, if any, is deleted.
- A session whose cookie the browser no longer presents (a lost cookie, another browser) stays in
  the table until the retention rule of ADR-0005 deletes it; that rule must delete it, with its
  encrypted tokens, no later than the realm's SSO session maximum lifespan after it was created.
- A state-changing request (any method other than `GET`, `HEAD`, `OPTIONS`) is refused unless its
  `Origin` header equals the application's own origin. The login callback is a `GET` and is
  protected by the login transaction above.
- The single-page application and the API are served from **one origin** (forwarded to ADR-0004 as
  a constraint on composition and HTTPS exposure).
- Tokens issued to the application carry the subject, the given and family name and the roles, and
  **no e-mail address and no username**: neither the `email` nor the `profile` client scope is
  assigned to the application's client, and the name claims come from mappers on that client that
  emit only `given_name`, `family_name` and `name` (the subject through Keycloak's `basic` scope
  where the version has one).

### How a request is verified, and the 5-minute bound

On every request, one application-wide FastAPI dependency (ADR-0001, Constraint 2) resolves the
session cookie to its stored session and verifies the access token held for it: signature against
the realm's published keys, issuer, audience (the application's client) and expiry. A request
without a session, or whose session cannot be resolved or verified, gets HTTP 401. When the access
token has expired, the backend renews it with the stored refresh token. Renewal is **serialised per
session** across every backend process: at most one refresh for a session is in flight, a
concurrent request on the same session waits for it and uses the tokens it stored, and no request
sends a refresh token that another request has replaced. The refresh call to Keycloak times out
after at most 5 seconds, and a request waits for another request's refresh at most 5 seconds; when
that refresh fails or the wait runs out, the waiting request answers 503 at once and does not
refresh itself. The per-session lock holds no database transaction open across the call to
Keycloak. Refresh-token rotation is on in the realm
(`revokeRefreshToken` true, `refreshTokenMaxReuse` 0), so each refresh token is used once.

- **Refused.** If Keycloak refuses the refresh with an OAuth error (such as `invalid_grant`:
  account disabled, Keycloak session ended, token revoked), the session is deleted and the request
  gets 401.
- **Unreachable.** If Keycloak cannot be reached, times out or answers with a server error, the
  session is kept, the request is not served and gets HTTP 503, and a later request tries the
  refresh again. The single-page application treats 503 as "try again", not as a logout. No request
  is served on an expired access token, so the bound below holds while Keycloak is down. A refresh
  that times out may already have been carried out by Keycloak, which has then replaced the refresh
  token the backend still holds; the next refresh with it is refused and the session is deleted as
  under *Refused*. This decision accepts that logout (`refreshTokenMaxReuse` stays 0): the user
  logs in again, and the request answered 401 is not carried out.

**Bound (at most 5 minutes).**

- After an administrator deactivates an account, a session already issued for that account stops
  being accepted within at most 5 minutes.
- After an administrator removes one role from an account that stays active, a session already
  issued for that account stops being granted that role within at most 5 minutes.

The mechanism is the access-token lifespan: the realm's access-token lifespan plus the backend's
clock-skew leeway plus the largest clock offset allowed between the backend's and Keycloak's clocks
is at most 300 seconds, and a new access token is obtained only through a Keycloak refresh, which
Keycloak refuses for a disabled account and builds from the roles held at that moment. The backend
and Keycloak read time from synchronised clocks: the same host clock, or hosts kept in step by NTP
within that allowed offset (placement: ADR-0004); an offset larger than the allowance breaks the
bound and is a defect. No per-request call to Keycloak is made. Every other session and idle
timeout value is decided by EKO-2-01 and does not relax this bound.

### Roles

- The application's roles are **`rep`, `manager` and `administrator`**, defined as client roles of
  the application's client in the realm. Roles come only from the identity server's verified
  assertion, never from a value the client sends: the backend reads a caller's roles **only** from
  that client's role claim in a token it verified as above. Realm roles, roles of other clients,
  and any role named in a request header, query, body or cookie other than the session cookie are
  ignored. An unknown role name in the claim is ignored.
- One account may hold several roles; the caller is granted all of its roles, that is the union of
  what each role grants. An account holding `manager` and `administrator` has manager rights.
- **`administrator` grants no CRM data.** An account holding only `administrator` is denied every
  API operation that reads or changes customers, visits, notes, actions or dashboards (HTTP 403).
  The administrator manages accounts in Keycloak's administration console of the application realm,
  not through the application, with the user-management permissions set out under *Administrator
  permissions in Keycloak* below. The rule binds the role and is checked per token: a person whose
  account holds `administrator` and also `manager` (assigned by anyone, including by themselves, as
  brief section 2 allows) has manager rights, and every such assignment is a stored admin event.
- **An authenticated account with none of the three roles is denied every API operation** (HTTP
  403). No role is assumed by default: the rights of `rep` require the `rep` role in the claim.
- The identity of the caller passed inward from the access dependency is a value defined in the
  `domain` layer (the subject identifier and the set of roles). `auth` builds it; `services` and
  `domain` receive it and never read a token, a claim or the session.

### Administrator permissions in Keycloak

- The client role `administrator` is a composite role whose composites are exactly these client
  roles of the realm's `realm-management` client, and not any other: `manage-users`, `view-users`,
  `query-users`, `query-groups`, `query-clients`. With them a holder of `administrator` manages
  accounts: creates, disables and enables them, assigns and unassigns the application's roles
  (including on their own account, brief section 2) and sets temporary passwords.
- Excluded from the role, and held by no account or group of the application realm: `realm-admin`,
  `impersonation`, `manage-realm`, `manage-clients`, `manage-events`, `manage-identity-providers`,
  `manage-authorization`, `create-client`, `view-realm`, `view-clients`, `view-events`,
  `view-identity-providers`, `view-authorization`. A holder of `administrator` therefore cannot
  impersonate anyone, change realm or client settings (grants, token lifespans, identity providers,
  client secrets), or view, alter or switch off the admin events below.
- If EKO-1-06 finds that Keycloak's console cannot assign the application's client roles with this
  set, that task stops and any additional role returns to the human as an addendum to this
  decision; `realm-admin`, `impersonation`, `manage-realm` and `manage-clients` are never added.
- Keycloak runs with its impersonation feature disabled, so no account in any realm, the master
  realm included, can impersonate a user.
- Keycloak refuses to let an account grant a `realm-management` role it does not hold itself, but
  holding `manage-users` lets it give any account the ones it holds (those of the composite). This
  decision forbids giving a `realm-management` role to any account other than through the
  `administrator` composite. Keycloak does not prevent that mechanically; every such mapping is a
  stored admin event, and ADR-0003-C22 finds an account holding one. ADR-0003-C16 proves only the
  refusal of the roles outside the composite; if it fails, the task running it stops and returns
  to the human.
- **Admin events are stored.** The realm stores admin events with their representation
  (`adminEventsEnabled` and `adminEventsDetailsEnabled` true). Every creation, update, enabling,
  disabling and deletion of an account, every password set by an administrator, and every
  role-mapping change (a role assigned or unassigned, for any account including the actor's own)
  is a stored admin event naming the acting account and the time. Their retention is decided by
  ADR-0005, which may not set it to zero; they are read by the operator (ADR-0004), not through the
  `administrator` role.
- A password an administrator sets is always temporary (the "update password" required action is
  set), for a new account and for a reset alike; the hand-over rule under *Password reset* applies.
- Because the role assigns roles and sets passwords, a person holding it is able to reach CRM data
  by giving their own account `manager` or `rep`, or by setting a user's temporary password and
  logging in first. This decision does not prevent either mechanically; it makes each one a stored
  admin event, and the user whose password was set sees the change at their next login.

### Identifier the application stores

The application refers to a staff member **only by the Keycloak subject identifier** (the `sub`
claim) of the one realm. It is stored as received, compared exactly (byte-wise, case-sensitive),
and unique among staff. Username and e-mail are never used as a reference: a change of either, or
two e-mail addresses differing only in case, leave the application's records linked to the same
account.

### Account lifecycle

- **Creation.** Accounts are created only by an administrator in Keycloak's console. User
  self-registration is disabled in the realm; no application endpoint creates an account.
- **Deactivation.** An administrator deactivates an account by disabling it in Keycloak. A disabled
  account cannot log in; its sessions stop being accepted within the bound above. The application
  deletes, changes and reassigns no data on deactivation: records owned or authored by that account
  keep its subject identifier.
- **Deactivation is the only removal** for an account the application's data refers to. Deleting
  such an account in Keycloak is forbidden by this decision. Keycloak does not prevent it
  mechanically, but every deletion is a stored admin event; the consequence of breaking the rule is
  that the records keep a subject no account holds, and an account created again for the same
  person gets a new subject with no access to them.
- **Reactivation.** Enabling a disabled account restores access to the same records, because its
  subject identifier is unchanged.
- **Role removal** takes effect within the same bound of at most 5 minutes and changes no data.
- **Names.** Staff do not change their own first or last name; only an administrator changes it,
  in Keycloak's console, as a stored admin event. In the realm's user profile `firstName` and
  `lastName` are editable by `admin` only, and the realm's default roles do not include the
  `account` client's `manage-account` or `view-profile` role, so Keycloak's account console is not
  usable by staff and is not exposed (*Network exposure*).
- Recovery when no active administrator remains, and the bootstrap of the first administrator, are
  not decided here (ADR-0004).

### Password reset

- Password reset is Keycloak's own forgot-password flow on Keycloak's pages, sending the reset
  e-mail through the **company SMTP mailbox** configured in the realm. The backend sends no reset
  e-mail, has no reset endpoint, and never receives a password.
- The response to a reset request does not reveal whether the address has an account: it is the
  same for an address that belongs to an account and for one that does not.
- A reset does not enable a disabled account: a disabled account still cannot log in after it.
- **Until the company mailbox exists**, the reset e-mail is disabled in shared environments; an
  administrator sets a temporary password in Keycloak's console with the "update password"
  required action, so the user replaces it at the next login on Keycloak's pages. The temporary
  password is handed over in person or in a phone call, never written in an e-mail, a messenger or
  any other written message, and it is set only right before the user logs in. For a reset, the
  administrator hands it over only in person or in a call the administrator makes to a phone number
  the company already holds for that person, never to an incoming caller. An account whose
  temporary password is still unused 7 days after it was set (the "update password" required action
  still pending) is disabled by the administrator. Developer and test environments point Keycloak
  at a local mail-catching container that delivers nothing outside the composition. No personal or
  third-party mailbox (including Gmail) is used as a stand-in.

### Accounts never depend on Google

No identity provider (Google or any other) is configured in the realm, and Keycloak's identity
brokering is not used: no one signs in, and no account is created, through an external provider.
Login works with no Google account linked. Linking a Google account for the calendar (ADR-0006)
creates, authenticates and alters no account, and is not done through Keycloak's brokering.

### Network exposure (constraint on ADR-0004)

Keycloak's login, password-reset and required-action pages are reachable from the internet. Its
administration console, and the admin REST API behind it, for every realm including the master
realm, are reachable only from the company network; its account console is reachable from
neither. ADR-0004 decides the placement, hostnames and
HTTPS that realise this; this decision fixes only who may reach which pages. Brute-force detection
is a precondition of that exposure: it is on in the realm (`bruteForceProtected` true) before the
login page of any shared environment is reachable from the internet. Its thresholds are decided
with the password policy (EKO-1-06 / EKO-2-01).

### Staff personal data

| Held by | Staff personal data |
|---|---|
| Keycloak | username, e-mail address, first and last name, password hash, role assignments, enabled state, active sessions (including their IP address and times); admin events with their representation (acting account, the account changed, its fields, role mappings and credential changes, times); login events only if their storage is turned on (ADR-0005) |
| Application | the subject identifier, in every record that refers to a staff member; a copy of the display name (given and family name) taken from the verified token at each login, kept after deactivation so attribution of past records stays readable; server-side sessions (hashed session identifier, subject, encrypted tokens carrying only the claims named under Browser flow, created and last-used instants); short-lived login transactions holding no personal data |

The application holds no staff e-mail address, username or password, neither in a column nor
inside a stored token. Retention of sessions, Keycloak events and the display-name copy, and what
may appear in logs, are decided by ADR-0005. How names are rendered is decided by the tasks that
display them.

### Layers

`backend/app/auth/` is a layer that may depend on `core`, `domain` and `data`, and **must not
depend on `services`, `api` or `integrations`**. Keycloak is the identity server of this
decision, not an external system in the sense of `integrations` (ADR-0001), so its OIDC client code
lives in `auth`.

**No inner layer may depend on `auth`.** Only `api` and `backend/app/main.py` depend on `auth`;
the layers `domain`, `services`, `data`, `core` and `integrations` each list `auth` under "Must not
depend on" in [`layer-dependencies.md`](../layer-dependencies.md). Because the layer table is
ADR-0001's, this rule is recorded there as the addendum of 2026-10-23.

### Forward references (not decided here)

- ADR-0004 (#16) — one origin for the SPA and the API; placement, hostnames and HTTPS of Keycloak's
  internet-facing pages and of its administration console (company network only), under the
  exposure constraint above, including the timing of the reset response for known and unknown
  addresses on an internet-facing page; time synchronisation of the backend's and Keycloak's hosts
  within the allowed clock offset; the connection-limit values; the session-encryption key, client
  secrets and SMTP credentials; who reads admin events; backup of Keycloak's database; bootstrap of
  the first administrator and recovery when none remains.
- ADR-0005 (#17) — retention of sessions (abandoned ones within the limit above), Keycloak admin
  events (never zero) and login events, and the display-name copy; logging.
- ADR-0006 (#18) — Google account linking, outside Keycloak.
- EKO-2-01 — session and idle timeout values other than the 5-minute bound; language, branding
  and wording of Keycloak's pages; logout.
- EKO-1-06 / EKO-2-01 — password policy, MFA, brute-force thresholds (the protection itself is on,
  above).

## Options considered

### Identity server product

| Option | Cost | Closes off |
|---|---|---|
| **A. Keycloak** (chosen; brief §5 preference) | A JVM service needing more memory than the others; frequent major releases, each upgrade an addendum; realm export kept in step with the console. | A lighter identity server; an identity server written in the backend's language. |
| B. Authentik | Python, PostgreSQL-backed; a server and a worker container. Smaller ecosystem of OIDC client documentation; departs from the stated preference. | Keycloak's console and realm export as the administrator's tool. |
| C. Zitadel | Go, PostgreSQL-backed, event-sourced storage that is harder to inspect and restore selectively; departs from the stated preference. | Same as B. |
| D. Accounts in the application itself | Breaks ADR-0001 Constraint 2 (a password store in the application). | Rejected by ADR-0001. |

### Browser flow

| Option | Cost | Closes off |
|---|---|---|
| **A. Backend session (backend-for-frontend), tokens server-side** (chosen) | A session table and encrypted token storage in the application database; an Origin check on state-changing requests; SPA and API on one origin (ADR-0004); `auth` depends on `data`. | Calling the API from another origin with a bearer token; a stateless backend. |
| B. SPA as a public client (code + PKCE), access token in browser memory, sent as a bearer token | No server-side session state, no CSRF surface; but tokens (and a refresh token, or reliance on Keycloak's cookie for silent renewal) are readable by any script running in the page, which renders free text from notes and customers. | Keeping tokens out of reach of a cross-site-scripting flaw. |
| C. An authenticating reverse proxy in front of the backend (e.g. oauth2-proxy) passing identity headers | One more container; the backend must still verify a token, or it trusts headers, which ADR-0001 Constraint 2 forbids. | Verification inside the backend on every request, unless the proxy forwards a token the backend verifies anyway. |

### Binding the login callback to the browser

| Option | Cost | Closes off |
|---|---|---|
| **A. Short-lived `SameSite=Lax` login-transaction cookie, new session identifier at login** (chosen) | A second cookie during login. Works wherever ADR-0004 places Keycloak's pages. | Nothing. |
| B. The `Strict` session cookie only, with Keycloak's pages on the application's site | Login fails whenever Keycloak's pages are on another site. | Placing Keycloak on its own domain. |
| C. Login transaction kept server-side without a browser binding | Login CSRF: a colleague's browser can end up logged in as another account, and entries are stored under that account's subject. | Nothing; rejected. |

### Meeting the 5-minute bound

| Option | Cost | Closes off |
|---|---|---|
| **A. Access-token lifespan plus leeway plus allowed clock offset ≤ 300 s, renewed only through Keycloak** (chosen) | One refresh call to Keycloak per active session at most every 5 minutes; while Keycloak is unreachable, requests on a session whose access token has expired get 503. | Long-lived access tokens. |
| B. Token introspection on every request | A Keycloak call on every API request; Keycloak's availability and latency become the API's. | Local verification; an API that answers while Keycloak is briefly down. |
| C. Back-channel logout or admin-event push to the backend | Covers deactivation only if Keycloak's event delivery is reliable; role removal is not a logout event. | Nothing, but does not meet the bound alone. |

### Renewal: concurrency and Keycloak outages

| Option | Cost | Closes off |
|---|---|---|
| **A. Rotation on, refresh serialised per session; refused means 401 and the session deleted, unreachable means 503 and the session kept** (chosen) | A per-session lock shared by every backend process; the SPA handles 503 as a retry; a refresh that times out after Keycloak rotated the token ends the session. | Nothing. |
| B. Rotation off, refresh not serialised | A stolen refresh token stays usable for the whole Keycloak session; concurrent refreshes race and the last write wins. | Detecting a reused refresh token. |
| C. 401 both when Keycloak refuses and when it is unreachable | Every Keycloak restart logs out the users whose access token expires during it. | Riding out a Keycloak restart. |

### Administrator's permissions in Keycloak

| Option | Cost | Closes off |
|---|---|---|
| **A. User-management roles only, impersonation feature off, admin events stored** (chosen) | A holder of the role can still reach CRM data by giving their own account a role or by setting a user's temporary password, visible after the fact in admin events, and can give another account the composite's `realm-management` roles, found by ADR-0003-C22; console role assignment may need one more read-only role (gate in EKO-1-06). | Delegating realm or client configuration to the role. |
| B. `realm-admin` for the role | Simplest to configure; brings impersonation and realm and client settings, so the live realm can drift from the export and CRM data can be reached under any user's identity. | Separating account management from realm configuration. |
| C. Account management through the application, with the backend calling Keycloak's admin API | An administrative credential to Keycloak in the backend and an admin surface in the API. | Keycloak's console as the only admin tool. |

### Identity server storage

| Option | Cost | Closes off |
|---|---|---|
| **A. Own database on the shared PostgreSQL 18 server, per-role connection limits** (chosen) | Shared failure domain and resources; a PostgreSQL major upgrade must be supported by both Keycloak and the application. | Upgrading PostgreSQL for one of them alone. |
| B. A second PostgreSQL container for Keycloak | A second database server to operate, back up and restore (ADR-0004), for about ten users. | Nothing. |
| C. Keycloak's embedded development database | Not supported by Keycloak for production use. | Rejected. |

### Identifier the application stores

| Option | Cost | Closes off |
|---|---|---|
| **A. Keycloak subject identifier (`sub`)** (chosen) | Opaque; a person recreated as a new account is a new subject. | Joining application records to a person by e-mail or username. |
| B. Username | Changeable in Keycloak; case questions. | Renaming a username without breaking records. |
| C. E-mail address | Changeable; case variants; puts staff e-mail into every referring record. | Same as B, and a minimal staff-data footprint. |

### Claims in the application's tokens

| Option | Cost | Closes off |
|---|---|---|
| **A. No `email` or `profile` scope; name mappers on the client** (chosen) | Mappers kept in the realm export. | Using the username anywhere in the application. |
| B. Default `profile` scope, the username listed as held inside stored tokens | The username in every session row, under ADR-0005's retention. | A minimal staff-data footprint. |

### Staff display name

| Option | Cost | Closes off |
|---|---|---|
| **A. Copy of the display name from the verified token at each login** (chosen) | A name changed in Keycloak shows in the application only after that person's next login. | Nothing. |
| B. Subject identifier only; names read from Keycloak's admin API by the backend | The backend holds an administrative credential to Keycloak and depends on it to render any attribution. | Rendering attribution while Keycloak is down. |

### Reset e-mail before the company mailbox exists

| Option | Cost | Closes off |
|---|---|---|
| **A. Reset e-mail off; administrator sets a temporary password with a required change, handed over in person or by phone, unused after 7 days means disabled; local mail catcher in developer and test environments** (chosen) | The administrator knows a temporary password until the user's next login; self-service reset waits for the mailbox. | Self-service reset before the mailbox exists. |
| B. A personal or third-party mailbox as a stand-in | Credentials of an account the company does not control; a Gmail mailbox makes reset depend on Google. | Accounts independent of Google, in spirit. |
| C. No shared environment until the mailbox exists | Blocks the pilot on the company. | Starting the pilot early. |

## Controls

Identifier and acceptance criterion only.

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C1 | The realm export under `identity/` has `registrationAllowed` false, `bruteForceProtected` true, an empty `identityProviders` list, `directAccessGrantsEnabled` false on every client, the application's client confidential with PKCE required, `revokeRefreshToken` true with `refreshTokenMaxReuse` 0, neither the `email` nor the `profile` client scope assigned to the application's client, and no protocol mapper on that client emitting `email` or `preferred_username`; its user profile makes `firstName` and `lastName` editable by `admin` only, and its default roles include neither the `account` client's `manage-account` nor its `view-profile` role. |
| ADR-0003-C2 | The realm export's `accessTokenLifespan` plus the backend's configured clock-skew leeway plus its configured maximum clock offset is at most 300 seconds, and the deployment (ADR-0004) keeps the backend's and Keycloak's clocks within that offset. |
| ADR-0003-C3 | Every reference to the Keycloak image in the repository names a full `<major>.<minor>.<patch>` tag or carries `@sha256:`. |
| ADR-0003-C4 | A test walking every API route: with no session cookie, or a session whose token has a wrong signature, issuer or audience, or whose expired token Keycloak refuses to renew, each route answers 401, and a session whose renewal was refused is deleted; with an expired token and Keycloak unreachable, each route answers 503 and the session is kept. |
| ADR-0003-C5 | A test walking every API route with a verified token holding none of `rep`, `manager`, `administrator` (including one holding realm roles with those names) gets 403 on each route; with only `administrator` it gets 403 on every route reading or changing customers, visits, notes, actions or dashboards; with `manager` and `administrator` it gets the same answers as with `manager` alone. |
| ADR-0003-C6 | A test with a `rep` token adding a header, query parameter or body field naming the role `manager` gets the same answer as without it. |
| ADR-0003-C7 | Against a running Keycloak: a session accepted for an active account is refused (401) within 300 seconds after the account is disabled; a session of an account holding `manager` loses manager rights within 300 seconds after that role is removed; in both cases the application's rows referring to the account are unchanged, and after the account is enabled again (and the role restored) a new login reaches the same records. |
| ADR-0003-C8 | No response body or non-`HttpOnly` cookie sent to the browser contains an access, refresh or ID token; the session cookie is `HttpOnly`, `Secure` and `SameSite=Strict`; both cookies' names start with `__Host-`; the only other cookie the backend sets is the login-transaction cookie, `HttpOnly`, `Secure`, `SameSite=Lax`, valid for at most 10 minutes and cleared at the callback; a callback without that cookie or with a `state` that does not match its transaction is refused and creates no session; the session identifier after a login differs from any the browser presented before it; a state-changing request with a foreign `Origin` header is refused. |
| ADR-0003-C9 | The OpenAPI document contains no operation whose request body has a property named `password`, `username` or `grant_type`, and no route sends e-mail. |
| ADR-0003-C10 | Against a running Keycloak with a mail-catching SMTP server: a reset request for an existing address and one for an unknown address return pages with the same text and status; exactly one message reaches the catcher, for the existing address; for a disabled account, login is still refused after the reset. |
| ADR-0003-C11 | On the PostgreSQL server, the application's database role cannot connect to Keycloak's database and Keycloak's role cannot connect to the application's. |
| ADR-0003-C12 | `bash scripts/layer-check.sh origin/main HEAD` exits 0 with an `auth` row whose "Must not depend on" lists `services`, `api`, `integrations`, with `auth` listed under "Must not depend on" in the rows `domain`, `services`, `data`, `core` and `integrations`, and not in the row `api`; `grep -rli -e jwt -e jose -e id_token -e access_token backend/app/services backend/app/domain` returns nothing. |
| ADR-0003-C13 | After `alembic upgrade head`, no column in the application schema is named or holds a staff e-mail address, username or password; staff are referenced by the subject identifier. |
| ADR-0003-C14 | The realm export under `identity/` has no `users` entries and no file holding users, and every client secret field and the SMTP password field in it is absent or an environment placeholder, never the mask string. |
| ADR-0003-C15 | In the realm export, the application's client role `administrator` is a composite whose composites are exactly the `realm-management` client roles `manage-users`, `view-users`, `query-users`, `query-groups` and `query-clients`, and not `realm-admin`, `impersonation`, `manage-realm`, `manage-clients`, `manage-events`, `manage-identity-providers`, `manage-authorization`, `create-client`, `view-realm`, `view-clients`, `view-events`, `view-identity-providers` or `view-authorization`; no group and no other role in the export includes a `realm-management` role. |
| ADR-0003-C16 | Against a running Keycloak started as the repository configures it, with the impersonation feature disabled: an account holding only `administrator` creates, disables and enables an account, sets a temporary password and assigns the application's roles, including to itself; the same account is denied each of impersonating a user, changing a realm or client setting, viewing or changing admin events, and giving any account a `realm-management` role outside the composite (at least `realm-admin`, `manage-realm`, `manage-clients`, `impersonation` and `view-events`). |
| ADR-0003-C17 | The realm export has `adminEventsEnabled` and `adminEventsDetailsEnabled` true; against a running Keycloak, creating an account, changing it, disabling and enabling it, setting its password, deleting a test account, and assigning or unassigning one of the application's roles each leave a stored admin event with its representation and the acting account, and no stored representation holds a password value. |
| ADR-0003-C18 | A test sending at least ten concurrent requests on one session whose access token has expired: every request is answered as authenticated, Keycloak receives exactly one refresh request for that session, and the session still exists afterwards; with Keycloak accepting the connection but never answering, every one of them gets 503 within 6 seconds of being sent and Keycloak receives exactly one refresh request. |
| ADR-0003-C19 | On the PostgreSQL server, Keycloak's database role and the application's database role each have a connection limit greater than zero, Keycloak's configured `db-pool-max-size` does not exceed its role's limit, the backend's configured workers × (pool size + max overflow) plus the background jobs' pools plus one migration connection does not exceed the application role's limit, and the two limits together are below `max_connections` minus `superuser_reserved_connections`. |
| ADR-0003-C20 | After a test login against a running Keycloak, the access, refresh and ID tokens stored for the session, once decrypted, carry no `email` and no `preferred_username` claim. |
| ADR-0003-C21 | By review of stored admin events and account state in each shared environment before the company mailbox exists: no enabled account still carries the "update password" required action more than 7 days after the admin event that set its temporary password. |
| ADR-0003-C22 | By review of the live application realm in each shared environment: no account and no group has a `realm-management` role in its own role mappings; such roles are held only through the `administrator` composite. |

## Addenda

<!-- A change to an accepted decision is a dated addendum with a reason, never an edit of the text
above. -->

### 2026-10-24 — The connection budget of ADR-0003-C19 includes the backup database role

**What it restates.** The connection budget of *Identity server storage* and of ADR-0003-C19 sums
two database roles: "the two limits together" of Keycloak's role and the application's role stay
below `max_connections` minus `superuser_reserved_connections`. ADR-0004 adds a third role that
connects to the same PostgreSQL server: the `backup` role, which runs `pg_dump` against both
databases. From this date the budget reads: Keycloak's database role, the application's database
role and the backup database role each have a connection limit greater than zero, and **the three
limits together** are below `max_connections` minus `superuser_reserved_connections`. Every other
clause of ADR-0003-C19 is unchanged. ADR-0004-C19 checks the three-role sum.

**Why.** Kept outside the sum, the backup role's connections would leave ADR-0003-C19 true in
letter while its guarantee — that no role can use up the shared server's connections — is gone.
ADR-0004 (deployment and backup) cannot meet the two-role sum as written, so the restatement is a
declared deviation, approved by the human at gate 1 of EKO-1-03 on 2026-10-24 (G-10 A, Issue #16).

### 2026-10-28 — Forwards to EKO-1-06 reassigned after its split

**What it restates.** EKO-1-06 (#19) was split into EKO-1-06 and EKO-1-10..EKO-1-15 (#51..#56).
This addendum changes only which task receives a duty this decision names. No rule, stop rule or
control changes. From this date:

- *Identity server product*: the walking skeleton, EKO-1-06 (#19), still chooses the Keycloak
  version first used, and it still stops when no release lists PostgreSQL 18. This is unchanged.
- *Identity server storage*: EKO-1-06 (#19) still sets the connection-limit values. This is
  unchanged.
- *Administrator permissions in Keycloak*, the console-role stop rule ("If EKO-1-06 finds that
  Keycloak's console cannot assign the application's client roles with this set, that task
  stops"): the task that makes this finding, and that stops, is **EKO-1-12 (#53)**. The rule is
  otherwise unchanged: any additional role returns to the human as an addendum to this decision,
  and `realm-admin`, `impersonation`, `manage-realm` and `manage-clients` are never added. The
  same applies to "gate in EKO-1-06" in the *Administrator's permissions in Keycloak* options
  table.
- *Network exposure* and *Forward references*, "EKO-1-06 / EKO-2-01 — password policy, MFA,
  brute-force thresholds": the receiving task is **EKO-2-01 (#21)**. Until EKO-2-01 sets the
  thresholds, EKO-1-12 (#53) keeps brute-force detection on (`bruteForceProtected` true) with
  provisional values. The precondition that detection is on before any login page of a shared
  environment is reachable from the internet is unchanged.

**Why.** Each of these passages names EKO-1-06. Left unchanged, the stop rule of *Administrator
permissions in Keycloak* would bind a task that no longer runs the console check, and the task
that does run it would find no rule naming it. Approved by the human at gate 1 of EKO-1-06 on
2026-10-28 (G-5 B, Issue #19). This is not a deviation: no rule changes.

### 2026-10-28 — Routes served without a session; the OpenAPI document in shared environments

**What it adds.** *How a request is verified* says that a request without a session, or whose
session cannot be resolved or verified, gets HTTP 401. ADR-0003-C4 tests that on every API route.
The decision implies two exceptions, the start of a login and its callback, but it names none, and
the walking skeleton (EKO-1-06, #19) adds a health route. From this date:

- **Exactly three routes are served without a session:** the route that starts a login, the login
  callback (still protected by the login transaction under *Browser flow*), and the health route.
  The access dependency exempts these three and no other route. Adding a route to this list is a
  change to this decision, recorded as an addendum.
- **The health route answers status only.** It is a readiness check: it answers success only when
  the backend can reach the application database, and failure otherwise. Its response holds the
  status and nothing else: no version, Alembic revision, host name, dependency name, error text,
  configuration value, personal data or secret. It accepts only `GET` and `HEAD`.
- **The OpenAPI document is not served through `proxy` in shared environments.** In the
  shared-environment profile, neither listener of `proxy` forwards a request for the backend's
  OpenAPI document or for FastAPI's documentation pages. They are reachable only inside the
  composition's network. ADR-0001-C7's test fetches the document from the backend directly,
  never through `proxy`, and so does any check that compares it between releases. The
  development profile may serve it through `proxy`.
- **ADR-0003-C4 reads:** a test walking every API route other than the start of a login, the login
  callback and the health route — this exemption list is held in the test explicitly — makes the
  checks below, and the test fails when a route outside that list answers a request without a
  session cookie with anything other than 401:
  - with no session cookie, or with a session whose token has a wrong signature, issuer or
    audience, or whose expired token Keycloak refuses to renew, each route answers 401, and a
    session whose renewal was refused is deleted;
  - with an expired token and Keycloak unreachable, each route answers 503 and the session is
    kept.
- **New control ADR-0003-C23:** without a session cookie, the health route answers success with a
  body holding only its status while the application database is reachable, and a failure status
  from `backend` while it is not. Through either listener of `proxy` in the shared-environment
  profile, a request for the backend's OpenAPI document or its documentation pages gets no
  OpenAPI content. The access dependency's exemption list holds exactly the start of a login, the
  login callback and the health route.

Every other rule and control of this decision is unchanged.

**Why.** The single-entry-point composition (ADR-0004) routes the health check through `proxy`,
and in shared environments `proxy` is reachable from the internet. Without a closed exemption
list, ADR-0003-C4 would fail on the health route the moment the access dependency exists, and each
later exemption would be decided in code instead of here. A health response that names versions
or errors, or an OpenAPI document served to the internet, would describe the system to anyone who
asks, with no login. Restating ADR-0003-C4 is a declared deviation, approved by the human at gate
1 of EKO-1-06 on 2026-10-28 (G-7 A, Issue #19).

### 2026-10-28 — Keycloak version first used

**What it records.** *Identity server product* has the walking skeleton (EKO-1-06, #19) choose the
Keycloak version first used, among releases whose documentation lists PostgreSQL 18 as a supported
database, and record it here. EKO-1-06 first uses **`quay.io/keycloak/keycloak:26.8.1`**, the
`image:` of the `keycloak` service in `compose.yaml`, a full `<major>.<minor>.<patch>` tag as
ADR-0003-C3 requires.

- **Source.** Keycloak's database guide, https://www.keycloak.org/server/db, read 2026-10-28 with
  26.8.1 shown as the current release. Its table of supported databases lists PostgreSQL with
  tested version 18 and supported versions 18.x, 17.x, 16.x, 15.x and 14.x.
- **The page is not version-pinned.** It tracks the latest release, and no version-pinned URL of it
  was found. The human keeps a capture of the page as read on 2026-10-28; that capture, not the
  live page, is the evidence for this choice.
- The stop rule of *Identity server product* ("If no such release exists when EKO-1-06 runs, that
  task stops") did not apply.

From this version on, every image change that crosses a major version is recorded as an addendum to
this decision (*Identity server product*). How a release references this image by digest is
recorded in ADR-0004's addendum of 2026-10-28 on *Images*.

No rule or control of this decision changes.

**Why.** *Identity server product* requires the version first used, and the documentation that
shows it supports PostgreSQL 18, to be recorded here. Approved by the human at gate 2 of EKO-1-06
on 2026-10-28 (Issue #19, PR #57). This is not a deviation.

### 2026-10-28 — Connection-limit values of ADR-0003-C19

**What it records.** *Identity server storage* has the walking skeleton (EKO-1-06, #19) set the
connection-limit values within the composition decided by ADR-0004, under the three-role budget of
this decision's addendum of 2026-10-24. EKO-1-06 sets these values. They are the same in every
environment and part of the release (ADR-0004's addendum of 2026-10-28 on initialising PostgreSQL):

| Value | Set to | Where |
|---|---|---|
| `max_connections` | 100 | the `postgres` command in `compose.yaml` |
| `superuser_reserved_connections` | 3 | the `postgres` command in `compose.yaml` |
| Application role `eko_app`, `CONNECTION LIMIT` | 30 | the init content in `compose.yaml` |
| Keycloak's role `eko_keycloak`, `CONNECTION LIMIT` | 25 | the init content in `compose.yaml` |
| Backup role `eko_backup`, `CONNECTION LIMIT` | 5 | the init content in `compose.yaml` |
| Keycloak `db-pool-max-size` | 20 | `KC_DB_POOL_MAX_SIZE` of `keycloak` in `compose.yaml` |
| `backend` | 2 workers (`WEB_CONCURRENCY`), each pool size 5 and max overflow 5 | `compose.yaml` |
| `worker` | pool size 2, max overflow 0 | `compose.yaml` |
| `migrate` | pool size 1, max overflow 0 | `compose.yaml` |

The budget these values meet:

- Keycloak's pool maximum, 20, does not exceed its role's limit, 25.
- The application's connections at their most are 2 × (5 + 5) for `backend`, plus 2 for `worker`,
  plus 1 for `migrate`, which is 23. This does not exceed the application role's limit, 30.
- The three role limits together, 30 + 25 + 5 = 60, are below `max_connections` minus
  `superuser_reserved_connections`, 100 − 3 = 97.

That the backup role's limit of 5 covers the sessions a backup holds, and that a nightly run under
it completes (ADR-0004-C19), is shown by EKO-1-14 (#55), as ADR-0004's addendum of 2026-10-28 on
the split of EKO-1-06 says.

No rule or control of this decision changes. A later change to any of these values keeps the
budget of ADR-0003-C19 and of the addendum of 2026-10-24.

**Why.** *Identity server storage* forwards the values to EKO-1-06, and ADR-0003-C19 can be checked
only against values recorded somewhere. Approved by the human at gate 2 of EKO-1-06 on 2026-10-28
(Issue #19, PR #57). This is not a deviation.

### 2026-10-29 — ADR-0003-C9 restated: any media type, any case, and request parameters

**Status:** Accepted 2026-10-29, as a declared deviation (gate 1 of EKO-1-10, Issue #51).

**What it restates.** EKO-1-10 (#51) builds ADR-0003-C9 as a check on the OpenAPI document the
application generates. Its letter reads only request-body properties "named" `password`,
`username` or `grant_type`. The flow this decision forbids, the resource-owner password grant,
arrives as an `application/x-www-form-urlencoded` body, and FastAPI places that body's schema
behind a `$ref`. *Browser flow* also says that no backend endpoint receives the password, and it
names no channel. From this date:

- **ADR-0003-C9 reads:** The OpenAPI document contains no operation with a request-body property
  named `username` or `grant_type`, or whose name contains `password`. Names are compared without
  regard to case. This covers any media type of the body, any depth, and a property reached
  through a `$ref`. The document also contains no operation with a query, header, cookie
  or path parameter named in the same way. No route sends e-mail.

Every other rule and control of this decision is unchanged. ADR-0001's addendum of 2026-10-29
restates ADR-0001-C6 in the same way.

**Why.** A check built to the letter of ADR-0003-C9 would pass the password grant in exactly the
shape it takes, a form body behind a `$ref`. It would also pass a credential sent in a
URL, which ends up in logs. Restating an accepted control is a declared deviation. It follows the
precedent of this decision's addendum of 2026-10-28 on ADR-0003-C4. Approved by the human at
gate 1 of EKO-1-10 on 2026-10-29 (G-4 A, Issue #51).

### 2026-11-04 — Application administrator: read-only client selection for application-role assignment

**Status:** Accepted 2026-11-04 (repeated gate 1 of EKO-1-12, Issue #53; option A accepted by the human in the driving session, recorded on the Issue).

**What it changes.** On acceptance, *Administrator permissions in Keycloak* and ADR-0003-C15 are
amended as a declared deviation so that the application client role `administrator` is a composite
whose composites are exactly these six client roles of the application realm's `realm-management`
client, and not any other: `manage-users`, `view-users`, `query-users`, `query-groups`,
`query-clients`, and `view-clients`. The sole addition is the read-only `view-clients` role, so the
administrator can select a client and resolve its identifier when assigning or unassigning the
application's roles.

`view-clients` is removed from the exclusions only to the extent that it is held through the
`administrator` composite. Every other excluded role remains forbidden: `realm-admin`,
`impersonation`, `manage-realm`, `manage-clients`, `manage-events`, `manage-identity-providers`,
`manage-authorization`, `create-client`, `view-realm`, `view-events`, `view-identity-providers`,
and `view-authorization` remain excluded from `administrator` and held by no account or group of
the application realm. No group and no other exported role includes a `realm-management` role.
ADR-0003-C16 continues to require refusal of the authority outside this composite, including
`realm-admin`, `impersonation`, `manage-realm`, `manage-clients`, and `view-events`.

This addendum changes no reviewer or master-realm role. The reviewer's dedicated read-only account,
the prohibition on reviewer administration, the break-glass account boundaries, and ADR-0004-C23
and C24 remain unchanged. Every other rule and control of this decision is unchanged.

**Why.** The local runtime stop record at `docs/evidence/EKO-1-12/console-role-stop.md` shows that
an account holding only the exact five-role `administrator` composite could authenticate, create,
disable, and enable a synthetic account, and set its password. `GET clients?clientId=eko-backend`
then returned an empty list both without and with `search=true`. The account therefore could not
resolve the client UUID needed to assign an application client role. The console-role stop rule
fired, and no role was added. Adding only `view-clients` is the smallest correction that addresses
the failed client-selection step without delegating client or realm administration.

That record is local runtime evidence from uncommitted work, not independent QA proof or a
shared-SHA verification. It does not prove that the amended composite succeeds; that remains to be
verified after approval. Before implementation resumes, K-01 and K-03 must be amended to the
six-role composite and the changed Issue scope and acceptance criteria must be relocked at a new
gate 1. The previous scope lock does not authorize this expansion, and this addendum does not
become accepted without the human's decision at that gate.

### 2026-11-04 — Administrator role mapping: an explicit allow-list, not composite membership

**Status:** Accepted 2026-11-04 (repeated gate 1 of EKO-1-12, Issue #53; accepted by the human in the driving session, recorded on the Issue).

**What it changes.** The statement in *Administrator permissions in Keycloak* that Keycloak refuses
to let an account grant a `realm-management` role it does not hold itself is withdrawn as incorrect
for the Keycloak version in use. Membership in the accepted six-role `administrator` composite is
not, by itself, a preventative boundary on which roles that account can assign.

On acceptance, the six-role composite and every exclusion in its addendum of 2026-11-04 remain
unchanged. The administrator may assign and unassign only the application client roles `rep`,
`manager` and `administrator` of `eko-backend`, including on its own account. Every direct
`realm-management` role mapping is refused, whether the requested role belongs to the composite or
is excluded from it. This enforces the existing rule that accounts and groups hold no direct
`realm-management` mappings; ADR-0003-C22 remains a recurring review, not a substitute for refusal.

Keycloak's built-in fine-grained admin permissions are the permitted additional boundary. The
versioned realm configuration carries an allow-list for exactly the three application roles above.
No account receives an additional `realm-management` role, and no provider, service or image is
added. If this built-in mechanism cannot satisfy the boundary, the task stops and returns to the
human before another mechanism or any additional authority is introduced.

ADR-0003-C16 is extended accordingly: the existing account-management, application-role and denial
checks remain, and a live check attempts every direct `realm-management` role mapping available to
the administrator. Each attempt must be refused and an independent privileged read must establish
that no mapping persisted. A successful HTTP response without a persisted mapping does not count as
a refusal. Every other rule and control of this decision is unchanged.

**Why.** The authorized local diagnostic on EKO-1-12 found that the administrator's assignment of
the excluded `view-authorization` role returned HTTP 204 and persisted, independently confirmed by
administrator and break-glass reads. This conflicts with the preventative denial required by
ADR-0003-C16 and with the prohibition on any account or group holding that role. Detection through
admin events or ADR-0003-C22 would leave the grant active and therefore cannot replace denial.

Keycloak's [Server Administration Guide](https://www.keycloak.org/docs/latest/server_admin/#_restrict_user_role_mapping)
documents per-role and per-client `map-role`/`map-roles` policies for restricting which roles an
administrator may assign. Its Users permission description says that user management permits role
mapping but does not select which roles may be mapped; those privileges must be defined per role or
per client role set. This establishes a candidate within the official image, not runtime proof that
it satisfies this decision.

**Options requiring a human choice.**

- **A — Accept this addendum (recommended).** Keep the six-role composite and all exclusions, and
  add the built-in allow-list boundary. This preserves preventative denial without new authority or
  components; its cost is additional versioned authorization policy and fresh denial evidence.
- **B — Reject it and require a different delegation model.** The current criteria remain stopped.
  A new decision must establish that model before implementation, with possible changes to the
  console-only and role-composite decisions.
- **C — Permit out-of-composite grants and rely on after-the-fact review.** This abandons the
  accepted exclusions and preventative security boundary, leaves privilege grants active until
  detected, and would require separate explicit deviations from ADR-0003-C16 and C22. It is not
  recommended.

### 2026-11-04 — Administrator password-reset events: audit fields without credential representation

**Status:** Accepted 2026-11-04 (repeated gate 1 of EKO-1-12, Issue #53; accepted by the human in the driving session, recorded on the Issue).

**What it changes.** On acceptance, ADR-0003-C17 has one narrow exception to its representation
rule, applying only to the administrator operation `PUT users/{id}/reset-password` recorded as an
`ACTION` admin event. That event may have no representation. It must still identify the acting
account, the affected account through its resource path, the operation and resource path, and the
time. No field of the event may contain a password or another credential value.

Every other account creation, change, enabling, disabling, deletion and application-role assignment
or unassignment event must still have a non-empty representation, acting account and time.
`adminEventsEnabled` and `adminEventsDetailsEnabled` remain true. The seven-day temporary-password
review continues to use the event's time, and the reviewer continues to read these events. No other
event type receives this exception. The paired ADR-0005 addendum of the same date is required so
that off-server shipping applies the same narrow rule.

**Why.** The authorized local diagnostic found no representation on reset-password `ACTION` events
while admin-event details were enabled and the other probed CREATE, UPDATE and DELETE events had
representations. The current ADR-0003-C17 wording therefore cannot be met by the observed behavior
of the official image through that setting alone. No accepted configuration that adds the missing
representation has been established.

This is security evidence, not merely observability convenience: an administrator can reach another
account by setting its password, so the reviewer needs a durable record of who changed whose
password and when. The narrow exception preserves that record. It does not preserve the request
representation, which describes a credential change and must never disclose the credential itself.

**Options requiring a human choice.**

- **A — Accept this addendum and its ADR-0005 pair (recommended).** Preserve actor, affected
  account, operation, resource path and time while explicitly allowing no representation for this
  one ACTION event. This keeps the audit and privacy duties without adding a component.
- **B — Reject the exception and preserve the existing representation requirement.** EKO-1-12
  remains stopped. A separate architecture and privacy decision must first establish a supported
  mechanism that supplies a useful, credential-free representation; no provider, image, version or
  custom extension is authorized or known to satisfy it by this assessment.

### 2026-11-06 — Custom Keycloak image for authentication-event detail filtering

**Status:** Accepted 2026-11-06

**Condition.** This addendum takes effect only if the human accepts ADR-0007 option A and its paired
ADR-0004 addendum of the same date. It does not select or implement A by itself.

**What it changes.** On acceptance, *Identity server product* receives a declared deviation for
EKO-1-12: the `keycloak` service uses a custom image built from the official Keycloak 26.8.1 image
with a custom `EventStoreProvider` and factory. The custom factory uses Keycloak's documented
same-ID, higher-order override of the built-in `jpa` factory. The custom store remains a
`JpaEventStoreProvider` subtype, removes non-excepted `details.code_id` before the inherited JPA
persist and subsequent local event delivery, and retains the inherited authentication/admin event,
query, and expiry behavior. It uses the existing Keycloak database and `EVENT_ENTITY` store; no
ordinary event listener, custom authenticator, added service, or new event store is substituted.

Every event type and audit field required by ADR-0005 *Retention*, every administrator/reviewer
permission, and every accepted local/off-server exception remains unchanged. Only non-excepted
`details.code_id` is removed. ADR-0007 supplies the filtering and runtime acceptance boundary.

**Compatibility and security boundary.** `EventStoreSpi` is internal and may change without prior
notice. Every Keycloak release or provider/image change requires review and fresh verification of
provider loading, selection, persistence, expiry, and recovery before deployment; the existing
major-version addendum rule remains unchanged. Provider code is unsandboxed and receives the server
process's privileges, so it is part of the trusted identity-image supply chain. No additional
Keycloak authority or application role is granted.

**Why.** ADR-0007's official 26.8.1 source assessment establishes that realm settings cannot filter
the field before built-in JPA and that an ordinary listener runs too late. It also establishes the
documented custom-provider override, session selection, JPA persistence, and expiry path above.
That is architectural direction only: no concrete provider or custom image has been built or run.

**Options requiring a human choice.**

- **A — Accept this addendum together with ADR-0007 option A and the paired ADR-0004 draft.** This
  permits the custom-image direction, with its internal-SPI and supply-chain costs, while retaining
  all required audit and privacy boundaries. Runtime proof remains mandatory.
- **B — Reject this addendum.** The official-image rule and EKO-1-12 STOP remain unchanged; no
  custom provider or image is authorized.

### 2026-11-02 — Session, logout, account-security, identity-page and refresh-lock policies

**Status:** Accepted 2026-11-02 (gate 1 of EKO-2-01, Issue #21, G-1 A through G-5 A).

**What it adds.** *Forward references* assigns EKO-2-01 the session and idle timeouts other than
the five-minute deactivation/role bound, logout, and the language, branding and wording of
Keycloak's pages. EKO-2-01 also receives the password policy, MFA and brute-force thresholds.
ADR-0005 makes the realm's SSO session maximum the retention bound for abandoned application
sessions and gives login transactions a one-hour bound. Issue #21's comment of 2026-10-23 adds a
case *How a request is verified* does not resolve: a refresh holder that dies must not strand its
session behind the per-session lock until logout. This addendum records the human's choices of
G-1 A, G-2 A, G-3 A, G-4 A and G-5 A from Issue #21.

From approval of this addendum:

- **Session limits (G-1 A).** The application session and the realm's SSO session have an idle
  limit of **30 minutes** and an absolute maximum of **10 hours**. The realm export records 1800
  seconds idle and 36000 seconds maximum. An accepted authenticated request is activity and extends
  only the idle deadline; it never extends the absolute maximum. A session works immediately before
  each deadline and is refused at and after it. ADR-0005-C8 therefore requires deletion of an
  abandoned application session and its encrypted tokens no later than 10 hours after creation;
  abandoned login transactions retain their separate one-hour bound. The access-token rules that
  enforce deactivation and role removal within five minutes are unchanged.
- **Logout (G-2 A).** Logout is an authenticated operation that deletes the application session and
  ends the Keycloak SSO session. Replaying the old application cookie receives 401, and a return to
  login cannot silently reauthenticate from the SSO session that logout ended. Ending the SSO
  session also ends its shared single-sign-on state for other clients; application-only logout is
  not sufficient.
- **Account security (G-3 A).** The realm requires MFA for every staff account, a password of at
  least **12 characters**, and a **15-minute** lock after **5** failed login attempts. The realm
  export records these selected values and the MFA requirement for existing and new staff accounts.
  Brute-force protection stays on, as *Network exposure* requires. The no-self-registration,
  temporary-password and reset rules are unchanged. Export assertions prove the selected
  configuration; they do not by themselves prove every runtime Keycloak behavior.
- **Keycloak pages (G-4 A).** Login, password-reset, required-action, lockout/error and MFA pages
  use **Polish wording**, the **Eko_CRM** name and restrained Eko_CRM branding. Default English
  replacements and pages that omit the application name do not meet the policy. Automated checks
  cover language, naming and customized-versus-default state; a human judges linguistic adequacy,
  wording in each state and visual acceptability. This is not a full accessibility, responsive-design
  or visual audit.
- **Refresh-lock release on holder death (G-5 A).** Renewal remains serialised per session across
  every backend process, with the five-second Keycloak call timeout and five-second waiter bound
  unchanged. The lock is a **session-level PostgreSQL advisory lock**, under a key distinct from
  the migration/backup advisory lock of ADR-0004. It is not a committed lease row and has no lease
  margin.
  - The holder takes the lock only after the transaction that reads the session and refresh token
    has ended. It keeps one database session checked out while the Keycloak call is in flight, but
    holds **no database transaction** across that call. Normal completion explicitly releases the
    lock and returns the connection; ending the holder's database session, including when its
    process dies, releases the lock automatically.
  - A waiter never blocks in a session-level advisory-lock wait and never pins a pooled connection
    while sleeping. It uses non-blocking lock probes in short database interactions, returns each
    connection between probes, and answers 503 when its existing five-second bound expires. It does
    not refresh itself. Thus one active refresh pins one holder connection; waiting requests pin
    none between probes.
  - Refreshed tokens become visible to waiters only after their storage transaction commits. A
    waiter never adopts incomplete token state. Death before Keycloak answers releases the lock and
    permits a later refresh of the same session. Death after Keycloak answered but before token
    storage completed retains the already accepted rotation consequence of *Unreachable*: the old
    refresh token may have been replaced, so a later refusal may delete the session and require
    login; it must not leave the lock held until logout.
  - ADR-0002's addendum of 2026-11-02 bounds every pool checkout in this path at 0.5 seconds. The
    holder-death test runs against real PostgreSQL and the running backend processes, kills the
    actual holder while its Keycloak call is in flight, and distinguishes lock release from merely
    observing that the killed request ended. It does not claim a detection bound for a network
    partition in which PostgreSQL has not yet detected the dead peer.

**New controls.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C24 | With a controlled clock, an application session works immediately before its 30-minute idle and 10-hour absolute limits and is refused at and after each; activity extends only the idle deadline. The realm export records SSO idle and maximum values of 1800 and 36000 seconds, and ADR-0005-C8 finds no abandoned session or encrypted tokens older than 10 hours and no login transaction older than 1 hour. |
| ADR-0003-C25 | Against running Keycloak, logout deletes the application session and ends the Keycloak SSO session; replaying the old application cookie gets 401, and login cannot silently reauthenticate from the ended SSO session. A contrast before logout accepts the same cookie and SSO session. Removing either session's termination as an independent mutation fails its assertion. |
| ADR-0003-C26 | The realm export declares MFA for all staff, a 12-character password minimum and a 15-minute lock after 5 failures. Assertions compare the selected values, and independently changing the password length, failure count, lock duration or removing the MFA requirement fails the corresponding assertion. These are configuration proofs, not a claim of complete runtime security behavior. |
| ADR-0003-C27 | Automated captures of every applicable login, password-reset, required-action, lockout/error and MFA page find Polish wording and the Eko_CRM name and reject default-English replacements or omitted naming; a human reviews linguistic adequacy, state wording and restrained visual branding, including Polish diacritics, long messages and a narrow mobile viewport. Human-only judgments are reported UNDECIDABLE until that review occurs. |
| ADR-0003-C28 | Against real PostgreSQL and the running backend processes, killing the actual refresh holder before its Keycloak answer releases its session-level advisory lock; a later refresh with Keycloak healthy succeeds, the same session remains usable, and repeated requests do not receive 503 solely because the holder died. Death before sending, while hanging, and after an answer but before token storage commits never exposes incomplete token state and never leaves the lock held until logout; the last case keeps the accepted refresh-rotation consequence. A contrast with release disabled prevents a new refresh, and removing holder-end release as a mutation fails the test through continued lock exclusion. Waiters hold no pooled connection between non-blocking probes and no lock transaction crosses the Keycloak call. |

Every other rule and control of this decision is unchanged. In particular, exactly three public
routes remain login start, login callback and status-only health; logout is not added to that list.
ADR-0005's retention and logging rules and ADR-0004's secret and exposure rules are unchanged.

**Options considered.**

| Question | Option | Cost | Closes off |
|---|---|---|---|
| Session limits (G-1) | **A. 30-minute idle, 10-hour maximum** (chosen) | Reauthentication after inactivity and after 10 hours. | Eight uninterrupted idle hours. |
| | B. 8-hour idle and maximum | Fewer interruptions but longer exposure on an unattended device. | A short idle bound within a workday. |
| Logout (G-2) | **A. End application and Keycloak SSO sessions** (chosen) | Ends shared SSO state for other clients too. | Silent reauthentication from the old SSO session. |
| | B. End only the application session | Other-client SSO survives, but returning to login can silently recreate an application session. | Logout that necessarily requires fresh credentials. |
| Account security (G-3) | **A. MFA for all staff; 12 characters; 15-minute lock after 5 failures** (chosen) | Enrolment and login friction; recovery must include MFA state. | Password-only staff access. |
| | B. Same password/lockout, no MFA | Simpler pilot but internet-facing login depends on the password alone. | A second factor for every staff account. |
| Keycloak pages (G-4) | **A. Polish wording, Eko_CRM naming and restrained branding** (chosen) | Custom page content and human language/visual review for each applicable state. | Unmodified default page maintenance alone. |
| | B. Default English wording and styling | Less work but a visible language and product-identity break for Polish staff. | A Polish Eko_CRM identity-server experience. |
| Refresh-lock release (G-5) | **A. Session-level advisory lock released when its holder ends; non-blocking waiter probes** (chosen) | One database session per active refresh remains checked out across the external call; PostgreSQL must observe the holder ending. Network-partition detection is not bounded here. | A committed lease that can strand a session until its expiry. |
| | B. Committed lease expiring no later than five seconds plus an approved margin | Requires a numeric margin, lease ownership/expiry handling and possible 503s until expiry; a dead holder must not later commit stale token state. | Immediate release when the holder process ends. |

**Why.** These choices settle the duties this decision expressly forwards to EKO-2-01 and the
holder-death duty forwarded by the human on 2026-10-23. The session-level lock uses PostgreSQL's
release-on-session-end behavior instead of adding lease expiry, while non-blocking probes prevent
waiters from consuming the pool that C18 needs. No earlier accepted rule or control is restated by
this addendum. The human approved G-1 A through G-5 A at gate 1 of EKO-2-01 on 2026-11-02
(Issue #21).

### 2026-11-12 — One login theme in the custom image; the OTP secret as a Keycloak-held staff credential

**Status:** Accepted 2026-11-12 (repeated gate 1 of EKO-2-01, Issue #21; accepted by the human in the driving session with every recommended option — G-A A, G-B A, G-C A, G-D A, G-E A, G-F outside EKO-2-01 — recorded on the Issue).

**Condition.** This addendum is drafted for gate 1 of EKO-2-01 (Issue #21). On 2026-11-12, in the
driving session, the human chose to deliver G-4 A ("restrained Eko_CRM branding") through a custom
login theme baked into the existing custom image. That is the Architect's delta check, Q-1 = B.
The choice in conversation does not accept this text. The addendum takes effect only if the human
accepts it together with the ADR-0004 addendum of the same date and the ADR-0005 addendum of the
same date.

**What it changes.**

The addendum of 2026-11-06 permits exactly one addition to the official Keycloak 26.8.1 image: the
event-store provider. *Identity server product* otherwise still names the official image. On
acceptance, the custom image may additionally carry **one login theme**, and nothing else is added
by this addendum. This is a declared deviation from *Identity server product*. Every boundary of the
2026-11-06 addendum stays unchanged.

- **What the theme may contain.** One theme directory, of type `login` only. It may contain only
  these files:
  - its `theme.properties`;
  - FreeMarker templates (`*.ftl`);
  - one Polish message file;
  - CSS files;
  - PNG images.

  It extends one parent theme shipped in the same official image. The theme adds no Java class, JAR,
  provider, JavaScript file, `scripts` entry in `theme.properties`, inline `<script>` element,
  HTML event-handler attribute, SVG, font file or other executable or active content.
- **No remote resources.** No theme file references another origin, whether by an absolute or
  protocol-relative URL, a CSS `@import`/`url()` pointing outside the theme's own resources, or a
  web font. Every page the theme renders loads only Keycloak's own resources from `<auth-host>`.
- **Templates are server-side code in effect, so they are restricted.** An overridden template:
  - uses none of FreeMarker's `?new`, `?api`, `?eval`, `?interpret` or `?no_esc`;
  - leaves Keycloak's escaping of every user- or request-derived value in place.

  A message key is overridden in preference to a template. A template is overridden only when the
  required Polish wording, the Eko_CRM name or the branding cannot be achieved through messages and
  CSS alone.
- **Polish only.** The theme declares Polish as its only locale and carries only a Polish message
  file. The application realm is localized with Polish as its only supported and default locale. No
  language selector is offered.
- **Selection.** The theme is selected in the versioned realm export under `identity/`: the
  application realm's `loginTheme` names it, and the realm's display name is "Eko_CRM". The account,
  admin and e-mail themes of the application realm, and every theme of the master realm, stay at the
  defaults of the image. A theme selected only in a console, or selected server-wide by a server
  option, is a defect under *Identity server product* ("a realm setting changed only in a console
  is a defect").
- **Upgrade review duty.** The theme overrides templates of its parent, and the parent changes with
  Keycloak releases without notice. Every change of the base image version (patch releases
  included), and every change to the theme, requires a review before deployment:
  - Compare each overridden template and each overridden message key with the parent's version in
    the new image.
  - Record the outcome, naming the Keycloak version it was reviewed against, in a versioned review
    record under `identity/`, outside the directory copied into the image.

  An image whose base version differs from the last reviewed version is not released. The existing
  major-version addendum rule and the provider re-verification duty of the 2026-11-06 addendum are
  unchanged and run in addition.
- **The OTP secret is a staff credential held by Keycloak.** G-3 A requires MFA for every staff
  account. Each enrolled account therefore has a one-time-password credential: its shared secret,
  and the algorithm metadata and label Keycloak keeps with it. Keycloak's database holds it; nothing
  else does.
  - It joins the password hash under *Staff personal data* (Keycloak row) and PD-S1 of ADR-0005.
  - Under *Identity server product* it is never in the realm export.
  - The application never receives, stores or logs it, and neither does any token the application
    holds.
  - No stored event, admin-event representation or container log contains the secret or a one-time
    code.
  - ADR-0003-C17's rule that "no stored representation holds a password value" applies to it
    equally.
- **MFA is enforced by the realm, not by the backend.** The backend verifies tokens exactly as *How
  a request is verified* states. This addendum adds no authentication-method claim check, and no
  claim, to the application's tokens. K-02's claim set is unchanged.
- **Recovery of a lost authenticator.** Only an administrator recovers a lost authenticator: they
  remove the account's OTP credential in Keycloak's console, which is a stored admin event, and the
  user enrols a new one at their next login on Keycloak's pages. The removal follows the hand-over
  rule of *Password reset*:
  - it is done only right before the user logs in;
  - the user's identity has been confirmed in person, or in a call the administrator makes to a
    phone number the company already holds for that person, never to an incoming caller.

  An account whose OTP credential was removed and has not been re-enrolled 7 days after the removal
  is disabled by the administrator, as for an unused temporary password.

Every other rule and control of this decision is unchanged. In particular:
- the closed public-route list;
- the custom-image provider boundary of 2026-11-06;
- the no-identity-provider rule;
- the account-console exposure rule.

**New controls.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C29 | A static check reads the repository's theme directory and the same directory inside the built custom image. It confirms all of the following, and a one-violation fixture of each kind fails naming the file: both hold the same files byte for byte; every file is one of `theme.properties`, `*.ftl`, the single Polish message file, `*.css` or `*.png`; `theme.properties` declares type `login`, one parent shipped in the image and Polish as its only locale, and no `scripts`; no file contains `<script`, an HTML `on…=` event attribute, an absolute or protocol-relative URL, a remote `@import`/`url()`, or one of `?new`, `?api`, `?eval`, `?interpret`, `?no_esc`. The fixtures are an added `.js` file, an SVG, an inline script, a remote font URL and `?no_esc` in a template. The unmodified theme passes the same check. |
| ADR-0003-C30 | The realm export's application realm names the theme in `loginTheme`, has internationalization enabled with Polish as the only supported locale and the default locale, has display name "Eko_CRM", and sets no account, admin or e-mail theme; the master realm sets no theme. Against the running composition, the login page served through the public listener comes from the theme and declares Polish as its language. Contrast: with `loginTheme` removed as the only change, the same request returns the parent's page and the check fails. |
| ADR-0003-C31 | The Keycloak version of the custom image's base (`identity/Dockerfile`) equals the version named by the latest entry of the theme's review record, and that entry lists every overridden template and message key present in the theme. Changing only the base version, or adding only an overridden template without a matching entry, fails the check. |
| ADR-0003-C32 | Against a running Keycloak, a synthetic account enrols an OTP credential, and a privileged read confirms that the credential exists. Then an account holding only `administrator` removes it, and the account's next login requires a new enrolment. Throughout, the realm export, every stored application- and master-realm event and admin-event representation, the Keycloak and backend container logs, and the application database contain neither the OTP secret nor any one-time code used. The removal is a stored admin event naming the acting account, the affected account and the time. Planting the secret value into a copy of any inspected source fails the check, which proves the scan reads that source. |

**Options considered.**

| Option | Cost | Closes off |
|---|---|---|
| **A. One restricted login theme in the custom image, selected by the realm export** (the human's direction of 2026-11-12, pending acceptance) | Template maintenance on every Keycloak release; a review record; an image change that re-triggers provider verification; templates are reviewed as server-side code. | Unmodified default pages; branding through bind-mounted or volume-held files. |
| B. Built-in Polish messages, `localizationTexts` and display name only, with no theme files | Text-only branding; no logo or colours. | Visual Eko_CRM branding on Keycloak's pages. |
| C. A theme carried in a provider JAR | The same review duty, plus a second JAR in the provider directory and the unsandboxed-provider supply-chain boundary for non-code content. | Keeping theme content outside `providers/`. |

**Why.** G-4 A was accepted with restrained branding, and the human requires visual branding that
messages alone cannot provide. The 2026-11-06 addendum admits only the provider, so a theme in the
same image needs its own declared deviation. The restrictions keep the addition to passive content
served from Keycloak's own origin. They also make the parent-template drift that each Keycloak
release can introduce a recorded review instead of a silent breakage. G-3 A creates a new
Keycloak-held credential that the staff-data inventory and the event/log rules do not name. Recording
it here prevents an implementation from treating it as anything other than a credential.

**Options requiring a human choice.**

- **A — Accept this addendum with the ADR-0004 and ADR-0005 addenda of 2026-11-12.** This permits
  the theme under the boundaries and controls above and records the OTP credential and its recovery
  rule.
- **B — Reject it.** The official-image rule outside the provider remains. G-4's branding is then
  delivered as option B above (text only), or G-4 returns to the human.

### 2026-11-16 — Logout without an application role; CRM-data refusal by default

**Status:** Accepted 2026-11-16 (gate 1 of EKO-2-02, Issue #22).

**What it changes.** *Roles* denies every API operation to an authenticated account with none of
the three roles, logout included. Such a session therefore cannot be ended by its user. It lives
until the idle limit and gains any role granted in that window at its next refresh. *Roles*
also denies an administrator-only account every operation on customers, visits, notes, actions
or dashboards, but does not say where that is enforced. From this date:

- **Logout needs no application role.** `POST /api/auth/logout` is the only API operation an
  authenticated account with none of `rep`, `manager`, `administrator` may call. It still
  requires a session resolved and verified as *How a request is verified* says, the `Origin`
  rule of *Browser flow* and the termination rules of the addendum of 2026-11-02. Every other
  operation outside the three session-exempt routes answers 403 to such an account, the session
  read included. Adding an operation to this role-free list is a change to this decision,
  recorded as an addendum.
- **CRM-data refusal is the default.** The application-wide access dependency refuses (403)
  every operation outside the session-exempt routes to a caller holding neither `rep` nor
  `manager`, unless the operation is marked non-CRM. A non-CRM operation reads or changes none
  of customers, visits, notes, actions or dashboards and returns no data derived from them.
  An operation without the mark is CRM-data class, whether it is added later, injected by a
  test, or declares no dependency of its own. At this date the non-CRM operations are
  `GET /api/auth/session` and `POST /api/auth/logout`.
- **Who marks, and how.** An operation is marked non-CRM only by the human at gate 1 of the task
  that adds or changes it, on the Architect's impact map, which names the operation and why it
  is non-CRM. The role-free list and the non-CRM list are each one closed constant of (method,
  path) entries in `backend/app/main.py`, beside the session-exempt list. Building the
  application fails when an entry is not served, when an entry's path is session-exempt, or when
  the role-free entry is not also non-CRM. The dependency matches the served route object by
  identity. No route attribute, setting, environment value or request input adds to either list.
- **Three classes, disjoint.** The session-exempt list holds exactly the three routes of the
  addendum of 2026-10-28, and neither logout nor any non-CRM operation joins it. The role-free
  list holds exactly logout. The non-CRM list holds the operations marked as above.
- **ADR-0003-C5 reads:** A test walking every API operation other than the start of a login,
  the login callback and the health route (this exemption list is held in the test explicitly)
  makes these checks:
  - with a verified token holding none of `rep`, `manager`, `administrator` (including one
    holding realm roles with those names), every operation answers 403 except logout, which ends
    the session;
  - with only `administrator`, every operation outside the non-CRM list held in the test answers
    403, including an operation planted by the test that declares no dependency of its own;
  - with `manager` and `administrator`, every operation answers as with `manager` alone;
  - the role-free list and the non-CRM list in the application equal the lists held in the test,
    and neither shares a path with the session-exempt list.

Every other rule and control of this decision is unchanged. In particular, the session-exempt
list holds exactly three routes, ADR-0003-C4 and C23 are unchanged, and logout is not served
without a session.

**Why.** A session that its user cannot end, and that silently gains a role granted later, is a
security effect, not a usability gap (EKO-2-02 Security Auditor finding B-01). Ending a session
grants no data, so it is the one operation exempted from the no-role refusal. An exclusion that
each route must remember fails open on the first route that forgets it (EKO-2-02 Reviewer
finding R-01). Making refusal the default means the next CRM route is refused, not served.
Restating ADR-0003-C5 and the *Roles* no-role bullet is a declared deviation. It follows the
precedent of this decision's addendum of 2026-10-28 on ADR-0003-C4. It supersedes gate-1
decision OQ-1 A of EKO-2-02 (2026-11-06), whose exemption reading it keeps as text. Approved by
the human at gate 1 of EKO-2-02 on 2026-11-16 (Issue #22).

### 2026-11-17 — Record ownership of customers; the access decision before the request body

**Status:** Accepted 2026-11-17 (gate 1 of EKO-3-01, Issue #195).

**What it adds.** *Roles* and the addendum of 2026-11-16 decide who may reach CRM data at all,
but not which records a caller may reach, nor where that rule is enforced. From this date:

- **Owner.** Every customer has one owner, the subject identifier of the caller that created it,
  taken from the caller value and stored as received. A request value never sets it. Creating a
  customer requires `rep`; a caller with `manager` and without `rep` is refused (403) and nothing
  is stored. A caller without `manager` reads only customers it owns; a caller with `manager`
  reads every customer. A customer's contacts are reached only through it.
- **Where it is enforced.** One `domain` function turns the caller value into a visibility scope
  and decides creation. Every `data` function that reads or changes rows of an owned table takes
  that scope as a required argument with no default and applies it in the statement that selects
  by identifier. No `data` function serving a request reads an owned table without it. `api`
  passes the caller value inward and decides nothing about ownership. Row-level security is not
  used. The owned tables at this date are the customer table and its contact table; a later task
  adding an owned record names its tables and owner rule at its gate 1.
- **Outside the scope means missing.** A record outside the caller's scope is answered exactly
  as a well-formed identifier that exists nowhere: the same status, body and headers other than
  `Eko-Correlation-Id`. A malformed identifier may be refused on its own terms.
- **Access first.** For every operation, the access dependency's answers (401, 503, the `Origin`
  refusal, the role refusals) are given whatever the request body holds, a body that is not valid
  JSON included; a request the dependency refuses is never answered 422 or 400.
- **New controls ADR-0003-C33, C34 and C35** (table below).

Every other rule and control of this decision is unchanged. The session-exempt, role-free and
non-CRM lists are unchanged; no customer operation is marked non-CRM.

**Why.** The brief makes the ownership rule a server-side guarantee (ACC-4, PRH-4). A rule that
each route must remember fails open on the first route that forgets it (EKO-2-02 Reviewer
finding R-01), and a denial computed after the record was loaded makes "not yours" and "missing"
depend on two branches staying identical. FastAPI decodes a JSON body before it solves the
access dependency, so without the access-first rule the first route with a body would answer an
unauthenticated request 422 against *How a request is verified*. This adds rules and controls
and restates none, so it is not a deviation. Approved by the human at gate 1 of EKO-3-01 on
2026-11-17 (Issue #195).

**New controls.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C33 | For every operation that names an owned record by identifier, a caller holding `rep` without `manager` that does not own the record gets an answer equal to the answer for a well-formed identifier that exists nowhere (status, body, and headers other than `Eko-Correlation-Id`), containing no field value of the record, while its owner and a caller holding `manager` get the record; every list answers a caller holding `rep` without `manager` exactly the records it owns and a caller holding `manager` all of them; a create stores the caller's subject as owner whatever owner the request names, and a caller holding `manager` without `rep` is refused and stores nothing. |
| ADR-0003-C34 | A test walking every API operation that accepts a request body sends, without a session cookie, with a foreign `Origin`, with a role-less session and with an administrator-only session, a body that is not valid JSON and a body that fails validation; each answer equals the answer the same request gets with a valid body (401, 403 `origin refused`, 403 `not permitted`), and nothing is stored. |
| ADR-0003-C35 | Every function under `backend/app/data/` that reads or changes rows of an owned table takes a visibility scope as a required parameter with no default; a fixture function on an owned table without one fails the check, and no module outside `backend/app/data/` refers to an owned table. |

**Added at gate 2 of EKO-3-01 (2026-11-19).** The human decided these at gate 2 of EKO-3-01
([PR #198](https://github.com/TanerCRB/Eko_CRM/pull/198), Issue #195); they add rules and restate
none.

- **A role field on a strict route (Invariant Guardian finding G-01, decision A of 2026-11-18).**
  On a route that refuses unknown fields, a role field is refused (422) and never honoured.
- **The cost of a request body (Reviewer finding R-01 and Security Auditor finding B-01; decision
  A of 2026-11-18 and the two decisions D of 2026-11-18).** The rules that bound what the first
  body-accepting operation costs, as built in EKO-3-01:
  - A request body is limited to 2 MiB. The limit is checked after the access decision and before
    the body is decoded, so a refused caller keeps the access answer: a stated length past the
    limit is refused before any byte is read, and a body counted past it while it arrives is cut
    off. The answer is 413 and nothing is stored. The application refuses to build when the
    largest valid request body is larger than the limit.
  - Each text field of a request model has a raw-length cap applied before trimming and Unicode
    normalisation; the limits counted on the NFC form stay the real bounds.
  - A 422 for a rejected request keeps the shape `{"detail": [...]}`. Each error carries only
    `type`, `loc`, `msg` and `ctx`, never `input`; every text in it is cut to 200 characters, and
    it names at most 50 errors.
  - Unknown keys in a request model are answered with one `extra_forbidden` error per model,
    naming the first unknown key in body order, while the known fields keep their own errors. The
    model validator that does this runs in `mode="wrap"`. The second decision D named a
    `mode="before"` validator; `wrap` is recorded because a `before` validator cannot keep the
    known fields' errors, which the same decision requires.
  - When a 422 body cannot be encoded as UTF-8 (a lone surrogate), it is answered as an
    ASCII-escaped 422, not a 500. No current request model reaches this branch; it stays as a guard
    against a library change.

### 2026-11-20 — A list narrowed within the visibility scope; ADR-0003-C33 restated

**Status:** Accepted 2026-11-20, as a declared deviation (gate 1 of EKO-3-04, Issue #215).

**What it adds.** The addendum of 2026-11-17 decides where the visibility scope comes from and
where it is applied, but not what a request value that narrows a list may do. From this date:

- `OwnedBy` and `AllRecords` are built only by the `domain` function of *Where it is enforced*,
  from the caller value. A request value never becomes a visibility scope.
- A list operation may take request values (a search term, an owner filter) that select records
  within the scope. The `data` function applies them in the same statement as the scope, joined
  by AND.
- An owner filter is 1 to 255 characters, each in U+0021..U+007E, compared byte-wise and never
  trimmed, folded or normalised. Outside that form it is refused (422) on its form alone, never
  depending on whether that subject exists. A caller holding `rep` without `manager` gets its
  scope intersected with the filter: another subject, existing or not, gives the answer of a
  search that matches nothing.

**What it restates.** ADR-0003-C33's clause "every list answers a caller holding `rep` without
`manager` exactly the records it owns and a caller holding `manager` all of them" reads: "every
list given no search or filter answers a caller holding `rep` without `manager` exactly the
records it owns and a caller holding `manager` all of them; a list given a search or filter
answers exactly the records of that set which the search or filter selects, so a caller holding
`rep` without `manager` is never answered a record it does not own, and its answer to a search or
filter that selects only another owner's records equals its answer to one that selects no record
at all (status, body, and headers other than `Eko-Correlation-Id`)". The rest of C33 is
unchanged.

**New control ADR-0003-C36** (table below). Every other rule and control of this decision is
unchanged.

**Why.** C33's letter fails on every searched or filtered list even when the scope holds. A
filter that replaced the scope would widen a rep's list by a request value (PRH-4). Restating an
accepted control is a declared deviation. It follows the precedent of the addenda of 2026-10-28
(C4) and 2026-10-29 (C9). Approved by the human at gate 1 of EKO-3-04 on 2026-11-20
(Issue #215).

**ADR-0003-C36 and ADR-0003-C33 restated.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C36 | Under `backend/app/`, an `OwnedBy` or `AllRecords` value is constructed only in `backend/app/domain/ownership.py`; a fixture module elsewhere under `backend/app/` that constructs either fails the check. |
| ADR-0003-C33 (restated) | As in the addendum text above: the unfiltered list as before; a searched or filtered list answers only records of the caller's scope that the search or filter selects, and a rep's answer to a search or filter that selects only another owner's records equals its answer to one that selects nothing (status, body, and headers other than `Eko-Correlation-Id`). |

### 2026-11-22 — The staff display-name copy: its items, written at login, never an authority; the retention sweep's reference read; ADR-0003-C35 restated

**Status:** Accepted 2026-11-22, as a declared deviation (gate 1 of EKO-3-08, Issue #216).

**What it adds.** *Staff personal data* names the display-name copy but not what else it holds
or what it may decide. From this date:

- The Application row of *Staff personal data* reads, for the copy: the subject identifier; the
  display name, the verified access token's `name` claim or none, in NFC; whether that login's
  token held `rep`; the instant of that login. Nothing else of the token is kept in it.
- The copy is written only by the login callback, after every check of *Browser flow* has passed,
  in the same database transaction as the new session; a refused callback writes nothing and a
  token refresh does not write it. One subject has one copy; a later login replaces its items.
- The copy is never an authority. No caller value is built from it, and no role check,
  visibility scope, ownership decision or access answer reads it. Every operation decides from
  the token verified for that request. Its role item only selects the entries of the
  manager-only list of reps.
- The copy table is not an owned table.

**What it restates.** The addendum of 2026-11-17, *Where it is enforced*: "Every `data` function
that reads or changes rows of an owned table takes that scope as a required argument with no
default" reads: "... with no default, except a function on the closed system-read list. A
function on that list reads an owned table only to test whether a row refers to a subject,
returns no column of an owned table, and is reached from no module under `backend/app/api/` or
`backend/app/auth/`. At this date the list holds only the deletion of display-name copies that no
referring record keeps (ADR-0005 addendum of the same date). Adding a function to it is a gate-1
decision of the task that adds it, on the Architect's impact map." `OwnedBy` and `AllRecords`
stay built only from a caller value. ADR-0003-C35 is restated (table below).

**New control ADR-0003-C37.** Every other rule and control of this decision is unchanged; the
session-exempt, role-free and non-CRM lists are unchanged.

**Why.** The 180-day rule needs the last-login instant and the list of reps needs the `rep`
role of the last login, and neither was in the inventory. A stored role that some later code
read as a caller's role would let a database row grant a right the identity server withdrew.
The retention run has no caller, so it cannot hold a scope, and making one for it would make
"all records" obtainable without a caller. Restating an accepted rule and control is a declared
deviation, following the addenda of 2026-10-28 (C4) and 2026-11-20 (C33). Approved by the human
at gate 1 of EKO-3-08 on 2026-11-22 (Issue #216); the text is that of
[`EKO-3-08-staff-display-name-copy-adr0003-adr0005-addendum-draft-2026-11-22.md`](EKO-3-08-staff-display-name-copy-adr0003-adr0005-addendum-draft-2026-11-22.md).

**ADR-0003-C35 restated and ADR-0003-C37.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C35 (restated) | Every function under `backend/app/data/` that reads or changes rows of an owned table takes a visibility scope as a required parameter with no default, or is on the closed system-read list held in the check; the list in the check equals the list held in the test; a fixture function on an owned table with neither fails, a listed function that returns a column of an owned table fails, and a listed function imported by a module under `backend/app/api/` or `backend/app/auth/` fails; no module outside `backend/app/data/` refers to an owned table. |
| ADR-0003-C37 | After `alembic upgrade head` the copy table has exactly the columns of the subject, the display name, the `rep` item and the last-login instant; a refused login callback leaves it unchanged; a copy rewritten in the database to the opposite `rep` item, or to any role, changes no answer of any operation for that subject, its session read included. |

### 2026-11-24 — A create refused by a company-wide unique constraint; the reference for an all-records caller

**Status:** Accepted 2026-11-24 (gate 1 of EKO-3-03, Issue #252).

**What it adds.** The addendum of 2026-11-17 decides what a caller may read, not what a refused
write may tell it. From this date, for a create refused because the database's unique
constraint on `customer.nip` refused its insert:
- the refusal is decided by that constraint, never by a read made before the insert;
- every caller holding `rep` without `manager` gets one answer, whoever owns the stored customer,
  the caller included. It is equal in status, body and headers other than
  `Eko-Correlation-Id`, and tells only that the value is taken;
- a caller whose visibility scope is all records also gets the stored customer's identifier. It
  is read after the refusal by a `data` function that takes that scope as a required parameter
  and applies it in its statement. The `domain` function of *Where it is enforced* decides,
  from the caller value, whether a caller gets it.
No function is added to the closed system-read list. **New control ADR-0003-C38** (table
below).

Every other rule and control of this decision is unchanged.

**Why.** A company-wide constraint necessarily tells a rep that a value exists outside its
scope. CUS-6 accepts exactly that one fact (gate-1 G-3), so it is written down as the only
disclosure, rather than left as an unstated exception to *Outside the scope means missing*.
Approved by the human at gate 1 of EKO-3-03 on 2026-11-24 (Issue #252); the text is that of
[`EKO-3-03-nip-uniqueness-contract-step-adr0002-adr0003-adr0004-adr0005-addendum-draft-2026-11-24.md`](EKO-3-03-nip-uniqueness-contract-step-adr0002-adr0003-adr0004-adr0005-addendum-draft-2026-11-24.md).

**ADR-0003-C38.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C38 | A test stores a customer with NIP N for rep A. A create with N by rep B, and by rep B for B's own customer holding M, answers 409 with equal status, body and headers other than `Eko-Correlation-Id`, and the body holds no identifier, subject, field value, count or NIP. The same create by a caller holding `rep` and `manager` answers the same status and body plus `existing_customer_id`, which `GET /api/customers/<id>` resolves to the stored customer under that caller. A caller holding `manager` without `rep` gets 403 whether N is taken or not, and nothing is stored. Of two overlapping creates with N, one is stored and the other gets the 409. |

### 2026-11-25 — Customers loaded by the operator seed: the owner the operator names; ADR-0003-C19 restated

**Status:** Accepted 2026-11-25, as a declared deviation (gate 1 of EKO-3-06, Issue #258).

**What it adds.** The addenda of 2026-11-17 and 2026-11-20 decide the owner of a customer a
caller creates. They do not decide the owner of a customer that no caller creates. From this
date:

- The operator seed (`backend/app/seed.py`, ADR-0004 addendum of the same date) creates
  customers owned by subjects the operator names. A named subject is judged on the owner form of
  the addendum of 2026-11-20 alone, never on whether an account holds it, and is stored as
  received.
- The creation scope for such a subject is built by one function of
  `backend/app/domain/ownership.py`, the operator creation scope. Only `backend/app/seed.py`
  imports it. No module under `backend/app/api/` or `backend/app/auth/`, nor
  `backend/app/main.py` or `backend/app/worker.py`, reaches it.
- The seed builds no caller value and assumes no role. It calls no Keycloak interface and neither
  reads nor writes the display-name copy.

**What it restates.**

- The addendum of 2026-11-17, *Owner*: "Every customer has one owner, the subject identifier of
  the caller that created it, taken from the caller value and stored as received" reads: "...
  taken from the caller value, or, for a customer the operator seed loads, the subject the
  operator names for it, and stored as received". "A request value never sets it" is unchanged.
- The addendum of 2026-11-20: "`OwnedBy` and `AllRecords` are built only by the `domain`
  function of *Where it is enforced*, from the caller value" reads: "... from the caller value,
  except the operator creation scope, which builds an `OwnedBy` from a subject the operator names
  and is reached only from the operator seed". The addendum of 2026-11-22's "stay built only
  from a caller value" is read the same way. ADR-0003-C36 is unchanged.
- ADR-0003-C19 is restated (table below).

**New control ADR-0003-C39.** Every other rule and control of this decision is unchanged. The
closed system-read list, the session-exempt, role-free and non-CRM lists are unchanged.

**Why.** SEED-1 needs customers that real reps' logins see (C-2 A), and no rep is logged in when
the operator loads them. Making up a caller for each subject would put into the process a
caller value that no identity server asserted, which *Roles* forbids. A scope built from an
operator value and reachable from one entry point keeps every request path deciding from the
verified token. Restating an accepted rule and control is a declared deviation, following the
addenda of 2026-11-20 (C33) and 2026-11-22 (C35). Approved by the human at gate 1 of EKO-3-06 on
2026-11-25 (Issue #258); the text is that of
[`EKO-3-06-operator-seed-adr0003-adr0004-adr0005-addendum-draft-2026-11-25.md`](EKO-3-06-operator-seed-adr0003-adr0004-adr0005-addendum-draft-2026-11-25.md).

**ADR-0003-C39 and ADR-0003-C19 (restated).**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C39 | Under `backend/app/`, the operator creation scope function of `backend/app/domain/ownership.py` is imported only by `backend/app/seed.py`; a fixture import of it from a module under `backend/app/api/`, `backend/app/auth/`, from `backend/app/main.py` or `backend/app/worker.py` fails the check; a seed run with three named subjects stores each share with exactly its named subject as `customer.owner_subject`, refuses a subject outside the owner form before any write, succeeds with Keycloak unreachable, and leaves `staff_display_name` byte-equal. |
| ADR-0003-C19 (restated) | On the PostgreSQL server, Keycloak's database role and the application's database role each have a connection limit greater than zero, Keycloak's configured `db-pool-max-size` does not exceed its role's limit, the backend's configured workers × (pool size + max overflow) plus the background jobs' pools plus one migration connection plus one connection of the operator seed does not exceed the application role's limit, and the two limits together are below `max_connections` minus `superuser_reserved_connections`; a seed run holds at most one connection to the application database. |

### 2026-11-26 — Changing a customer; a change refused by the NIP unique constraint; the archived state is a filter, never a scope; ADR-0003-C33 restated

**Status:** Accepted 2026-11-26, as a declared deviation (gate 1 of EKO-3-05, Issue #253).

**What it adds.** The addendum of 2026-11-17 decides who reads and who creates a customer, not
who changes one, and the EKO-3-03 addendum (C38) decides what a create refused by the unique
constraint on `customer.nip` tells its caller, not what a refused change tells it. From this
date:

- Editing, archiving and restoring a customer take the visibility scope: a caller holding
  `manager` changes every customer, with or without `rep`; a caller holding `rep` without
  `manager` only those it owns. Creation still needs `rep`. A change never sets or alters the
  owner; changing it is reassignment (EKO-3-07).
- The `data` function that writes a change applies the scope in the statement that writes the
  row; a customer's contacts are changed only through a customer selected under the scope.
- A change never writes the dataset key of the EKO-3-06 addendum: a seeded customer keeps its
  key through an edit, an archive and a restore, so the operator seed adds nothing for it. The
  operator creation scope is a creation scope only; no change is made with it, and the seed
  changes no stored customer and writes no archived state.
- The archived state is a value of the record, never part of a visibility scope. A list selects
  by state as a request value within the scope, joined by AND; with no state given it selects
  active customers. An archived customer stays in its owner's and the manager's scope and is read
  by identifier as an active one is.
- For an operation naming a record by identifier, a record outside the scope gets the not-found
  answer whatever its state; a state-dependent answer is given only inside the scope, judged on
  the row the scoped statement selected, in the transaction that writes it.
- An edit refused because the unique constraint on `customer.nip` refused its write is answered
  as the EKO-3-03 addendum answers a refused create: decided by the constraint, never by a read
  before the write; one answer for every caller holding `rep` without `manager`, whoever holds
  the NIP, the caller included; the holder's identifier added only for a caller whose visibility
  scope is all records, read after the refusal under that scope. A caller holding `manager`
  without `rep` gets it too. An edit keeping the customer's own NIP is not refused. The NIP is
  judged only for a record inside the scope and in a state that may be changed: the access
  decision, then the body, then the scope, then the state, then the constraint. An archived
  customer keeps holding its NIP.

**What it restates.** ADR-0003-C33's list clause, as restated on 2026-11-20, reads: "every list
given no search or filter other than the default state answers a caller holding `rep` without
`manager` exactly the active records it owns and a caller holding `manager` all active records;
a list given the state that selects every state, and no other search or filter, answers them
every record it owns, and all records, respectively; a list given a search or filter answers
exactly the records of that set which the search or filter selects, so a caller holding `rep`
without `manager` is never answered a record it does not own, and its answer to a search or
filter that selects only another owner's records equals its answer to one that selects no record
at all (status, body, and headers other than `Eko-Correlation-Id`)". The rest of C33 is
unchanged.

**New controls ADR-0003-C40 and ADR-0003-C41** (table below). ADR-0003-C38 and the EKO-3-03
addendum text, and ADR-0003-C39 and the EKO-3-06 addendum text, are unchanged. Every other
rule and control of this decision is unchanged; the session-exempt, role-free and non-CRM lists
are unchanged, no change operation is marked non-CRM, and no function is added to the closed
system-read list.

**Why.** ACC-5 has the manager edit any rep's customer, and C-2 A and C-3 A have the manager
archive and restore any customer. The manager may hold no `rep`, so the creation rule cannot be
the change rule. A state folded into the scope would let a request value widen it (PRH-4). A
state or NIP answer given before the scope would tell a rep that another rep's customer exists
(ACC-8). CUS-6 accepts one disclosure, that a NIP is taken; an edit reaching the same constraint
must disclose no more than a create does. A change that cleared a seeded customer's dataset key
would make the next seed run load it again. C33's letter fails on a default-active list where the
rule holds. Restating an accepted control is a declared deviation, following the addenda of
2026-11-20 (C33) and 2026-11-22 (C35). Approved by the human at gate 1 of EKO-3-05 on
2026-11-24 (D-1) and, as revised after the EKO-3-03 and EKO-3-06 merges, on 2026-11-25 (D-6) and
2026-11-26 (D-8) (Issue #253); the text is that of
[`EKO-3-05-changing-customers-archived-state-adr0003-adr0004-addendum-draft-2026-11-24.md`](EKO-3-05-changing-customers-archived-state-adr0003-adr0004-addendum-draft-2026-11-24.md).

**ADR-0003-C40, ADR-0003-C41 and ADR-0003-C33 (restated).**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C40 | A test stores customer X with NIP N for rep A, and customers Y of rep A and Z of rep B, neither holding N. Rep A's edit of Y setting N and rep B's edit of Z setting N answer 409 with status, body and headers other than `Eko-Correlation-Id` equal to each other and to EKO-3-03's refused create, and the body holds no identifier, subject, field value, count or NIP; the edit of Y setting N by a caller holding `manager` with `rep`, and by one holding `manager` without `rep`, answers the same status and body plus `existing_customer_id`, which `GET /api/customers/<id>` resolves to X under that caller; after each refused edit the edited customer's row and contacts are byte-identical; an edit of X that keeps N succeeds; with X archived the same edit of Y is still refused; with Y archived the owner's edit setting N answers `{"detail":"restore it first"}`, and a rep's edit of another rep's customer setting N answers the missing-identifier 404; of two overlapping edits setting N on two customers, one is stored and the other gets the 409. |
| ADR-0003-C41 | For every operation that changes an owned record named by identifier (at this date: edit, archive and restore of a customer): a caller holding `manager`, with or without `rep`, changes a customer of any owner; a caller holding `rep` without `manager` changes its own; administrator-only and role-less callers get 403 and nothing changes; a rep's change of another owner's customer, active or archived, and with a body whose NIP another customer holds, answers equal to the same change on a well-formed identifier that exists nowhere (status, body, headers other than `Eko-Correlation-Id`), gives no state-dependent or NIP-taken answer, and leaves that customer's row and contacts byte-identical; after any change by any caller the owner and the dataset key are the stored ones, shown on a customer that holds a dataset key; a seed run over a seeded customer that was edited and archived adds nothing and leaves its row and contacts byte-identical; the scope is applied in the statement that writes the row, so removing it from that statement alone, with any scoped read kept, fails a test or is recorded as a redundant layer by QA. |
| ADR-0003-C33 (restated) | As in the addendum text above: with no filter other than the default state, a rep gets exactly its own active customers and the manager all active customers; with the every-state value, exactly its own and all customers; a searched or filtered list answers only records of the caller's scope that the search or filter selects, for every state value; and a rep's answer to a search or filter that selects only another owner's records equals its answer to one that selects nothing (status, body, and headers other than `Eko-Correlation-Id`). |

### 2026-11-26 — Visits as owned records; a create that names another owned record; values of a customer shown through a visit

**Status:** Accepted 2026-11-26 (gate 1 of EKO-4-01, Issue #268).

**What it adds.** The addendum of 2026-11-17 has a later task adding an owned record name its
tables and owner rule at its gate 1. It decides the scope of the record a create makes, not of an
owned record that create refers to. From this date:

- The visit table is an owned table. Its owner is `visit.owner_subject`, the subject of the
  caller that planned the visit, stored as received; a request value never sets it. Visibility of
  a visit is decided by that column, never by its customer's owner: a caller holding `rep`
  without `manager` reads only the visits it owns, a caller holding `manager` every visit. The
  customer's archived state narrows no visit read or list.
- Creating a visit needs `rep` (`creation_scope`). The customer it names is looked up under
  `OwnedBy` the caller's subject for every caller, a caller holding `manager` included; the
  visibility scope never decides which customer a visit may be planned for.
- On a create the answers come in this order, each judged only when the ones before it passed:
  the access decision; the body alone (422), the wall-time resolution and the end after the
  start included; `creation_scope` (403); the customer under the own-records scope (404 when it
  selects nothing); for a caller whose visibility scope is all records, a customer inside that
  scope but not its own (403 `not permitted`); the customer's archived state (409
  `restore it first`). A refused create stores nothing. The state is judged on the row the scoped
  statement selected, in the transaction that inserts the visit.
- A visit answer may carry its customer's identifier, name and current address. They are read
  under the visit's scope and returned only through a visit the caller may read. EKO-3-07 decides
  at its gate 1 whether a past visit that keeps its original owner still shows them.
- No function is added to the closed system-read list.

**New control ADR-0003-C42** (table below). Every other rule and control of this decision is
unchanged; the session-exempt, role-free and non-CRM lists are unchanged, and no visit operation
is marked non-CRM.

**Why.** ACC-5 forbids the manager to create another user's visits and ACC-7 limits a rep to its
own customers; a customer looked up under the visibility scope would let a `rep`+`manager`
account plan for any customer. CUS-10 keeps a past visit's original owner after reassignment, so
the visit's own owner, not its customer's, decides who reads it. A state answer before the scope
would tell a rep that another rep's customer exists (ACC-8). This adds rules and restates none,
so it is not a deviation. Approved by the human at gate 1 of EKO-4-01 on 2026-11-26 (Issue #268);
the text is that of
[`EKO-4-01-visit-ownership-adr0003-adr0005-addendum-draft-2026-11-26.md`](EKO-4-01-visit-ownership-adr0003-adr0005-addendum-draft-2026-11-26.md).
In the ADR-0003-C42 row the draft's alternative "(under A-2 B: the missing-customer 404)" is left out,
because the human accepted A-2 A.

**ADR-0003-C42.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C42 | With customers and visits of reps A and B stored: a caller holding `rep` without `manager` creates a visit only for a customer it owns, and the stored owner is its subject whatever owner the request names; naming another owner's customer, active or archived, answers equal to naming a well-formed customer identifier that exists nowhere (status, body, headers other than `Eko-Correlation-Id`) and stores nothing; naming its own archived customer answers 409 `{"detail":"restore it first"}` and stores nothing; a caller holding `manager` without `rep` gets 403 and nothing is stored; a caller holding `rep` and `manager` creates visits for its own customers, and naming another owner's customer answers 403 `{"detail":"not permitted"}` and stores nothing; a body failing validation gets its 422 whoever owns the named customer; every visit read and list answers a caller holding `rep` without `manager` exactly the visits whose `owner_subject` is its subject, a visit it owns on a customer another subject owns included, and a caller holding `manager` every visit; another owner's visit by identifier answers equal to a well-formed visit identifier that exists nowhere; archiving a customer changes no visit list; the visit table is an owned table of the ADR-0003-C35 check, and removing the owner condition from the statement of the visit read, the visit list or the customer lookup of the create fails a test. |

### 2026-11-28 — What a successful write may tell its caller about other records; the likely-duplicate warning

**Status:** Accepted 2026-11-28 (gate 1 of EKO-3-09, Issue #254).

**What it adds.** The addenda of 2026-11-24 and 2026-11-26 decide what a refused write may tell
its caller, not what a write that succeeds may tell it. From this date, for a create or a change
of an owned record that succeeds:

- its answer may carry, beside the record written, facts about other records only inside the
  caller's visibility scope of *Where it is enforced*, never the creation scope or the reference
  scope; they are read by a `data` function that takes that scope as a required parameter,
  applies it in its statement and returns record identifiers only;
- for a caller holding `rep` without `manager` the answer is equal, in status, body and headers
  other than `Eko-Correlation-Id`, whatever records outside its scope hold, the written record's
  own identifier excepted; it carries no count, flag or other trace of them;
- when no record inside the scope qualifies, the answer equals the answer the operation gave
  before this addendum; the added part is absent, not empty;
- the facts are read after the write committed, in a transaction of their own; a refused write
  carries none of them and runs no such read; a failure of that read leaves the write as
  committed and answers it without them.

The first such answer is CUS-7's likely-duplicate warning on `customer_create` and
`customer_edit`. No function is added to the closed system-read list. **New control
ADR-0003-C43** (table below).

Every other rule and control of this decision is unchanged; ADR-0003-C38, C40 and C41 and their
addendum texts are unchanged.

**Why.** CUS-7 warns a rep about its own customers and the manager about every customer. A
warning read under any scope but the caller's would either tell a rep about another rep's
customer (PRH-4, ACC-8) or leave the rep unwarned. A trace of out-of-scope records (a count, a
flag) would be the same disclosure in a smaller form. A read inside the save's transaction that
PostgreSQL refuses aborts the save, and CUS-7 must never cost a save. Approved by the human at
gate 1 of EKO-3-09 on 2026-11-28 (Issue #254); the text is that of
[`EKO-3-09-duplicate-warnings-adr0002-adr0003-addendum-draft-2026-11-28.md`](EKO-3-09-duplicate-warnings-adr0002-adr0003-addendum-draft-2026-11-28.md).

**ADR-0003-C43.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C43 | A test stores customer X for rep A holding phone P, e-mail E, and name N in town T. Rep A's create with P, with E, and with N in T, and rep A's edit of its own Y setting each, answer the unmatched success status with a warning naming X; rep B's same create and edit, while only X holds the value, answer equal to rep B's same request in a world where X holds another value (status, body and headers other than `Eko-Correlation-Id`, the saved customer's own identifier excepted); rep B owning Y' that holds P gets, with and without X also holding P, the same answer naming only Y'; a caller holding `manager` and `rep` creating with P, and a caller holding `manager` without `rep` editing rep B's customer to P, get a warning whose identifiers `GET /api/customers/<id>` resolves under that caller; an answer with no in-scope match equals the answer of EKO-3-01..EKO-3-05 for the same request; a create or edit refused by 401, 403, 413, 422, 404, the state's 409 or the NIP's 409 carries no warning and equals its answer without the match; with the warning's read refused by the database alone the save answers its success status without the warning and the customer and its contacts are stored once; the warning's `data` function takes a visibility scope as a required parameter and `SYSTEM_READS` is unchanged. |

### 2026-11-28 — Changing a visit: only its owner changes it; the answer order of a change; ADR-0003-C41 restated

**Status:** Accepted 2026-11-28, as a declared deviation (gate 1 of EKO-4-02, Issue #279).

**What it adds.** The addendum of 2026-11-26 on visits decides who creates, reads and lists a
visit, not who changes one, and the addendum of 2026-11-26 on customers lets a caller holding
`manager` change any customer, which ACC-5 forbids for visits. From this date:

- Every operation that changes a visit named by identifier (at this date: the change of its
  start, end and own address, the reschedule and the cancel) needs `rep`. The visit is selected
  under `OwnedBy` the caller's subject for every caller, a caller holding `manager` included,
  in the statement that writes the row; the visibility scope never decides which visit may be
  changed. A caller holding `manager` without `rep` is refused (403) and nothing changes.
- A change never sets or alters the visit's identifier, customer or owner. The cancelled state
  and the Moved flag are values of the record, never part of a scope; a cancelled visit is read
  and listed as any other.
- On a change the answers come in this order, each judged only when the ones before it passed:
  the access decision; the body alone (422), the wall-time resolution and the end after the
  start included; the `rep` requirement (403); the visit under the own-records scope (404 when it
  selects nothing); for a caller whose visibility scope is all records, a visit inside that scope
  but not its own (403 `not permitted`); the state-dependent answers, judged on the row the
  own-records statement selected, in the transaction that writes it. A refused change changes
  nothing.
- No function is added to the closed system-read list.

**What it restates.** ADR-0003-C41's opening words "For every operation that changes an owned
record named by identifier (at this date: edit, archive and restore of a customer)" read "For
every operation that changes a customer named by identifier (at this date: edit, archive and
restore)". The rest of C41 is unchanged.

**New control ADR-0003-C44** (table below). Every other rule and control of this
decision is unchanged; the session-exempt, role-free and non-CRM lists are unchanged, and no visit
operation is marked non-CRM.

**Numbering.** The draft and the EKO-4-02 code and tests name this control C43, because the two
drafts of 2026-11-28 were written in parallel; it is recorded as C44 because EKO-3-09 took C43
first (decided by the human, 2026-11-29). The code and tests are renamed by follow-up #287.

**Why.** ACC-5 lets only a visit's owner move or cancel it, and a caller holding `manager` may
hold `rep` as well, so the visibility scope cannot be the change scope. A state answer before the
scope would tell a rep that another rep's visit exists and what state it is in (ACC-8). C41's
opening words cover every owned record, so without the restatement two accepted controls would
contradict each other on every visit change. Restating an accepted control is a declared
deviation, following the addenda of 2026-11-20 (C33), 2026-11-22 (C35) and 2026-11-26 (C33).
Approved by the human at gate 1 of EKO-4-02 on 2026-11-28 (Issue #279); the text is that of
[`EKO-4-02-changing-visits-adr0003-addendum-draft-2026-11-28.md`](EKO-4-02-changing-visits-adr0003-addendum-draft-2026-11-28.md).

**ADR-0003-C44 and ADR-0003-C41 (restated).**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C44 | With visits of reps A and B stored, and a visit of rep A planted on a customer rep B owns: for every operation that changes a visit named by identifier (at this date: the change of start, end and own address, the reschedule and the cancel), a caller holding `rep` without `manager` changes only visits whose `owner_subject` is its subject, the planted visit included, and rep B cannot change the planted visit although B owns its customer; a rep naming another owner's visit, Planned, Held or cancelled, gets an answer equal to the same request on a well-formed visit identifier that exists nowhere (status, body, headers other than `Eko-Correlation-Id`), never a state-dependent answer, and that visit's row is byte-identical afterwards; a caller holding `manager` without `rep` gets 403 and nothing changes, also on a visit whose `owner_subject` is its own subject; a caller holding `rep` and `manager` changes its own visits, and naming another owner's visit answers 403 `{"detail":"not permitted"}` and changes nothing; administrator-only and role-less callers get 403, a request without a session 401; a body failing validation gets its 422 whoever owns the named visit; a body naming an owner, a customer or an identifier is a 422 and changes nothing; after every change the visit's identifier, `customer_id` and `owner_subject` are the stored ones; the own-records scope is applied in the statement that writes the row, so removing it from that statement alone, with any scoped read kept, fails a test or is recorded as a redundant layer by QA. |
| ADR-0003-C41 (restated) | As ADR-0003-C41 of 2026-11-26, its opening words reading "For every operation that changes a customer named by identifier (at this date: edit, archive and restore)"; every clause after them is unchanged. |

### 2026-11-30 — ADR-0003-C44 carriers renamed

The code and tests of EKO-4-02 cite ADR-0003-C44
from EKO-4-07 (Issues #285 and #287, [PR #292](https://github.com/TanerCRB/Eko_CRM/pull/292)); the
*Numbering* paragraph above stays as it was written (gate 1 of EKO-4-07, clarification C-1), and the
EKO-4-02 draft and the dated records of EKO-4-02 keep their printed C43. The EKO-3-09 references to
ADR-0003-C43 (the duplicate-warning control) are unchanged.

### 2026-11-30 — Notes as owned records: the owner rule, creating a note, only its author changes it, the manager mark; ADR-0003-C33 restated

**Status:** Accepted 2026-11-30, as a declared deviation (gate 1 of EKO-4-03, Issue #296).

**What it adds.** The addendum of 2026-11-17 has a later task adding an owned record name its
tables and owner rule at its gate 1. From this date:

- The note table is an owned table. A note's owner is the owner of its customer
  (`customer.owner_subject` of `note.customer_id`), applied in the statement that reads or writes
  the note; the note stores no owner. Visibility of a note is decided by that rule, never by its
  author or its visit's owner: a caller holding `rep` without `manager` reads the notes of the
  customers it owns, of every author; a caller holding `manager` reads every note. A visit's
  notes are listed only through a visit the caller may read (ADR-0003-C42). A note answer carries
  no value of its visit but the visit's identifier.
- A note on a visit needs `rep`; the visit is selected under `OwnedBy` the caller's subject for
  every caller, a caller holding `manager` included. A note on a customer takes the visibility
  scope: a caller holding `manager`, with or without `rep`, writes on any customer, a caller
  holding `rep` without `manager` on its own. No visit or customer state refuses a note. The
  customer of a visit note is the visit's. On a create the answers come in this order: the access
  decision; the body alone (422); the `rep` requirement for a visit note (403); the visit under the
  own-records scope, or the customer under the visibility scope (404 when it selects nothing); for
  a caller whose visibility scope is all records, a visit inside that scope but not its own (403
  `not permitted`). A refused create stores nothing.
- The author is the caller's subject; the manager mark is set exactly when the token verified for
  that request held `manager`. Neither is ever a request value. The mark is never an authority: no
  role check, scope, authorship decision or access answer reads it.
- Only a note's author changes it, and only its text. On a change the answers come in this order:
  the access decision; the body alone (422); the note under the caller's note scope (404 when it
  selects nothing); a note in that scope that the caller did not author (403 `not permitted`, for
  every caller). The authorship condition and the scope are applied in the statement that writes
  the row. A change never alters a note's identifier, customer, visit, author, creation instant or
  mark.
- A note answer carries its author's display name from the copy, read under the caller's note
  scope, or none; and whether the caller authored it; never a staff subject. The copy stays never
  an authority.
- No function is added to the closed system-read list.

**What it restates.** ADR-0003-C33's clause "a create stores the caller's subject as owner
whatever owner the request names, and a caller holding `manager` without `rep` is refused and
stores nothing" reads "a create of a customer or a visit stores the caller's subject as owner
whatever owner the request names, and a caller holding `manager` without `rep` is refused and
stores nothing; the creation of a note is governed by ADR-0003-C45". The rest of C33, as restated
on 2026-11-20 and 2026-11-26, is unchanged.

**New controls ADR-0003-C45 and ADR-0003-C46** (table below). Every other rule and control of
this decision is unchanged; ADR-0003-C41, C42 and C44 are unchanged; the session-exempt,
role-free and non-CRM lists are unchanged, and no note operation is marked non-CRM.

**Why.** ACC-4 gives a rep its own customers' notes, ACC-5 and NOT-2 give the manager every note
and a note on any customer but no write on a rep's visit, and ACC-5 and PRH-6 let only the author
edit a note; the customer rule (C41) would let the manager edit any note, the visit rule (C44)
would forbid every manager note. A mark worked out later from roles would follow the author's
current roles, which ADR-0003 reads only from each request's token. C33's create clause covers
every owned record, so without the restatement it contradicts NOT-2 on every manager note.
Restating an accepted control is a declared deviation, following the addenda of 2026-11-20
(C33), 2026-11-26 (C33) and 2026-11-28 (C41). Approved by the human at gate 1 of EKO-4-03 on
2026-11-30 (Issue #296, D-1: every recommendation accepted, Q-A..Q-G A); the text is that of
[`EKO-4-03-notes-adr0003-adr0005-addendum-draft-2026-11-30.md`](EKO-4-03-notes-adr0003-adr0005-addendum-draft-2026-11-30.md).

**ADR-0003-C45, ADR-0003-C46 and ADR-0003-C33 (restated).**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C45 | With customers, visits and notes of reps A and B stored, notes of a caller holding `manager` on A's customer, and a visit of rep A planted on a customer rep B owns, with a note on it: every note read and list answers a caller holding `rep` without `manager` exactly the notes of the customers it owns, of every author, the manager's notes on them included, and a caller holding `manager` every note; B lists the planted note and no note list answers it to A; another owner's customer or visit named in a note list, or another owner's customer's note named by identifier, answers equal to the same request on a well-formed identifier that exists nowhere (status, body, headers other than `Eko-Correlation-Id`); a note on a visit is created only by a caller holding `rep` on a visit whose `owner_subject` is its subject: a rep naming another owner's visit gets the missing-visit answer, a caller holding `rep` and `manager` naming it gets 403 `{"detail":"not permitted"}`, a caller holding `manager` without `rep` gets 403, and nothing is stored; a note on a customer is created by a caller holding `rep` on a customer it owns and by a caller holding `manager`, with or without `rep`, on any customer, and a rep naming another owner's customer gets the missing-customer answer and nothing is stored; a note on a Planned, Held, cancelled or Moved visit and on an archived customer is stored as any other; every stored note's customer is the named visit's `customer_id`, its `author_subject` the caller's subject, and its mark set exactly when the caller's verified token held `manager`; a body naming an author, a customer, a visit, a mark or a time is a 422 and stores nothing; a mark rewritten in the database changes no answer but the mark itself; administrator-only and role-less callers get 403 on every note operation; the note table is an owned table of the ADR-0003-C35 check, neither foreign key of the note table has a cascading action, and removing the scope from the statement of the note read, the note list, or the visit or customer lookup of a create fails a test. |
| ADR-0003-C46 | For the edit of a note named by identifier: its author changes its text, a caller holding `manager` editing its own note and a caller that has since lost `manager` editing its own note inside its scope included, and the note's identifier, customer, visit, `author_subject`, creation instant and mark are byte-equal afterwards; a caller that can read the note but did not author it gets 403 `{"detail":"not permitted"}` and the note is byte-equal, for a caller holding `manager` on a rep's note, a caller holding `rep` and `manager` on another's note, and a rep on a manager's note on its own customer; a rep naming a note of another owner's customer gets an answer equal to the same request on a well-formed note identifier that exists nowhere, and that note is byte-equal; a body naming anything but the text is a 422 and changes nothing; a body failing validation gets its 422 whoever authored the note; every other note row is byte-equal after any edit; the authorship condition is applied in the statement that writes the row, so removing it from that statement alone, with any read that checks it kept, fails a test or is recorded as a redundant layer by QA. |
| ADR-0003-C33 (restated) | As ADR-0003-C33 restated on 2026-11-26, its create clause reading "a create of a customer or a visit stores the caller's subject as owner whatever owner the request names, and a caller holding `manager` without `rep` is refused and stores nothing; the creation of a note is governed by ADR-0003-C45"; every other clause unchanged. |

### 2026-12-01 — Actions as owned records: the scope owner and the action's owner, creating an action from one's own note, its owner moves it and a manager only closes it, its owner-author edits it, its status history

**Status:** Accepted 2026-12-01 (gate 1 of EKO-4-04, Issue #312).

**What it adds.** The addendum of 2026-11-17 has a later task adding an owned record name its
tables and owner rule at its gate 1. From this date:

- The action table and its status-history table `action_status_change` are owned tables. Their
  scope owner is the owner of the action's customer (`customer.owner_subject` of
  `action.customer_id`), applied in the statement that reads or writes the row; a history row is
  reached only through its action. A caller holding `rep` without `manager` reads the actions
  and history of the customers it owns; a caller holding `manager` reads every action. Where
  ADR-0003-C33 speaks of a caller that "does not own the record", for these tables it means the
  scope owner.
- The action's owner of ACT-1 is a value of the record, `action.owner_subject`; it decides who
  changes the action and never decides visibility. An action stores its note and its customer,
  both `NOT NULL` with no cascading action; its customer is its note's, taken from the note row
  the scoped statement selected.
- An action is created only from a note the caller authored, selected under the caller's note
  scope and the authorship condition. On a create the answers come in this order: the access
  decision; the body alone (422); the note under the note scope (404 when it selects nothing); a
  note in that scope the caller did not author (403 `not permitted`). No customer or visit state
  refuses it. Its status is To do, its author the caller's subject, its owner the caller's
  subject unless the token verified for that request held `manager`, and then the scope owner of
  the note's customer; its mark is set exactly when that token held `manager`. None of these is
  ever a request value. A refused create stores nothing; a create writes no history row.
- The action's owner makes every glossary transition, whatever its roles; a caller holding
  `manager` that is not its owner makes only Done and Cancelled; any other caller in the scope
  is refused. On a status change the answers come in this order: the access decision; the body
  alone (422); the action under the action scope (404); a target the caller may not set (403
  `not permitted`); a transition the glossary does not allow from the stored status, the same
  status included (409). The transition is judged in the statement that writes the status. An
  accepted change and its history row (from, to, the changer's subject, its mark set exactly when
  the token held `manager`, the clock's instant) are written in one transaction; a refused change
  writes neither.
- Only a caller that is both the action's owner and its author edits it, and only its
  description and due date. On an edit the answers come in this order: the access decision; the
  body alone (422); the action under the action scope (404); an action in that scope whose owner
  or author is not the caller (403 `not permitted`). The conditions and the scope are applied in
  the statement that writes the row. No operation deletes an action.
- No change alters an action's identifier, note, customer, owner, author, mark or creation
  instant. No mark is an authority. An action answer carries its owner's and author's display
  names, a history row its changer's, read under the caller's action scope, or none; flags telling
  the caller whether it is the owner, the author or the changer; never a staff subject.
- No function is added to the closed system-read list.

**New controls ADR-0003-C47, ADR-0003-C48 and ADR-0003-C49** (table below). This adds rules and
restates none, so it is not a deviation. ADR-0003-C33, C41, C42, C44, C45 and C46 are unchanged;
the session-exempt, role-free and non-CRM lists are unchanged, and no action operation is marked
non-CRM.

**Why.** ACC-4 gives a rep its own customers' actions; ACC-5 and PRH-6 let the manager create
actions from its own notes and close any action but edit none of a rep's; ACT-1 makes the
customer's owner the owner of a manager-created action and CUS-10 keeps that owner through a
reassignment, so it is stored and cannot be the visibility rule. The customer rule (C41) would let
the manager edit any action; the note rule (C46) would let no one but the author move it.
Approved by the human at gate 1 of EKO-4-04 on 2026-12-01 (Issue #312, D-1: every
recommendation accepted, G-1..G-12 A and Q-A..Q-F A); the text is that of
[`EKO-4-04-actions-adr0003-adr0005-addendum-draft-2026-12-01.md`](EKO-4-04-actions-adr0003-adr0005-addendum-draft-2026-12-01.md).

**ADR-0003-C47, ADR-0003-C48 and ADR-0003-C49.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C47 | With customers, notes and actions of reps A and B stored, notes of a caller holding `manager` on A's customer, and an action owned by A planted on a customer B owns: every action read and list, and every history read, answers a caller holding `rep` without `manager` exactly the actions of the customers it owns, the planted action included for B and excluded for A, and a caller holding `manager` every action; another owner's action, or a note, customer or action list of another owner, named by identifier, answers equal to the same request on a well-formed identifier that exists nowhere (status, body, headers other than `Eko-Correlation-Id`); an action is created only from a note whose `author_subject` is the caller's subject inside its note scope: rep B naming A's note gets the missing-note answer, a caller holding `manager` naming A's note and rep A naming the manager's note on A's customer get 403 `{"detail":"not permitted"}`, and nothing is stored; a stored action's customer is its note's `customer_id`, its status To do, its `author_subject` the caller's subject, its `owner_subject` the caller's subject when the caller's token lacked `manager` and the customer's `owner_subject` when it held it, its mark set exactly when it held `manager`, and no history row exists for it; a body naming an owner, an author, a status, a mark, a time or Overdue is a 422 and stores nothing; a mark rewritten in the database changes no answer or refusal but the mark itself; administrator-only and role-less callers get 403 on every action operation; the action and `action_status_change` tables are owned tables of the ADR-0003-C35 check, none of their foreign keys has a cascading action, and removing the scope from the statement of the action read, the action list, the history read or the note lookup of a create fails a test. |
| ADR-0003-C48 | For a status change of an action named by identifier, on every pair of stored and target status: the action's owner, holding `rep`, `rep` and `manager`, or `manager` alone, has exactly the glossary transitions accepted; a caller holding `manager` that is not the owner has exactly To do → Done or Cancelled and In progress → Done or Cancelled accepted, and a target of To do or In progress answered 403 `{"detail":"not permitted"}`; a caller holding `rep` without `manager` that can read the action but does not own it gets 403 `{"detail":"not permitted"}`; a rep naming another owner's customer's action gets the missing-action answer; a transition outside the glossary, the same status included, is answered 409 with a fixed detail; after any refused change the action row and its history are byte-equal; each accepted change adds exactly one history row holding from-status, to-status, the caller's subject, a mark set exactly when the caller's token held `manager` and the clock's instant, and alters no other column of the action; of two interleaved changes from In progress to Done and to Cancelled, one is accepted and the other refused, and no history row holds a pair outside the glossary; the ownership and scope conditions and the stored status are applied in the statement that writes the row, so removing any of them from that statement alone, with any read that checks it kept, fails a test or is recorded as a redundant layer by QA. |
| ADR-0003-C49 | For the edit of an action named by identifier: a caller that is both its `owner_subject` and its `author_subject` changes its description and due date, and its identifier, note, customer, status, owner, author, mark, creation instant and history are byte-equal afterwards; a caller that can read the action and is not both, a caller holding `manager` on a rep's action, a rep on a manager-created action it owns and a caller holding `manager` on an action it authored included, gets 403 `{"detail":"not permitted"}` and the action is byte-equal; a rep naming another owner's customer's action gets the missing-action answer; a body naming anything but the description and the due date is a 422 and changes nothing; the conditions and the scope are applied in the statement that writes the row, so removing either from that statement alone fails a test or is recorded as a redundant layer by QA. |

### 2026-12-03 — The effects of archiving a customer: its Planned visits and open actions cancelled in the archive's transaction, selected by the customer; ADR-0003-C42 restated

**Status:** Accepted 2026-12-03, as a declared deviation (gate 1 of EKO-4-06, Issue #317).

**What it adds.** The addendum of 2026-11-26 on customers decides who archives a customer. The
addenda of 2026-11-28 and 2026-12-01 decide who changes a visit or an action named by
identifier. None decides the writes that CUS-9 attaches to an archive. From this date:

- When an archive moves a customer from active to archived, the same transaction makes these
  writes. The move is judged by the result of the archive's scoped statement in that
  transaction.
  - Every visit of that customer that is not cancelled and ends after the archive instant gets
    `cancelled` set, and nothing else of the visit row is written.
  - Every action of that customer in To do or In progress is set to Cancelled. The status is
    judged in the statement that writes it.
  - Each of those actions gets one status-history row: from the replaced status, to Cancelled,
    the archiving caller's subject, the mark set exactly when the token verified for that
    request held `manager`, and the archive instant.
- A repeat archive, a refused archive and a restore write no visit, action or history row.
- One instant from the injected clock serves as the archived state, the Planned cut-off and
  every history row's instant.
- Held and cancelled visits, Done and Cancelled actions, notes and every other customer's
  records are not written. Nothing is deleted.
- The effect statements select by the archived customer's identifier and apply the caller's
  visibility scope to that customer's owner. They never apply a visit's or an action's
  `owner_subject`, the own-records scope of ADR-0003-C44 or the owner condition of ADR-0003-C48.
  A caller holding `manager` cancels the Planned visits and open actions of any customer it
  archives. ADR-0003-C44 and C48 still govern every operation naming one visit or one action,
  and are unchanged.
- The archived state, the effects and the read-back are written in one transaction, held by
  the `data` function that writes the archived state. A failure of any part leaves the customer
  active and every visit, action and history row as before.
- Locks are taken in this order: the customer row, its visit rows, its action rows, then the
  history inserts. An operation writing more than one of these kinds in one transaction keeps
  this order.
- No function is added to the closed system-read list.

**What it restates.** ADR-0003-C42's clause "archiving a customer changes no visit list" reads
"archiving a customer adds no visit to and removes no visit from any visit read or list; a visit
it cancels (ADR-0003-C51) is read and listed as a cancelled visit". The rest of C42 is unchanged.

**New control ADR-0003-C51** (table below). ADR-0003-C41, C44, C47, C48 and C49 are unchanged.
The session-exempt, role-free and non-CRM lists are unchanged.

**Numbering.** ADR-0003-C50 is reserved by EKO-4-05 (Issue #313), whose addendum was accepted at
its gate 1 and is appended to this decision by that task's gate-3 documentation PR; this addendum,
appended first, keeps the number C51 that the draft, the EKO-4-06 code and its tests use.

**Why.** CUS-9 cancels a customer's future visits and open actions when it is archived. The
manager archives any customer (EKO-3-05), and ACC-6 attributes a manager's status change to the
manager. Applying C44's owner-only rule to the effect would leave a manager-archived customer
with Planned visits. Taking the visit's own owner as the selection would let a drifted record
escape CUS-9. Writing the effects outside the archive's transaction would leave an archived
customer with open work and make a retry a no-op. ADR-0006 already requires a visit change and
its job in one transaction. C42's letter fails on every such archive. Restating an accepted
control is a declared deviation, following the addenda of 2026-11-20 (C33), 2026-11-22 (C35),
2026-11-26 (C33), 2026-11-28 (C41) and 2026-11-30 (C33); the label `adr-deviation` is on
Issue #317. Approved by the human at gate 1 of EKO-4-06 on 2026-12-03 (Issue #317, D-1: every
recommendation accepted, G-1..G-7 A, A-1..A-4 A and Q-A..Q-F A); the text is that of
[`EKO-4-06-archive-effects-adr0003-addendum-draft-2026-12-03.md`](EKO-4-06-archive-effects-adr0003-addendum-draft-2026-12-03.md).

**ADR-0003-C51 and ADR-0003-C42 (restated).**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C51 | Setup: with the injected clock fixed, rep A's customer X holds visits starting later, under way, ending exactly at the instant, ending one microsecond after it, Held, and cancelled earlier (one of them Moved), and actions in To do, In progress, Done and Cancelled. Rep A's customer W and rep B's customer V hold the same. Then: an archive of X by rep A, by a caller holding `manager` without `rep`, and by one holding both, each on a fresh copy, sets `cancelled` on exactly the visits of X that were not cancelled and end after the instant, with every other column of those rows byte-equal; it sets exactly the To do and In progress actions of X to Cancelled, each with exactly one new history row holding its previous status, the caller's subject, a mark set exactly when the caller's token held `manager`, and the instant equal to X's `archived_at`; every other row of every owned table is byte-equal, W's and V's included; a visit or action of X whose `owner_subject` is not X's owner is cancelled in the same way; rep B's archive of X answers equal to the same request on a well-formed identifier that exists nowhere (status, body, headers other than `Eko-Correlation-Id`) and changes no row; administrator-only and role-less callers get 403 and change no row; a repeat archive and a restore change no visit, action or history row; with a database error injected on the archive's last write, and on its visit write, the answer is an error, X reads active and every row is byte-equal, and the same archive sent again applies every effect once; removing from the effect statements the condition on the archived customer, the dependence on the archive statement's result, or the instant, fails a test. |
| ADR-0003-C42 (restated) | As ADR-0003-C42 of 2026-11-26, its clause "archiving a customer changes no visit list" reading "archiving a customer adds no visit to and removes no visit from any visit read or list; a visit it cancels (ADR-0003-C51) is read and listed as a cancelled visit"; every other clause unchanged. |

### 2026-12-02 — The reminders read: an action list narrowed to the caller's own due actions

**Status:** Accepted 2026-12-02 (gate 1 of EKO-4-05, Issue #313).

**What it adds.** The addendum of 2026-11-20 lets a list take request values that select records
within the scope; the addendum of 2026-12-01 makes actions owned records whose scope owner is
the customer's owner. From this date:

- The reminders read applies the caller's action scope in its statement and, joined by AND in the
  same statement, selects the actions whose `owner_subject` or `author_subject` is the caller's
  subject, whose status is To do or In progress, and whose due date is set and not after "today"
  of *Now, today, and Europe/Warsaw days* in ADR-0002, one value for the whole read, the same one
  that decides each entry's Overdue.
- The owner-or-author condition is a selection within the scope, never a visibility scope: it is
  not an `OwnedBy` or `AllRecords` value and never replaces or widens the action scope;
  `action.owner_subject` still never decides visibility. The caller's subject comes from the caller
  value only; no request value names or changes the owner, author, day or status selected.
- The answer holds the selected actions and their count, the number of those entries, and no
  count, flag or other trace of any other action. With nothing selected it is the same success with
  no entries and a count of zero.
- The read needs `rep` or `manager`; administrator-only and role-less callers get 403, a request
  without a session 401. It writes no row. No function is added to the closed system-read list.

**New control ADR-0003-C50** (table below). This adds a rule and restates none, so it is not a
deviation. ADR-0003-C33, C47, C48 and C49 are unchanged; the session-exempt, role-free and non-CRM
lists are unchanged, and the reminders read is not marked non-CRM.

**Numbering.** This addendum is appended after the addendum of 2026-12-03 on the effects of
archiving a customer (ADR-0003-C51), whose gate-3 documentation PR was merged first and which left
ADR-0003-C50 reserved for this one; it keeps the number C50 that the draft, the EKO-4-05 code and
its tests use.

**Why.** ACT-4 reminds a user of "their" actions: for a manager that is what it owns or created,
not every action it may read (ACC-5), so the read narrows C47's scope by the caller's own subject.
A subject comparison on `action.owner_subject` that stood in for the scope would show a rep the
action it owns on another rep's customer, which EKO-4-04 keeps out of its reads; a count taken over
another selection than the list is the trace the addendum of 2026-11-28 forbids. Approved by the
human at gate 1 of EKO-4-05 on 2026-12-02 (Issue #313, D-1: every recommendation accepted,
G-1..G-7 A and Q-A..Q-C A; confirmed without change on 2026-12-03, D-2, when the impact map was
re-read against `main` after EKO-4-04 merged); the text is that of
[`EKO-4-05-reminders-adr0003-adr0005-addendum-draft-2026-12-01.md`](EKO-4-05-reminders-adr0003-adr0005-addendum-draft-2026-12-01.md).

**ADR-0003-C50.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C50 | With customers, notes and actions of reps A and B stored, an action created by a caller holding `manager` without `rep` from its own note on A's customer (owner A), actions created by a caller holding `rep` and `manager` on its own customer and on B's customer (owner B), an action owned and authored by A planted on a customer B owns, and, for each, actions in each status, with no due date and due before, on and after the clock's Europe/Warsaw day: the reminders read answers each caller exactly the actions inside its action scope whose `owner_subject` or `author_subject` is its subject, whose status is To do or In progress and whose due day is not after that day, and a count equal to the number of those entries; the planted action is in no caller's answer; the `manager`-only caller's answer holds only the actions it owns or authored; rep A's answer equals (status, body, headers other than `Eko-Correlation-Id`) its answer in the same world without B's customers and actions; a request value naming a subject, an owner, an author, a day or a status changes neither the entries nor the count; each entry's Overdue equals that of the same action's by-identifier read at the same instant; administrator-only and role-less callers get 403 and a request without a session 401; every application table is byte-equal after any reminders read, successful or refused; removing the action scope from the reminders statement while keeping the owner-or-author condition, or dropping that condition while keeping the scope, fails a test. |

### 2026-12-03 — Reassigning customers: the owner a manager's request sets, the records that move, what the old and the new owner read and write; ADR-0003-C37, C41, C42, C44, C45 and C46 restated

**Status:** Accepted 2026-12-03, as a declared deviation (gate 1 of EKO-3-07, Issue #318).

**What it adds.** The addendum of 2026-11-26 on customers forwards the change of a customer's
owner to reassignment (EKO-3-07). From this date:

- Reassignment takes a list of 1 to 500 customer identifiers and one target subject, and needs
  `manager`. Every other caller is refused 403 `not permitted` before the body is read, with one
  answer whatever the body names. The answers come in this order: the access decision; the
  `manager` requirement (403); the body alone (422: a malformed identifier, an empty list, more
  than 500, an identifier named twice, a target outside the owner form); the target (409 with
  one fixed detail for every refused target, repeating no submitted value); the customers under
  the caller's visibility scope (any identifier selecting nothing gives the missing-customer
  answer for a well-formed identifier that exists nowhere). A refused request changes nothing.
- The target is accepted only when its display-name copy records a last login whose token held
  `rep`, read in the transaction that writes.
- For each named customer whose owner is not the target, with one instant read once from the
  injected clock: the customer's owner becomes the target, and nothing else of the row is
  written; every visit of that customer that is not cancelled, ends after the instant and is not
  owned by the target gets the target as owner, and nothing else of the row is written; every
  action of that customer in To do or In progress not owned by the target gets the target as
  owner, and nothing else is written and no history row. The statements select by the customer,
  never by a previous owner. Held and cancelled visits, Done and Cancelled actions, notes, the
  display-name copy and every other customer's records are not written; nothing is deleted. A
  customer already the target's is not written.
- Every write of the request, the target check and each transfer mark (ADR-0006 addendum of the
  same date) are one transaction held by a `data` function. Locks are taken in the order that
  ADR-0003-C51 (addendum of 2026-12-03 on the effects of archiving a customer) fixes for every
  operation writing more than one of these kinds in one transaction: the customer rows, their
  visit rows, their action rows, then the inserts, here the transfer marks. The named customers
  are locked among themselves in ascending identifier order. A reassignment and an archive,
  restore or edit of the same customer therefore meet first on the customer row, and one waits
  for the other.
- A create that names a customer, directly or through a visit or a note (a visit, a note on a
  customer, a note on a visit, an action), takes `FOR KEY SHARE` on that customer's row before it
  judges the customer's owner, in the transaction that inserts the record, so a concurrent
  reassignment, which holds the row `FOR UPDATE`, cannot interleave with it: the create waits for
  the reassignment, and the owner is judged on the committed row. A create naming a customer that
  has just moved away from the caller is answered as missing and stores nothing, and an action a
  caller holding `manager` creates is owned by the customer's owner after the move. The created
  record is read back under the caller's scope before the commit, so a read-back that finds
  nothing stores nothing.
- A caller holding `rep` without `manager` reads and lists a visit when it owns the visit or
  owns the visit's customer. A visit answer carries its customer's name and current address
  only when the caller's visibility scope holds that customer, read in the same statement;
  otherwise it carries the customer identifier alone.
- A caller holding `rep` without `manager` reads and lists a note when it owns the note's
  customer, or when it authored the note and the note is on a visit it owns.
- A change or cancel of a visit, a note on a visit, a note edit and an action create also need,
  for a caller holding `rep` without `manager`, that the record's customer is one it owns. A
  write naming a record the caller can read but may not write by this rule is answered 403
  `{"detail":"not permitted"}` and changes nothing.
- The display-name copy decides which subject a reassignment accepts as the new owner, and
  nothing else. It decides no caller value, role check, visibility scope or access answer of any
  caller.
- Where ADR-0003-C33 speaks of a caller that "does not own the record", for the visit table it
  means a caller that neither owns the visit nor owns its customer, and for the note table a
  caller outside the note rule above (as the addendum of 2026-12-01 reads it for actions).
- The transfer-mark table is not an owned table. No function is added to the closed system-read
  list. No operation is added to the session-exempt, role-free or non-CRM lists.

**What it restates.**

- The addendum of 2026-11-17, *Owner*: "A request value never sets it" reads "A request value
  never sets it, except the target of a reassignment". The addendum of 2026-11-26 on visits:
  "a request value never sets it" reads the same way, and "Visibility of a visit is decided by
  that column, never by its customer's owner" reads "Visibility of a visit is decided by that
  column and, for a caller holding `rep` without `manager`, also by its customer's owner". The
  addendum of 2026-11-30: "never by its author or its visit's owner" reads "never by its visit's
  owner, and by its author only for a note on a visit the author owns". The addendum of
  2026-12-01: "No change alters an action's identifier, note, customer, owner, ..." reads "No
  change other than a reassignment alters an action's owner; no change alters an action's
  identifier, note, customer, author, mark or creation instant".
- The addendum of 2026-11-22: "no role check, visibility scope, ownership decision or access
  answer reads it ... Its role item only selects the entries of the manager-only list of reps"
  reads "... Its role item only selects the entries of the manager-only list of reps and decides
  which subject a reassignment accepts as the new owner".
- ADR-0003-C37, C41, C42, C44, C45 and C46 are restated (table below).

**New controls ADR-0003-C52 and C53** (table below). ADR-0003-C33, C47, C48, C49 and C51 are
unchanged.

**Numbering.** This addendum is appended after the addenda of 2026-12-03 on the effects of
archiving a customer (ADR-0003-C51) and of 2026-12-02 on the reminders read (ADR-0003-C50),
whose gate-3 documentation PRs were merged first; it keeps the numbers C52 and C53 that the
draft, the EKO-3-07 code and its tests use, and ADR-0003-C50 is unchanged too.

**Changes from the draft, recorded at gate 3.** The text is the draft's with three changes. The
lock-order sentence cites ADR-0003-C51 instead of stating the order anew, and the restatement of
ADR-0003-C42 is written over C42 as the addendum of 2026-12-03 left it, as the draft's
*Composition with EKO-4-06* section asks when EKO-4-06 merges first. The clause on creates taking
`FOR KEY SHARE` is added: it records the fix of the Reviewer's R-01 and R-02 in the two fix
rounds of the code PR (#326), which goes further than the Out-of-scope line accepted at gate 1 ("a
create that read the old owner can commit after the move") and which the human accepted by
merging #326 at gate 2 on 2026-12-05.

**Why.** CUS-10 has the manager move a customer, its future visits and its open actions, which
four accepted sentences forbid to any request. C-2 A needs a rep target, and the copy is the
only trace of a subject's role the application holds; keeping it out of every caller's rights
keeps the reason for "never an authority". C-4 A has the old owner read its own past visits and
notes and the new owner the full history, which the visit and note visibility rules forbid. A
rep writing on a customer it can no longer read would reopen what ACC-4 closes. One transaction
and one lock order keep a bulk request all or nothing (C-3 A) and free of deadlocks with an
archive; a create that judged the previous owner without a lock could commit a visit, note or
action against a customer that had just moved, leaving a future visit nobody may change or an
open action with the previous rep. Restating accepted rules and controls is a declared
deviation, following the addenda of 2026-11-20 (C33), 2026-11-22 (C35), 2026-11-26 (C33),
2026-11-28 (C41), 2026-11-30 (C33) and 2026-12-03 (C42); the label `adr-deviation` is on
Issue #318. Approved by the human at gate 1 of EKO-3-07 on 2026-12-03 (Issue #318: every
recommendation accepted, G-1..G-11 A and the G-4 refinement A, after C-1..C-4 A in the
clarification round); the text is that of
[`EKO-3-07-reassignment-adr0003-adr0005-adr0006-addendum-draft-2026-12-03.md`](EKO-3-07-reassignment-adr0003-adr0005-adr0006-addendum-draft-2026-12-03.md),
with the changes above.

**ADR-0003-C52, C53 and the restated controls.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C52 | Setup, with the injected clock fixed: rep A's customers X and Y, rep B's V and rep C's W; X holds visits starting later, under way, ending exactly at the instant, ending one microsecond after it, Held, cancelled with a later end, and Planned with Moved set, a future visit owned by C, actions in To do, In progress, Done and Cancelled, an action a manager created that A owns, and notes; rep D's and rep A's copies record `rep`, manager M's copy does not. Then: a reassignment of X to D by a caller holding `manager` without `rep`, and by one holding both, each on a fresh copy, makes `customer.owner_subject` of X equal to D with every other column of X and its contacts byte-equal; sets `owner_subject` = D on exactly the visits of X not cancelled and ending after the instant, every other column of them byte-equal; sets `owner_subject` = D on exactly the To do and In progress actions of X, every other column byte-equal and no history row added; leaves every other row of every owned table and of the copy table byte-equal, Y, V and W included; a bulk of X and Y does the same for each; the same request with X already D's changes no row; a rep (for X, for V and for a well-formed identifier that exists nowhere), an administrator-only and a role-less caller get 403 with equal status and body, and nothing changes; a target of M, of a subject with no copy and of a malformed subject is refused and nothing changes; a list with one identifier that exists nowhere, an empty list, 501 identifiers and a list naming X twice are refused and nothing changes; with a database error injected on the last write of a two-customer bulk and on its first visit write, the answer is an error, every row and mark is byte-equal, and the same request sent again applies each effect once; no outbound connection is opened; removing from the visit or action statement the condition on the customer, the instant or the status, or removing the `manager` requirement, fails a test. |
| ADR-0003-C53 | After rep A's customer X, holding A's ended visit P with A's note on P, a manager's note on P, A's note on X itself and a moved future visit F, is reassigned to rep B: A gets the missing answer for X, for X's note and action lists, for F and for each action of X; A reads and lists P with X's identifier and no customer name or address, and lists on P only its own note; B reads and lists P and F with X's name and address, and reads every note and action of X; a caller holding `manager` reads everything as before; A's cancel of P, A's note create on P, A's edit of its note on P and A's action create from it, and B's change of P and B's note create on P, each get 403 `{"detail":"not permitted"}` and change nothing; a rep naming another rep's visit or note it cannot read still gets the missing answer; removing the customer-owner branch from the visit read, the author branch from the note read, or the customer condition from a write fails a test. |
| ADR-0003-C37 (restated) | As ADR-0003-C37 of 2026-11-22, its last clause reading "a copy rewritten in the database to the opposite `rep` item, or to any role, changes no answer of any operation for that subject, its session read included, and changes no other answer except whether a reassignment accepts that subject as its target"; every other clause unchanged. |
| ADR-0003-C41 (restated) | As ADR-0003-C41 restated on 2026-11-28, its opening words reading "For every operation that changes a customer named by identifier (at this date: edit, archive and restore; reassignment is governed by ADR-0003-C52)"; every clause after them is unchanged. |
| ADR-0003-C42 (restated) | As ADR-0003-C42 of 2026-11-26, with its clause on archiving as restated on 2026-12-03 (ADR-0003-C51), its clause "every visit read and list answers a caller holding `rep` without `manager` exactly the visits whose `owner_subject` is its subject, a visit it owns on a customer another subject owns included" reading "... exactly the visits whose `owner_subject` is its subject or whose customer it owns, a visit it owns on a customer another subject owns included, and such a visit carries no customer name or address", and its clause "the stored owner is its subject whatever owner the request names" holding for every create; every other clause unchanged. |
| ADR-0003-C44 (restated) | As ADR-0003-C44 of 2026-11-28, its planted-visit clause reading "a caller holding `rep` without `manager` changes only visits whose `owner_subject` is its subject and whose customer it owns; on a visit it owns of a customer another subject owns, and on a visit of a customer it owns that another subject owns, it gets 403 `{"detail":"not permitted"}` and nothing changes"; every other clause unchanged. |
| ADR-0003-C45 (restated) | As ADR-0003-C45 of 2026-11-30, its read clause reading "every note read and list answers a caller holding `rep` without `manager` exactly the notes of the customers it owns, of every author, and the notes it authored on visits it owns" and its visit-note create clause also requiring that the caller owns the visit's customer, with 403 `{"detail":"not permitted"}` for a visit it can read but whose customer it does not own; every other clause unchanged. |
| ADR-0003-C46 (restated) | As ADR-0003-C46 of 2026-11-30, with the clause added: "the author of a note it can read only as the author of a note on a visit it owns, on a customer it does not own, gets 403 `{"detail":"not permitted"}` and the note is byte-equal"; every other clause unchanged. |

### 2026-12-05 — A status change or edit of an action waits for a reassignment of its customer

**Status:** Accepted 2026-12-05 (gate 1 of EKO-3-13, Issue #330).

**What it adds.** The addendum of 2026-12-03 on reassignment has a create that names a customer
take `FOR KEY SHARE` on that customer's row. ADR-0003-C48 and C49 apply the scope and the owner
in the statement that writes an action. From this date:

- A status change and an edit of an action named by identifier take `FOR KEY SHARE` on the row
  of that action's customer, for every caller, before the statement that judges the scope, the
  owner and the stored status, in the transaction that writes the action. A reassignment, which
  holds the row `FOR UPDATE`, makes the write wait, and the owner is judged on the committed row.
- The customer is found from the action's identifier alone. An action's customer never changes,
  so that lookup decides only which row is locked, never an answer. The answer is decided by the
  scoped writing statement, as ADR-0003-C48 and C49 require. An identifier that names no action
  takes no lock.
- A caller holding `rep` without `manager` whose action's customer has moved away from it gets
  the missing-action answer, and nothing is written.
- The customer lock is the write's first lock, in the order of ADR-0003-C51.
- For a caller holding `manager` the wait changes no answer; ADR-0003-C48 is unchanged.
- No route, request or answer changes. No function is added to the closed system-read list. No
  operation is added to the session-exempt, role-free or non-CRM lists.

**New control ADR-0003-C54** (table below). This adds a rule and restates none, so it is not a
deviation. ADR-0003-C47, C48, C49, C51, C52 and C53 and the clause of 2026-12-03 on creates are
unchanged.

**Numbering.** This addendum is appended after the addendum of 2026-12-03 on reassigning
customers (ADR-0003-C52 and C53), whose gate-3 documentation PR was merged first and whose
ADR-0003-C53 was the last control appended; it keeps the number C54 that the draft, the
EKO-3-13 code and its tests use.

**Why.** CUS-10 and ADR-0003-C52 leave a Done or Cancelled action with its owner when its customer
moves. A reopen or an edit that judged the customer's owner on a snapshot taken before the move
committed could leave an open action with the previous rep on the new owner's customer, outside
every reminders answer (ADR-0003-C50), which the new owner may not change and only a manager may
close (the Reviewer's R-01 at `f848a96` on #318). The addendum of 2026-12-03 closed the same shape
for creates. Approved by the human at gate 1 of EKO-3-13 on 2026-12-05 (Issue #330: G-1 B′,
G-2 B and G-3 A, after C-1 A in the clarification round); the text is that of
[`EKO-3-13-action-writes-wait-for-reassignment-adr0003-addendum-draft-2026-12-05.md`](EKO-3-13-action-writes-wait-for-reassignment-adr0003-addendum-draft-2026-12-05.md).

**ADR-0003-C54.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C54 | Setup: rep A's customers X and Y; on X a future visit, and a Done, a Cancelled and a To do action that A owns and authored. While a reassignment of X to rep B holds X uncommitted (after its writes, and separately before its action statement), rep A's status change of the Done and of the Cancelled action to To do and to In progress, its status change of the To do action to In progress, and its edit of each action, sent after the reassignment took X and completed after it commits, are each answered equal to the same request on a well-formed identifier that exists nowhere (status, body, headers other than `Eko-Correlation-Id`); afterwards every action of X and its history are byte-equal to their state right after the reassignment, and no action of X in To do or In progress is owned by A; the same requests while the reassignment holds Y instead are accepted without waiting; no request is answered 5xx or ends in a deadlock (SQLSTATE 40P01), and no status change or edit adds a transfer mark or opens an outbound connection; the C51 archive tests and the C52 reassignment tests pass unchanged; taking the customer lock after the action statement, taking it on the action row instead, or judging the scope or the owner on values read before the lock was granted, fails a test. |

### 2026-12-07 — The calendar-sync read list

**Status:** Accepted 2026-12-07 (gate 1 of EKO-5-02, Issue #329).

**What it restates.** The addendum of 2026-11-22's exception "except a function on the closed
system-read list" reads "except a function on the closed system-read list or on the closed
calendar-sync read list". The calendar-sync read list holds three functions. `read_sync_visit`
reads, by one visit's identifier, only the visit's owner, times, own address and cancelled
state, its customer's archived state, name, address and primary-contact phone (the allowed
columns). Two whole-table reads are permitted, by name only: `end_stopped_jobs` and
`queue_unmirrored_visits`. Each reads only the allowed columns, writes no owned row, and returns
only a count or identifiers, with no row content leaving the function. No function on the list
writes an owned row or takes a scope. Adding any further function, or any further whole-table
read, is a gate-1 decision. A function on the list is reached only from the worker's job code,
never from a module under `backend/app/api/` or `backend/app/auth/` or from a service a request
reaches. `OwnedBy` and `AllRecords` stay built only from a caller value. The event record and the
per-visit flag record are not owned tables. ADR-0003-C35 is restated, and ADR-0003-C55 is added.

**Corrections before acceptance into this text.** The list and the restated ADR-0003-C35 are the
draft's text as corrected by the human's decisions D-15 and D-16 of 2026-12-08 on Issue #329 (the
Invariant Guardian's S-01 at `0ca69f1`): the draft first said that every function on the list
reads by one visit's identifier, while two of its three functions read whole tables. The text now
names the three functions and permits the two whole-table reads by name only, and C35 checks it.

**Numbering.** This addendum is appended after the addendum of 2026-12-05 on action writes that
wait for a reassignment (ADR-0003-C54). It keeps the number C55 that the draft, the EKO-5-02 code
and its tests use.

**Why.** ADR-0006 has a job read the current data with no caller. Restating an accepted rule
and control is a declared deviation, following the addendum of 2026-11-22. Approved by the human
at gate 1 of EKO-5-02 on 2026-12-07 (Issue #329: Q-A1 A and Q-A10 A); the text is that of
[`EKO-5-02-visit-mirroring-adr0006-adr0003-adr0005-addendum-draft-2026-12-07.md`](EKO-5-02-visit-mirroring-adr0006-adr0003-adr0005-addendum-draft-2026-12-07.md).

**ADR-0003-C35 (restated) and ADR-0003-C55.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C35 (restated) | Every function under `backend/app/data/` that reads or changes rows of an owned table takes a visibility scope as a required parameter with no default, or is on the closed system-read list or the closed calendar-sync read list held in the check; each list in the check equals the list held in the test; a fixture function on an owned table with none fails; a system-read function returning a column of an owned table fails; a calendar-sync function that writes an owned row, or returns a column outside its stated set, fails; a calendar-sync function that reads a whole table fails unless it is `end_stopped_jobs` or `queue_unmirrored_visits`; a function on the calendar-sync list beyond `read_sync_visit`, `end_stopped_jobs` and `queue_unmirrored_visits` fails; `end_stopped_jobs` or `queue_unmirrored_visits` returning anything but a count or identifiers fails (carrier: `backend/tests/static/test_eko502_adr0003_c35_calendar_sync_list.py`); a function of either list imported by a module under `backend/app/api/` or `backend/app/auth/` or by a request-reached service fails; no module outside `backend/app/data/` refers to an owned table. |
| ADR-0003-C55 | After `alembic upgrade head`, neither the event record table nor the per-visit flag table is in the owned-table set of the check; the worker's job code builds no `OwnedBy` or `AllRecords`; a planted `OwnedBy(...)` in the worker's job code fails. |

### 2026-12-14 — The worker applies Google changes to visits; the page-open read needs `rep`; ADR-0003-C35 restated

**Status:** Accepted 2026-12-14 (gate 1 of EKO-5-03, Issue #377). Amended at gate 2 of EKO-5-03
on 2026-12-15 (Security Auditor finding S-01).

**What it restates.** The closed calendar-sync read list of the addendum of 2026-12-07 gains
three functions, reached only from the worker's job code: one read by one owner's subject,
returning for each confirmed event record of that owner the visit identifier, its times,
cancelled, Moved and Awaiting-decision state and the record's synchronised and own-write
columns, and no customer value; and two writes by one visit's identifier, each under that
visit's row lock and only while the visit is Planned, one writing its start, end and Moved with
the record's last synchronised values, the other writing Awaiting decision with the record's
state `deleted`. The sentence "No function on the list writes an owned row" reads "No function
on the list writes an owned row, except the two writes of the addendum of 2026-12-14, each
writing only the columns it names". Each of the two writes writes only while, judged on the
visit row it has locked first (before the event record), the visit's owner equals the owner its
event record names and no transfer mark of the visit exists; in that condition only it may name
the visit's owner and the transfer table, and it writes and returns neither. `OwnedBy` and
`AllRecords` stay built only from a caller value. The page-open read needs `rep` and is CRM-data
class. ADR-0003-C35 is restated, and ADR-0003-C56 is added.

**As built.** The three functions are `read_owner_events`, `apply_provider_times` and
`record_awaiting_decision` in `backend/app/data/calendar_events.py`, reached from
`backend/app/services/calendar_poll.py` and `backend/app/services/calendar_sync.py`:

- `read_owner_events` selects the records by the record's owner (`calendar_event.owner_subject`)
  in state `confirmed`. Beside the columns above it returns, for each record, one boolean: the
  visit is still that owner's and carries no transfer mark. It names the visit's `owner_subject`
  and the transfer table for that boolean only, and returns neither. This is the poll's exclusion
  of the visit (ADR-0006 addendum of 2026-12-14, *The transfer mark*).
- Under the visit's row lock, both writes also require that the visit is not Awaiting decision
  and ends after the caller's instant. `apply_provider_times` also requires that the record is
  still `confirmed` and still holds the synchronised, own-write and in-flight values the caller
  compared. It answers "application wins", writing nothing, when an update of the record
  committed at or after Google's `updated` instant is queued. It sets Moved only when the start
  changes. `record_awaiting_decision` accepts a record `pending` or `confirmed`, because a
  retried create answered "already exists" for a cancelled event reaches it before its record
  is confirmed.
- Lock order: the visit row, then the event record, both `FOR UPDATE`. The record's owner in the
  visit's condition is read by a subquery that takes no lock, and the transfer mark is tested for
  existence. A reassignment writes the visit's owner and inserts the mark in one transaction and
  locks no event record, so no cycle arises.
- The page-open read is `POST /api/calendar-link/read` on the calendar-link router, with the
  access-first route class. It reaches its owner only through the shared link-owner dependency
  (the session's subject, once the caller holds `rep`), and its body and query declare no field.

**Corrections before acceptance into this text.** The draft's text did not say that the by-owner
read returns the owner-and-mark boolean, so it did not say that this read names the visit's owner
column and the transfer table. It also did not say that `record_awaiting_decision` accepts a
pending record, or that `apply_provider_times` has the further conditions above. The merged code
of PR #386 and its C35 check (`backend/tests/support/ownership_checks.py`, `BY_OWNER_READS`)
do all of this, and the text follows them. ADR-0003-C35 below names the columns the by-owner read
may name, as the check holds them. The rest is the draft's text as amended on 2026-12-14.

**Residual, accepted at gate 2.** The C35 check collects only `<owned model>.<column>` names, and
the transfer table is not an owned table. So the check does not see a write to the transfer table,
and it does not see the transfer table named in either write's condition. ADR-0006-C43 holds at
runtime that the two writes leave the transfer mark byte-equal.

**Numbering.** This addendum is appended after the addendum of 2026-12-07 on the calendar-sync
read list (ADR-0003-C55). It keeps the number C56 that the draft, the EKO-5-03 code and its tests
use.

**Why.** Applying a Google time change and recording a deletion in Google write the visit with
no caller. The owner and transfer-mark condition under the lock was added at gate 2 (Security
Auditor finding S-01). Without it, a reassignment committed between the worker's read and its
write would let the previous owner's calendar change the new owner's visit. Restating an accepted
rule and control is a declared deviation, following the addendum of 2026-11-22. Approved by the
human at gate 1 of EKO-5-03 on 2026-12-14. The S-01 amendment was approved at gate 2 on
2026-12-15. The text is that of
[`EKO-5-03-google-changes-back-adr0006-adr0003-addendum-draft-2026-12-14.md`](EKO-5-03-google-changes-back-adr0006-adr0003-addendum-draft-2026-12-14.md),
as corrected above.

**ADR-0003-C35 (restated) and ADR-0003-C56.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C35 (restated) | As restated by the addendum of 2026-12-07, with: the calendar-sync list in the check holds exactly `read_sync_visit`, `end_stopped_jobs`, `queue_unmirrored_visits` and the three functions of the addendum of 2026-12-14, and equals the list held in the test; a calendar-sync function that writes an owned row fails unless it is one of the two named writes, and either of them writing a column beyond those it names fails (writing the visit's `owner_subject` included); either of them naming an owned column other than the visit's `id`, `cancelled`, `awaiting_decision`, `starts_at`, `ends_at`, `moved` and `owner_subject` fails, `owner_subject` being allowed to be named and never written; the by-owner read naming an owned column other than the visit's `id`, `owner_subject`, `starts_at`, `ends_at`, `cancelled`, `moved` and `awaiting_decision`, or reading without a filter on one owner's subject, fails, so it returns no customer column; a function of the list imported by a module under `backend/app/api/` or `backend/app/auth/` or by a request-reached service fails. |
| ADR-0003-C56 | Static and runtime: the page-open route uses the access-first route class, requires `rep`, takes the owner from the session only, and is reached by no other route; a planted route without the `rep` requirement fails. |

### 2026-12-15 — The owner's decision on an Awaiting-decision visit; the prompt read narrowed to the caller's own decidable visits

**Status:** Accepted 2026-12-15 (gate 1 of EKO-5-04, Issue #378). Amended at gate 2 of EKO-5-04
on 2026-12-15 and 2026-12-16 (Reviewer finding R-01, Invariant Guardian item U-01).

**What it adds.** From this date:

- The reschedule decision and the cancel decision are operations that change a visit named by
  identifier (addendum of 2026-11-28): they need `rep`, select the visit under `OwnedBy` the
  caller's subject with the customer condition for a caller holding `rep` without `manager`, in
  the statement that writes the row, and answer in that addendum's order; their state answer,
  last, is 409 `not awaiting decision` for a visit that is not Awaiting decision, and, for the
  reschedule, 409 `restore it first` for an own visit of an archived customer.
- The prompt read answers the visits the caller could decide: those selected by `OwnedBy` the
  caller's subject with that customer condition, Awaiting decision and not cancelled, in start
  order. The selection is the decision's write condition, never a visibility scope and never in
  its place. It needs `rep` (403 otherwise; 401 without a session), writes no row, and carries no
  count or trace of any other visit. No function is added to the closed system-read list or the
  calendar-sync list.

**As built** (merged code of PR #390):

- The routes are `GET /api/visits/awaiting-decision` (declared before `GET /api/visits/{visit_id}`),
  `POST /api/visits/{visit_id}/decision/reschedule` (the VIS-10 reschedule's body) and
  `POST /api/visits/{visit_id}/decision/cancel` (no body), on the visits router with the
  access-first route class. Each takes its scope from `visit_change_scope` and
  `visit_customer_condition` in `backend/app/services/visits.py`.
- One condition, `_decidable` in `backend/app/data/visits.py`, is the selection of the prompt read
  and of both decisions' writing `UPDATE`. It holds owner equality with the caller's subject,
  the customer condition, Awaiting decision and not cancelled; the reschedule's `UPDATE` adds the
  active customer. When a decision writes nothing, `_undecided` asks why under the same scope and
  customer condition in the same transaction, so scope is judged before state.
- The answers: 404 `not found` to a caller who cannot read the visit; 403 `not permitted` to one
  who reads it but does not own it; then 409 `not awaiting decision`; then, for the reschedule,
  409 `restore it first`. An own visit that is not Awaiting decision and whose customer is
  archived is answered 409 `not awaiting decision`, the VIS-10 order (backend assumption A-01).
  A body sent with the cancel decision is ignored, as with the VIS-10 cancel (backend assumption
  A-02).
- A visit that moved with its customer to a new owner at a reassignment is that owner's visit, so
  it is prompted to the new owner and decided by them (Issue #378, C-16). A visit that stayed with
  the previous owner after its end is in no prompt and keeps its badge, until EKO-5-06 (Q-A4 A).

**Amended at gate 2 of EKO-5-04 (2026-12-15, 2026-12-16).**

- **The reschedule decision locks the visit's customer `FOR SHARE` first** (Reviewer finding
  R-01). Before its writing `UPDATE`, the reschedule decision selects the visit's customer row,
  joined by the visit identifier and the caller's subject, `FOR SHARE OF customer`. The lock order
  is the customer, then the visit, the order of an archive (ADR-0003-C51) and of a reassignment.
  The lock selects nothing for a caller who does not own the visit, so that caller's answers do
  not change. The writing `UPDATE` is a later statement, so it judges the customer as a waiting
  archive or reassignment committed it: after an archive, 409 `restore it first`; after a
  reassignment away, 403 `not permitted`. `FOR KEY SHARE` would not wait for an archive's update
  of a non-key column.
- **The cancel decision takes no customer lock** (backend assumption A-03, accepted as a decision
  not to change behaviour). An ended Awaiting-decision visit is not moved by a reassignment, so
  the previous owner's cancel may land an instant before the reassignment commits; the visit is
  then Cancelled and nothing is sent to Google. The Reviewer and the Security Auditor judged this
  harmless.
- **Guardian U-01 (C-16).** The approved draft governs: the new owner of a visit that moved with
  its customer is prompted (above). Only the Issue's Out-of-scope line was corrected.

These narrow when a write lands and restate no accepted text.

**New control ADR-0003-C57** (table below). ADR-0003-C44 applies to the two decisions as written
("for every operation that changes a visit named by identifier"); its "at this date" list gains
them. This adds rules and restates none, so it is not a deviation. The session-exempt, role-free
and non-CRM lists are unchanged.

**Numbering.** This addendum is appended after the addendum of 2026-12-14 (ADR-0003-C56). It
keeps the number C57 that the draft, the EKO-5-04 code and its tests use.

**Corrections before acceptance into this text.** The draft's addendum text is followed, with
the "As built" paragraph naming the merged routes, the shared condition and the answers; the
gate-2 amendment above; and the developers' assumptions the human accepted at gate 2 on
2026-12-16 (A-01, A-02, A-03 of the backend ledger on Issue #378; A-02 has no test yet, owed by
follow-up [#394](https://github.com/TanerCRB/Eko_CRM/issues/394)). The control row is the
draft's.

**Residual, accepted at gate 2.**

- A cancel decision racing a reassignment is not serialised and not tested (A-03, above).
- Same class, found during verification and not caused by this change: a visit create racing an
  archive (the create locks the customer `FOR KEY SHARE`, which does not wait for the archive;
  follow-up [#391](https://github.com/TanerCRB/Eko_CRM/issues/391)), and the VIS-10 edit of an
  ended Awaiting-decision visit racing an archive or a reassignment (a stale row, nothing sent;
  follow-up [#392](https://github.com/TanerCRB/Eko_CRM/issues/392)).
- At runtime the prompt read's owner condition is told apart from visibility only in the
  reassigned-customer scenario. The static test of ADR-0003-C57 was not mutation-run.

**Why.** VIS-11: only the owner sees the prompt and decides. A caller holding `rep` and `manager`
reads other reps' visits, so the prompt cannot be the visibility scope; a visit the decision may
not write must not be prompted. The customer lock was added at gate 2 so that a decision cannot
make a visit of a customer archived or reassigned away Planned again. Approved by the human at
gate 1 of EKO-5-04 on 2026-12-15; the amendment and the assumptions were approved at gate 2 on
2026-12-15 and 2026-12-16. The text is that of
[`EKO-5-04-deletion-decision-adr0006-adr0003-addendum-draft-2026-12-15.md`](EKO-5-04-deletion-decision-adr0006-adr0003-addendum-draft-2026-12-15.md),
as corrected above.

**New control ADR-0003-C57.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C57 | Static and runtime: the two decision routes and the prompt read use the access-first route class and require `rep`; with Awaiting-decision visits of reps A and B stored, one of A on a customer reassigned to B after the visit ended, and a caller M holding `rep` and `manager` with one of its own: the prompt read answers each caller exactly its own Awaiting-decision, not cancelled visits that its decision could write, in start order then identifier, so M's answer holds only M's visit, and A's answer omits the visit of the reassigned customer; M's decisions on A's visit answer 403 `{"detail":"not permitted"}`, rep B's answer equals that for a visit identifier that exists nowhere, `manager`-only, administrator-only and role-less callers get 403 and a request without a session 401, each with every table byte-equal; a request value naming a subject, an owner or a state changes no answer; removing the owner condition from the prompt read's statement, replacing it with the visibility scope, or removing the Awaiting-decision condition from a decision's writing statement fails a test. |

### 2026-12-17 — The P2 sign-in look of the login theme; wording carried by the stylesheet; the Eko_CRM name behind the P2 wordmark; the parent page structure under review

**Status:** Accepted 2026-12-17 (gate 1 of EKO-2-03, Issue #401). Built and merged in
[PR #402](https://github.com/TanerCRB/Eko_CRM/pull/402) on 2026-12-19.

**What it changes.** From this date:

1. **Branding level.** On the application realm's login pages, the "restrained Eko_CRM branding"
   of the addendum of 2026-11-02 (G-4 A) and the "restrained visual branding" a human reviews under
   ADR-0003-C27 mean **the P2 sign-in look**: `docs/prototype/P2/` at commit 1a91098, without the
   prototype's demo-only parts and within EKO-2-03's Out of scope. The human review under C27 judges
   the pages against that look. Polish wording, the Eko_CRM name, and every boundary of the
   addendum of 2026-11-12 are unchanged. In particular the theme still holds only
   `theme.properties`, templates, one Polish message file, CSS and PNG, adds no script, SVG or font
   file, and loads nothing from another origin.
2. **Wording carried by the stylesheet.** CSS generated content (`content:`) is part of "messages
   and CSS". It may carry fixed text that no message key renders in the place the look needs. It
   never carries:
   - a page heading, a form label, a field value, a button label or a link text;
   - Keycloak's information, warning or error messages;
   - text that varies by flow state, account or request.

   Text a message key can render in the needed place goes into the message file. Generated text
   never substitutes for an element's own text, so the heading and every control's accessible name
   stay the text in the markup. Each non-empty string the stylesheets generate is listed verbatim
   in the latest entry of the review record, beside the overridden templates and message keys.
3. **The Eko_CRM name behind the P2 wordmark.** The stylesheet may replace the visible header text
   with the P2 leaf mark and wordmark. On every page the application name is then present in two
   places, and C27's automated capture reads both:
   - the document title (`loginTitle` with the realm display name "Eko_CRM");
   - the header's text "Eko_CRM" (`loginTitleHtml`), which stays in the markup and in the
     accessibility tree (visually hidden, never `display: none` or `visibility: hidden`).

   The realm display name and `loginTitleHtml` are unchanged.
4. **The parent's page structure is reviewed.** The upgrade review duty also covers the parent's
   page structure that the theme's stylesheets depend on. The latest review entry lists every
   element id, class and `data-page-id` value of the parent's pages that a selector of the theme's
   stylesheets names (the hooks). It records that each hook is still rendered by the reviewed
   version. A base-image change, or a theme change that adds a hook, is reviewed against that list
   as an overridden template is.

Every other rule and control of this decision is unchanged, including ADR-0003-C29, C30 and C31,
the OTP-secret rules of the addendum of 2026-11-12, and the account, admin, e-mail and master-realm
themes. No template is overridden by this addendum.

**Why.** The human asked on 2026-12-17 for the P2 sign-in look on Keycloak's pages. Building the
frame from messages, CSS generated content and PNG on the parent's pages reaches it without
touching the passive-content boundary of ADR-0003-C29: no template, no script, no SVG, no font.
Wording outside the message file is bounded and listed, structural drift gets a recorded review,
and ADR-0003-C58 makes both checkable. Overriding `template.ftl` or `login.ftl` would have cost
either the parent's inline behaviour (the dark-mode switch, session polling, the once-link guard,
the double-submit guard, the reveal control's loader) or a deviation from C29. Bullet 3 keeps the
application name where the existing ADR-0003-C27 check already reads it. Approved by the human at
gate 1 of EKO-2-03 on 2026-12-17 (C-6 on Issue #401: G-1/Q-A1 A, Q-A2 A, G-8/Q-A4 A, so bullet 3
applies). The text is that of
[`EKO-2-03-p2-sign-in-look-adr0003-addendum-draft-2026-12-17.md`](EKO-2-03-p2-sign-in-look-adr0003-addendum-draft-2026-12-17.md).

**The hooks as first recorded.** The review entry of 2026-12-17 in
[`identity/theme-review.md`](../../../identity/theme-review.md) lists the parent hooks the
stylesheet names when this addendum was built: `.login-pf`, `[data-page-id="login-login"]`,
`.pf-v5-c-login`, `.pf-v5-c-login__container`, `#kc-header`, `#kc-header-wrapper`,
`.pf-v5-c-login__main`, `.pf-v5-c-login__main-header`, `#kc-page-title`,
`.pf-v5-c-login__main-body`, `.pf-v5-c-login__main-footer`, `.pf-v5-c-form__label`,
`.pf-v5-c-form__label-text`, `.pf-v5-c-form-control`, `#username`, `#password`,
`.pf-v5-c-input-group`, `.pf-v5-c-input-group__item`, `.pf-m-fill`, `.pf-v5-c-button`,
`.pf-m-control`, `.pf-m-primary`, `.pf-v5-c-alert`, `.pf-v5-c-form` and `.kc-qr-code`; and the
generated stylesheet text `eko`, `crm`, `Dobre relacje rosną z każdą rozmową.` and
`Zaloguj się na swoje konto w Eko CRM.` The review record, not this list, is what a later review
compares against.

**New control ADR-0003-C58.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C58 | A static check reads the theme's stylesheets and the latest entry of the review record. Every non-empty string value of a CSS `content` property occurs verbatim in that entry's listing of stylesheet text, and the listing holds no other string. No rule generating a non-empty string selects `#kc-page-title`, a `label`, `input`, `button` or `a` element, or Keycloak's message area. Against the running custom image, each hook the entry lists is present in the pages rendered for sign-in, OTP code, OTP enrolment, update password and the error page. Each one-violation fixture fails naming its item: an unlisted generated string, a listed string the stylesheets do not generate, a generated string on `#kc-page-title`, and a listed hook absent from the rendered pages. The unmodified theme passes. |
