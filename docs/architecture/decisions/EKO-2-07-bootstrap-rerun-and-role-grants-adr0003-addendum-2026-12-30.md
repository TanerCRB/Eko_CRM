# EKO-2-07 — A bootstrap rerun keeps every user's role mappings; an administrator grants only the listed roles — ADR-0003 addendum draft — 2026-12-30

**Status:** Draft — pending approval
<!-- Only a human changes this to "Accepted <YYYY-MM-DD>". Once accepted, the section of
"Addendum text" is appended to ADR-0003 as a dated addendum; this file is never edited into the
ADR's accepted text. -->

This draft covers #436 (PR A). The part for #437 (PR B) is marked as such and is filled in by
PR B before this draft is put to the human.

## Context

The bootstrap imports the versioned realm export on every run. A new realm is created from it;
an existing realm took it through `partialImport` with `ifResourceExists=OVERWRITE`
(`scripts/keycloak-bootstrap.sh`). Measured on a throwaway Keycloak 26.8.1 (the digest-pinned
base of `identity/Dockerfile`) with the unchanged export of main `af3139a7`, after granting
synthetic accounts `rep`, `manager` and `account-administrator` and a group membership:

- OVERWRITE deleted and re-created every exported realm role and every exported client role (23)
  and the application client `eko-backend` (built-in clients were left alone). Every one of them
  came back with a new identifier.
- Every user lost each mapping to those roles: `rep`, `manager`, `account-administrator`, and
  `default-roles-eko` too. Every account of the realm, not only staff, was left without its
  default role (and with it `offline_access` and `uma_authorization`). Group memberships
  survived.
- The allow-list's map-role permissions (`eko112-map-*`) were dropped with the re-created roles;
  the role policy survived pointing at the deleted role. The client secret and root URL were
  reset (the bootstrap sets both again).
- The bootstrap then restored only its own administrator account. Any rerun against a realm with
  real staff (an upgrade, a configuration change, the EKO-1-08 restore procedure) silently took
  every person's access away.

The EKO-2-06 addendum (2026-12-29, decisions 4 and 5) relied on that OVERWRITE behaviour: the
retired permission `eko112-map-administrator` was left to Keycloak to drop with the re-created
role, and no step moved other users' direct `administrator` mappings because none survived. Both
statements stop holding with this addendum; decision 3 below replaces them.

Measured with `ifResourceExists=SKIP` on the same realm: every role, client, user mapping, group
membership, allow-list permission, the secret and the root URL keep their identifiers and
values; a role the export adds is created; a change the export makes to an existing role or
client (a redirect URI, `fullScopeAllowed`, a role description, a composite removed) is not
applied. Measured for an admin REST update of the application client: a PUT of the export's
representation applies every field it carries and replaces the protocol mappers (adds the
listed, removes the unlisted); it leaves the default and optional client scopes alone; it
ignores a null (a URL is cleared only by an empty string); it merges attributes and flow
overrides (a key left out keeps its value, a key with an empty value is removed). Adding a
client scope the client already holds in the other kind (default or optional) is accepted and
ignored. Keycloak itself writes the attributes `realm_client` and `client.secret.creation.time`.

## Decision

1. **The import of an existing realm takes only what the realm lacks.** `partialImport` runs
   with `ifResourceExists=SKIP`. Nothing the realm already holds is deleted or re-created by the
   import, so no user's role mapping or group membership and no allow-list permission is touched
   by it. A new realm is still created from the export.
