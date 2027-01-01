"""EKO-2-07 (#437), ADR-0003-C66 and C67: an administrator grants only the listed roles.

Before this task the realm role `account-administrator` carried `realm-management:manage-users`.
With fine-grained admin permissions v2, `manage-users` lets its holder map ANY role that is not
a realm-management role, so the map-role allow-list (rep, manager, account-administrator) did
not bound what an administrator could grant: the application's bare `administrator` role,
`default-roles-eko`, `offline_access` and the `account` client's roles were all grantable
(measured on Keycloak 26.8.1). The realm role now carries no `manage-users`; user management
comes from one fine-grained Users permission (view, manage, map-roles on every user, granted to
the same role policy), so a grant needs both that permission and the role's own map-role
permission.

C66 reads the operations an administrator's console token can and cannot do. C67 proves the
bootstrap rerun restores the model: it removes a hand-added `manage-users`, re-creates a deleted
Users permission, narrows a widened one back to its shape, and refuses (exit 7, kept) a foreign
permission.
"""

import secrets
from collections.abc import Iterator
from typing import Any, cast

import pytest

from tests.runtime.conftest import Composition, Started
from tests.runtime.keycloak_client import RealmClient, prepare, run_bootstrap
from tests.support import eko112_fixtures as fixtures

pytestmark = pytest.mark.runtime

ADMINISTRATOR_REALM_ROLE = "account-administrator"
USERS_PERMISSION = "eko112-manage-users"
ROLE_POLICY = "eko112-application-administrator"
USERS_SCOPES = {"view", "manage", "map-roles"}
FOREIGN_PERMISSION = "eko207-synthetic-foreign"
LISTED = (
    ("eko-backend", "rep"),
    ("eko-backend", "manager"),
    ("realm", ADMINISTRATOR_REALM_ROLE),
)
UNLISTED = (
    ("eko-backend", "administrator"),
    ("realm", "default-roles-eko"),
    ("realm", "offline_access"),
    ("realm", "uma_authorization"),
    ("account", "manage-account"),
    ("account", "delete-account"),
    ("realm-management", "manage-users"),
    ("realm-management", "realm-admin"),
)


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


def find_user(master: RealmClient, token: str, name: str) -> list[dict[str, Any]]:
    found = master.admin_json(
        token, "GET", "users", params={"username": name, "exact": "true"}, realm="eko"
    )
    return cast(list[dict[str, Any]], found)


def console_token(composition: Composition) -> str:
    client = RealmClient(composition, "eko")
    try:
        return client.console_token(
            fixtures.ACCOUNTS["administrator"],
            composition.env[fixtures.PASSWORD_VARIABLES["administrator"]],
        )
    finally:
        client.close()


def role_body(master: RealmClient, token: str, owner: str, name: str) -> tuple[dict[str, Any], str]:
    """The role's representation and the mapping path suffix for a user."""
    if owner == "realm":
        return master.admin_json(token, "GET", f"roles/{name}", realm="eko"), "realm"
    holder = client_named(master, token, owner)
    body = master.admin_json(token, "GET", f"clients/{holder['id']}/roles/{name}", realm="eko")
    return body, f"clients/{holder['id']}"


