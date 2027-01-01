"""EKO-2-07 (#436): a bootstrap rerun keeps every user's role mappings.

The import on an existing realm now takes only what the realm lacks (`ifResourceExists=SKIP`);
the earlier OVERWRITE deleted and re-created every exported role and the application client,
and every user lost each mapping to them (measured on Keycloak 26.8.1: `rep`, `manager`,
`account-administrator` and `default-roles-eko` mappings were all gone after one rerun with
an unchanged export). What the export changes on resources that already exist is applied by
the bootstrap's reconcile step, which these tests run against a recording fake Keycloak: it
writes the application client, its client scopes and every exported role's composites to the
export's state, deletes only what the role-mapping policy names as retired, and never writes a
user's mappings. The runtime carrier is `test_eko207_k01_bootstrap_rerun.py`.
"""

import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.support.repo import REPO_ROOT

BOOTSTRAP = REPO_ROOT / "scripts" / "keycloak-bootstrap.py"
SHELL = REPO_ROOT / "scripts" / "keycloak-bootstrap.sh"
EXPORT = REPO_ROOT / "identity" / "eko-realm.json"
POLICY = REPO_ROOT / "identity" / "eko-role-mapping-policy.json"
ORIGIN = "https://app.example.test:8443"
SECRET = "synthetic-client-secret"


def load(monkeypatch: pytest.MonkeyPatch, policy: Path = POLICY) -> ModuleType:
    spec = importlib.util.spec_from_file_location("eko_keycloak_bootstrap_207", BOOTSTRAP)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "EXPORT_FILE", EXPORT)
    monkeypatch.setattr(module, "POLICY_FILE", policy)
    monkeypatch.setenv("APP_ORIGIN", ORIGIN)
    monkeypatch.setenv("OIDC_CLIENT_SECRET", SECRET)
    return module


def export() -> dict[str, Any]:
    document: dict[str, Any] = json.loads(EXPORT.read_text(encoding="utf-8"))
    return document