2. **The bootstrap applies the export to existing resources itself (reconcile step).** Before
   anything else in the application step, `scripts/keycloak-bootstrap.py` writes, by admin REST:
   - the application client `eko-backend` from the export's representation (protocol mappers
     included), with the live identifier, the deployment's secret and the application's origin as
     root URL; `protocol` `openid-connect`, `enabled` true, `consentRequired` false, `clientAuthenticatorType`
     `client-secret`, `authorizationServicesEnabled` false and `adminUrl`/`baseUrl` as the export
     has them (empty) are written explicitly; every flow binding override is cleared; the
     export's attributes are written and Keycloak's own two are kept. Any other live attribute is
     not written and not removed: the live read refuses it (decision 5);
   - a fresh registration access token for it, discarded unread: the SKIP import keeps the
     earlier one, and issuing a new one invalidates it (measured on Keycloak 26.8.1); the answer,
     which also carries the client secret, is neither kept nor logged;
   - its default and optional client scopes, exactly the export's: every removal of both kinds
     first, then every addition, so a scope moved between the kinds converges in one run;
   - every exported realm role and every `eko-backend` client role: description, attributes and
     exactly the export's composites (missing ones added, surplus ones removed), the default role
     `default-roles-eko` included.

   The step writes no account's role mappings. The bootstrap's other steps write only its own
   accounts' mappings: the bootstrap administrator's realm role (decision 4) and the reviewer's
   master-realm roles. Built-in clients other than the console (whose settings the EKO-2-06 step
   applies) are not reconciled.
3. **Retired is explicit; unknown fails closed.** The role-mapping policy
   (`identity/eko-role-mapping-policy.json`) names retired roles (`retiredRoles`, by container:
   the realm or `eko-backend`) and retired clients (`retiredClients`); the bootstrap deletes
   them. A name the export owns, or a Keycloak built-in (the clients `realm-management`,
   `admin-permissions`, `account`, `account-console`, `admin-cli`, `broker`,
   `security-admin-console`; the realm roles `default-roles-eko`, `offline_access`,
   `uma_authorization`), is refused before anything is deleted. The retired map-role permissions (`retiredPermissions`) are deleted by the allow-list
   step and verified absent. A role or client the realm holds and the export neither defines nor
   retires is not deleted (it may carry real mappings): it keeps the public listener closed with
   the settings-drift exit until an operator removes it or the export takes it over. The
   Keycloak-created `admin-permissions` client is the one expected client the export does not
   list. The shipped policy retires no role and no client.
4. **The bootstrap's own administrator account holds administrator status through the realm role
   only.** A direct mapping of the bare client role `administrator` left on that account by an
   earlier role model is removed by the bootstrap. Other accounts' direct mappings are not
   changed (see Residual risk).