@pytest.fixture
def administrator_session(keycloak_running: Started) -> Iterator[dict[str, Any]]:
    """The bootstrap administrator's console token, a break-glass session to read and clean up
    with, and the names of the synthetic accounts and group the test creates."""
    composition = keycloak_running.composition
    # The console login first: the break-glass token below is then the fresher of the two, and
    # the cleanup takes a new one of its own (a token taken at the start may have expired by
    # then: the realm's access tokens live under five minutes).
    token = console_token(composition)
    master, breakglass_token = breakglass(composition)
    suffix = secrets.token_hex(4)
    names = {"target": f"eko207-synthetic-target-{suffix}", "group": f"eko207-synthetic-{suffix}"}
    session: dict[str, Any] = {
        "composition": composition,
        "master": master,
        "breakglass": breakglass_token,
        "admin": RealmClient(composition, "eko"),
        "token": token,
        "names": names,
    }
    administrator = one(
        find_user(master, breakglass_token, fixtures.ACCOUNTS["administrator"]), "administrator"
    )
    session["self"] = administrator["id"]
    before = master.admin_json(
        breakglass_token, "GET", f"users/{administrator['id']}/role-mappings", realm="eko"
    )
    try:
        yield session
    finally:
        master.close()
        master, breakglass_token = breakglass(composition)
        for item in find_user(master, breakglass_token, names["target"]):
            master.admin(breakglass_token, "DELETE", f"users/{item['id']}", realm="eko")
        for group in master.admin_json(
            breakglass_token, "GET", "groups", params={"search": names["group"]}, realm="eko"
        ):
            master.admin(breakglass_token, "DELETE", f"groups/{group['id']}", realm="eko")
        # The bootstrap administrator's own mappings are exactly what they were (a direct
        # client role on that account is drift the next bootstrap run refuses).
        after = master.admin_json(
            breakglass_token, "GET", f"users/{administrator['id']}/role-mappings", realm="eko"
        )
        for client, body in (after.get("clientMappings") or {}).items():
            held_before = {
                item["name"]
                for item in ((before.get("clientMappings") or {}).get(client) or {}).get(
                    "mappings", []
                )
            }
            extra = [item for item in body["mappings"] if item["name"] not in held_before]
            if extra:
                master.admin(
                    breakglass_token,
                    "DELETE",
                    f"users/{administrator['id']}/role-mappings/clients/{body['id']}",
                    json_body=extra,
                    realm="eko",
                )
        session["admin"].close()
        master.close()


