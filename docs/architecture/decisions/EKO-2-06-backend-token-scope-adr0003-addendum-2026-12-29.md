# EKO-2-06 — The application client's tokens carry no realm-management role — ADR-0003 addendum draft — 2026-12-29

**Status:** Accepted 2026-12-29
<!-- Only a human changes this to "Accepted <YYYY-MM-DD>". Once accepted, the section of
"Addendum text" is appended to ADR-0003 as a dated addendum; this file is never edited into the
ADR's accepted text. -->

## Context

ADR-0003 *Administrator permissions in Keycloak* (addenda of 2026-11-04) makes the application
client role `administrator` of `eko-backend` a composite of six `realm-management` roles
(`manage-users`, `view-users`, `query-users`, `query-groups`, `query-clients`, `view-clients`,
ADR-0003-C15). The `eko-backend` client left `fullScopeAllowed` unset, and Keycloak's default is
true. Every access and refresh token the backend obtained for a logged-in administrator therefore
carried those six roles, and the backend stores those tokens in its session store. The backend
reaches Keycloak directly over the internal network (`APP_OIDC_INTERNAL_URL`). Anyone with code
execution in the backend, or with the session store and its sealing key, could manage the realm's
accounts for as long as an administrator's SSO session lasts. ADR-0003's alternatives table
rejected options B and C precisely because they would put "an administrative credential to
Keycloak in the backend" (#187, raised by the Security Auditor on EKO-2-02).

Measured on Keycloak 26.8.1 (the pinned base) while planning, with a throwaway server and a realm
of the same shape:

- **`fullScopeAllowed: false` alone changes nothing.** A client's role scope always includes its
  own roles and everything they are composed of. With the composite on the client's own
  `administrator` role, the backend token still carried all six `realm-management` roles and
  `GET /admin/realms/<realm>/users` with it answered 200.
- **`KC_HOSTNAME_ADMIN` does not close admin REST on the internal listener.** With
  `KC_HOSTNAME_ADMIN` set, admin REST answered 200 with `Host: keycloak:8080`, with the public
  hostname and with the admin hostname alike (the third point of #187's definition of done). The
  token is the boundary, not the listener.
- **Admin REST authorizes by the requesting client's role scope, not by the token's claims.** A
  token of the realm's `security-admin-console` client (full scope, no `roles` client scope)
  carries no role claims at all and is accepted; a token of a client whose role scope excludes the
  `realm-management` roles is refused with 403 although the user holds them.
- **The application realm's console client could not log in.** The realm export lists
  `security-admin-console` with no redirect URI, root URL or base URL, and a realm created from it
  keeps that stub: every login through `/admin/eko/console/` is refused (`Invalid parameter:
  redirect_uri`). Until now the administrator's account work (ADR-0003-C16, K-03) was exercised
  with tokens of the application client itself, which is the authority this task removes.

The human approved the plan on 2026-12-28: a realm role, the console client made usable, the
bootstrap reconciling existing realms.

## Decision

1. **Administrator status is a realm role.** The realm role `account-administrator` is a
   composite of exactly the six `realm-management` roles of ADR-0003-C15 and the application's
   own client role `administrator`. The client role `administrator` carries nothing. Every other
   role and group carries no `realm-management` role, as before. An account is an administrator
   by holding `account-administrator`; the application still reads only the client role
   `administrator` from its tokens (ADR-0003-C5, C37 unchanged), which the realm role gives.
2. **The application client's role scope is its own roles.** `eko-backend` has
   `fullScopeAllowed: false` and no scope mappings, so its tokens carry the application's client
   roles (`rep`, `manager`, `administrator`) and nothing else: no `realm-management` role, no realm
   role.
3. **The administrator works in the application realm's own console.** The export's
   `security-admin-console` carries the settings Keycloak gives the built-in client (`rootUrl`
   `${authAdminUrl}`, `baseUrl` and redirect `/admin/eko/console/`, PKCE S256). A partial import
   never touches that built-in client, so the bootstrap applies those settings from the export on
   every run and reads them back before the public listener opens.
4. **Granting administrator status.** The mapping allow-list (addendum of 2026-11-04) names the
   realm role `account-administrator` and the client roles `manager` and `rep`; its role policy
   is "holds `account-administrator`". The bare client role `administrator` is no longer on the
   list. On an existing realm its permission `eko112-map-administrator` goes with the client
   role the partial import recreates (Keycloak 26.8.1 drops a role's permission with the role;
   measured, and a bootstrap without any deletion step still passed ADR-0003-C64); the
   bootstrap verifies it absent and fails closed otherwise. An
   administrator makes another account an administrator by granting the realm role from the
   console.
5. **Existing realms.** On a rerun against an existing volume the partial import (`OVERWRITE`)
   already replaces the `eko-backend` client, its roles and the realm role with the export's, so
   the composite, the role scope and the realm role follow the export. The bootstrap then gives its
   administrator account the realm role, applies the console settings, reconciles the allow-list,
   and reads the whole role model back live; any difference fails the run closed before the public
   listener opens ("application security settings not applied", exit 7). The read covers the
   application client's effective role scope as Keycloak evaluates it (its own three roles, no
   realm role, nothing of any other client), the application roles carrying nothing, the realm
   role's full composite set, every other realm role and every group (none reaches a
   `realm-management` role or the realm role), the administrator's mappings and the console
   client's settings, flow switches and PKCE. A role or client the read cannot find is drift too.

