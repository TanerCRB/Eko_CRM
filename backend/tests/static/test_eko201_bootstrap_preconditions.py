"""EKO-2-01 R-07: the bootstrap tells an application realm that lacks the export's browser flow
(a realm persisted before EKO-2-01; a partial import cannot add a flow) apart from settings
drift. Absent flow: its own message and exit 8. Drift: the existing message and exit 7. Both
keep the public listener closed. Runs the bootstrap's own functions against a fake Keycloak."""

import importlib.util
import json
import urllib.parse
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.support.repo import REPO_ROOT

BOOTSTRAP = REPO_ROOT / "scripts" / "keycloak-bootstrap.py"
EXPORT = REPO_ROOT / "identity" / "eko-realm.json"
POLICY = REPO_ROOT / "identity" / "eko-role-mapping-policy.json"
ORIGIN = "https://app.example.test:8443"


def bootstrap(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    spec = importlib.util.spec_from_file_location("eko_keycloak_bootstrap_pre", BOOTSTRAP)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "EXPORT_FILE", EXPORT)
    monkeypatch.setattr(module, "POLICY_FILE", POLICY)
    monkeypatch.setenv("APP_ORIGIN", ORIGIN)
    return module


def export_document() -> dict[str, Any]:
    document: dict[str, Any] = json.loads(EXPORT.read_text(encoding="utf-8"))
    return document


