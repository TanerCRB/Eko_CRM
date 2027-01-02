"""Run inside the existing backend container against the official Keycloak service."""

import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from typing import Any

BASE_URL = "http://keycloak:8080"
POLICY_FILE = Path("/tmp/eko112-role-mapping-policy.json")
EXPORT_FILE = Path("/tmp/eko112-realm.json")
# EKO-2-01: the application realm's gate-1 security and page settings, applied from the
# versioned export on every run (a partial import on an existing realm leaves realm-level
# settings alone) and read back live before the public listener may open.
EXPORT_REALM_SETTINGS = (
    "displayName",
    "loginTheme",
    "internationalizationEnabled",
    "supportedLocales",
    "defaultLocale",
    "bruteForceProtected",
    "failureFactor",
    "waitIncrementSeconds",
    "maxFailureWaitSeconds",
    "permanentLockout",
    "passwordPolicy",
    "ssoSessionIdleTimeout",
    "ssoSessionMaxLifespan",
    "accessCodeLifespanLogin",
    "browserFlow",
)
CALLBACK_PATH = "/api/auth/callback"
# EKO-2-06 (#187): administrator status is the realm role, never the bare client role. The
# realm role carries the console's realm-management roles and the application's own
# `administrator` role; the application client's role scope is its own roles only, so the
# tokens the backend obtains and stores carry no realm-management role.
ADMINISTRATOR_REALM_ROLE = "account-administrator"
APPLICATION_ADMINISTRATOR = "administrator"
APPLICATION_CLIENT = "eko-backend"
# Clients of the application realm the export does not list but Keycloak itself creates (the
# fine-grained admin permissions client, with `adminPermissionsEnabled`).
KEYCLOAK_OWNED_CLIENTS = ("admin-permissions",)
# Built-in clients and roles of the realm: never retired by the role-mapping policy.
BUILT_IN_CLIENTS = (
    "realm-management",
    "admin-permissions",
    "account",
    "account-console",
    "admin-cli",
    "broker",
    "security-admin-console",
)
BUILT_IN_REALM_ROLES = ("default-roles-eko", "offline_access", "uma_authorization")
# Application client attributes Keycloak writes itself (measured on Keycloak 26.8.1): kept as
# they are. Any other live attribute the export does not name fails the run closed.
KEYCLOAK_GENERATED_ATTRIBUTES = ("realm_client", "client.secret.creation.time")
# The application client's fields the export leaves to Keycloak's defaults, written explicitly
# so a hand change cannot survive a rerun.
APPLICATION_FIXED = {
    "protocol": "openid-connect",
    "enabled": True,
    "consentRequired": False,
    "clientAuthenticatorType": "client-secret",
    "authorizationServicesEnabled": False,
}
# Written as the export says; an empty string clears them (Keycloak ignores a null on update).
APPLICATION_URLS = ("adminUrl", "baseUrl")
# EKO-2-07 D3: every role of every client other than `eko-backend`, with its direct composites,
# as Keycloak 26.8.1 leaves them on a realm created from this export with fine-grained admin
# permissions enabled (measured 2026-12-30 on a fresh realm from identity/eko-realm.json, official
# image of the identity/Dockerfile base). Only `realm-management` and `account` carry roles;
# `account-console`, `admin-cli`, `admin-permissions`, `broker` and `security-admin-console`
# carry none. A role or composite added to any of them would grant through it what the
# allow-list governs; any difference, a client missing from here included, fails the run closed.
BUILT_IN_ROLE_COMPOSITES: dict[str, tuple[str, ...]] = {
    "account:delete-account": (),
    "account:manage-account": (),
    "account:view-profile": (),
    "realm-management:create-client": (),
    "realm-management:impersonation": (),
    "realm-management:manage-authorization": (),
    "realm-management:manage-clients": (),
    "realm-management:manage-events": (),
    "realm-management:manage-identity-providers": (),
    "realm-management:manage-organizations": (),
    "realm-management:manage-realm": (),
    "realm-management:manage-users": (),
    "realm-management:query-clients": (),
    "realm-management:query-groups": (),
    "realm-management:query-organizations": (),
    "realm-management:query-realms": (),
    "realm-management:query-users": (),
    "realm-management:realm-admin": (
        "realm-management:manage-organizations",
        "realm-management:query-organizations",
        "realm-management:query-realms",
        "realm-management:view-organizations",
    ),
    "realm-management:view-authorization": (),
    "realm-management:view-clients": ("realm-management:query-clients",),
    "realm-management:view-events": (),
    "realm-management:view-identity-providers": (),
    "realm-management:view-organizations": ("realm-management:query-organizations",),
    "realm-management:view-realm": (),
    "realm-management:view-users": (
        "realm-management:query-groups",
        "realm-management:query-users",
    ),
}
# EKO-2-07 D2: holders read per role with Keycloak's paginated role-users endpoint, which lists
# direct holders only (measured on Keycloak 26.8.1: an account holding the bare application role
# through `account-administrator`, or a role through a group, is not listed).
HOLDER_PAGE = 100
CONSOLE_CLIENT = "security-admin-console"
# The console client is a realm built-in a partial import never touches, so these settings are
# applied from the versioned export on every run and read back live (the eko realm's own
# administration console; without them it has no redirect URI and refuses every login).
CONSOLE_SETTINGS = (
    "rootUrl",
    "baseUrl",
    "redirectUris",
    "webOrigins",
    "publicClient",
    "standardFlowEnabled",
    "implicitFlowEnabled",
    "directAccessGrantsEnabled",
    "serviceAccountsEnabled",
)
# The application roles the backend reads; none of them carries anything (EKO-2-06).
APPLICATION_ROLES = ("rep", "manager", "administrator")
CONSOLE_ATTRIBUTES = ("pkce.code.challenge.method", "post.logout.redirect.uris")
# F-1 A: the backend drops a default port from APP_ORIGIN (443 for https, 80 for http), as a
# browser and Keycloak do; the client root URL must be that same origin, or Keycloak refuses the
# redirect URI the backend sends. Same rule as `app.core.settings.without_default_port`, written
# here because this script runs alone inside the container.
AUTHORITY = re.compile(r"(?P<scheme>https?)://(?P<host>\[[^\]/]*\]|[^:/\[\]]+)(?::(?P<port>\d+))?")
DEFAULT_PORTS = {"https": 443, "http": 80}
CUSTOM_FACTORY = "org.eko_crm.keycloak.events.FilteringJpaEventStoreProviderFactory"
VERIFICATION_USER = "eko112-verification-probe"
ACCOUNTS = {
    "breakglass_one": "eko112-breakglass-one",
    "breakglass_two": "eko112-breakglass-two",
    "reviewer": "eko112-reviewer",
    "administrator": "eko112-administrator",
}
ADDRESSES = {key: f"{username}@example.org" for key, username in ACCOUNTS.items()}
PASSWORDS = {
    "breakglass_one": "EKO112_BREAKGLASS_ONE_PASSWORD",
    "breakglass_two": "EKO112_BREAKGLASS_TWO_PASSWORD",
    "reviewer": "EKO112_REVIEWER_PASSWORD",
    "administrator": "EKO112_ADMINISTRATOR_PASSWORD",
}
REVIEWER_ROLES = (
    "view-events",
    "view-users",
    "view-realm",
    "view-clients",
    "query-users",
    "query-groups",
    "query-clients",
)


@dataclass
class ApiResponse:
    status_code: int
    body: Any
    headers: Any


class ApiClient:
    def request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str],
        data: dict[str, str] | None,
        body: Any,
    ) -> ApiResponse:
        request_headers = dict(headers)
        payload = None
        if data is not None:
            payload = urllib.parse.urlencode(data).encode()
            request_headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif body is not None:
            payload = json.dumps(body).encode()
            request_headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            BASE_URL + path, data=payload, headers=request_headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                raw = response.read()
                status = response.status
                response_headers = response.headers
        except urllib.error.HTTPError as error:
            raw = error.read()
            status = error.code
            response_headers = error.headers
        parsed = json.loads(raw) if raw else None
        return ApiResponse(status, parsed, response_headers)