def test_eko207_c66_an_administrator_grants_only_the_listed_roles(
    administrator_session: dict[str, Any],
) -> None:
    """C66: on the console token of an account holding `account-administrator` the full user
    life cycle works; every listed role is granted and removed; every other role is refused,
    to another account and to the administrator's own (a listed one is granted to the own and
    removed again); group membership, group creation and impersonation are refused; the
    application client's secret is not readable; the console's whoami shows `query-users` and
    no `manage-users`."""
    session = administrator_session
    admin: RealmClient = session["admin"]
    master: RealmClient = session["master"]
    token: str = session["token"]
    breakglass_token: str = session["breakglass"]
    names: dict[str, str] = session["names"]

    whoami = admin.request("GET", "/admin/eko/console/whoami?currentRealm=eko", token=token)
    assert whoami.status_code == 200, whoami.status_code
    console_roles = set((whoami.json().get("realm_access") or {}).get("eko", []))
    assert "query-users" in console_roles, console_roles
    assert "manage-users" not in console_roles, console_roles

    created = admin.admin(
        token,
        "POST",
        "users",
        json_body={
            "username": names["target"],
            "email": f"{names['target']}@example.org",
            "firstName": "EKO207",
            "lastName": "Synthetic",
            "enabled": True,
        },
    )
    assert created.status_code == 201, created.status_code
    target = one(find_user(master, breakglass_token, names["target"]), "target")["id"]
    operations = {
        "list users": admin.admin(token, "GET", "users", params={"max": "5"}).status_code,
        "read user": admin.admin(token, "GET", f"users/{target}").status_code,
        "edit user": admin.admin(
            token, "PUT", f"users/{target}", json_body={"firstName": "Edited"}
        ).status_code,
        "disable user": admin.admin(
            token, "PUT", f"users/{target}", json_body={"enabled": False}
        ).status_code,
        "enable user": admin.admin(
            token, "PUT", f"users/{target}", json_body={"enabled": True}
        ).status_code,
        "set password": admin.admin(
            token,
            "PUT",
            f"users/{target}/reset-password",
            json_body={"type": "password", "value": secrets.token_urlsafe(24), "temporary": True},
        ).status_code,
        "read role mappings": admin.admin(
            token, "GET", f"users/{target}/role-mappings"
        ).status_code,
    }
    assert operations == {
        "list users": 200,
        "read user": 200,
        "edit user": 204,
        "disable user": 204,
        "enable user": 204,
        "set password": 204,
        "read role mappings": 200,
    }, operations

    own = session["self"]
    granted: dict[str, tuple[int, int]] = {}
    for who, account in (("other", target), ("self", own)):
        for owner, name in LISTED if who == "other" else (("eko-backend", "rep"),):
            body, suffix = role_body(master, breakglass_token, owner, name)
            path = f"users/{account}/role-mappings/{suffix}"
            added = admin.admin(token, "POST", path, json_body=[body]).status_code
            removed = admin.admin(token, "DELETE", path, json_body=[body]).status_code
            granted[f"{who} {owner}:{name}"] = (added, removed)
    assert granted == {
        **{f"other {owner}:{name}": (204, 204) for owner, name in LISTED},
        "self eko-backend:rep": (204, 204),
    }, granted

    refused: dict[str, int] = {}
    for owner, name in UNLISTED:
        body, suffix = role_body(master, breakglass_token, owner, name)
        status = admin.admin(
            token, "POST", f"users/{target}/role-mappings/{suffix}", json_body=[body]
        ).status_code
        refused[f"{owner}:{name}"] = status
    # The administrator's own account: neither the bare application administrator nor a
    # realm-management role (the fixture restores the account's own mappings either way).
    for owner, name in (("eko-backend", "administrator"), ("realm-management", "realm-admin")):
        body, suffix = role_body(master, breakglass_token, owner, name)
        refused[f"self {owner}:{name}"] = admin.admin(
            token, "POST", f"users/{own}/role-mappings/{suffix}", json_body=[body]
        ).status_code
    default_role, _ = role_body(master, breakglass_token, "realm", "default-roles-eko")
    refused["remove default-roles-eko"] = admin.admin(
        token, "DELETE", f"users/{target}/role-mappings/realm", json_body=[default_role]
    ).status_code
    master.admin_json(
        breakglass_token,
        "POST",
        "groups",
        json_body={"name": names["group"]},
        expected=201,
        realm="eko",
    )
    group = one(
        master.admin_json(
            breakglass_token, "GET", "groups", params={"search": names["group"]}, realm="eko"
        ),
        "group",
    )
    refused["join a group"] = admin.admin(
        token, "PUT", f"users/{target}/groups/{group['id']}"
    ).status_code
    refused["create a group"] = admin.admin(
        token, "POST", "groups", json_body={"name": f"{names['group']}-2"}
    ).status_code
    assert refused == dict.fromkeys(refused, 403), refused
    # The composition runs with Keycloak's impersonation feature disabled (ADR-0003), so the
    # endpoint answers 501 before any permission is evaluated; a realm with the feature on
    # answers 403 (measured on Keycloak 26.8.1). Never a success either way.
    impersonated = admin.admin(token, "POST", f"users/{target}/impersonation").status_code
    assert impersonated in (403, 501), impersonated
    # `view-clients` reads the application client, but never its secret: the secret endpoint
    # is refused and the representation carries Keycloak's mask (measured on 26.8.1).
    application = client_named(master, breakglass_token, "eko-backend")
    secret_read = admin.admin(token, "GET", f"clients/{application['id']}/client-secret")
    assert secret_read.status_code == 403, secret_read.status_code
    shown = admin.admin_json(token, "GET", f"clients/{application['id']}")
    secret = session["composition"].env["OIDC_CLIENT_SECRET"]
    assert shown.get("secret") != secret and set(shown.get("secret") or "*") == {"*"}

    mappings = master.admin_json(
        breakglass_token, "GET", f"users/{target}/role-mappings", realm="eko"
    )
    assert {item["name"] for item in mappings.get("realmMappings") or []} == {
        "default-roles-eko"
    }, mappings
    assert not mappings.get("clientMappings"), mappings
    own_mappings = master.admin_json(
        breakglass_token, "GET", f"users/{own}/role-mappings", realm="eko"
    )
    assert not own_mappings.get("clientMappings"), own_mappings

    assert admin.admin(token, "DELETE", f"users/{target}").status_code == 204