class FakeKeycloak:
    """Answers the admin GETs the precondition reads, from an in-memory realm. Its role model
    (EKO-2-06) is the export's: the application client's effective role scope is its own three
    roles, which carry nothing; the realm role carries the export's composites; no other role
    and no group escalates; the bootstrap administrator holds the realm role; the console client
    has the export's settings. A path it does not hold answers 404, as Keycloak does."""

    def __init__(self, module: ModuleType, realm: dict[str, Any], flows: list[str]) -> None:
        self.module = module
        self.realm = realm
        self.flows = flows
        export = export_document()
        exported = {item["clientId"]: item for item in export["clients"]}
        # EKO-2-07: the application client as the reconcile step leaves it, the export's
        # representation with the live identifier and the deployment's root URL. Keycloak
        # stores no attribute with an empty value, so the export's empty
        # `post.logout.redirect.uris` reads back absent (measured on Keycloak 26.8.1).
        application = {
            key: value for key, value in exported["eko-backend"].items() if key != "secret"
        }
        attributes = {key: value for key, value in application["attributes"].items() if value}
        assert attributes != application["attributes"], "the export has an empty attribute"
        self.client = {
            **application,
            "id": "c1",
            "rootUrl": ORIGIN,
            "attributes": {**attributes, "realm_client": "false"},
            "protocol": "openid-connect",
            "enabled": True,
            "consentRequired": False,
            "clientAuthenticatorType": "client-secret",
            "authenticationFlowBindingOverrides": {},
        }
        policy = json.loads(POLICY.read_text(encoding="utf-8"))
        # EKO-2-07 (#437): the allow-list as the reconcile step leaves it, in the shapes Keycloak
        # 26.8.1 reads back (measured): the role policy names the administrator realm role by
        # live identifier; a map-role permission's one resource is its role's identifier; the
        # Users permission's one resource is `Users` (every user).
        specs = policy["adminPermissionsClient"]["authorizationSettings"]["policies"]
        role_policy = next(item for item in specs if item["type"] == "role")
        mappable = {item["name"]: item for item in policy["mappableRoles"]}
        self.authorization: list[dict[str, Any]] = []
        for item in specs:
            entry: dict[str, Any] = {
                "id": f"p-{item['name']}",
                "name": item["name"],
                "type": item["type"],
                "logic": "POSITIVE",
                "decisionStrategy": "UNANIMOUS",
            }
            if item["type"] == "role":
                entry["config"] = {
                    "roles": json.dumps([{"id": "rid-account-administrator", "required": False}])
                }
            else:
                role_name = item["name"].removeprefix("eko112-map-")
                if item["resourceType"] == "Users":
                    resources = ["Users"]
                elif mappable[role_name]["container"] == "realm":
                    resources = [f"rid-{role_name}"]
                else:
                    resources = [f"rid-c1-{role_name}"]
                entry.update(
                    resourceType=item["resourceType"],
                    scopes=[scope["name"] for scope in item["scopesData"]],
                    resources=resources,
                    policies=[role_policy["name"]],
                )
            self.authorization.append(entry)
        self.role_meta: dict[str, dict[str, Any]] = {}
        # D3: built-in client roles and their composites (`owner:name`), as Keycloak leaves them.
        self.built_in: dict[str, set[str]] = {
            named: set(values) for named, values in module.BUILT_IN_ROLE_COMPOSITES.items()
        }
        # D2: direct holders (account or group identifiers) per role, `owner:name`.
        self.user_holders: dict[str, list[str]] = {}
        self.group_holders: dict[str, list[str]] = {}
        self.client_scopes: dict[str, list[str]] = {
            "default": list(application["defaultClientScopes"]),
            "optional": list(application["optionalClientScopes"]),
        }
        self.clients: dict[str, dict[str, Any]] = {
            "eko-backend": self.client,
            "realm-management": {"id": "c2", "clientId": "realm-management"},
            "security-admin-console": {**exported["security-admin-console"], "id": "c3"},
            "account": {"id": "c4", "clientId": "account"},
            "account-console": {"id": "c5", "clientId": "account-console"},
            "admin-cli": {"id": "c6", "clientId": "admin-cli"},
            "broker": {"id": "c7", "clientId": "broker"},
            "admin-permissions": {"id": "c8", "clientId": "admin-permissions"},
        }
        # Effective scope of eko-backend per role container ("eko" is the realm).
        self.granted: dict[str, list[str]] = {
            "eko": [],
            **{item["id"]: [] for item in self.clients.values()},
            "c1": ["rep", "manager", "administrator"],
        }
        self.application_roles: dict[str, dict[str, Any]] = {
            name: {"name": name, "composite": False} for name in ("rep", "manager", "administrator")
        }
        self.application_composites: dict[str, set[str]] = {}
        # The bare client role keeps its own name for the drift cases written against it.
        self.bare_administrator = self.application_roles["administrator"]
        administrator = next(
            item for item in export["roles"]["realm"] if item["name"] == "account-administrator"
        )
        ids = {item["clientId"]: item["id"] for item in self.clients.values()}
        self.realm_role_composites: dict[str, list[dict[str, Any]]] = {
            "account-administrator": [
                {"name": name, "clientRole": True, "containerId": ids[owner]}
                for owner, names in administrator["composites"]["client"].items()
                for name in names
            ],
            "default-roles-eko": [
                {"name": "offline_access", "clientRole": False},
                {"name": "uma_authorization", "clientRole": False},
            ],
            "offline_access": [],
            "uma_authorization": [],
        }
        self.groups: list[dict[str, Any]] = []
        self.group_children: dict[str, list[dict[str, Any]]] = {}
        self.group_mappings: dict[str, dict[str, Any]] = {}
        self.administrator_mappings: dict[str, Any] = {
            "realmMappings": [{"name": "default-roles-eko"}, {"name": "account-administrator"}],
            "clientMappings": {},
        }
        self.executions = [
            {"providerId": "auth-username-password-form", "requirement": "REQUIRED"},
            {"providerId": "auth-otp-form", "requirement": "REQUIRED"},
        ]

    def rep(self, named: str) -> dict[str, Any]:
        owner, name = named.split(":", 1)
        if owner == "realm":
            return {"name": name, "clientRole": False}
        return {"name": name, "clientRole": True, "containerId": self.clients[owner]["id"]}

    def role_answer(self, path: str) -> Any:
        """Role sub-resources: client role lists, composites, direct users and groups."""
        realm = "/admin/realms/eko"
        owners = {item["id"]: name for name, item in self.clients.items()}
        rest = path.removeprefix(f"{realm}/")
        query = ""
        if "?" in rest:
            rest, query = rest.split("?", 1)
        parts = [urllib.parse.unquote(part) for part in rest.split("/")]
        if parts[0] == "clients" and len(parts) >= 3 and parts[2] == "roles":
            owner = owners.get(parts[1])
            if owner is None:
                return None
            if len(parts) == 3:
                if owner == "eko-backend":
                    return list(self.application_roles.values())
                return [
                    {"name": key.split(":", 1)[1]}
                    for key in self.built_in
                    if key.startswith(f"{owner}:")
                ]
            named = f"{owner}:{parts[3]}"
        elif parts[0] == "roles" and len(parts) >= 2:
            named = f"realm:{parts[1]}"
        else:
            return NotImplemented
        tail = parts[4:] if parts[0] == "clients" else parts[2:]
        if tail == ["users"] or tail == ["groups"]:
            assert "first=" in query and "max=" in query, path
            first = int(query.split("first=", 1)[1].split("&", 1)[0])
            holders = (self.user_holders if tail == ["users"] else self.group_holders).get(
                named, []
            )
            return [{"id": item} for item in holders[first : first + 100]]
        if tail == ["composites"] and named in self.built_in:
            return [self.rep(item) for item in sorted(self.built_in[named])]
        if tail == ["composites"] and named.startswith("eko-backend:"):
            role = self.application_roles.get(named.split(":", 1)[1])
            if role is None:
                return None
            return [
                self.rep(item) for item in sorted(self.application_composites.get(named, set()))
            ]
        return NotImplemented

    def answer(self, path: str) -> Any:
        realm = "/admin/realms/eko"
        by_id = {item["id"]: item for item in self.clients.values()}
        sub = self.role_answer(path)
        if sub is not NotImplemented:
            return sub
        evaluate = f"{realm}/clients/c1/evaluate-scopes/scope-mappings/"
        if path == realm:
            return self.realm
        if path == f"{realm}/authentication/flows":
            return [{"alias": alias} for alias in self.flows]
        if path.startswith(f"{realm}/authentication/flows/"):
            return self.executions
        if path.startswith(f"{realm}/clients?clientId="):
            name = path.split("=", 1)[1]
            return [self.clients[name]] if name in self.clients else []
        if path == f"{realm}/clients":
            return list(self.clients.values())
        if path.startswith(evaluate) and path.endswith("/granted"):
            container = path[len(evaluate) : -len("/granted")]
            return [{"name": name} for name in self.granted[container]]
        if path == f"{realm}/clients/c1/roles":
            return list(self.application_roles.values())
        for kind, scopes in self.client_scopes.items():
            if path == f"{realm}/clients/c1/{kind}-client-scopes":
                return [{"id": f"s-{name}", "name": name} for name in scopes]
        authorization = f"{realm}/clients/c8/authz/resource-server"
        if path == f"{authorization}/policy":
            return [
                {key: value for key, value in item.items() if key not in ("scopes", "resources")}
                for item in self.authorization
            ]
        if path == f"{authorization}/permission":
            return [
                {key: item[key] for key in ("id", "name", "type", "logic", "decisionStrategy")}
                | {"resourceType": item.get("resourceType")}
                for item in self.authorization
                if item.get("type") == "scope"
            ]
        if path.startswith(f"{authorization}/policy/"):
            permission_id, sub = path.removeprefix(f"{authorization}/policy/").split("/", 1)
            item = next(entry for entry in self.authorization if entry.get("id") == permission_id)
            if sub == "scopes":
                return [{"name": name} for name in item["scopes"]]
            if sub == "resources":
                return [{"name": name} for name in item["resources"]]
            if sub == "associatedPolicies":
                return [{"name": name, "type": "role"} for name in item["policies"]]
        if path.startswith(f"{realm}/clients/c1/roles/"):
            name = path.rsplit("/", 1)[1]
            role = self.application_roles.get(name)
            if role is None:
                return None
            return {"id": f"rid-c1-{name}", **role, **self.role_meta.get(f"c1:{name}", {})}
        if path.startswith(f"{realm}/clients/"):
            return by_id.get(path.rsplit("/", 1)[1])
        if path == f"{realm}/roles":
            return [
                {"name": name, "composite": bool(composites)}
                for name, composites in self.realm_role_composites.items()
            ]
        if path.startswith(f"{realm}/roles/") and path.endswith("/composites"):
            return self.realm_role_composites.get(path.split("/")[-2])
        if path.startswith(f"{realm}/roles/"):
            name = path.rsplit("/", 1)[1]
            if name not in self.realm_role_composites:
                return None
            return {"id": f"rid-{name}", "name": name, **self.role_meta.get(f"realm:{name}", {})}
        listing, _, query = path.partition("?")
        if listing == f"{realm}/groups" or (
            listing.startswith(f"{realm}/groups/") and listing.endswith("/children")
        ):
            # Paged like Keycloak: `first`/`max` required (children default to a page of 10).
            assert "first=" in query and "max=" in query, path
            first = int(query.split("first=", 1)[1].split("&", 1)[0])
            size = int(query.split("max=", 1)[1].split("&", 1)[0])
            items = (
                self.groups
                if listing == f"{realm}/groups"
                else self.group_children.get(listing.split("/")[-2], [])
            )
            return items[first : first + size]
        if path.startswith(f"{realm}/groups/") and path.endswith("/role-mappings"):
            return self.group_mappings.get(
                path.split("/")[-2], {"realmMappings": [], "clientMappings": {}}
            )
        if path.startswith(f"{realm}/users?"):
            return [{"id": "u1", "username": self.module.ACCOUNTS["administrator"]}]
        if path == f"{realm}/users/u1/role-mappings":
            return self.administrator_mappings
        raise AssertionError(path)

    def request(
        self, method: str, path: str, *, headers: dict[str, str], data: Any, body: Any
    ) -> Any:
        assert method == "GET", path
        answer = self.answer(path)
        if answer is None:
            return self.module.ApiResponse(404, {"error": "not found"}, {})
        return self.module.ApiResponse(200, answer, {})