def required(name: str) -> str:
    value = os.environ.get(name, "")
    if not value.strip():
        raise RuntimeError(f"missing required bootstrap input: {name}")
    return value


def application_origin() -> str:
    """APP_ORIGIN as the backend uses it: an explicit default port removed, any other kept."""
    origin = required("APP_ORIGIN")
    match = AUTHORITY.match(origin)
    if match is None or match.group("port") is None:
        return origin
    if int(match.group("port")) != DEFAULT_PORTS[match.group("scheme")]:
        return origin
    return f"{match.group('scheme')}://{match.group('host')}{origin[match.end():]}"


def setting(name: str, default: str) -> str:
    return os.environ.get(name, default).strip().lower()


def emit(event: str) -> None:
    print(json.dumps({"event": event}, separators=(",", ":")), flush=True)  # leftovers-allow: K-02


def request(
    client: ApiClient,
    method: str,
    path: str,
    *,
    token: str | None = None,
    data: dict[str, str] | None = None,
    body: Any = None,
    expected: tuple[int, ...] = (200,),
) -> ApiResponse:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = client.request(method, path, headers=headers, data=data, body=body)
    if response.status_code not in expected:
        raise RuntimeError(f"Keycloak {method} {path}: HTTP {response.status_code}")
    return response


def master_token(client: ApiClient, bootstrap: bool) -> str:
    if bootstrap:
        username = required("KC_BOOTSTRAP_ADMIN_USERNAME")
        password = required("KC_BOOTSTRAP_ADMIN_PASSWORD")
    else:
        username = ACCOUNTS["breakglass_one"]
        password = required(PASSWORDS["breakglass_one"])
    response = request(
        client,
        "POST",
        "/realms/master/protocol/openid-connect/token",
        data={
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": username,
            "password": password,
        },
    )
    token: str = response.body["access_token"]
    return token


def find_user(client: ApiClient, token: str, realm: str, username: str) -> dict[str, Any] | None:
    # R-07: read with the filtered exact query, the way the tests do. The unfiltered admin
    # user list is capped at Keycloak's default page (100), so a rerun against a realm grown
    # past that page missed a bootstrap account, fell through to create and died on the
    # uniqueness conflict (HTTP 409) after the admin gate had opened; the truncated read also
    # silently limited the duplicate check.
    query = urllib.parse.urlencode({"username": username, "exact": "true"})
    response = request(client, "GET", f"/admin/realms/{realm}/users?{query}", token=token)
    matches = [item for item in response.body if item.get("username") == username]
    if len(matches) > 1:
        raise RuntimeError("duplicate synthetic bootstrap account")
    return matches[0] if matches else None


def ensure_user(client: ApiClient, token: str, realm: str, key: str) -> dict[str, Any]:
    username = ACCOUNTS[key]
    existing = find_user(client, token, realm, username)
    if existing is not None:
        return existing
    response = request(
        client,
        "POST",
        f"/admin/realms/{realm}/users",
        token=token,
        body={
            "username": username,
            "email": ADDRESSES[key],
            "firstName": "EKO112",
            "lastName": "Synthetic",
            "enabled": True,
        },
        expected=(201,),
    )
    location = response.headers.get("location", "")
    user_id = location.rstrip("/").rsplit("/", 1)[-1]
    if not user_id:
        found = find_user(client, token, realm, username)
        if found is None:
            raise RuntimeError("created synthetic account cannot be read")
        return found
    request(
        client,
        "PUT",
        f"/admin/realms/{realm}/users/{user_id}/reset-password",
        token=token,
        body={"type": "password", "value": required(PASSWORDS[key]), "temporary": False},
        expected=(204,),
    )
    created = find_user(client, token, realm, username)
    if created is None:
        raise RuntimeError("created synthetic account cannot be read")
    return created


def management_client(client: ApiClient, token: str, realm: str, name: str) -> dict[str, Any]:
    response = request(client, "GET", f"/admin/realms/{realm}/clients?clientId={name}", token=token)
    clients = response.body
    if len(clients) != 1:
        raise RuntimeError(f"required management client is unavailable in {realm}")
    client_body: dict[str, Any] = clients[0]
    return client_body


def assign_client_roles(
    client: ApiClient,
    token: str,
    realm: str,
    user_id: str,
    client_name: str,
    role_names: tuple[str, ...],
) -> None:
    management = management_client(client, token, realm, client_name)
    roles = []
    for name in role_names:
        response = request(
            client,
            "GET",
            f"/admin/realms/{realm}/clients/{management['id']}/roles/{name}",
            token=token,
        )
        roles.append(response.body)
    request(
        client,
        "POST",
        f"/admin/realms/{realm}/users/{user_id}/role-mappings/clients/{management['id']}",
        token=token,
        body=roles,
        expected=(204,),
    )


def assign_realm_roles(
    client: ApiClient, token: str, realm: str, user_id: str, role_names: tuple[str, ...]
) -> None:
    roles = [
        request(client, "GET", f"/admin/realms/{realm}/roles/{name}", token=token).body
        for name in role_names
    ]
    request(
        client,
        "POST",
        f"/admin/realms/{realm}/users/{user_id}/role-mappings/realm",
        token=token,
        body=roles,
        expected=(204,),
    )


def configure_master(client: ApiClient, bootstrap: bool) -> None:
    token = master_token(client, bootstrap)
    realm = request(client, "GET", "/admin/realms/master", token=token).body
    realm.update(
        {
            "bruteForceProtected": setting("EKO112_MASTER_BRUTE_FORCE", "true") == "true",
            "eventsEnabled": True,
            "adminEventsEnabled": True,
            "adminEventsDetailsEnabled": True,
            "eventsExpiration": 7776000,
            "eventsListeners": [],
        }
    )
    realm.setdefault("attributes", {})["adminEventsExpiration"] = "7776000"
    request(client, "PUT", "/admin/realms/master", token=token, body=realm, expected=(204,))
    for key in ("breakglass_one", "breakglass_two"):
        account = ensure_user(client, token, "master", key)
        role = request(client, "GET", "/admin/realms/master/roles/admin", token=token).body
        request(
            client,
            "POST",
            f"/admin/realms/master/users/{account['id']}/role-mappings/realm",
            token=token,
            body=[role],
            expected=(204,),
        )
    reviewer = ensure_user(client, token, "master", "reviewer")
    assign_client_roles(client, token, "master", reviewer["id"], "master-realm", REVIEWER_ROLES)
    if bootstrap:
        temporary_name = required("KC_BOOTSTRAP_ADMIN_USERNAME")
        temporary = find_user(client, token, "master", temporary_name)
        if temporary is not None and temporary["id"] not in {
            find_user(client, token, "master", ACCOUNTS["breakglass_one"])["id"],
            find_user(client, token, "master", ACCOUNTS["breakglass_two"])["id"],
        }:
            request(
                client,
                "DELETE",
                f"/admin/realms/master/users/{temporary['id']}",
                token=token,
                expected=(204,),
            )
    verification_token = master_token(client, False) if bootstrap else token
    emit("master accounts ready")
    live = request(client, "GET", "/admin/realms/master", token=verification_token).body
    for name, expected in (
        ("eventsEnabled", True),
        ("adminEventsEnabled", True),
        ("eventsExpiration", 7776000),
    ):
        if live.get(name) != expected:
            raise RuntimeError(f"live master setting was not applied: {name}")
    if live.get("attributes", {}).get("adminEventsExpiration") != "7776000":
        raise RuntimeError("live master setting was not applied: adminEventsExpiration")
    if live.get("bruteForceProtected") is not True:
        emit("master bruteForceProtected false")
        raise SystemExit(3)
    emit("master bruteForceProtected true")