def permissions_state(composition: Composition) -> dict[str, Any]:
    """The allow-list's permissions and the administrator realm role's composites, as the
    break-glass account reads them."""
    master, token = breakglass(composition)
    try:
        permissions_client = client_named(master, token, "admin-permissions")
        base = f"clients/{permissions_client['id']}/authz/resource-server"
        found: dict[str, Any] = {}
        for item in master.admin_json(token, "GET", f"{base}/permission", realm="eko"):
            scopes = master.admin_json(
                token, "GET", f"{base}/policy/{item['id']}/scopes", realm="eko"
            )
            resources = master.admin_json(
                token, "GET", f"{base}/policy/{item['id']}/resources", realm="eko"
            )
            policies = master.admin_json(
                token, "GET", f"{base}/policy/{item['id']}/associatedPolicies", realm="eko"
            )
            found[item["name"]] = {
                "id": item["id"],
                "resource type": item.get("resourceType"),
                "scopes": sorted(scope["name"] for scope in scopes or []),
                "resources": sorted(resource["name"] for resource in resources or []),
                "policies": sorted(policy["name"] for policy in policies or []),
            }
        composites = master.admin_json(
            token, "GET", f"roles/{ADMINISTRATOR_REALM_ROLE}/composites", realm="eko"
        )
        return {
            "permissions": found,
            "administrator composites": sorted(item["name"] for item in composites),
        }
    finally:
        master.close()


EXACT_USERS_PERMISSION = {
    "resource type": "Users",
    "scopes": sorted(USERS_SCOPES),
    "resources": ["Users"],
    "policies": [ROLE_POLICY],
}


def users_permission_shape(state: dict[str, Any]) -> dict[str, Any]:
    entry = dict(state["permissions"][USERS_PERMISSION])
    entry.pop("id")
    return entry


def with_permissions_client(composition: Composition, act: Any) -> None:
    master, token = breakglass(composition)
    try:
        permissions_client = client_named(master, token, "admin-permissions")
        act(master, token, f"clients/{permissions_client['id']}/authz/resource-server")
    finally:
        master.close()


def plant_manage_users_and_delete_users_permission(composition: Composition) -> None:
    def act(master: RealmClient, token: str, base: str) -> None:
        management = client_named(master, token, "realm-management")
        manage_users = master.admin_json(
            token, "GET", f"clients/{management['id']}/roles/manage-users", realm="eko"
        )
        master.admin_json(
            token,
            "POST",
            f"roles/{ADMINISTRATOR_REALM_ROLE}/composites",
            json_body=[manage_users],
            expected=204,
            realm="eko",
        )
        permission = one(
            [
                item
                for item in master.admin_json(token, "GET", f"{base}/permission", realm="eko")
                if item["name"] == USERS_PERMISSION
            ],
            "Users permission",
        )
        master.admin_json(
            token, "DELETE", f"{base}/permission/{permission['id']}", expected=204, realm="eko"
        )

    with_permissions_client(composition, act)