class RecordingKeycloak:
    """The realm as the export defines it, held in memory; every write is recorded and applied
    to the state, so a second read sees it."""

    CLIENT_IDS = {
        "eko-backend": "c1",
        "realm-management": "c2",
        "account": "c4",
        "admin-permissions": "c8",
    }

    def __init__(self, module: ModuleType) -> None:
        self.module = module
        self.writes: list[tuple[str, str, Any]] = []
        document = export()
        application = next(c for c in document["clients"] if c["clientId"] == "eko-backend")
        self.clients: dict[str, dict[str, Any]] = {
            "c1": {
                "id": "c1",
                "clientId": "eko-backend",
                "rootUrl": ORIGIN,
                "secret": SECRET,
                "attributes": {"client.secret.creation.time": "1"},
            },
            "c2": {"id": "c2", "clientId": "realm-management"},
            "c4": {"id": "c4", "clientId": "account"},
            "c8": {"id": "c8", "clientId": "admin-permissions"},
        }
        # Role description and attributes, by role key.
        self.role_meta: dict[str, dict[str, Any]] = {}
        # The bootstrap administrator's direct mappings of application client roles.
        self.administrator_client_roles: list[dict[str, Any]] = []
        # The allow-list's authorization entries on the permissions client, by name.
        self.realm: dict[str, Any] = {"realm": "eko"}
        self.authorization: dict[str, dict[str, Any]] = {}
        self.scopes: dict[str, list[str]] = {
            "default": list(application["defaultClientScopes"]),
            "optional": list(application["optionalClientScopes"]),
        }
        self.realm_scopes = ["basic", "web-origins", "roles", "acr", "phone", "offline_access"]
        # role key -> composites as `owner:name`
        self.roles: dict[str, set[str]] = {}
        for role in document["roles"]["realm"]:
            self.roles[f"realm:{role['name']}"] = self.module.export_composites(role)
        for role in document["roles"]["client"]["eko-backend"]:
            self.roles[f"eko-backend:{role['name']}"] = self.module.export_composites(role)
        for owner in ("realm-management", "account"):
            for role in document["roles"]["client"][owner]:
                self.roles[f"{owner}:{role['name']}"] = set()

    def role_rep(self, key: str) -> dict[str, Any]:
        owner, name = key.split(":", 1)
        rep: dict[str, Any] = {"id": f"id-{key}", "name": name, "clientRole": owner != "realm"}
        if owner != "realm":
            rep["containerId"] = self.CLIENT_IDS[owner]
        return rep

    def role_key(self, path: str) -> str | None:
        match = re.fullmatch(r"/admin/realms/eko/roles/([^/]+)(/composites)?", path)
        if match:
            return f"realm:{match.group(1)}"
        match = re.fullmatch(r"/admin/realms/eko/clients/(c\d)/roles/([^/]+)(/composites)?", path)
        if match:
            owner = self.clients[match.group(1)]["clientId"]
            return f"{owner}:{match.group(2)}"
        return None

    def authorization_entry(self, name: str, entry: dict[str, Any]) -> dict[str, Any]:
        body = entry["body"]
        shown: dict[str, Any] = {
            "id": entry["id"],
            "name": name,
            "type": entry["type"],
            "logic": body.get("logic", "POSITIVE"),
            "decisionStrategy": body.get("decisionStrategy", "UNANIMOUS"),
        }
        if entry["type"] == "role":
            roles = [{"id": item["id"], "required": False} for item in body.get("roles", [])]
            shown["config"] = {"roles": json.dumps(roles)}
        else:
            shown["resourceType"] = body.get("resourceType")
        return shown

    def authorization_answer(self, method: str, path: str, body: Any) -> tuple[int, Any]:
        rest = path.removeprefix("/admin/realms/eko/clients/c8/authz/resource-server/")
        listing = {"policy": None, "permission": None, "permission/scope": "scope"}
        if method == "GET" and rest in listing:
            kind = listing[rest]
            return 200, [
                self.authorization_entry(name, entry)
                for name, entry in self.authorization.items()
                if kind is None or entry["type"] == kind
            ]
        sub = re.fullmatch(r"policy/([^/]+)/(scopes|resources|associatedPolicies)", rest)
        if method == "GET" and sub:
            # The shapes Keycloak 26.8.1 reads back (measured): "every user" is the one resource
            # `Users`; a map-role permission's resource is its role's identifier.
            body = next(e for e in self.authorization.values() if e["id"] == sub.group(1))["body"]
            if sub.group(2) == "scopes":
                return 200, [{"name": name} for name in body.get("scopes", [])]
            if sub.group(2) == "resources":
                resources = body.get("resources", [])
                if body.get("resourceType") == "Users" and not resources:
                    resources = ["Users"]
                return 200, [{"name": name} for name in resources]
            names = {e["id"]: n for n, e in self.authorization.items()}
            return 200, [
                {"name": names.get(policy, policy), "type": "role"}
                for policy in body.get("policies", [])
            ]
        if method == "POST" and rest in ("policy/role", "permission/scope"):
            kind = "role" if rest == "policy/role" else "scope"
            entry = {"id": f"a-{body['name']}", "type": kind, "body": body}
            self.authorization[body["name"]] = entry
            return 201, {"id": entry["id"], "name": body["name"]}
        named = {entry["id"]: name for name, entry in self.authorization.items()}
        target = rest.rsplit("/", 1)[-1]
        if method == "PUT" and target in named:
            self.authorization[named[target]]["body"] = body
            return 204, None
        if method == "DELETE" and rest.startswith("permission/") and target in named:
            del self.authorization[named[target]]
            return 204, None
        raise AssertionError((method, path))

    def answer(self, method: str, path: str, body: Any) -> tuple[int, Any]:
        realm = "/admin/realms/eko"
        if method != "GET":
            self.writes.append((method, path, body))
        if path == f"{realm}/clients/c1/registration-access-token" and method == "POST":
            # Keycloak answers with the client and a fresh token; the bootstrap keeps neither.
            return 200, {**self.clients["c1"], "registrationAccessToken": "synthetic-rat"}
        if path.startswith(f"{realm}/clients/c8/authz/"):
            return self.authorization_answer(method, path, body)
        if path == realm:
            if method == "PUT":
                self.realm = dict(body)
                return 204, None
            return 200, self.realm
        user_clients = f"{realm}/users/u1/role-mappings/clients/c1"
        if path == user_clients:
            if method == "GET":
                return 200, list(self.administrator_client_roles)
            removed = {item["name"] for item in body}
            self.administrator_client_roles = [
                item for item in self.administrator_client_roles if item["name"] not in removed
            ]
            return 204, None
        if re.fullmatch(rf"{realm}/clients/c\d+", path) and method == "DELETE":
            del self.clients[path.rsplit("/", 1)[1]]
            return 204, None
        if path == f"{realm}/clients" and method == "GET":
            return 200, list(self.clients.values())
        if path.startswith(f"{realm}/clients?clientId="):
            name = path.split("=", 1)[1]
            return 200, [c for c in self.clients.values() if c["clientId"] == name]
        if path == f"{realm}/clients/c1" and method == "PUT":
            self.clients["c1"] = dict(body)
            return 204, None
        if path == f"{realm}/clients/c1" and method == "GET":
            return 200, self.clients["c1"]
        if re.fullmatch(rf"{realm}/clients/c\d", path) and method == "GET":
            return 200, self.clients[path.rsplit("/", 1)[1]]
        if path == f"{realm}/client-scopes":
            return 200, [{"id": f"s-{name}", "name": name} for name in self.realm_scopes]
        scope = re.fullmatch(
            rf"{realm}/clients/c1/(default|optional)-client-scopes(?:/s-(.+))?", path
        )
        if scope:
            kind, name = scope.group(1), scope.group(2)
            if method == "GET":
                return 200, [{"id": f"s-{n}", "name": n} for n in self.scopes[kind]]
            if method == "PUT":
                # Keycloak ignores adding a scope the client holds in the other kind (measured
                # on Keycloak 26.8.1): the request succeeds and nothing changes.
                other = "optional" if kind == "default" else "default"
                if name not in self.scopes[other]:
                    self.scopes[kind].append(name)
            else:
                self.scopes[kind].remove(name)
            return 204, None
        key = self.role_key(path)
        if key is not None:
            if key not in self.roles:
                return 404, {"error": "not found"}
            if path.endswith("/composites"):
                if method == "GET":
                    return 200, [self.role_rep(item) for item in sorted(self.roles[key])]
                names = self.module.role_names_by_container(self, "token", body)
                if method == "POST":
                    self.roles[key] |= names
                else:
                    self.roles[key] -= names
                return 204, None
            if method == "GET":
                return 200, {**self.role_rep(key), **self.role_meta.get(key, {})}
            if method == "DELETE":
                del self.roles[key]
            else:
                self.role_meta[key] = {
                    "description": body.get("description"),
                    "attributes": body.get("attributes") or {},
                }
            return 204, None
        raise AssertionError((method, path))

    def request(
        self, method: str, path: str, *, headers: dict[str, str], data: Any, body: Any
    ) -> Any:
        status, answer = self.answer(method, path, body)
        return self.module.ApiResponse(status, answer, {})