def configure_mapping_allow_list(client: ApiClient, token: str) -> None:
    document = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
    mappable = document["mappableRoles"]
    role_names = [item["name"] for item in mappable]
    policy_specs = document["adminPermissionsClient"]["authorizationSettings"]["policies"]
    policy_name = next(item["name"] for item in policy_specs if item["type"] == "role")
    realm = request(client, "GET", "/admin/realms/eko", token=token).body
    realm["adminPermissionsEnabled"] = True
    request(client, "PUT", "/admin/realms/eko", token=token, body=realm, expected=(204,))
    permissions_client = management_client(client, token, "eko", "admin-permissions")
    base = f"/admin/realms/eko/clients/{permissions_client['id']}/authz/resource-server"
    # The allow-list names roles by container: the administrator realm role, the application's
    # client roles. Identifiers are read live (a role the export added on this run is new).
    role_ids: dict[str, str] = {}
    for item in mappable:
        if item["container"] == "realm":
            path = f"/admin/realms/eko/roles/{item['name']}"
        else:
            owner = management_client(client, token, "eko", item["container"])
            path = f"/admin/realms/eko/clients/{owner['id']}/roles/{item['name']}"
        role_ids[item["name"]] = request(client, "GET", path, token=token).body["id"]
    administrator_id = role_ids[document["policyRole"]]
    existing_policies = request(client, "GET", f"{base}/policy", token=token).body
    existing_policy = next(
        (item for item in existing_policies if item.get("name") == policy_name), None
    )
    # EKO-2-07 (#437): what the writes below are about to put back, read before them. A hand
    # change to an existing permission or to the role policy is undone silently otherwise; the
    # operator gets an identifiers-only notice (the exit code is unchanged). A foreign permission
    # is not written here (the live read refuses it), and a policy or permission still to be
    # created is no reconciliation.
    application = management_client(client, token, "eko", APPLICATION_CLIENT)
    reconciled = [
        label
        for label in permission_shape_drift(client, token, base, application["id"])
        if not label.startswith("foreign permission")
        and (existing_policy is not None or label != "allow-list role policy")
    ]
    policy_body = {
        "name": policy_name,
        "logic": "POSITIVE",
        "roles": [{"id": administrator_id}],
    }
    if existing_policy is None:
        created = request(
            client,
            "POST",
            f"{base}/policy/role",
            token=token,
            body=policy_body,
            expected=(201,),
        )
        policy_id = created.headers.get("location", "").rstrip("/").rsplit("/", 1)[-1]
        if not policy_id and isinstance(created.body, dict):
            policy_id = created.body.get("id", "")
    else:
        policy_id = existing_policy["id"]
        # The role policy can arrive with the realm import (the versioned export carries the
        # allow-list), and Keycloak's update returns the stored representation. Reconcile the
        # imported entry to the live role identifier.
        request(
            client,
            "PUT",
            f"{base}/policy/role/{policy_id}",
            token=token,
            body={"id": policy_id, **policy_body},
            expected=(200, 201, 204),
        )
    if not policy_id:
        raise RuntimeError("application role policy has no identifier")
    existing_permissions = request(client, "GET", f"{base}/permission/scope", token=token).body
    for role_name in role_names:
        permission_name = f"eko112-map-{role_name}"
        permission_body = {
            "name": permission_name,
            "resourceType": "Roles",
            "scopes": ["map-role"],
            "resources": [role_ids[role_name]],
            "policies": [policy_id],
            "decisionStrategy": "UNANIMOUS",
        }
        existing = next(
            (
                item
                for item in existing_permissions
                if item.get("name") == permission_name
            ),
            None,
        )
        if existing is None:
            request(
                client,
                "POST",
                f"{base}/permission/scope",
                token=token,
                body=permission_body,
                expected=(201,),
            )
        else:
            # Reconcile an imported permission to the live role identifier; Keycloak's update
            # on the authorization resource server answers with the stored representation.
            request(
                client,
                "PUT",
                f"{base}/permission/scope/{existing['id']}",
                token=token,
                body={"id": existing["id"], **permission_body},
                expected=(200, 201, 204),
            )

    # EKO-2-07 (#437): the administrator realm role no longer carries `manage-users`, which let
    # its holders map any role outside realm-management. User management comes from one
    # fine-grained Users permission instead (view, manage, map-roles on every user, granted to
    # the same role policy), so a grant needs both this permission and the role's own map-role
    # permission. Created, or reconciled back to exactly the document's shape on every run
    # (a PUT replaces the scope and resource sets, measured on Keycloak 26.8.1).
    for spec in user_permission_specs(document):
        user_body = {
            "name": spec["name"],
            "resourceType": "Users",
            "scopes": [scope["name"] for scope in spec["scopesData"]],
            "resources": [],
            "policies": [policy_id],
            "decisionStrategy": "UNANIMOUS",
        }
        existing = next(
            (item for item in existing_permissions if item.get("name") == spec["name"]), None
        )
        if existing is None:
            request(
                client,
                "POST",
                f"{base}/permission/scope",
                token=token,
                body=user_body,
                expected=(201,),
            )
        else:
            request(
                client,
                "PUT",
                f"{base}/permission/scope/{existing['id']}",
                token=token,
                body={"id": existing["id"], **user_body},
                expected=(200, 201, 204),
            )

    # A permission of the earlier role model (the bare client role `administrator`) would keep
    # granting what this allow-list no longer names. Under the earlier OVERWRITE import Keycloak
    # dropped it with the re-created role (EKO-2-06); the import now keeps existing roles
    # (EKO-2-07), so the permission survives and is deleted here, then verified absent below.
    retired = set(document.get("retiredPermissions", []))
    for item in request(client, "GET", f"{base}/permission", token=token).body:
        if item.get("name") in retired:
            request(
                client, "DELETE", f"{base}/permission/{item['id']}", token=token, expected=(204,)
            )

    def live_names(path: str) -> set[str]:
        body = request(client, "GET", f"{base}/{path}", token=token).body
        return {str(item.get("name", "")) for item in body}

    live_policies = live_names("policy")
    live_permissions = live_names("permission/scope")
    if policy_name not in live_policies:
        raise RuntimeError("mapping allow-list role policy is absent after reconciliation")
    for role_name in role_names:
        permission_name = f"eko112-map-{role_name}"
        if permission_name not in live_policies | live_permissions:
            raise RuntimeError(
                f"map-role permission for {role_name} is absent after reconciliation"
            )
    for spec in user_permission_specs(document):
        if spec["name"] not in live_permissions:
            raise RuntimeError(f"{spec['name']} permission is absent after reconciliation")
    if retired & (live_policies | live_permissions):
        raise RuntimeError("a retired map-role permission is still present after reconciliation")
    if reconciled:
        write_notice("reconciled", reconciled)


def write_notice(kind: str, labels: list[str]) -> None:
    """One stderr line naming what was found, identifiers only; control characters escaped so a
    role, group or permission name cannot forge a line."""
    escaped = (label.encode("unicode_escape").decode("ascii") for label in sorted(set(labels)))
    sys.stderr.write(f"keycloak-bootstrap: {kind}: " + "; ".join(escaped) + "\n")


def user_permission_specs(document: dict[str, Any]) -> list[dict[str, Any]]:
    """The policy document's Users permissions (EKO-2-07, #437)."""
    return [
        item
        for item in document["adminPermissionsClient"]["authorizationSettings"]["policies"]
        if item.get("resourceType") == "Users"
    ]


def remove_direct_application_administrator(
    client: ApiClient, token: str, user_id: str, application_id: str
) -> None:
    """The bootstrap's own administrator account holds administrator status through the realm
    role only (EKO-2-06). A direct mapping of the bare client role that an earlier role model
    left behind is removed; the import no longer wipes it (EKO-2-07)."""
    path = f"/admin/realms/eko/users/{user_id}/role-mappings/clients/{application_id}"
    held = [
        item
        for item in request(client, "GET", path, token=token).body or []
        if item.get("name") == APPLICATION_ADMINISTRATOR
    ]
    if held:
        request(client, "DELETE", path, token=token, body=held, expected=(204,))


