"""EKO-2-06 (#187): the tokens the backend obtains carry no realm-management authority.

Before this task the application client role `administrator` was a composite of six
realm-management roles and the application client kept Keycloak's default full role scope, so
every access and refresh token the backend obtained (and stored) for a logged-in administrator
carried `manage-users` and its siblings, and Keycloak accepted those tokens on the admin REST
API, including on the internal listener the backend reaches directly (`keycloak:8080`).
Measured on Keycloak 26.8.1 while planning: `fullScopeAllowed` false alone does not help, because
a client's role scope always includes its own roles and everything they are composed of.

The role model is now: realm role `account-administrator` = the console roles (five since
EKO-2-07, without `manage-users`) plus the application's own `administrator` role; the client
role `administrator` carries nothing; the application client's role scope is its own roles.
The administrator manages accounts through the application realm's own administration console
client (`security-admin-console`).

The carriers below log the bootstrap administrator in through both clients of the composed
realm. The backend token must carry only application roles and be refused by admin REST, on
the internal listener and through the proxy; the console token of the same person must be
accepted, which also records that Keycloak does NOT refuse admin REST on its internal listener
when `KC_HOSTNAME_ADMIN` is set (the token, not the listener, is the boundary). The second
carrier plants the earlier realm shape on an existing volume and proves a bootstrap rerun
reconciles it.
"""

import base64
import json
import secrets
from typing import Any, cast

import pytest

from tests.runtime.conftest import Composition, Started
from tests.runtime.keycloak_client import RealmClient, prepare, run_bootstrap
from tests.support import eko112_fixtures as fixtures

pytestmark = pytest.mark.runtime

ADMINISTRATOR_REALM_ROLE = "account-administrator"
# The six console roles of the earlier realm shape (planted by the second carrier). EKO-2-07
# (#437): the reconciled realm role carries them without `manage-users`, which let a holder map
# any role outside realm-management; user management comes from the fine-grained Users
# permission instead.
CONSOLE_ROLES = {
    "manage-users",
    "view-users",
    "query-users",
    "query-groups",
    "query-clients",
    "view-clients",
}
RECONCILED_CONSOLE_ROLES = CONSOLE_ROLES - {"manage-users"}
RETIRED_PERMISSION = "eko112-map-administrator"

# Admin REST on the internal listener, from inside the backend container: the exact network
# position of the backend. The token arrives inside the script on stdin, never on a command
# line; only the status code comes back.
INTERNAL_ADMIN_CALL = """
import urllib.error, urllib.request
request = urllib.request.Request(
    "http://keycloak:8080/admin/realms/eko/" + %r,
    data=%r,
    method=%r,
    headers={"Authorization": "Bearer " + %r, "Content-Type": "application/json"},
)
try:
    with urllib.request.urlopen(request, timeout=30) as response:
        print(response.status)  # leftovers-allow: the probe reports its status on stdout
except urllib.error.HTTPError as error:
    print(error.code)  # leftovers-allow: the probe reports its status on stdout
"""


def claims(token: str) -> dict[str, Any]:
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    decoded: dict[str, Any] = json.loads(base64.urlsafe_b64decode(payload))
    return decoded


def internal_admin_status(
    composition: Composition,
    token: str,
    method: str = "GET",
    path: str = "users?max=1",
    body: Any = None,
) -> int:
    payload = None if body is None else json.dumps(body).encode()
    result = composition.python_in_backend(INTERNAL_ADMIN_CALL % (path, payload, method, token))
    assert result.returncode == 0, result.stderr[-2000:]
    return int(result.stdout.strip().splitlines()[-1])


def administrator_credentials(composition: Composition) -> tuple[str, str]:
    return (
        fixtures.ACCOUNTS["administrator"],
        composition.env[fixtures.PASSWORD_VARIABLES["administrator"]],
    )


def backend_tokens(composition: Composition) -> dict[str, Any]:
    """The administrator's tokens as the backend obtains them (code flow, client secret)."""
    username, password = administrator_credentials(composition)
    client = RealmClient(composition, "eko")
    try:
        return client.browser_token(
            username,
            password,
            client_id="eko-backend",
            client_secret=composition.env["OIDC_CLIENT_SECRET"],
        )
    finally:
        client.close()