def reconcile(module: ModuleType, fake: RecordingKeycloak) -> None:
    module.reconcile_role_model(fake, "token")


def composite_writes(fake: RecordingKeycloak) -> list[tuple[str, str]]:
    return [(method, path) for method, path, _ in fake.writes if path.endswith("/composites")]


def test_the_import_of_an_existing_realm_keeps_what_exists() -> None:
    text = SHELL.read_text(encoding="utf-8")
    imports = re.findall(r"create partialImport -r eko \\\s*\n\s*-s ifResourceExists=(\w+)", text)
    assert imports == ["SKIP"], imports
    assert "OVERWRITE" not in re.sub(r"#.*", "", text)


def test_an_unchanged_realm_gets_no_role_or_scope_write_and_no_user_write(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    reconcile(module, fake)
    assert composite_writes(fake) == []
    assert [w for w in fake.writes if "client-scopes" in w[1]] == []
    assert [w for w in fake.writes if w[0] == "DELETE"] == []
    assert [w for w in fake.writes if "/users" in w[1]] == []


def test_the_application_client_is_written_from_the_export(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    fake.clients["c1"].update(fullScopeAllowed=True, redirectUris=["/elsewhere"])
    reconcile(module, fake)
    written = fake.clients["c1"]
    expected = next(c for c in export()["clients"] if c["clientId"] == "eko-backend")
    for key in module.APPLICATION_FIELDS:
        assert written[key] == expected[key], key
    assert written["protocolMappers"] == expected["protocolMappers"]
    assert written["id"] == "c1" and written["secret"] == SECRET and written["rootUrl"] == ORIGIN
    # Keycloak merges client attributes; a live attribute the export does not name is kept.
    assert written["attributes"]["client.secret.creation.time"] == "1"


def test_client_scopes_become_exactly_the_exports(monkeypatch: pytest.MonkeyPatch) -> None:
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    fake.scopes["default"].remove("roles")
    fake.scopes["default"].append("phone")
    fake.scopes["optional"].append("offline_access")
    reconcile(module, fake)
    expected = next(c for c in export()["clients"] if c["clientId"] == "eko-backend")
    assert sorted(fake.scopes["default"]) == sorted(expected["defaultClientScopes"])
    assert sorted(fake.scopes["optional"]) == sorted(expected["optionalClientScopes"])


def test_composites_become_exactly_the_exports(monkeypatch: pytest.MonkeyPatch) -> None:
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    wanted = dict(fake.roles)
    fake.roles["realm:account-administrator"] = (
        wanted["realm:account-administrator"] - {"realm-management:view-users"}
    ) | {"realm-management:view-events"}
    fake.roles["eko-backend:administrator"] = {"realm-management:manage-users"}
    fake.roles["realm:default-roles-eko"] = {"realm:offline_access", "account:manage-account"}
    reconcile(module, fake)
    for key in (
        "realm:account-administrator",
        "eko-backend:administrator",
        "realm:default-roles-eko",
    ):
        assert fake.roles[key] == wanted[key], key
    assert ("DELETE", "/admin/realms/eko/roles/account-administrator/composites") in (
        composite_writes(fake)
    )
    assert ("POST", "/admin/realms/eko/roles/account-administrator/composites") in (
        composite_writes(fake)
    )


def retiring_policy(tmp_path: Path, roles: list[dict[str, str]]) -> Path:
    document = json.loads(POLICY.read_text(encoding="utf-8"))
    document["retiredRoles"] = roles
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_a_retired_role_is_deleted(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    retired = [
        {"container": "eko-backend", "name": "synthetic-retired"},
        {"container": "realm", "name": "synthetic-retired-realm"},
    ]
    module = load(monkeypatch, retiring_policy(tmp_path, retired))
    fake = RecordingKeycloak(module)
    fake.roles["eko-backend:synthetic-retired"] = set()
    fake.roles["realm:synthetic-retired-realm"] = set()
    reconcile(module, fake)
    assert "eko-backend:synthetic-retired" not in fake.roles
    assert "realm:synthetic-retired-realm" not in fake.roles


def test_contrast_an_unknown_role_is_left_for_the_precondition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Not retired: the reconcile step deletes nothing (a role may carry real mappings); the
    precondition reports the unknown role and the public listener stays closed
    (`test_eko201_bootstrap_preconditions.py`, `unknown-application-role`)."""
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    fake.roles["eko-backend:synthetic-unknown"] = set()
    reconcile(module, fake)
    assert "eko-backend:synthetic-unknown" in fake.roles
    assert [w for w in fake.writes if w[0] == "DELETE"] == []


def test_a_retired_role_outside_the_exports_containers_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module = load(
        monkeypatch, retiring_policy(tmp_path, [{"container": "realm-management", "name": "x"}])
    )
    with pytest.raises(RuntimeError, match="container the export does not own"):
        reconcile(module, RecordingKeycloak(module))


def test_the_shipped_policy_retires_no_role_or_client() -> None:
    document = json.loads(POLICY.read_text(encoding="utf-8"))
    assert document["retiredRoles"] == []
    assert document["retiredClients"] == []


def test_the_application_client_carries_no_hand_state_after_the_write(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """State the export does not name is written too: the default-valued fields, empty URLs, a
    cleared flow override; Keycloak's own attributes are kept, any other one is not written
    (the live read refuses it, `application-unknown-attribute`)."""
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    fake.clients["c1"].update(
        enabled=False,
        consentRequired=True,
        clientAuthenticatorType="client-jwt",
        adminUrl="https://elsewhere.example.org",
        baseUrl="/elsewhere",
        authorizationServicesEnabled=True,
        authenticationFlowBindingOverrides={"browser": "synthetic-flow-id"},
        attributes={
            "client.secret.creation.time": "1",
            "realm_client": "false",
            "access.token.lifespan": "86400",
        },
    )
    reconcile(module, fake)
    written = fake.clients["c1"]
    assert written["enabled"] is True and written["consentRequired"] is False
    assert written["clientAuthenticatorType"] == "client-secret"
    assert written["authorizationServicesEnabled"] is False
    assert written["adminUrl"] == "" and written["baseUrl"] == ""
    assert written["authenticationFlowBindingOverrides"] == {"browser": ""}
    assert written["attributes"]["realm_client"] == "false"
    assert "access.token.lifespan" not in written["attributes"]


def test_the_deployment_secret_and_root_url_are_written(monkeypatch: pytest.MonkeyPatch) -> None:
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    fake.clients["c1"].update(secret="synthetic-stale-secret", rootUrl="https://stale.example.org")
    reconcile(module, fake)
    assert fake.clients["c1"]["secret"] == SECRET
    assert fake.clients["c1"]["rootUrl"] == ORIGIN


def test_a_scope_moving_between_the_kinds_converges_in_one_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    fake.scopes["default"].remove("roles")
    fake.scopes["optional"].append("roles")
    reconcile(module, fake)
    assert "roles" in fake.scopes["default"]
    assert "roles" not in fake.scopes["optional"]


def test_role_description_and_attributes_become_the_exports(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    for key in ("realm:offline_access", "eko-backend:rep"):
        fake.role_meta[key] = {"description": "synthetic", "attributes": {"k": ["v"]}}
    reconcile(module, fake)
    for key in ("realm:offline_access", "eko-backend:rep"):
        assert fake.role_meta[key] == {"description": None, "attributes": {}}, key


def test_a_retired_client_is_deleted(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    document = json.loads(POLICY.read_text(encoding="utf-8"))
    document["retiredClients"] = ["synthetic-retired-client"]
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    module = load(monkeypatch, path)
    fake = RecordingKeycloak(module)
    fake.clients["c9"] = {"id": "c9", "clientId": "synthetic-retired-client"}
    reconcile(module, fake)
    assert "c9" not in fake.clients


@pytest.mark.parametrize(
    ("clients", "roles"),
    [
        pytest.param(["eko-backend"], [], id="export-client"),
        pytest.param(["realm-management"], [], id="built-in-client"),
        pytest.param(["admin-permissions"], [], id="permissions-client"),
        pytest.param([], [{"container": "eko-backend", "name": "rep"}], id="export-client-role"),
        pytest.param(
            [], [{"container": "realm", "name": "account-administrator"}], id="export-realm-role"
        ),
        pytest.param(
            [], [{"container": "realm", "name": "default-roles-eko"}], id="built-in-realm-role"
        ),
        pytest.param([], [{"container": "realm", "name": "offline_access"}], id="offline-access"),
    ],
)
def test_retiring_what_the_export_or_keycloak_owns_is_refused(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    clients: list[str],
    roles: list[dict[str, str]],
) -> None:
    document = json.loads(POLICY.read_text(encoding="utf-8"))
    document["retiredClients"] = clients
    document["retiredRoles"] = roles
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    module = load(monkeypatch, path)
    fake = RecordingKeycloak(module)
    with pytest.raises(RuntimeError, match="the export's own or a built-in"):
        reconcile(module, fake)
    assert [w for w in fake.writes if w[0] == "DELETE"] == []


def test_a_direct_bare_administrator_mapping_on_the_bootstrap_account_is_removed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    fake.administrator_client_roles = [{"id": "r-admin", "name": "administrator"}]
    module.remove_direct_application_administrator(fake, "token", "u1", "c1")
    assert fake.administrator_client_roles == []


def test_contrast_no_direct_mapping_means_no_write(monkeypatch: pytest.MonkeyPatch) -> None:
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    module.remove_direct_application_administrator(fake, "token", "u1", "c1")
    assert fake.writes == []


def test_the_retired_map_role_permission_is_deleted(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the import keeping existing roles, Keycloak no longer drops the earlier model's
    permission with its role; the allow-list step deletes it."""
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    fake.authorization["eko112-map-administrator"] = {
        "id": "a-retired",
        "type": "scope",
        "body": {},
    }
    module.configure_mapping_allow_list(fake, "token")
    names = set(fake.authorization)
    assert "eko112-map-administrator" not in names
    expected = {
        item["name"]
        for item in json.loads(POLICY.read_text(encoding="utf-8"))["adminPermissionsClient"][
            "authorizationSettings"
        ]["policies"]
    }
    assert names == expected


def test_a_fresh_registration_access_token_is_issued_and_discarded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The registration access token survives the SKIP import; every run issues a new one,
    which invalidates the earlier (measured on Keycloak 26.8.1), and keeps nothing of it."""
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    reconcile(module, fake)
    issued = [
        w for w in fake.writes if w[1] == "/admin/realms/eko/clients/c1/registration-access-token"
    ]
    assert [w[0] for w in issued] == ["POST"]
    assert "registrationAccessToken" not in fake.clients["c1"]
    assert fake.clients["c1"]["protocol"] == "openid-connect"


USERS_PERMISSION = "eko112-manage-users"


def test_the_users_permission_is_created_with_exactly_its_shape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """#437: a realm without the Users permission (a fresh one, or one where it was deleted by
    hand) gets it: view, manage and map-roles on every user, granted by the role policy."""
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    module.configure_mapping_allow_list(fake, "token")
    created = fake.authorization[USERS_PERMISSION]
    assert created["type"] == "scope"
    assert created["body"] == {
        "name": USERS_PERMISSION,
        "resourceType": "Users",
        "scopes": ["view", "manage", "map-roles"],
        "resources": [],
        "policies": [fake.authorization["eko112-application-administrator"]["id"]],
        "decisionStrategy": "UNANIMOUS",
    }
    posts = [
        w for w in fake.writes if w[0] == "POST" and (w[2] or {}).get("name") == USERS_PERMISSION
    ]
    assert len(posts) == 1


def test_a_hand_widened_users_permission_is_reconciled_to_its_shape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An extra scope (impersonate), one user instead of all, or another policy are replaced:
    a PUT replaces the scope and resource sets (measured on Keycloak 26.8.1)."""
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    fake.authorization[USERS_PERMISSION] = {
        "id": "a-users",
        "type": "scope",
        "body": {
            "name": USERS_PERMISSION,
            "resourceType": "Users",
            "scopes": ["view", "manage", "map-roles", "impersonate"],
            "resources": ["u-synthetic"],
            "policies": ["synthetic"],
        },
    }
    module.configure_mapping_allow_list(fake, "token")
    puts = [w for w in fake.writes if w[0] == "PUT" and w[1].endswith("/permission/scope/a-users")]
    assert len(puts) == 1
    body = fake.authorization[USERS_PERMISSION]["body"]
    assert body["id"] == "a-users"
    assert body["scopes"] == ["view", "manage", "map-roles"]
    assert body["resources"] == []
    assert body["policies"] == [fake.authorization["eko112-application-administrator"]["id"]]
    assert body["resourceType"] == "Users"


def test_a_reconciled_hand_change_is_named_on_stderr_by_identifier(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A hand change the allow-list step undoes is reported, identifiers only and escaped,
    and the step still returns normally (the exit code is the run's, unchanged)."""
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    module.configure_mapping_allow_list(fake, "token")
    assert capsys.readouterr().err == ""
    entry = fake.authorization[USERS_PERMISSION]
    entry["body"] = {**entry["body"], "scopes": ["view", "manage", "map-roles", "impersonate"]}
    rep = fake.authorization["eko112-map-rep"]
    rep["body"] = {**rep["body"], "logic": "NEGATIVE"}
    fake.authorization["synthetic-foreign"] = {
        "id": "a-synthetic\nkeycloak-bootstrap: forged",
        "type": "scope",
        "body": {"resourceType": "Groups", "scopes": ["manage"], "resources": []},
    }
    module.configure_mapping_allow_list(fake, "token")
    err = capsys.readouterr().err
    assert err == (
        "keycloak-bootstrap: reconciled: map-role permission shape: a-eko112-map-rep; "
        f"users permission shape: {entry['id']}\n"
    ), err
    assert fake.authorization[USERS_PERMISSION]["body"]["scopes"] == ["view", "manage", "map-roles"]
    assert "synthetic-foreign" in fake.authorization


def test_contrast_an_unchanged_allow_list_writes_no_notice(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = load(monkeypatch)
    fake = RecordingKeycloak(module)
    module.configure_mapping_allow_list(fake, "token")
    module.configure_mapping_allow_list(fake, "token")
    assert capsys.readouterr().err == ""


def test_a_forged_label_is_escaped_in_the_reconciled_notice(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = load(monkeypatch)
    module.write_notice("reconciled", ["users permission shape: a\nkeycloak-bootstrap: x"])
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "a\\nkeycloak-bootstrap: x" in err, err