def widen_users_permission(composition: Composition) -> None:
    """An extra scope (impersonate) and one account instead of every user."""

    def act(master: RealmClient, token: str, base: str) -> None:
        permission = one(
            [
                item
                for item in master.admin_json(token, "GET", f"{base}/permission", realm="eko")
                if item["name"] == USERS_PERMISSION
            ],
            "Users permission",
        )
        policy = one(
            [
                item
                for item in master.admin_json(token, "GET", f"{base}/policy", realm="eko")
                if item["name"] == ROLE_POLICY
            ],
            "role policy",
        )
        administrator = one(
            find_user(master, token, fixtures.ACCOUNTS["administrator"]), "administrator"
        )
        response = master.admin(
            token,
            "PUT",
            f"{base}/permission/scope/{permission['id']}",
            json_body={
                "id": permission["id"],
                "name": USERS_PERMISSION,
                "resourceType": "Users",
                "scopes": [*sorted(USERS_SCOPES), "impersonate"],
                "resources": [administrator["id"]],
                "policies": [policy["id"]],
                "decisionStrategy": "UNANIMOUS",
            },
            realm="eko",
        )
        assert response.status_code in (200, 201, 204), response.status_code

    with_permissions_client(composition, act)


def add_foreign_permission(composition: Composition) -> None:
    def act(master: RealmClient, token: str, base: str) -> None:
        policy = one(
            [
                item
                for item in master.admin_json(token, "GET", f"{base}/policy", realm="eko")
                if item["name"] == ROLE_POLICY
            ],
            "role policy",
        )
        master.admin_json(
            token,
            "POST",
            f"{base}/permission/scope",
            json_body={
                "name": FOREIGN_PERMISSION,
                "resourceType": "Groups",
                "scopes": ["manage-membership"],
                "resources": [],
                "policies": [policy["id"]],
                "decisionStrategy": "UNANIMOUS",
            },
            expected=201,
            realm="eko",
        )

    with_permissions_client(composition, act)


def remove_foreign_permission(composition: Composition) -> None:
    def act(master: RealmClient, token: str, base: str) -> None:
        for item in master.admin_json(token, "GET", f"{base}/permission", realm="eko"):
            if item["name"] == FOREIGN_PERMISSION:
                master.admin_json(
                    token, "DELETE", f"{base}/permission/{item['id']}", expected=204, realm="eko"
                )

    with_permissions_client(composition, act)


def test_eko207_c67_bootstrap_rerun_restores_the_user_management_model(
    fresh: Composition,
) -> None:
    """C67: a rerun removes a hand-added `manage-users` composite and re-creates a deleted Users
    permission; a widened Users permission goes back to exactly its shape; a foreign permission
    fails the rerun closed (exit 7) and is kept, never deleted; with it gone the rerun passes."""
    prepare(fresh)
    run_bootstrap(fresh)
    initial = permissions_state(fresh)
    assert "manage-users" not in initial["administrator composites"], initial
    assert users_permission_shape(initial) == EXACT_USERS_PERMISSION, initial

    plant_manage_users_and_delete_users_permission(fresh)
    planted = permissions_state(fresh)
    assert "manage-users" in planted["administrator composites"], planted
    assert USERS_PERMISSION not in planted["permissions"], planted
    run_bootstrap(fresh)
    restored = permissions_state(fresh)
    assert restored["administrator composites"] == initial["administrator composites"], restored
    assert users_permission_shape(restored) == EXACT_USERS_PERMISSION, restored

    widen_users_permission(fresh)
    widened = users_permission_shape(permissions_state(fresh))
    assert "impersonate" in widened["scopes"] and widened["resources"] != ["Users"], widened
    run_bootstrap(fresh)
    narrowed = permissions_state(fresh)
    assert users_permission_shape(narrowed) == EXACT_USERS_PERMISSION, narrowed
    # Reconciled in place, not re-created.
    assert (
        narrowed["permissions"][USERS_PERMISSION]["id"]
        == restored["permissions"][USERS_PERMISSION]["id"]
    )

    add_foreign_permission(fresh)
    run_bootstrap(fresh, expected=7)
    assert FOREIGN_PERMISSION in permissions_state(fresh)["permissions"]
    remove_foreign_permission(fresh)
    run_bootstrap(fresh)
    final = permissions_state(fresh)
    assert set(final["permissions"]) == set(initial["permissions"]), final
    assert users_permission_shape(final) == EXACT_USERS_PERMISSION, final