def console_token(composition: Composition) -> str:
    username, password = administrator_credentials(composition)
    client = RealmClient(composition, "eko")
    try:
        return client.console_token(username, password)
    finally:
        client.close()


def application_roles_only(token: str) -> list[str]:
    """Empty when the token carries the application role `administrator`, nothing of any other
    client and no realm role at all; otherwise the reasons."""
    found = claims(token)
    resource_access = found.get("resource_access") or {}
    problems = [f"roles of {name}" for name in sorted(resource_access) if name != "eko-backend"]
    if "administrator" not in (resource_access.get("eko-backend") or {}).get("roles", []):
        problems.append("no application administrator role")
    realm_roles = (found.get("realm_access") or {}).get("roles", [])
    if realm_roles:
        problems.append(f"realm roles {sorted(realm_roles)}")
    return problems


def breakglass(composition: Composition) -> tuple[RealmClient, str]:
    master = RealmClient(composition, "master")
    token = master.direct_master_token(
        fixtures.ACCOUNTS["breakglass_one"],
        composition.env[fixtures.PASSWORD_VARIABLES["breakglass_one"]],
    )
    return master, token


def one(items: Any, what: str) -> dict[str, Any]:
    assert isinstance(items, list) and len(items) == 1, f"expected one {what}"
    return cast(dict[str, Any], items[0])


def client_named(master: RealmClient, token: str, name: str) -> dict[str, Any]:
    return one(
        master.admin_json(token, "GET", "clients", params={"clientId": name}, realm="eko"),
        f"client {name}",
    )


def user_named(master: RealmClient, token: str, name: str) -> dict[str, Any]:
    return one(
        master.admin_json(
            token, "GET", "users", params={"username": name, "exact": "true"}, realm="eko"
        ),
        f"account {name}",
    )


def test_eko206_k01_backend_token_carries_no_console_authority(
    keycloak_running: Started,
) -> None:
    composition = keycloak_running.composition
    tokens = backend_tokens(composition)
    access = tokens["access_token"]
    assert application_roles_only(access) == [], claims(access).get("resource_access")

    # The refreshed token is what the backend stores next; same scope.
    app = RealmClient(composition, "eko", listener="auth")
    try:
        refreshed = app.refresh(
            "eko-backend", tokens["refresh_token"], composition.env["OIDC_CLIENT_SECRET"]
        )["access_token"]
    finally:
        app.close()
    assert application_roles_only(refreshed) == [], claims(refreshed).get("resource_access")

    # Admin REST refuses the backend's token on the internal listener and through the proxy:
    # reads of each kind the console roles cover, and a role-mapping write.
    assert internal_admin_status(composition, access) == 403
    assert internal_admin_status(composition, refreshed) == 403
    assert internal_admin_status(composition, access, path="clients") == 403
    assert internal_admin_status(composition, access, path="groups") == 403
    master, breakglass_token = breakglass(composition)
    try:
        target = user_named(master, breakglass_token, fixtures.ACCOUNTS["administrator"])
        offline = master.admin_json(breakglass_token, "GET", "roles/offline_access", realm="eko")
        held_before = master.admin_json(
            breakglass_token, "GET", f"users/{target['id']}/role-mappings/realm", realm="eko"
        )
        write = internal_admin_status(
            composition,
            access,
            method="POST",
            path=f"users/{target['id']}/role-mappings/realm",
            body=[offline],
        )
        assert write == 403, write
        held_after = master.admin_json(
            breakglass_token, "GET", f"users/{target['id']}/role-mappings/realm", realm="eko"
        )
        assert held_after == held_before, "the refused write changed the mappings"
    finally:
        master.close()
    admin = RealmClient(composition, "eko")
    try:
        assert admin.admin(access, "GET", "users", params={"max": "1"}).status_code == 403
    finally:
        admin.close()

    # Contrast, same person, same listener: the console token is accepted. The internal
    # listener serves admin REST although KC_HOSTNAME_ADMIN is set, so the boundary is the
    # token's client and role scope, not the listener.
    console = console_token(composition)
    assert internal_admin_status(composition, console) == 200


