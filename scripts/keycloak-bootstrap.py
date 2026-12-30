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
    # client roles. Identifiers are read live (a partial import recreates the roles).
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

    # A permission of the earlier role model (the bare client role `administrator`) would keep
    # granting what this allow-list no longer names. The partial import that precedes this step
    # recreates that role and Keycloak drops the role's permission with it (measured on
    # Keycloak 26.8.1, EKO-2-06), so nothing deletes it here; it is verified absent below.
    retired = set(document.get("retiredPermissions", []))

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
    if retired & (live_policies | live_permissions):
        raise RuntimeError("a retired map-role permission is still present after reconciliation")


def configure_application(client: ApiClient) -> None:
    token = master_token(client, False)
    if setting("EKO112_APPLICATION_IMPORT", "true") != "true":
        emit("application realm import incomplete")
        raise SystemExit(4)
    emit("application realm import complete")
    application = management_client(client, token, "eko", "eko-backend")
    application["secret"] = required("OIDC_CLIENT_SECRET")
    application["directAccessGrantsEnabled"] = False
    # The real callback: the export registers its path relative to the client's root URL, and
    # the root URL is the application's own origin from the backend's own environment
    # (compose.yaml wires APP_ORIGIN into this container), like the secret above.
    application["rootUrl"] = application_origin()
    request(
        client,
        "PUT",
        f"/admin/realms/eko/clients/{application['id']}",
        token=token,
        body=application,
        expected=(204,),
    )
    administrator = ensure_user(client, token, "eko", "administrator")
    assign_realm_roles(client, token, "eko", administrator["id"], (ADMINISTRATOR_REALM_ROLE,))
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
    try:
        return role_model_reads(client, token, application)
    except RuntimeError:
        return ["role model unreadable"]


def role_names_by_container(
    client: ApiClient, token: str, roles: list[dict[str, Any]]
) -> set[str]:
    """`realm:<name>` or `<clientId>:<name>` for each role of a composite or mapping list."""
    client_ids: dict[str, str] = {}
    named: set[str] = set()
    for item in roles:
        if not item.get("clientRole"):
            named.add(f"realm:{item.get('name')}")
            continue
        container = str(item.get("containerId"))
        if container not in client_ids:
            owner = request(
                client, "GET", f"/admin/realms/eko/clients/{container}", token=token
            ).body
            client_ids[container] = str(owner.get("clientId"))
        named.add(f"{client_ids[container]}:{item.get('name')}")
    return named


def role_model_reads(client: ApiClient, token: str, application: dict[str, Any]) -> list[str]:
    """The application client's effective role scope is exactly its own three roles, which
    carry nothing; the administrator realm role carries exactly the export's composites; no
    other role and no group reaches a realm-management role or the administrator realm role;
    the bootstrap administrator holds the realm role and no direct application `administrator`;
    the console client has the export's settings."""
    drift: list[str] = []
    if application.get("fullScopeAllowed") is not False:
        drift.append("application role scope")
    application_id = application["id"]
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
    role_path = f"/admin/realms/eko/roles/{ADMINISTRATOR_REALM_ROLE}"
    live = request(client, "GET", f"{role_path}/composites", token=token).body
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

    for role in request(client, "GET", "/admin/realms/eko/roles", token=token).body:
        if role.get("name") == ADMINISTRATOR_REALM_ROLE or not role.get("composite"):
            continue
        composites = request(
            client, "GET", f"/admin/realms/eko/roles/{role['name']}/composites", token=token
        ).body
        if escalates(role_names_by_container(client, token, composites)):
            drift.append("another role grants administration")
    groups = list(request(client, "GET", "/admin/realms/eko/groups", token=token).body)
    while groups:
        group = groups.pop()
        groups.extend(
            request(
                client, "GET", f"/admin/realms/eko/groups/{group['id']}/children", token=token
            ).body
        )
        mappings = request(
            client, "GET", f"/admin/realms/eko/groups/{group['id']}/role-mappings", token=token
        ).body
        held = [*(mappings.get("realmMappings") or [])]
        for body in (mappings.get("clientMappings") or {}).values():
            held.extend(
                {**item, "clientRole": True, "containerId": body["id"]}
                for item in body["mappings"]
            )
        if escalates(role_names_by_container(client, token, held)):
            drift.append("a group grants administration")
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
        direct = (mappings.get("clientMappings") or {}).get("eko-backend", {})
        direct_names = {str(item.get("name")) for item in direct.get("mappings") or []}
        if ADMINISTRATOR_REALM_ROLE not in realm_names or APPLICATION_ADMINISTRATOR in direct_names:
            drift.append("administrator account roles")
    console = management_client(client, token, "eko", CONSOLE_CLIENT)
    console_expected = export_client(CONSOLE_CLIENT)
    if any(console.get(key) != console_expected[key] for key in CONSOLE_SETTINGS) or any(
        (console.get("attributes") or {}).get(key) != console_expected["attributes"][key]
        for key in CONSOLE_ATTRIBUTES
    ):
        drift.append("console client")
    return sorted(set(drift))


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