def configure_application(client: ApiClient) -> None:
    token = master_token(client, False)
    if setting("EKO112_APPLICATION_IMPORT", "true") != "true":
        emit("application realm import incomplete")
        raise SystemExit(4)
    emit("application realm import complete")
    # The real callback: the export registers its path relative to the client's root URL, and
    # the root URL is the application's own origin from the backend's own environment
    # (compose.yaml wires APP_ORIGIN into this container), like the secret. The reconcile step
    # applies both together with the rest of the export's application client and roles.
    application = reconcile_role_model(client, token)
    administrator = ensure_user(client, token, "eko", "administrator")
    assign_realm_roles(client, token, "eko", administrator["id"], (ADMINISTRATOR_REALM_ROLE,))
    remove_direct_application_administrator(client, token, administrator["id"], application["id"])
    configure_console(client, token)
    configure_mapping_allow_list(client, token)
    reviewer = find_user(client, token, "master", ACCOUNTS["reviewer"])
    if reviewer is None:
        raise RuntimeError("reviewer account is unavailable")
    assign_client_roles(client, token, "master", reviewer["id"], "eko-realm", REVIEWER_ROLES)
    realm = request(client, "GET", "/admin/realms/eko", token=token).body
    expected = export_settings()
    require_browser_flow(client, token, expected)
    realm.update(expected)
    development = setting("EKO112_DEVELOPMENT", "true") == "true"
    realm["resetPasswordAllowed"] = development
    realm["bruteForceProtected"] = setting("EKO112_APPLICATION_BRUTE_FORCE", "true") == "true"
    realm["smtpServer"] = (
        {
            "host": "mailcatcher",
            "port": "1025",
            "from": "eko112-no-reply@example.org",
            "fromDisplayName": "EKO112 synthetic reset",
            "starttls": "false",
            "ssl": "false",
            "auth": "false",
        }
        if development
        else {}
    )
    request(client, "PUT", "/admin/realms/eko", token=token, body=realm, expected=(204,))
    live = request(client, "GET", "/admin/realms/eko", token=token).body
    if live.get("bruteForceProtected") is not True:
        emit("application bruteForceProtected false")
        raise SystemExit(5)
    emit("application bruteForceProtected true")
    verify_application_settings(client, token, expected)


def export_document() -> dict[str, Any]:
    document: dict[str, Any] = json.loads(EXPORT_FILE.read_text(encoding="utf-8"))
    return document


def export_settings() -> dict[str, Any]:
    document = export_document()
    return {key: document[key] for key in EXPORT_REALM_SETTINGS}


def export_client(name: str) -> dict[str, Any]:
    found: dict[str, Any] = next(
        item for item in export_document()["clients"] if item["clientId"] == name
    )
    return found


def export_realm_role(name: str) -> dict[str, Any]:
    found: dict[str, Any] = next(
        item for item in export_document()["roles"]["realm"] if item["name"] == name
    )
    return found


def policy_document() -> dict[str, Any]:
    document: dict[str, Any] = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
    return document


def export_role_names(document: dict[str, Any]) -> dict[str, set[str]]:
    """The roles the export owns, by container: `realm` and the application client."""
    return {
        "realm": {str(item["name"]) for item in document["roles"]["realm"]},
        APPLICATION_CLIENT: {
            str(item["name"]) for item in document["roles"]["client"][APPLICATION_CLIENT]
        },
    }


def export_composites(role: dict[str, Any]) -> set[str]:
    """`realm:<name>` / `<clientId>:<name>` for the composites an exported role carries."""
    composites = role.get("composites") or {}
    return {f"realm:{name}" for name in composites.get("realm", [])} | {
        f"{owner}:{name}"
        for owner, names in (composites.get("client") or {}).items()
        for name in names
    }


def role_path(container: str, name: str, client_id: str) -> str:
    if container == "realm":
        return f"/admin/realms/eko/roles/{urllib.parse.quote(name, safe='')}"
    return f"/admin/realms/eko/clients/{client_id}/roles/{urllib.parse.quote(name, safe='')}"


def composite_role(client: ApiClient, token: str, named: str, clients: dict[str, str]) -> Any:
    owner, name = named.split(":", 1)
    return request(client, "GET", role_path(owner, name, clients.get(owner, "")), token=token).body


def reconcile_role(
    client: ApiClient,
    token: str,
    path: str,
    expected: dict[str, Any],
    clients: dict[str, str],
) -> None:
    """One export-owned role: description, attributes and exactly the export's composites."""
    live = request(client, "GET", path, token=token).body
    request(
        client,
        "PUT",
        path,
        token=token,
        body={
            "id": live["id"],
            "name": live["name"],
            "description": expected.get("description"),
            "attributes": expected.get("attributes") or {},
        },
        expected=(204,),
    )
    wanted = export_composites(expected)
    held = request(client, "GET", f"{path}/composites", token=token).body or []
    held_names = role_names_in_order(client, token, held)
    names = set(held_names)
    surplus = [item for item, named in zip(held, held_names, strict=True) if named not in wanted]
    if surplus:
        request(client, "DELETE", f"{path}/composites", token=token, body=surplus, expected=(204,))
    missing = [composite_role(client, token, named, clients) for named in sorted(wanted - names)]
    if missing:
        request(client, "POST", f"{path}/composites", token=token, body=missing, expected=(204,))


def reconcile_client_scopes(
    client: ApiClient, token: str, application_id: str, wanted: dict[str, list[str]]
) -> None:
    """The application client's default and optional client scopes, exactly the export's (a
    client update leaves them alone). Every removal of both kinds runs before any addition:
    Keycloak ignores adding a scope the client holds in the other kind (measured on Keycloak
    26.8.1), so a scope moving between the kinds converges in one run."""
    base = f"/admin/realms/eko/clients/{application_id}"
    held: dict[str, dict[str, str]] = {}
    for kind in wanted:
        held[kind] = {
            str(item["name"]): str(item["id"])
            for item in request(client, "GET", f"{base}/{kind}-client-scopes", token=token).body
        }
    for kind, names in wanted.items():
        for name, scope_id in sorted(held[kind].items()):
            if name not in names:
                request(
                    client,
                    "DELETE",
                    f"{base}/{kind}-client-scopes/{scope_id}",
                    token=token,
                    expected=(204,),
                )
    missing = {kind: [n for n in names if n not in held[kind]] for kind, names in wanted.items()}
    if any(missing.values()):
        realm_scopes = {
            str(item["name"]): str(item["id"])
            for item in request(client, "GET", "/admin/realms/eko/client-scopes", token=token).body
        }
        for kind, names in missing.items():
            for name in names:
                if name not in realm_scopes:
                    raise RuntimeError(f"client scope {name} is absent from the realm")
                request(
                    client,
                    "PUT",
                    f"{base}/{kind}-client-scopes/{realm_scopes[name]}",
                    token=token,
                    expected=(204,),
                )


def refuse_retiring_what_the_export_owns(document: dict[str, Any], policy: dict[str, Any]) -> None:
    """A retired name must be neither the export's own nor a Keycloak built-in: retiring it
    would delete a role or client the realm needs, with every mapping to it."""
    owned = export_role_names(document)
    exported_clients = {str(item["clientId"]) for item in document["clients"]}
    for name in policy.get("retiredClients", []):
        if name in exported_clients or name in BUILT_IN_CLIENTS:
            raise RuntimeError("a retired client is the export's own or a built-in")
    for retired in policy.get("retiredRoles", []):
        container, name = retired["container"], retired["name"]
        if container not in ("realm", APPLICATION_CLIENT):
            raise RuntimeError("a retired role names a container the export does not own")
        if name in owned[container] or (container == "realm" and name in BUILT_IN_REALM_ROLES):
            raise RuntimeError("a retired role is the export's own or a built-in")