5. **The live read before the public listener opens covers the export's ownership.** In
   addition to the EKO-2-06 role-model read, the run is failed closed ("application security
   settings not applied", exit 7) when:
   - the realm holds a client the export does not list (other than `admin-permissions`), or a
     realm or `eko-backend` role the export does not define, or lacks one it defines;
   - the application client differs from the export in `name`, `publicClient`, `bearerOnly`,
     `standardFlowEnabled`, `implicitFlowEnabled`, `directAccessGrantsEnabled`,
     `fullScopeAllowed`, `serviceAccountsEnabled`, `redirectUris`, `webOrigins`,
     `frontchannelLogout`, `adminUrl`, `baseUrl` or any exported attribute; is not enabled;
     requires consent; authenticates other than by client secret; has authorization services
     enabled; carries any flow binding override; carries an attribute outside the export's and
     Keycloak's own two; differs in its protocol mappers (name, type, configuration) or in its
     default or optional client scopes (`rootUrl` and the callback have their EKO-2-01 check);
   - an exported realm role or `eko-backend` role differs from the export in description or
     attributes, or an exported realm role carries other composites than the export's;
   - the permissions client's authorization entries (policies and permissions) are not exactly
     the role-mapping policy's;
   - a group, default groups included, is mapped to a `realm-management` role, to
     `account-administrator` or to any `eko-backend` role (the export defines no group);
   - any account or group holds a `realm-management` role or the bare `eko-backend`
     `administrator` directly (both come only through `account-administrator`, which anyone may
     hold), or the bootstrap's own account holds any client role directly. Holders are read per
     role through Keycloak's paginated role-users and role-groups endpoints, which list direct
     holders only (measured: an account holding the bare role through `account-administrator`,
     or a role through a group, is not listed). The notice names the role and the holder by
     identifier only, never by username or address, and no mapping is changed;
   - the roles of any client other than `eko-backend` — every client the realm lists, built-in
     or not — differ, by name or by direct composites, from what Keycloak 26.8.1 gives a realm
     created from this export with fine-grained admin permissions on (recorded as a constant,
     measured 2026-12-30 on a fresh realm: `realm-management` and `account` carry roles;
     `account-console`, `admin-cli`, `admin-permissions`, `broker` and `security-admin-console`
     carry none, so any role on them is drift); or the transitive composite closure of
     `account-administrator` or `default-roles-eko` differs from the one the export and that
     constant define. The closure comparison is a second line behind the direct ones: it alone
     catches a composite a role carries while its composite flag reads false. Keycloak refuses
     any composite change on a `realm-management` role with 403 even to the master
     administrator (measured);
   - a group, at any depth and on any page (top-level groups and every group's children are
     read in pages of 100; children otherwise come 10 at a time, measured), holds a client role
     outside the export and that constant, or a set of roles whose transitive closure reaches a
     `realm-management` role, `account-administrator` or an `eko-backend` role; the group is
     named by identifier. The closure part of this check is currently redundant with the direct
     ones (an unknown client role, an `eko-backend` role, a directly escalating role, and the
     pinned per-client and realm-role composites): no realm state reaches it that those miss,
     and a mutation removing it survives by design. It is kept as defence in depth against a
     future weakening of the direct checks;
   - the application client's protocol is not `openid-connect`.

   A read that fails part-way (an unreadable role or client, a network error) keeps every label
   found before it and adds "role model unreadable"; it ends in exit 7, never exit 1. The
   drift notice escapes control characters, so a role or group name cannot forge a line.
6. **Failure.** A crash anywhere in the reconcile step leaves every account's mappings untouched
   (the step writes none) and the public listener closed; a partly reconciled realm fails the
   live read (exit 7) or the step itself (exit 1). Recovery is a rerun of the bootstrap: every
   write sets a value or a set to the export's, so a rerun converges, a client scope moved
   between the kinds included (decision 2). A fail-closed rerun caused by state the bootstrap
   refuses to remove (an unknown role or client, an unnamed attribute, an extra authorization
   entry, a group grant, a stray direct holder, a built-in composite) needs the operator to
   remove it first; the drift notice on the bootstrap's error output names what differs.

**PR B (#437), placeholder.** An administrator may grant and unassign only
`account-administrator`, `manager` and `rep`; the realm role stops carrying `manage-users`,
whose holder may map every non-`realm-management` role, and user management comes from a
fine-grained Users permission instead. Filled in by PR B with its evidence and controls
ADR-0003-C66 and ADR-0003-C67.

## Controls

| Control | Statement | Carrier |
|---|---|---|
| ADR-0003-C65 | Against the running composition, after the bootstrap has run once: synthetic accounts granted `rep`, `manager` and `account-administrator` (each also holding `default-roles-eko`) and a group membership keep exactly those mappings and that membership through bootstrap reruns; the application client, the exported roles and the allow-list's policy and permissions keep their identifiers; drift planted before the rerun (a second redirect URI, a changed mapper, web origins and front-channel logout on the application client, a browser-flow override, a composite removed from the administrator realm role and from `default-roles-eko`, an extra default client scope; each checked as planted) is gone after it; an unknown realm role, an unnamed client attribute, a direct `realm-management` role on an account, a `realm-admin` composite on the built-in `account` role `manage-account`, and a role of its own on `account-console` composed of `realm-admin` and held by an account each fail a rerun closed on their own (exit 7; every mapping, the stray ones included, and the composites kept) and, once removed by hand, the next rerun succeeds; the deployment's client secret still authenticates the application client. Statically: the existing-realm import is `SKIP`; the reconcile step writes the export's client (defaulted fields, cleared overrides, the deployment's secret and root URL), client scopes (a move between the kinds included), role descriptions, attributes and composites, deletes only retired roles and clients, refuses to retire the export's own or built-ins, and writes no account's mappings; the bootstrap account's direct bare `administrator` mapping and the retired map-role permission are deleted; the live read fails closed on every difference of decision 5, stray holders are read across every page and named by identifier only | `backend/tests/runtime/test_eko207_k01_bootstrap_rerun.py`, `backend/tests/static/test_eko207_bootstrap_reconcile.py`, `backend/tests/static/test_eko201_bootstrap_preconditions.py` |
| ADR-0003-C64 (unchanged statement) | The EKO-2-06 rerun carrier now proves the reconcile step instead of the OVERWRITE import: the planted composite on the bare client role, the planted full role scope, the deleted realm role (re-added by the import), the direct client-role mapping on the bootstrap administrator and the planted retired permission are each undone by the bootstrap's own writes | `backend/tests/runtime/test_eko206_k01_backend_token_scope.py` |
| ADR-0003-C66 | PR B (#437) | PR B |
| ADR-0003-C67 | PR B (#437) | PR B |

## Residual risk

- **Stray direct mappings survive a rerun, and stop it.** Under OVERWRITE direct mappings of
  the bare client role `administrator` were wiped by accident; now they stay. The live read
  verifies that no account or group holds it, or any `realm-management` role, directly, and
  fails the run closed if one does; removing the mapping is an operator decision, never the
  bootstrap's. PR B's allow-list refuses new grants of the bare role.
- **The group-closure comparison has no test of its own.** It is redundant with the direct
  checks today (decision 5), so no test can fail on its removal; it guards only against a
  future weakening of those checks, and such a change must keep it or replace it knowingly.
- **The client-role baseline is tied to Keycloak 26.8.1.** A Keycloak upgrade that
  changes the roles of any client other than `eko-backend` fails the first
  bootstrap after it closed, until the constant is re-measured with the new base (the same duty
  as the U-02 observation on a base change). A realm created by an earlier Keycloak with other
  built-ins fails the same way.
- **The export no longer reaches existing resources by itself.** A future change to the export
  that the reconcile step does not apply (a field outside the reconciled set, a built-in client
  other than the console) has no effect on an existing realm. The live read names the fields it
  compares; a change outside them needs the reconcile step and the read extended together.
- **Unknown roles or clients stop a rerun.** A role or client someone adds by hand keeps the
  public listener closed until it is removed or the export takes it over. This is the intended
  fail-closed behaviour; it is an operator action, not an automatic deletion.

## Addendum text

### ADR-0003 — addendum 2026-12-30 (EKO-2-07): a bootstrap rerun keeps every user's role mappings

The bootstrap imports the realm export into an existing realm with `ifResourceExists=SKIP` and
applies the export to the existing application client and exported roles itself (client fields,
defaulted fields, flow overrides and protocol mappers, default and optional client scopes, role
descriptions, attributes and exact composites). No import or reconcile step writes any account's
role mappings other than the bootstrap's own accounts'; roles and clients are deleted only when
the role-mapping policy names them as retired (never the export's own or a built-in), and a role
or client the export neither defines nor retires fails the run closed, as do an unnamed client
attribute, an authorization entry outside the policy, a group mapped to an administrative or
application role, any direct holder of a `realm-management` role or of the bare application
`administrator` role (named by identifier, never stripped), and built-in client role composites
or administrator/default role closures that differ from Keycloak 26.8.1's recorded set. The bootstrap's own administrator
account loses any direct mapping of the bare client role `administrator`. The live read before
the public listener opens covers the export's ownership: client and role sets, the application
client's fields, mappers and client scopes, and every exported role's composites (ADR-0003-C65).
Supersedes the statements of the 2026-12-29 addendum that rely on the OVERWRITE import
(decisions 4 and 5 there). Measured on Keycloak 26.8.1: the earlier OVERWRITE import took every
exported role away from every user, `default-roles-eko` included.