def test_eko206_k01_console_grants_administrator_status_through_the_realm_role(
    keycloak_running: Started,
) -> None:
    """From the console an administrator makes another account an administrator by granting
    the realm role (which carries realm-management roles through its composite), while a direct
    grant of a realm-management role stays refused (ADR-0003-C16). The role representation is
    read with the break-glass account: the console's own token has no `view-realm`."""
    composition = keycloak_running.composition
    token = console_token(composition)
    admin = RealmClient(composition, "eko")
    master, breakglass_token = breakglass(composition)
    name = "eko206-synthetic-" + secrets.token_hex(4)
    try:
        created = admin.admin(
            token,
            "POST",
            "users",
            json_body={
                "username": name,
                "email": f"{name}@example.org",
                "firstName": "EKO206",
                "lastName": "Synthetic",
                "enabled": True,
            },
        )
        assert created.status_code == 201, created.status_code
        target = user_named(master, breakglass_token, name)
        realm_role = master.admin_json(
            breakglass_token, "GET", f"roles/{ADMINISTRATOR_REALM_ROLE}", realm="eko"
        )
        granted = admin.admin(
            token, "POST", f"users/{target['id']}/role-mappings/realm", json_body=[realm_role]
        )
        assert granted.status_code == 204, granted.status_code
        held = master.admin_json(
            breakglass_token, "GET", f"users/{target['id']}/role-mappings/realm", realm="eko"
        )
        assert ADMINISTRATOR_REALM_ROLE in {item["name"] for item in held}
        management = client_named(master, breakglass_token, "realm-management")
        manage_users = master.admin_json(
            breakglass_token,
            "GET",
            f"clients/{management['id']}/roles/manage-users",
            realm="eko",
        )
        refused = admin.admin(
            token,
            "POST",
            f"users/{target['id']}/role-mappings/clients/{management['id']}",
            json_body=[manage_users],
        )
        assert not 200 <= refused.status_code < 300, refused.status_code
    finally:
        found = master.admin_json(
            breakglass_token,
            "GET",
            "users",
            params={"username": name, "exact": "true"},
            realm="eko",
        )
        for item in found:
            master.admin(breakglass_token, "DELETE", f"users/{item['id']}", realm="eko")
        admin.close()
        master.close()


def plant_earlier_shape(composition: Composition) -> None:
    """The realm as a bootstrap before EKO-2-06 left it: composite client role with the six
    console roles, a direct client-role mapping for the administrator, no realm role, the
    default full role scope, the stub console client and the retired map-role permission."""
    master, token = breakglass(composition)
    try:
        application = client_named(master, token, "eko-backend")
        management = client_named(master, token, "realm-management")
        bare = master.admin_json(
            token, "GET", f"clients/{application['id']}/roles/administrator", realm="eko"
        )
        console_roles = [
            master.admin_json(token, "GET", f"clients/{management['id']}/roles/{name}", realm="eko")
            for name in sorted(CONSOLE_ROLES)
        ]
        administrator = user_named(master, token, fixtures.ACCOUNTS["administrator"])
        master.admin_json(
            token,
            "DELETE",
            f"roles/{ADMINISTRATOR_REALM_ROLE}",
            expected=204,
            realm="eko",
        )
        master.admin_json(
            token,
            "POST",
            f"clients/{application['id']}/roles/administrator/composites",
            json_body=console_roles,
            expected=204,
            realm="eko",
        )
        master.admin_json(
            token,
            "POST",
            f"users/{administrator['id']}/role-mappings/clients/{application['id']}",
            json_body=[bare],
            expected=204,
            realm="eko",
        )
        full = master.admin_json(token, "GET", f"clients/{application['id']}", realm="eko")
        full["fullScopeAllowed"] = True
        master.admin_json(
            token,
            "PUT",
            f"clients/{application['id']}",
            json_body=full,
            expected=204,
            realm="eko",
        )
        console = client_named(master, token, "security-admin-console")
        console.update(rootUrl=None, baseUrl=None, redirectUris=[], webOrigins=[])
        # Keycloak merges client attributes on update: a key left out keeps its stored value,
        # so the plant blanks it (the earlier stub carried no PKCE requirement).
        attributes = dict(console.get("attributes") or {})
        attributes["pkce.code.challenge.method"] = ""
        console["attributes"] = attributes
        master.admin_json(
            token,
            "PUT",
            f"clients/{console['id']}",
            json_body=console,
            expected=204,
            realm="eko",
        )
        permissions = client_named(master, token, "admin-permissions")
        base = f"clients/{permissions['id']}/authz/resource-server"
        policy = one(
            master.admin_json(
                token,
                "GET",
                f"{base}/policy",
                params={"name": "eko112-application-administrator"},
                realm="eko",
            ),
            "role policy",
        )
        master.admin_json(
            token,
            "POST",
            f"{base}/permission/scope",
            json_body={
                "name": RETIRED_PERMISSION,
                "resourceType": "Roles",
                "scopes": ["map-role"],
                "resources": [bare["id"]],
                "policies": [policy["id"]],
                "decisionStrategy": "UNANIMOUS",
            },
            expected=201,
            realm="eko",
        )
    finally:
        master.close()