def reconcile_role_model(client: ApiClient, token: str) -> dict[str, Any]:
    """EKO-2-07 (#436): the export's roles and application client on an existing realm.

    The import on an existing realm only adds what is missing (SKIP), so every user's role
    mappings, group memberships and the allow-list permissions survive a rerun; what the export
    changes on resources that already exist is applied here. Nothing here touches a user's
    mappings. Roles and clients the export retires (the role-mapping policy names them) are
    deleted explicitly; any other role or client the export does not own is left in place and
    keeps the public listener closed (`role_model_drift`)."""
    document = export_document()
    policy = policy_document()
    refuse_retiring_what_the_export_owns(document, policy)
    for name in policy.get("retiredClients", []):
        found = request(
            client, "GET", f"/admin/realms/eko/clients?clientId={name}", token=token
        ).body
        for item in found:
            request(
                client,
                "DELETE",
                f"/admin/realms/eko/clients/{item['id']}",
                token=token,
                expected=(204,),
            )
    application = management_client(client, token, "eko", APPLICATION_CLIENT)
    clients = {
        str(item["clientId"]): str(item["id"])
        for item in request(client, "GET", "/admin/realms/eko/clients", token=token).body
    }
    for retired in policy.get("retiredRoles", []):
        path = role_path(retired["container"], retired["name"], application["id"])
        if request(client, "GET", path, token=token, expected=(200, 404)).status_code == 200:
            request(client, "DELETE", path, token=token, expected=(204,))
    # The application client: the export's representation (protocol mappers included, which a
    # client update replaces), the fields the export leaves to defaults written explicitly, no
    # flow override, with the live identifier, the deployment's secret and the application's
    # own origin as root URL. Keycloak merges attributes and overrides on update: a key left
    # out keeps its value, an empty value removes it (measured on Keycloak 26.8.1). Live
    # attributes outside the export and Keycloak's own are left for the live read to refuse.
    expected = dict(export_client(APPLICATION_CLIENT))
    live = application
    live_attributes = live.get("attributes") or {}
    application = {
        **expected,
        **APPLICATION_FIXED,
        **{key: expected.get(key) or "" for key in APPLICATION_URLS},
        "id": live["id"],
        "secret": required("OIDC_CLIENT_SECRET"),
        "attributes": {
            **{
                key: value
                for key, value in live_attributes.items()
                if key in KEYCLOAK_GENERATED_ATTRIBUTES
            },
            **expected["attributes"],
        },
        "authenticationFlowBindingOverrides": {
            key: "" for key in live.get("authenticationFlowBindingOverrides") or {}
        },
    }
    application["rootUrl"] = application_origin()
    request(
        client,
        "PUT",
        f"/admin/realms/eko/clients/{application['id']}",
        token=token,
        body=application,
        expected=(204,),
    )
    # The registration access token survives the SKIP import; a fresh one is issued and
    # discarded on every run, which invalidates the earlier one (measured on Keycloak 26.8.1).
    # The answer also carries the client secret: nothing of it is kept or logged.
    request(
        client,
        "POST",
        f"/admin/realms/eko/clients/{application['id']}/registration-access-token",
        token=token,
    )
    reconcile_client_scopes(
        client,
        token,
        application["id"],
        {kind: list(expected[f"{kind}ClientScopes"]) for kind in ("default", "optional")},
    )
    for role in document["roles"]["realm"]:
        reconcile_role(client, token, role_path("realm", role["name"], ""), role, clients)
    for role in document["roles"]["client"][APPLICATION_CLIENT]:
        reconcile_role(
            client,
            token,
            role_path(APPLICATION_CLIENT, role["name"], application["id"]),
            role,
            clients,
        )
    return management_client(client, token, "eko", APPLICATION_CLIENT)


def configure_console(client: ApiClient, token: str) -> None:
    """The application realm's administration console client, from the export (EKO-2-06)."""
    expected = export_client(CONSOLE_CLIENT)
    console = management_client(client, token, "eko", CONSOLE_CLIENT)
    for key in CONSOLE_SETTINGS:
        console[key] = expected[key]
    attributes = dict(console.get("attributes") or {})
    for key in CONSOLE_ATTRIBUTES:
        attributes[key] = expected["attributes"][key]
    console["attributes"] = attributes
    request(
        client,
        "PUT",
        f"/admin/realms/eko/clients/{console['id']}",
        token=token,
        body=console,
        expected=(204,),
    )


def role_model_drift(client: ApiClient, token: str, application: dict[str, Any]) -> list[str]:
    """EKO-2-06 (#187): the live role model the export defines. A role or client the read
    needs and cannot find is drift too (the documented exit 7), never an unexplained exit 1."""
    drift: list[str] = []
    try:
        role_model_reads(client, token, application, drift)
    except (RuntimeError, OSError, KeyError, TypeError, ValueError):
        # Labels collected before the failure are kept (an unreachable or malformed read is
        # drift too, never an exit 1 that hides what was already found).
        drift.append("role model unreadable")
    return sorted(set(drift))


def role_names_by_container(
    client: ApiClient, token: str, roles: list[dict[str, Any]]
) -> set[str]:
    """`realm:<name>` or `<clientId>:<name>` for each role of a composite or mapping list."""
    return set(role_names_in_order(client, token, roles))


def role_names_in_order(client: ApiClient, token: str, roles: list[dict[str, Any]]) -> list[str]:
    client_ids: dict[str, str] = {}
    named: list[str] = []
    for item in roles:
        if not item.get("clientRole"):
            named.append(f"realm:{item.get('name')}")
            continue
        container = str(item.get("containerId"))
        if container not in client_ids:
            owner = request(
                client, "GET", f"/admin/realms/eko/clients/{container}", token=token
            ).body
            client_ids[container] = str(owner.get("clientId"))
        named.append(f"{client_ids[container]}:{item.get('name')}")
    return named


def mapper_shape(mapper: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        str(mapper.get("name")),
        str(mapper.get("protocol")),
        str(mapper.get("protocolMapper")),
        json.dumps(mapper.get("config") or {}, sort_keys=True),
    )


# The application client's fields the reconcile step applies from the export and the precondition
# reads back; the secret, the root URL (the deployment's own) and the parts with their own checks
# (mappers, client scopes, attributes) are compared separately.
APPLICATION_FIELDS = (
    "name",
    "publicClient",
    "bearerOnly",
    "standardFlowEnabled",
    "implicitFlowEnabled",
    "directAccessGrantsEnabled",
    "fullScopeAllowed",
    "serviceAccountsEnabled",
    "redirectUris",
    "webOrigins",
    "frontchannelLogout",
)


def export_ownership_drift(client: ApiClient, token: str, application: dict[str, Any]) -> list[str]:
    """EKO-2-07 (#436): the realm holds exactly the export's clients and roles (no unknown, no
    retired one), the application client matches the export field by field, with exactly its
    protocol mappers and client scopes, and every exported role carries exactly its composites."""
    document = export_document()
    drift: list[str] = []
    live_clients = {
        str(item["clientId"]): str(item["id"])
        for item in request(client, "GET", "/admin/realms/eko/clients", token=token).body
    }
    exported_clients = {str(item["clientId"]) for item in document["clients"]}
    if set(live_clients) != exported_clients | set(KEYCLOAK_OWNED_CLIENTS):
        drift.append("client set")
    owned = export_role_names(document)
    live_realm_roles = {
        str(item["name"])
        for item in request(client, "GET", "/admin/realms/eko/roles", token=token).body
    }
    if live_realm_roles != owned["realm"]:
        drift.append("realm role set")
    application_id = application["id"]
    live_application_roles = {
        str(item["name"])
        for item in request(
            client, "GET", f"/admin/realms/eko/clients/{application_id}/roles", token=token
        ).body
    }
    if live_application_roles != owned[APPLICATION_CLIENT]:
        drift.append("application role set")
    expected = export_client(APPLICATION_CLIENT)
    attributes = application.get("attributes") or {}
    fixed = {**APPLICATION_FIXED, "authorizationServicesEnabled": None}
    if (
        any(application.get(key) != expected[key] for key in APPLICATION_FIELDS)
        or any(application.get(key) != value for key, value in fixed.items() if value is not None)
        or bool(application.get("authorizationServicesEnabled"))
        or any(
            (application.get(key) or "") != (expected.get(key) or "") for key in APPLICATION_URLS
        )
        or bool(application.get("authenticationFlowBindingOverrides"))
        # Keycloak stores no attribute with an empty value (the export's empty
        # `post.logout.redirect.uris`), so an absent attribute reads as the empty string.
        or any(attributes.get(key, "") != value for key, value in expected["attributes"].items())
        or bool(set(attributes) - set(expected["attributes"]) - set(KEYCLOAK_GENERATED_ATTRIBUTES))
    ):
        drift.append("application client")
    if sorted(map(mapper_shape, application.get("protocolMappers") or [])) != sorted(
        map(mapper_shape, expected["protocolMappers"])
    ):
        drift.append("application protocol mappers")
    for kind in ("default", "optional"):
        held = {
            str(item["name"])
            for item in request(
                client,
                "GET",
                f"/admin/realms/eko/clients/{application_id}/{kind}-client-scopes",
                token=token,
            ).body
        }
        if held != set(expected[f"{kind}ClientScopes"]):
            drift.append(f"application {kind} client scopes")
    exported_roles = [("realm", role) for role in document["roles"]["realm"]] + [
        (APPLICATION_CLIENT, role) for role in document["roles"]["client"][APPLICATION_CLIENT]
    ]
    for container, role in exported_roles:
        held_now = live_realm_roles if container == "realm" else live_application_roles
        if role["name"] not in held_now:
            continue  # the set checks above report it
        live_role = request(
            client, "GET", role_path(container, role["name"], application_id), token=token
        ).body
        if (live_role.get("description") or None) != (role.get("description") or None) or (
            live_role.get("attributes") or {}
        ) != (role.get("attributes") or {}):
            drift.append("role description or attributes")
    for role in document["roles"]["realm"]:
        if role["name"] == ADMINISTRATOR_REALM_ROLE or role["name"] not in live_realm_roles:
            continue  # the administrator realm role has its own labelled check below
        held_composites = request(
            client, "GET", f"{role_path('realm', role['name'], '')}/composites", token=token
        ).body
        if role_names_by_container(client, token, held_composites or []) != export_composites(role):
            drift.append("realm role composites")
    return drift