## Controls

| Identifier | Control | Carrier |
|---|---|---|
| ADR-0003-C15 (restated) | In the realm export, the realm role `account-administrator` is composed of exactly the six `realm-management` roles and the client role `eko-backend` `administrator`; the client role `administrator` and every other role and group carry no `realm-management` role; `eko-backend` has `fullScopeAllowed: false`; the console client carries its redirect, root and PKCE settings; the allow-list names `account-administrator`, `manager` and `rep` and retires the bare-role permission | `backend/tests/static/test_eko112_k01_realm_export.py` |
| ADR-0003-C16 (restated) | The account management, application-role assignment and denials of C16 are exercised with a token of the application realm's own console client for an account holding `account-administrator` | `backend/tests/runtime/test_eko112_k03_runtime_roles_and_events.py` |
| ADR-0003-C62 | Against the running composition, the bootstrap administrator's access and refreshed tokens obtained through `eko-backend` carry roles of `eko-backend` only (with `administrator`) and no realm role at all; admin REST answers 403 to them on the internal listener (`keycloak:8080`, from inside the backend container) for reading users, clients and groups and for writing a user's realm role mappings (which stay unchanged), and through the admin listener; the same person's console token is answered 200 on the internal listener | `backend/tests/runtime/test_eko206_k01_backend_token_scope.py` |
| ADR-0003-C63 | From the console, an administrator grants `account-administrator` to an account, and a direct grant of a `realm-management` role to it is refused | `backend/tests/runtime/test_eko206_k01_backend_token_scope.py` |
| ADR-0003-C64 | A realm planted with the earlier shape (composite client role, direct client-role mapping, no realm role, full role scope, stub console client without redirect or PKCE, retired permission; each checked as planted) is reconciled by a bootstrap rerun: the export's role model, the administrator holding the realm role and no direct client role, the console's redirect and PKCE, the retired permission gone; the backend token refused by admin REST again | `backend/tests/runtime/test_eko206_k01_backend_token_scope.py` |

## Residual risk

- **The backend still holds application tokens.** Code execution in the backend, or the session
  store with its sealing key, still yields valid tokens of staff for the application's own API.
  This decision removes Keycloak administration from them, nothing else.
- **Console tokens are unchanged.** The console client keeps Keycloak's full role scope, so a
  console token of an administrator carries the six roles' authority. It lives in the
  administrator's browser, not in the backend.
- **A bootstrap rerun drops staff role mappings (pre-existing, not changed here).** The partial
  import with `OVERWRITE` deletes and re-creates the `eko-backend` client and the realm role, and
  with them every user's mapping to their roles (measured on Keycloak 26.8.1: two users' direct
  `administrator` and `rep` mappings, and a realm-role mapping, were all gone after one rerun with
  the unchanged export). The bootstrap restores only its own administrator account. This is
  why decision 5 has no step that moves other users' direct `administrator` mappings: none is
  left by the time the bootstrap runs. It is recorded as a separate follow-up (#436); until it is fixed,
  a rerun against a realm with real staff requires the operator to re-grant roles.
- **The allow-list does not limit grants of other non-administrative roles (pre-existing,
  observed here).** On the composed realm, an administrator's console token was refused when
  granting `realm-management` roles, but granted with 204 the bare client role `administrator`,
  the realm roles `offline_access` and `uma_authorization`, and the `account` client role
  `manage-account`, none of them on the allow-list. The 2026-11-04 addendum's statement that the
  administrator "may assign and unassign only" the listed roles is therefore not enforced by
  Keycloak 26.8.1's fine-grained permissions for roles outside `realm-management`. The holder of a
  bare `administrator` gets the application role without console authority; `offline_access`
  stays out of every backend token (the client's role scope and its scopes exclude it). Recorded as
  a separate follow-up (#437); this decision neither relies on nor changes it.
- **Console tokens are issued on the public host.** The public listener's allow-list forwards the
  application realm's authorization and token endpoints, so anyone holding an administrator's
  password and one-time code can obtain a `security-admin-console` token through `<auth-host>`.
  The public listener refuses every `/admin` path, so that token reaches admin REST only from the
  company network through the admin listener, or from inside the composition. This is no
  regression: before this decision the same person's `eko-backend` tokens, issued on the same
  public endpoints, carried the same six roles. Which host the console's own script uses for its
  login was not measured.
- **A direct grant by a break-glass account.** Master-realm accounts can still map the bare client
  role `administrator`; the holder then has the application role without console authority. No
  account of the application realm can make that grant.

## Addendum text

### ADR-0003 — addendum 2026-12-29 (EKO-2-06): the application client's tokens carry no realm-management role

Administrator status is the realm role `account-administrator`, composed of exactly the six
`realm-management` roles of the addenda of 2026-11-04 and the application client role
`administrator`; that client role carries nothing, and the application client `eko-backend` has
`fullScopeAllowed: false`. Tokens the backend obtains carry only the application's client roles,
and Keycloak's admin REST refuses them on every listener. The administrator manages accounts in
the application realm's own administration console, whose client the export and the bootstrap
configure. The mapping allow-list names `account-administrator`, `manager` and `rep`. Keycloak
26.8.1 does not refuse admin REST on its internal listener when `KC_HOSTNAME_ADMIN` is set; the
token's client and role scope are the boundary. ADR-0003-C15 and C16 are restated; controls
ADR-0003-C62..C64.