def role_model_state(composition: Composition) -> dict[str, Any]:
    master, token = breakglass(composition)
    try:
        application = client_named(master, token, "eko-backend")
        bare = master.admin_json(
            token, "GET", f"clients/{application['id']}/roles/administrator", realm="eko"
        )
        realm_role = master.admin(token, "GET", f"roles/{ADMINISTRATOR_REALM_ROLE}", realm="eko")
        composites: set[str] = set()
        if realm_role.status_code == 200:
            composites = {
                f"{'client' if item.get('clientRole') else 'realm'}:{item['name']}"
                for item in master.admin_json(
                    token, "GET", f"roles/{ADMINISTRATOR_REALM_ROLE}/composites", realm="eko"
                )
            }
        administrator = user_named(master, token, fixtures.ACCOUNTS["administrator"])
        mappings = master.admin_json(
            token, "GET", f"users/{administrator['id']}/role-mappings", realm="eko"
        )
        console = client_named(master, token, "security-admin-console")
        permissions = client_named(master, token, "admin-permissions")
        names = {
            item["name"]
            for item in master.admin_json(
                token,
                "GET",
                f"clients/{permissions['id']}/authz/resource-server/permission/scope",
                realm="eko",
            )
        }
        return {
            "full scope": application.get("fullScopeAllowed"),
            "bare composite": bool(bare.get("composite")),
            "realm role composites": composites,
            "administrator realm roles": {
                item["name"] for item in mappings.get("realmMappings") or []
            },
            "administrator client roles": {
                client: sorted(item["name"] for item in body["mappings"])
                for client, body in (mappings.get("clientMappings") or {}).items()
            },
            "console redirect": console.get("redirectUris"),
            "console pkce": (console.get("attributes") or {}).get("pkce.code.challenge.method"),
            "retired permission": RETIRED_PERMISSION in names,
        }
    finally:
        master.close()


RECONCILED = {
    "full scope": False,
    "bare composite": False,
    "realm role composites": {"client:administrator"}
    | {f"client:{n}" for n in RECONCILED_CONSOLE_ROLES},
    "console redirect": ["/admin/eko/console/*"],
    "console pkce": "S256",
    "retired permission": False,
}


def test_eko206_k02_bootstrap_rerun_reconciles_the_earlier_role_model(
    fresh: Composition,
) -> None:
    prepare(fresh)
    run_bootstrap(fresh)
    plant_earlier_shape(fresh)

    # Premise: the plant reproduces the defect the task removes.
    planted = role_model_state(fresh)
    assert planted["full scope"] is True and planted["bare composite"] is True, planted
    assert planted["administrator client roles"] == {"eko-backend": ["administrator"]}, planted
    assert planted["retired permission"] is True, planted
    assert planted["console redirect"] == [] and not planted["console pkce"], planted
    assert planted["realm role composites"] != RECONCILED["realm role composites"], planted
    before = backend_tokens(fresh)["access_token"]
    assert "realm-management" in (claims(before).get("resource_access") or {})
    assert internal_admin_status(fresh, before) == 200

    run_bootstrap(fresh)

    state = role_model_state(fresh)
    assert {key: state[key] for key in RECONCILED} == RECONCILED, state
    assert ADMINISTRATOR_REALM_ROLE in state["administrator realm roles"], state
    assert state["administrator client roles"] == {}, state
    after = backend_tokens(fresh)["access_token"]
    assert application_roles_only(after) == [], claims(after).get("resource_access")
    assert internal_admin_status(fresh, after) == 403
    assert internal_admin_status(fresh, console_token(fresh)) == 200