def paged(client: ApiClient, token: str, path: str) -> list[dict[str, Any]]:
    """Every item of a paginated admin listing, `first`/`max` pages of HOLDER_PAGE."""
    found: list[dict[str, Any]] = []
    first = 0
    separator = "&" if "?" in path else "?"
    while True:
        page = request(
            client, "GET", f"{path}{separator}first={first}&max={HOLDER_PAGE}", token=token
        ).body
        found.extend(page)
        if len(page) < HOLDER_PAGE:
            return found
        first += HOLDER_PAGE


def direct_holders(client: ApiClient, token: str, path: str) -> list[str]:
    """Identifiers of the accounts holding the role at `path` directly, every page read."""
    found: list[str] = []
    first = 0
    while True:
        page = request(
            client,
            "GET",
            f"{path}/users?first={first}&max={HOLDER_PAGE}&briefRepresentation=true",
            token=token,
        ).body
        found.extend(str(item["id"]) for item in page)
        if len(page) < HOLDER_PAGE:
            return found
        first += HOLDER_PAGE


def group_holders(client: ApiClient, token: str, path: str) -> list[str]:
    found: list[str] = []
    first = 0
    while True:
        page = request(
            client,
            "GET",
            f"{path}/groups?first={first}&max={HOLDER_PAGE}&briefRepresentation=true",
            token=token,
        ).body
        found.extend(str(item["id"]) for item in page)
        if len(page) < HOLDER_PAGE:
            return found
        first += HOLDER_PAGE


def stray_holder_drift(client: ApiClient, token: str, application_id: str) -> list[str]:
    """EKO-2-07 D2: no account or group holds a `realm-management` role or the bare application
    role `administrator` directly; those come only through `account-administrator`. Holders are
    named by identifier only. Nothing here changes a mapping."""
    drift: list[str] = []
    management = management_client(client, token, "eko", "realm-management")
    paths = [
        (f"realm-management:{role['name']}", role_path("client", role["name"], management["id"]))
        for role in request(
            client, "GET", f"/admin/realms/eko/clients/{management['id']}/roles", token=token
        ).body
    ]
    paths.append(
        (
            f"{APPLICATION_CLIENT}:{APPLICATION_ADMINISTRATOR}",
            role_path(APPLICATION_CLIENT, APPLICATION_ADMINISTRATOR, application_id),
        )
    )
    for named, path in paths:
        drift.extend(
            f"stray holder of {named}: user {holder}"
            for holder in direct_holders(client, token, path)
        )
        drift.extend(
            f"stray holder of {named}: group {holder}"
            for holder in group_holders(client, token, path)
        )
    return drift


def transitive(client: ApiClient, token: str, start: set[str], clients: dict[str, str]) -> set[str]:
    """Every role reached from `start` (`owner:name`) through live composites."""
    seen: set[str] = set()
    pending = list(start)
    while pending:
        named = pending.pop()
        if named in seen:
            continue
        seen.add(named)
        owner, name = named.split(":", 1)
        path = role_path(owner, name, clients.get(owner, ""))
        pending.extend(
            role_names_by_container(
                client, token, request(client, "GET", f"{path}/composites", token=token).body or []
            )
        )
    return seen


def expected_transitive(start: set[str], document: dict[str, Any]) -> set[str]:
    """The same closure over the export's roles and the built-in expected composites."""
    composites: dict[str, set[str]] = {
        named: set(values) for named, values in BUILT_IN_ROLE_COMPOSITES.items()
    }
    for role in document["roles"]["realm"]:
        composites[f"realm:{role['name']}"] = export_composites(role)
    for role in document["roles"]["client"][APPLICATION_CLIENT]:
        composites[f"{APPLICATION_CLIENT}:{role['name']}"] = export_composites(role)
    seen: set[str] = set()
    pending = list(start)
    while pending:
        named = pending.pop()
        if named not in seen:
            seen.add(named)
            pending.extend(composites.get(named, set()))
    return seen


def built_in_composite_drift(client: ApiClient, token: str) -> list[str]:
    """EKO-2-07 D3: built-in client roles carry exactly Keycloak's composites, and the
    administrator realm role and the default role reach exactly the expected role closure."""
    drift: list[str] = []
    clients = {
        str(item["clientId"]): str(item["id"])
        for item in request(client, "GET", "/admin/realms/eko/clients", token=token).body
    }
    live: dict[str, set[str]] = {}
    for owner in sorted(clients):
        if owner == APPLICATION_CLIENT:
            continue
        for role in request(
            client, "GET", f"/admin/realms/eko/clients/{clients[owner]}/roles", token=token
        ).body:
            path = role_path(owner, str(role["name"]), clients[owner])
            live[f"{owner}:{role['name']}"] = role_names_by_container(
                client, token, request(client, "GET", f"{path}/composites", token=token).body or []
            )
    expected = {named: set(values) for named, values in BUILT_IN_ROLE_COMPOSITES.items()}
    if live != expected:
        drift.append("built-in role composites")
    document = export_document()
    for name in (ADMINISTRATOR_REALM_ROLE, "default-roles-eko"):
        start = {f"realm:{name}"}
        if transitive(client, token, start, clients) != expected_transitive(start, document):
            drift.append(f"transitive composites of {name}")
    return drift