def live_realm(module: ModuleType) -> dict[str, Any]:
    settings: dict[str, Any] = module.export_settings()
    return dict(settings)


def emitted(capsys: pytest.CaptureFixture[str]) -> list[str]:
    return [json.loads(line)["event"] for line in capsys.readouterr().out.splitlines() if line]


def test_a_realm_without_the_export_flow_exits_8_with_its_own_message(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = bootstrap(monkeypatch)
    fake = FakeKeycloak(module, live_realm(module), ["browser", "direct grant"])
    with pytest.raises(SystemExit) as stopped:
        module.require_browser_flow(fake, "token", module.export_settings())
    assert stopped.value.code == 8
    assert emitted(capsys) == ["application browser flow absent"]


def test_contrast_the_same_realm_with_the_flow_passes_the_flow_check(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = bootstrap(monkeypatch)
    fake = FakeKeycloak(module, live_realm(module), ["browser", "eko browser", "eko browser forms"])
    module.require_browser_flow(fake, "token", module.export_settings())
    assert emitted(capsys) == []


def test_settings_drift_keeps_exit_7_and_the_drift_message(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = bootstrap(monkeypatch)
    realm = live_realm(module)
    realm["failureFactor"] = 30
    fake = FakeKeycloak(module, realm, ["eko browser"])
    with pytest.raises(SystemExit) as stopped:
        module.verify_application_settings(fake, "token", module.export_settings())
    assert stopped.value.code == 7
    assert emitted(capsys) == ["application security settings not applied"]


def test_contrast_no_drift_is_verified(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = bootstrap(monkeypatch)
    fake = FakeKeycloak(module, live_realm(module), ["eko browser"])
    module.verify_application_settings(fake, "token", module.export_settings())
    assert emitted(capsys) == ["application security settings verified"]


def add_group(fake: FakeKeycloak, mappings: dict[str, Any]) -> None:
    fake.groups.append({"id": "g1", "name": "synthetic"})
    fake.group_mappings["g1"] = mappings


ESCALATING = {
    "realmMappings": [],
    "clientMappings": {"realm-management": {"id": "c2", "mappings": [{"name": "view-users"}]}},
}


def add_late_child_group(fake: FakeKeycloak) -> None:
    """13 subgroups (Keycloak pages children by 10 by default); only the last escalates."""
    fake.groups.append({"id": "gp", "name": "parent"})
    fake.group_children["gp"] = [{"id": f"gc{n:02d}", "name": f"c{n:02d}"} for n in range(13)]
    fake.group_mappings["gc12"] = ESCALATING


def add_late_top_group(fake: FakeKeycloak) -> None:
    fake.groups.extend({"id": f"gt{n:03d}", "name": f"t{n:03d}"} for n in range(101))
    fake.group_mappings["gt100"] = ESCALATING


def add_nested_group(fake: FakeKeycloak) -> None:
    fake.groups.append({"id": "ga", "name": "a"})
    fake.group_children["ga"] = [{"id": "gb", "name": "b"}]
    fake.group_children["gb"] = [{"id": "gd", "name": "d"}]
    fake.group_mappings["gd"] = ESCALATING


def add_unknown_client(fake: FakeKeycloak) -> None:
    fake.clients["synthetic-unknown"] = {"id": "c9", "clientId": "synthetic-unknown"}
    fake.granted["c9"] = []


def console_setting(key: str, value: Any) -> Any:
    return lambda fake: fake.clients["security-admin-console"].update({key: value})


@pytest.mark.parametrize(
    "drift",
    [
        pytest.param(lambda fake: fake.client.update(fullScopeAllowed=True), id="full-scope"),
        pytest.param(lambda fake: fake.client.pop("fullScopeAllowed"), id="full-scope-default"),
        pytest.param(
            lambda fake: fake.bare_administrator.update(composite=True), id="client-composite"
        ),
        pytest.param(
            lambda fake: fake.application_roles["rep"].update(composite=True), id="rep-composite"
        ),
        pytest.param(
            lambda fake: fake.application_roles["manager"].update(composite=True),
            id="manager-composite",
        ),
        pytest.param(
            lambda fake: fake.granted["c2"].append("view-users"),
            id="effective-scope-console-role",
        ),
        pytest.param(
            lambda fake: fake.granted["eko"].append("account-administrator"),
            id="effective-scope-realm-role",
        ),
        pytest.param(
            lambda fake: fake.granted["c4"].append("manage-account"),
            id="effective-scope-other-client",
        ),
        pytest.param(
            lambda fake: fake.realm_role_composites["account-administrator"].remove(
                {"name": "administrator", "clientRole": True, "containerId": "c1"}
            ),
            id="realm-role-without-application-role",
        ),
        pytest.param(
            lambda fake: fake.realm_role_composites["account-administrator"].append(
                {"name": "view-events", "clientRole": True, "containerId": "c2"}
            ),
            id="realm-role-extra-console-role",
        ),
        pytest.param(
            lambda fake: fake.realm_role_composites["account-administrator"].append(
                {"name": "manage-account", "clientRole": True, "containerId": "c4"}
            ),
            id="realm-role-third-client-composite",
        ),
        pytest.param(
            lambda fake: fake.realm_role_composites["account-administrator"].append(
                {"name": "offline_access", "clientRole": False}
            ),
            id="realm-role-realm-composite",
        ),
        pytest.param(
            lambda fake: fake.realm_role_composites["default-roles-eko"].append(
                {"name": "account-administrator", "clientRole": False}
            ),
            id="default-role-grants-administrator",
        ),
        pytest.param(
            lambda fake: fake.realm_role_composites["default-roles-eko"].append(
                {"name": "view-users", "clientRole": True, "containerId": "c2"}
            ),
            id="default-role-grants-console-role",
        ),
        pytest.param(
            lambda fake: add_group(
                fake, {"realmMappings": [{"name": "account-administrator"}], "clientMappings": {}}
            ),
            id="group-grants-administrator",
        ),
        pytest.param(
            lambda fake: add_group(
                fake,
                {
                    "realmMappings": [],
                    "clientMappings": {
                        "realm-management": {"id": "c2", "mappings": [{"name": "manage-users"}]}
                    },
                },
            ),
            id="group-grants-console-role",
        ),
        pytest.param(
            lambda fake: fake.realm_role_composites.pop("account-administrator"),
            id="realm-role-missing",
        ),
        pytest.param(lambda fake: fake.clients.pop("realm-management"), id="client-missing"),
        pytest.param(
            lambda fake: fake.administrator_mappings.update(
                realmMappings=[{"name": "default-roles-eko"}]
            ),
            id="administrator-without-realm-role",
        ),
        pytest.param(
            lambda fake: fake.administrator_mappings.update(
                clientMappings={"eko-backend": {"mappings": [{"name": "administrator"}]}}
            ),
            id="administrator-direct-client-role",
        ),
        pytest.param(console_setting("redirectUris", []), id="console-redirect"),
        pytest.param(console_setting("publicClient", False), id="console-confidential"),
        pytest.param(console_setting("standardFlowEnabled", False), id="console-no-code-flow"),
        pytest.param(console_setting("implicitFlowEnabled", True), id="console-implicit"),
        pytest.param(console_setting("directAccessGrantsEnabled", True), id="console-direct-grant"),
        pytest.param(console_setting("serviceAccountsEnabled", True), id="console-service-account"),
        pytest.param(
            lambda fake: fake.clients["security-admin-console"]["attributes"].pop(
                "pkce.code.challenge.method"
            ),
            id="console-without-pkce",
        ),
        # EKO-2-07 (#436): the import keeps what exists, so the precondition reads the export's
        # ownership back: no unknown role or client, the application client field by field,
        # its mappers and client scopes, and every exported role's composites.
        pytest.param(
            lambda fake: fake.realm_role_composites.update({"synthetic-unknown": []}),
            id="unknown-realm-role",
        ),
        pytest.param(
            lambda fake: fake.application_roles.update(
                {"synthetic-unknown": {"name": "synthetic-unknown", "composite": False}}
            ),
            id="unknown-application-role",
        ),
        pytest.param(
            add_unknown_client,
            id="unknown-client",
        ),
        pytest.param(
            lambda fake: fake.client.update(directAccessGrantsEnabled=True),
            id="application-direct-grant",
        ),
        pytest.param(
            lambda fake: fake.client.update(webOrigins=["*"]), id="application-web-origins"
        ),
        pytest.param(
            lambda fake: fake.client["attributes"].update({"pkce.code.challenge.method": "plain"}),
            id="application-pkce",
        ),
        pytest.param(
            lambda fake: fake.client["protocolMappers"].append(
                {
                    "name": "synthetic",
                    "protocol": "openid-connect",
                    "protocolMapper": "oidc-hardcoded-claim-mapper",
                    "config": {"claim.name": "synthetic"},
                }
            ),
            id="application-extra-mapper",
        ),
        pytest.param(
            lambda fake: fake.client["protocolMappers"][0]["config"].update(
                {"included.client.audience": "account"}
            ),
            id="application-mapper-config",
        ),
        pytest.param(
            lambda fake: fake.client_scopes["default"].append("phone"),
            id="application-extra-default-scope",
        ),
        pytest.param(
            lambda fake: fake.client_scopes["default"].remove("roles"),
            id="application-missing-default-scope",
        ),
        pytest.param(
            lambda fake: fake.client_scopes["optional"].append("offline_access"),
            id="application-extra-optional-scope",
        ),
        pytest.param(
            lambda fake: fake.realm_role_composites["default-roles-eko"].pop(),
            id="default-role-missing-composite",
        ),
        pytest.param(
            lambda fake: fake.realm_role_composites["offline_access"].append(
                {"name": "uma_authorization", "clientRole": False}
            ),
            id="realm-role-extra-composite",
        ),
        # Review round: hand state on the application client the export does not name, extra
        # allow-list entries, a group with an application role, role description/attributes.
        pytest.param(
            lambda fake: fake.client.update(
                authenticationFlowBindingOverrides={"browser": "synthetic-flow-id"}
            ),
            id="application-flow-override",
        ),
        pytest.param(
            lambda fake: fake.client["attributes"].update({"access.token.lifespan": "86400"}),
            id="application-unknown-attribute",
        ),
        pytest.param(lambda fake: fake.client.update(enabled=False), id="application-disabled"),
        pytest.param(
            lambda fake: fake.client.update(consentRequired=True), id="application-consent"
        ),
        pytest.param(
            lambda fake: fake.client.update(clientAuthenticatorType="client-jwt"),
            id="application-authenticator",
        ),
        pytest.param(
            lambda fake: fake.client.update(adminUrl="https://elsewhere.example.org"),
            id="application-admin-url",
        ),
        pytest.param(
            lambda fake: fake.client.update(baseUrl="/elsewhere"), id="application-base-url"
        ),
        pytest.param(
            lambda fake: fake.client.update(authorizationServicesEnabled=True),
            id="application-authorization-services",
        ),
        pytest.param(
            lambda fake: fake.authorization.append({"name": "synthetic-hand-added-permission"}),
            id="allow-list-extra-entry",
        ),
        pytest.param(lambda fake: fake.authorization.pop(), id="allow-list-missing-entry"),
        pytest.param(
            lambda fake: add_group(
                fake,
                {
                    "realmMappings": [],
                    "clientMappings": {
                        "eko-backend": {"id": "c1", "mappings": [{"name": "administrator"}]}
                    },
                },
            ),
            id="group-grants-application-administrator",
        ),
        pytest.param(
            lambda fake: add_group(
                fake,
                {
                    "realmMappings": [],
                    "clientMappings": {"eko-backend": {"id": "c1", "mappings": [{"name": "rep"}]}},
                },
            ),
            id="group-grants-application-role",
        ),
        pytest.param(
            lambda fake: fake.role_meta.update({"realm:offline_access": {"description": "x"}}),
            id="realm-role-description",
        ),
        pytest.param(
            lambda fake: fake.role_meta.update({"c1:rep": {"attributes": {"k": ["v"]}}}),
            id="application-role-attributes",
        ),
        # D2: stray direct holders, named by identifier; the bootstrap account's client roles.
        pytest.param(
            lambda fake: fake.user_holders.update({"realm-management:manage-users": ["u-stray"]}),
            id="user-holds-console-role-directly",
        ),
        pytest.param(
            lambda fake: fake.group_holders.update({"realm-management:view-realm": ["g-stray"]}),
            id="group-holds-console-role",
        ),
        pytest.param(
            lambda fake: fake.user_holders.update({"eko-backend:administrator": ["u-stray"]}),
            id="user-holds-bare-administrator-directly",
        ),
        pytest.param(
            lambda fake: fake.group_holders.update({"eko-backend:administrator": ["g-stray"]}),
            id="group-holds-bare-administrator",
        ),
        pytest.param(
            lambda fake: fake.administrator_mappings.update(
                clientMappings={"account": {"mappings": [{"name": "manage-account"}]}}
            ),
            id="administrator-account-other-client-role",
        ),
        # D3: built-in composites and the closures of the administrator and default roles.
        pytest.param(
            lambda fake: fake.built_in["realm-management:query-users"].add(
                "realm-management:realm-admin"
            ),
            id="built-in-role-extra-composite",
        ),
        pytest.param(
            lambda fake: fake.built_in["realm-management:view-users"].discard(
                "realm-management:query-users"
            ),
            id="built-in-role-missing-composite",
        ),
        pytest.param(
            lambda fake: fake.built_in["account:manage-account"].add("account:view-profile"),
            id="account-role-extra-composite",
        ),
        pytest.param(
            lambda fake: fake.built_in.update({"account:synthetic": set()}),
            id="built-in-client-extra-role",
        ),
        pytest.param(
            # Only the closure comparison sees this: the application role's `composite` flag
            # stays false, so the direct application-role check passes.
            lambda fake: fake.application_composites.update(
                {"eko-backend:administrator": {"realm-management:view-events"}}
            ),
            id="administrator-closure-through-application-role",
        ),
        # Second security round: roles on every other client, the protocol, deep and wide groups.
        pytest.param(
            lambda fake: fake.built_in.update(
                {"account-console:synthetic": {"realm-management:realm-admin"}}
            ),
            id="account-console-role-with-console-composite",
        ),
        pytest.param(
            lambda fake: fake.built_in.update({"admin-permissions:synthetic": set()}),
            id="permissions-client-role",
        ),
        pytest.param(
            lambda fake: fake.built_in.update({"security-admin-console:synthetic": set()}),
            id="console-client-role",
        ),
        pytest.param(lambda fake: fake.client.update(protocol="saml"), id="application-protocol"),
        pytest.param(add_late_child_group, id="group-escalating-past-the-first-children-page"),
        pytest.param(add_late_top_group, id="group-escalating-past-the-first-groups-page"),
        pytest.param(add_nested_group, id="group-escalating-three-levels-down"),
    ],
)
def test_eko206_role_model_drift_keeps_exit_7(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], drift: Any
) -> None:
    """EKO-2-06 (#187): any difference from the export's role model keeps the public listener
    closed with the settings-drift exit; the unchanged fake is
    `test_contrast_no_drift_is_verified`."""
    module = bootstrap(monkeypatch)
    fake = FakeKeycloak(module, live_realm(module), ["eko browser"])
    drift(fake)
    with pytest.raises(SystemExit) as stopped:
        module.verify_application_settings(fake, "token", module.export_settings())
    assert stopped.value.code == 7
    assert emitted(capsys) == ["application security settings not applied"]


def entry(fake: FakeKeycloak, name: str) -> dict[str, Any]:
    return next(item for item in fake.authorization if item["name"] == name)


def add_foreign_permission(fake: FakeKeycloak, resource_type: str) -> None:
    fake.authorization.append(
        {
            "id": "p-synthetic-foreign",
            "name": "synthetic-foreign",
            "type": "scope",
            "logic": "POSITIVE",
            "decisionStrategy": "UNANIMOUS",
            "resourceType": resource_type,
            "scopes": ["manage"],
            "resources": [resource_type],
            "policies": ["eko112-application-administrator"],
        }
    )


@pytest.mark.parametrize(
    ("drift", "label"),
    [
        pytest.param(
            lambda fake: fake.realm_role_composites["account-administrator"].append(
                {"name": "manage-users", "clientRole": True, "containerId": "c2"}
            ),
            "administrator realm role reaches manage-users",
            id="administrator-holds-manage-users",
        ),
        pytest.param(
            # Only the closure sees it: the realm role's own composites stay the export's.
            lambda fake: fake.built_in["realm-management:view-users"].add(
                "realm-management:manage-users"
            ),
            "administrator realm role reaches manage-users",
            id="administrator-reaches-manage-users-through-a-console-role",
        ),
        pytest.param(
            lambda fake: entry(fake, "eko112-manage-users")["scopes"].append("impersonate"),
            "users permission shape: p-eko112-manage-users",
            id="users-permission-extra-scope",
        ),
        pytest.param(
            lambda fake: entry(fake, "eko112-manage-users")["scopes"].remove("map-roles"),
            "users permission shape: p-eko112-manage-users",
            id="users-permission-missing-scope",
        ),
        pytest.param(
            lambda fake: entry(fake, "eko112-manage-users").update(resources=["u-synthetic"]),
            "users permission shape: p-eko112-manage-users",
            id="users-permission-one-user",
        ),
        pytest.param(
            lambda fake: entry(fake, "eko112-manage-users").update(policies=["synthetic"]),
            "users permission shape: p-eko112-manage-users",
            id="users-permission-other-policy",
        ),
        pytest.param(
            lambda fake: entry(fake, "eko112-manage-users").update(resourceType="Groups"),
            "users permission shape: p-eko112-manage-users",
            id="users-permission-on-groups",
        ),
        pytest.param(
            lambda fake: entry(fake, "eko112-manage-users").update(decisionStrategy="AFFIRMATIVE"),
            "users permission shape: p-eko112-manage-users",
            id="users-permission-affirmative",
        ),
        pytest.param(
            lambda fake: entry(fake, "eko112-map-rep").update(resources=["rid-c1-administrator"]),
            "map-role permission shape: p-eko112-map-rep",
            id="map-role-permission-other-role",
        ),
        pytest.param(
            lambda fake: entry(fake, "eko112-map-rep")["scopes"].append("map-role-composite"),
            "map-role permission shape: p-eko112-map-rep",
            id="map-role-permission-extra-scope",
        ),
        pytest.param(
            lambda fake: add_foreign_permission(fake, "Users"),
            "foreign permission: p-synthetic-foreign",
            id="foreign-users-permission",
        ),
        pytest.param(
            lambda fake: add_foreign_permission(fake, "Groups"),
            "foreign permission: p-synthetic-foreign",
            id="foreign-groups-permission",
        ),
        pytest.param(
            lambda fake: add_foreign_permission(fake, "Clients"),
            "foreign permission: p-synthetic-foreign",
            id="foreign-clients-permission",
        ),
        pytest.param(
            lambda fake: entry(fake, "eko112-application-administrator")["config"].update(
                roles=json.dumps([{"id": "rid-default-roles-eko", "required": False}])
            ),
            "allow-list role policy",
            id="role-policy-other-role",
        ),
        # Code review M1: each sub-check of the shape comparison has its own case.
        pytest.param(
            lambda fake: entry(fake, "eko112-manage-users").update(logic="NEGATIVE"),
            "users permission shape: p-eko112-manage-users",
            id="users-permission-negative",
        ),
        pytest.param(
            lambda fake: entry(fake, "eko112-application-administrator").update(logic="NEGATIVE"),
            "allow-list role policy",
            id="role-policy-negative",
        ),
        pytest.param(
            lambda fake: fake.authorization.remove(entry(fake, "eko112-application-administrator")),
            "allow-list role policy",
            id="role-policy-absent",
        ),
        pytest.param(
            lambda fake: entry(fake, "eko112-application-administrator").update(type="user"),
            "allow-list role policy",
            id="role-policy-wrong-type",
        ),
        pytest.param(
            lambda fake: entry(fake, "eko112-map-rep").update(policies=["synthetic-other"]),
            "map-role permission shape: p-eko112-map-rep",
            id="map-role-permission-other-policy",
        ),
    ],
)
def test_eko207_user_management_drift_is_named(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    drift: Any,
    label: str,
) -> None:
    """EKO-2-07 (#437): each user-management check has its own label, so removing any one check
    fails its case even while another check would still end the run in exit 7."""
    module = bootstrap(monkeypatch)
    fake = FakeKeycloak(module, live_realm(module), ["eko browser"])
    assert module.role_model_drift(fake, "token", fake.client) == []
    drift(fake)
    assert label in module.role_model_drift(fake, "token", fake.client)
    with pytest.raises(SystemExit) as stopped:
        module.verify_application_settings(fake, "token", module.export_settings())
    assert stopped.value.code == 7


def test_the_drift_notice_names_holders_by_identifier_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """D2: the operator learns which account or group holds a role it must not, by identifier;
    the notice goes to stderr, carries no username or address, and nothing is written."""
    module = bootstrap(monkeypatch)
    fake = FakeKeycloak(module, live_realm(module), ["eko browser"])
    fake.user_holders["realm-management:manage-users"] = ["u-stray"]
    fake.group_holders["eko-backend:administrator"] = ["g-stray"]
    with pytest.raises(SystemExit) as stopped:
        module.verify_application_settings(fake, "token", module.export_settings())
    assert stopped.value.code == 7
    captured = capsys.readouterr()
    assert "stray holder of realm-management:manage-users: user u-stray" in captured.err
    assert "stray holder of eko-backend:administrator: group g-stray" in captured.err
    assert "@" not in captured.err and module.ACCOUNTS["administrator"] not in captured.err


def test_holders_are_read_across_every_page(monkeypatch: pytest.MonkeyPatch) -> None:
    module = bootstrap(monkeypatch)
    fake = FakeKeycloak(module, live_realm(module), ["eko browser"])
    held = [f"u{n}" for n in range(module.HOLDER_PAGE)] + ["u-late"]
    fake.user_holders["realm-management:realm-admin"] = held
    fake.group_holders["realm-management:realm-admin"] = held
    path = module.role_path("client", "realm-admin", "c2")
    assert module.direct_holders(fake, "token", path) == held
    assert module.group_holders(fake, "token", path) == held


def test_a_control_character_in_a_name_cannot_forge_a_notice_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = bootstrap(monkeypatch)
    fake = FakeKeycloak(module, live_realm(module), ["eko browser"])
    forged = "synthetic\nkeycloak-bootstrap: application security settings verified"
    fake.built_in[f"realm-management:{forged}"] = set()
    fake.user_holders[f"realm-management:{forged}"] = ["u-stray"]
    with pytest.raises(SystemExit) as stopped:
        module.verify_application_settings(fake, "token", module.export_settings())
    assert stopped.value.code == 7
    notice = capsys.readouterr().err
    assert notice.count("\n") == 1 and notice.endswith("\n"), notice
    assert "synthetic\\nkeycloak-bootstrap" in notice


class Unreachable(FakeKeycloak):
    def request(
        self, method: str, path: str, *, headers: dict[str, str], data: Any, body: Any
    ) -> Any:
        if "/groups" in path:
            raise OSError("synthetic network failure")
        return super().request(method, path, headers=headers, data=data, body=body)


def test_an_unreadable_role_model_keeps_what_was_already_found(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A read failing mid-way (here a network error on the group listing) adds its own label
    and keeps the labels found before it; the run still ends in exit 7, never exit 1."""
    module = bootstrap(monkeypatch)
    fake = Unreachable(module, live_realm(module), ["eko browser"])
    fake.client["fullScopeAllowed"] = True
    found = module.role_model_drift(fake, "token", fake.client)
    assert "application role scope" in found and "role model unreadable" in found, found
    with pytest.raises(SystemExit) as stopped:
        module.verify_application_settings(fake, "token", module.export_settings())
    assert stopped.value.code == 7
    assert emitted(capsys) == ["application security settings not applied"]


def test_the_two_exit_codes_and_messages_differ() -> None:
    text = BOOTSTRAP.read_text(encoding="utf-8")
    assert text.count('emit("application browser flow absent")') == 1
    assert text.count("raise SystemExit(8)") == 1
    assert (
        Path(BOOTSTRAP)
        .read_text(encoding="utf-8")
        .count('emit("application security settings not applied")')
        == 1
    )