def permission_shape_drift(
    client: ApiClient, token: str, authorization: str, application_id: str
) -> list[str]:
    """EKO-2-07 (#437): every fine-grained permission is one the policy document defines, in
    exactly its shape. A map-role permission covers exactly its one listed role; the Users
    permission carries exactly its scopes on every user (Keycloak shows "all users" as the one
    resource `Users`, measured on 26.8.1); each is granted by exactly the administrator role
    policy. Any other permission (on Users, Groups, Clients or Roles) is foreign. Permissions
    are named by identifier."""
    drift: list[str] = []
    document = policy_document()
    specs = document["adminPermissionsClient"]["authorizationSettings"]["policies"]
    role_policy = next(item for item in specs if item["type"] == "role")
    live_policies = request(client, "GET", f"{authorization}/policy", token=token).body
    live_role_policy = next(
        (item for item in live_policies if item.get("name") == role_policy["name"]), None
    )
    administrator_id = request(
        client, "GET", role_path("realm", ADMINISTRATOR_REALM_ROLE, ""), token=token
    ).body["id"]
    if (
        live_role_policy is None
        or live_role_policy.get("type") != "role"
        or live_role_policy.get("logic") != "POSITIVE"
        or [
            str(item.get("id"))
            for item in json.loads((live_role_policy.get("config") or {}).get("roles", "[]"))
        ]
        != [administrator_id]
    ):
        drift.append("allow-list role policy")
    expected: dict[str, tuple[str, set[str], set[str]]] = {}
    for item in document["mappableRoles"]:
        if item["container"] == "realm":
            path = role_path("realm", item["name"], "")
        else:
            path = role_path(item["container"], item["name"], application_id)
        role_id = str(request(client, "GET", path, token=token).body["id"])
        expected[f"eko112-map-{item['name']}"] = ("Roles", {"map-role"}, {role_id})
    for spec in user_permission_specs(document):
        expected[spec["name"]] = (
            "Users",
            {scope["name"] for scope in spec["scopesData"]},
            {"Users"},
        )
    for permission in request(client, "GET", f"{authorization}/permission", token=token).body:
        name = str(permission.get("name"))
        permission_id = str(permission.get("id"))
        if name not in expected:
            drift.append(f"foreign permission: {permission_id}")
            continue
        resource_type, scopes, resources = expected[name]
        base = f"{authorization}/policy/{permission_id}"
        live_scopes = {
            str(item.get("name"))
            for item in request(client, "GET", f"{base}/scopes", token=token).body or []
        }
        live_resources = {
            str(item.get("name"))
            for item in request(client, "GET", f"{base}/resources", token=token).body or []
        }
        associated = request(client, "GET", f"{base}/associatedPolicies", token=token).body
        granted_by = [str(item.get("name")) for item in associated or []]
        if (
            permission.get("resourceType") != resource_type
            or permission.get("decisionStrategy") != "UNANIMOUS"
            or permission.get("logic") != "POSITIVE"
            or live_scopes != scopes
            or live_resources != resources
            or granted_by != [role_policy["name"]]
        ):
            label = "users" if resource_type == "Users" else "map-role"
            drift.append(f"{label} permission shape: {permission_id}")
    return drift


def role_model_reads(
    client: ApiClient, token: str, application: dict[str, Any], drift: list[str]
) -> None:
    """The application client's effective role scope is exactly its own three roles, which
    carry nothing; the administrator realm role carries exactly the export's composites; no
    other role and no group reaches a realm-management role or the administrator realm role;
    the bootstrap administrator holds the realm role and no direct application `administrator`;
    the console client has the export's settings. Labels go into `drift` as they are found."""
    if application.get("fullScopeAllowed") is not False:
        drift.append("application role scope")
    application_id = application["id"]
    drift.extend(export_ownership_drift(client, token, application))
    # Effective scope, as Keycloak evaluates it (client scope mappings and every assigned
    # client scope's mappings included): granted realm roles and roles of every client.
    evaluate = f"/admin/realms/eko/clients/{application_id}/evaluate-scopes/scope-mappings"
    if request(client, "GET", f"{evaluate}/eko/granted", token=token).body:
        drift.append("application role scope")
    for other in request(client, "GET", "/admin/realms/eko/clients", token=token).body:
        granted = {
            str(item.get("name"))
            for item in request(
                client, "GET", f"{evaluate}/{other['id']}/granted", token=token
            ).body
        }
        allowed = set(APPLICATION_ROLES) if other["id"] == application_id else set()
        if granted != allowed:
            drift.append("application role scope")
    for name in APPLICATION_ROLES:
        role = request(
            client, "GET", f"/admin/realms/eko/clients/{application_id}/roles/{name}", token=token
        ).body
        if role.get("composite"):
            drift.append("application role composite")
    exported = export_realm_role(ADMINISTRATOR_REALM_ROLE)["composites"]
    expected = {f"realm:{name}" for name in exported.get("realm", [])} | {
        f"{owner}:{name}" for owner, names in exported["client"].items() for name in names
    }
    administrator_path = f"/admin/realms/eko/roles/{ADMINISTRATOR_REALM_ROLE}"
    live = request(client, "GET", f"{administrator_path}/composites", token=token).body
    if role_names_by_container(client, token, live) != expected:
        drift.append("administrator realm role composites")
    # Nothing else grants console authority or administrator status: no other realm role
    # (the default role included) and no group carries a realm-management role or the
    # administrator realm role.
    def escalates(names: set[str]) -> bool:
        return any(
            name.startswith("realm-management:") or name == f"realm:{ADMINISTRATOR_REALM_ROLE}"
            for name in names
        )

    live_clients = {
        str(item["clientId"]): str(item["id"])
        for item in request(client, "GET", "/admin/realms/eko/clients", token=token).body
    }
    # EKO-2-07 (#437): `manage-users` lets its holder map any role outside realm-management, so
    # the administrator realm role must not reach it by any path; user management comes from the
    # Users permission, bounded by the map-role allow-list.
    administrator_closure = transitive(
        client, token, {f"realm:{ADMINISTRATOR_REALM_ROLE}"}, live_clients
    )
    if "realm-management:manage-users" in administrator_closure:
        drift.append("administrator realm role reaches manage-users")
    for role in request(client, "GET", "/admin/realms/eko/roles", token=token).body:
        if role.get("name") == ADMINISTRATOR_REALM_ROLE or not role.get("composite"):
            continue
        composites = request(
            client, "GET", f"{role_path('realm', str(role['name']), '')}/composites", token=token
        ).body
        if escalates(role_names_by_container(client, token, composites)):
            drift.append("another role grants administration")
    # Every group at every level, every page (children default to a page of 10, measured).
    groups = paged(client, token, "/admin/realms/eko/groups")
    while groups:
        group = groups.pop()
        groups.extend(paged(client, token, f"/admin/realms/eko/groups/{group['id']}/children"))
        mappings = request(
            client, "GET", f"/admin/realms/eko/groups/{group['id']}/role-mappings", token=token
        ).body
        held = [*(mappings.get("realmMappings") or [])]
        for body in (mappings.get("clientMappings") or {}).values():
            held.extend(
                {**item, "clientRole": True, "containerId": body["id"]}
                for item in body["mappings"]
            )
        # The export defines no group: a group mapped to a console role, the administrator realm
        # role or any application role (the bare `administrator` included) grants through
        # membership what the allow-list governs per account.
        group_held = role_names_by_container(client, token, held)
        known = set(BUILT_IN_ROLE_COMPOSITES) | {
            f"{APPLICATION_CLIENT}:{name}" for name in APPLICATION_ROLES
        }
        # Defence in depth: today every role a group can hold is flagged directly (an unknown
        # client role, an application role, a directly escalating role) or has its composites
        # pinned (per-client baseline, exported realm roles), so no realm state reaches this
        # closure that the direct checks miss and its mutation survives by design. It guards
        # against a future weakening of those direct checks.
        reached = transitive(client, token, group_held, live_clients)
        if (
            escalates(reached)
            or any(name.startswith(f"{APPLICATION_CLIENT}:") for name in reached)
            or any(not name.startswith("realm:") and name not in known for name in group_held)
        ):
            drift.append(f"a group grants administration: group {group['id']}")
    administrator = find_user(client, token, "eko", ACCOUNTS["administrator"])
    if administrator is None:
        drift.append("administrator account")
    else:
        mappings = request(
            client,
            "GET",
            f"/admin/realms/eko/users/{administrator['id']}/role-mappings",
            token=token,
        ).body
        realm_names = {str(item.get("name")) for item in mappings.get("realmMappings") or []}
        # D2: the bootstrap's own account holds no client role directly, of any client.
        if ADMINISTRATOR_REALM_ROLE not in realm_names or mappings.get("clientMappings"):
            drift.append("administrator account roles")
    drift.extend(stray_holder_drift(client, token, application_id))
    drift.extend(built_in_composite_drift(client, token))
    # The allow-list's authorization entries are exactly the policy document's: a hand-added
    # policy or permission on the fine-grained permissions client could grant beyond it.
    permissions_client = management_client(client, token, "eko", "admin-permissions")
    authorization = f"/admin/realms/eko/clients/{permissions_client['id']}/authz/resource-server"
    live_authorization = {
        str(item.get("name"))
        for item in request(client, "GET", f"{authorization}/policy", token=token).body
    }
    settings = policy_document()["adminPermissionsClient"]["authorizationSettings"]
    expected_authorization = {str(item["name"]) for item in settings["policies"]}
    if live_authorization != expected_authorization:
        drift.append("allow-list authorization entries")
    drift.extend(permission_shape_drift(client, token, authorization, application_id))
    console = management_client(client, token, "eko", CONSOLE_CLIENT)
    console_expected = export_client(CONSOLE_CLIENT)
    if any(console.get(key) != console_expected[key] for key in CONSOLE_SETTINGS) or any(
        (console.get("attributes") or {}).get(key) != console_expected["attributes"][key]
        for key in CONSOLE_ATTRIBUTES
    ):
        drift.append("console client")


def flow_aliases(client: ApiClient, token: str) -> set[str]:
    flows = request(client, "GET", "/admin/realms/eko/authentication/flows", token=token).body
    return {str(item.get("alias", "")) for item in flows}


def require_browser_flow(client: ApiClient, token: str, expected: dict[str, Any]) -> None:
    """R-07: an application realm without the export's browser flow is a realm persisted
    before EKO-2-01 (a partial import adds no flow). It is not settings drift: its own message
    and exit code, and the public listener stays closed. Recovery is an operator decision."""
    if expected["browserFlow"] not in flow_aliases(client, token):
        emit("application browser flow absent")
        raise SystemExit(8)


def verify_application_settings(client: ApiClient, token: str, expected: dict[str, Any]) -> None:
    """Live precondition of the public listener (EKO-2-01): the realm holds the export's
    session, password, lockout, MFA and page settings, its browser flow requires the password
    and the one-time code, and the application client has the real callback and its audience."""
    live = request(client, "GET", "/admin/realms/eko", token=token).body
    drift = sorted(key for key, value in expected.items() if live.get(key) != value)
    alias = urllib.parse.quote(str(expected["browserFlow"]), safe="")
    executions = request(
        client, "GET", f"/admin/realms/eko/authentication/flows/{alias}/executions", token=token
    ).body
    required_providers = {
        item.get("providerId") for item in executions if item.get("requirement") == "REQUIRED"
    }
    if not {"auth-username-password-form", "auth-otp-form"} <= required_providers:
        drift.append("browser flow")
    if any(item.get("requirement") == "CONDITIONAL" for item in executions):
        drift.append("browser flow condition")
    application = management_client(client, token, "eko", "eko-backend")
    if application.get("rootUrl") != application_origin() or application.get(
        "redirectUris"
    ) != [CALLBACK_PATH]:
        drift.append("callback")
    if not any(
        mapper.get("protocolMapper") == "oidc-audience-mapper"
        and (mapper.get("config") or {}).get("included.client.audience") == "eko-backend"
        for mapper in application.get("protocolMappers") or []
    ):
        drift.append("audience")
    drift.extend(role_model_drift(client, token, application))
    if drift:
        # What differs, for the operator: labels and identifiers only, never a name or address.
        # Control characters escaped: a role or group name cannot forge a line of its own.
        write_notice("drift", drift)
        emit("application security settings not applied")
        raise SystemExit(7)
    emit("application security settings verified")


def raw_get(path: str, headers: dict[str, str]) -> tuple[int, bytes, Any]:
    request = urllib.request.Request(BASE_URL + path, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers


def raw_post(
    path: str, form: dict[str, str], headers: dict[str, str]
) -> tuple[int, bytes, Any]:
    payload = urllib.parse.urlencode(form).encode()
    request = urllib.request.Request(
        BASE_URL + path,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers


def verification_redirect() -> str:
    host = required("AUTH_ADMIN_HOST")
    port = required("PROXY_ADMIN_PORT")
    return f"https://{host}:{port}/admin/master/console/"


def failed_browser_login(client: ApiClient, token: str) -> None:
    """One master-realm code-flow login failure with a wrong password, as a live event carrier."""
    redirect = verification_redirect()
    query = urllib.parse.urlencode(
        {
            "client_id": "security-admin-console",
            "redirect_uri": redirect,
            "response_type": "code",
            "scope": "openid",
            "state": "eko112-verification",
            "code_challenge": secrets.token_urlsafe(48),
            "code_challenge_method": "S256",
        }
    )
    status, page, headers = raw_get(
        "/realms/master/protocol/openid-connect/auth?" + query, {}
    )
    if status != 200:
        raise RuntimeError(f"verification login page status {status}")
    match = re.search(r'<form[^>]+action="([^"]+)"', page.decode("utf-8", "replace"))
    if match is None:
        raise RuntimeError("verification login form not found")
    action = unescape(match.group(1))
    parsed = urllib.parse.urlparse(action)
    cookies = "; ".join(
        value.split(";", 1)[0] for value in (headers.get_all("set-cookie") or [])
    )
    if not cookies:
        raise RuntimeError("verification login carried no session cookie")
    status, _, _ = raw_post(
        parsed.path + ("?" + parsed.query if parsed.query else ""),
        {"username": VERIFICATION_USER, "password": "synthetic-" + secrets.token_urlsafe(24)},
        {"Cookie": cookies},
    )
    if status not in (200, 401):
        raise RuntimeError(f"verification login failure POST status {status}")


def ensure_verification_user(client: ApiClient, token: str) -> dict[str, Any]:
    existing = find_user(client, token, "master", VERIFICATION_USER)
    if existing is not None:
        return existing
    response = request(
        client,
        "POST",
        "/admin/realms/master/users",
        token=token,
        body={
            "username": VERIFICATION_USER,
            "email": f"{VERIFICATION_USER}@example.org",
            "enabled": True,
        },
        expected=(201,),
    )
    location = response.headers.get("location", "")
    user_id = location.rstrip("/").rsplit("/", 1)[-1]
    created = find_user(client, token, "master", VERIFICATION_USER)
    if created is None and not user_id:
        raise RuntimeError("verification account cannot be read")
    request(
        client,
        "PUT",
        f"/admin/realms/master/users/{created['id'] if created else user_id}/reset-password",
        token=token,
        body={"type": "password", "value": "synthetic-" + secrets.token_urlsafe(24), "temporary": False},
        expected=(204,),
    )  # fmt: skip
    return created if created is not None else {"id": user_id, "username": VERIFICATION_USER}


def verify_filtering(client: ApiClient) -> None:
    """Live pre-listener check: the custom store filters its carrier event in the running server.

    The carrier (a master-realm browser login failure) provably reaches the built-in JPA store
    with a non-excepted details.code_id; only an active custom same-ID override removes it. An
    absent or empty event is a failed verification, never a privacy pass.
    """
    token = master_token(client, bootstrap=False)
    account = ensure_verification_user(client, token)
    start_ms = int(time.time() * 1000) - 60_000
    try:
        failed_browser_login(client, token)
        events = request(
            client, "GET", "/admin/realms/master/events?max=100&type=LOGIN_ERROR", token=token
        ).body  # fmt: skip
        mine = [
            event
            for event in events
            if event.get("time", 0) >= start_ms
            and (event.get("details") or {}).get("username") == VERIFICATION_USER
        ]
        if not mine:
            raise RuntimeError("verification carrier event was not stored")
        recent = [event for event in events if event.get("time", 0) >= start_ms]
        if any("code_id" in (event.get("details") or {}) for event in recent):
            raise RuntimeError("non-excepted code_id reached the live store: built-in JPA path")
    finally:
        request(client, "DELETE", f"/admin/realms/master/users/{account['id']}",
                token=token, expected=(204,))  # fmt: skip


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in {"master", "application", "verify"}:
        raise RuntimeError("usage: keycloak-bootstrap.py master|application|verify")
    client = ApiClient()
    if sys.argv[1] == "master":
        configure_master(client, setting("EKO112_USE_BOOTSTRAP", "false") == "true")
    elif sys.argv[1] == "verify":
        verify_filtering(client)
        emit("filtering verified")
    else:
        configure_application(client)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as error:
        notice = f"bootstrap failed: {type(error).__name__}: {error}"
        print(notice, file=sys.stderr)  # leftovers-allow: operator failure notice before exit
        raise SystemExit(1) from None
