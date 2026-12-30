"""EKO-2-01 R-07: the bootstrap tells an application realm that lacks the export's browser flow
(a realm persisted before EKO-2-01; a partial import cannot add a flow) apart from settings
drift. Absent flow: its own message and exit 8. Drift: the existing message and exit 7. Both
keep the public listener closed. Runs the bootstrap's own functions against a fake Keycloak."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.support.repo import REPO_ROOT

BOOTSTRAP = REPO_ROOT / "scripts" / "keycloak-bootstrap.py"
EXPORT = REPO_ROOT / "identity" / "eko-realm.json"
ORIGIN = "https://app.example.test:8443"


def bootstrap(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    spec = importlib.util.spec_from_file_location("eko_keycloak_bootstrap_pre", BOOTSTRAP)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "EXPORT_FILE", EXPORT)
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
        self.client = {
            "id": "c1",
            "clientId": "eko-backend",
            "rootUrl": ORIGIN,
            "redirectUris": ["/api/auth/callback"],
            "fullScopeAllowed": False,
            "protocolMappers": [
                {
                    "protocolMapper": "oidc-audience-mapper",
                    "config": {"included.client.audience": "eko-backend"},
                }
            ],
        }
        export = export_document()
        console = next(
            item for item in export["clients"] if item["clientId"] == "security-admin-console"
        )
        self.clients: dict[str, dict[str, Any]] = {
            "eko-backend": self.client,
            "realm-management": {"id": "c2", "clientId": "realm-management"},
            "security-admin-console": {**console, "id": "c3"},
            "account": {"id": "c4", "clientId": "account"},
        }
        # Effective scope of eko-backend per role container ("eko" is the realm).
        self.granted: dict[str, list[str]] = {
            "eko": [],
            "c1": ["rep", "manager", "administrator"],
            "c2": [],
            "c3": [],
            "c4": [],
        }
        self.application_roles: dict[str, dict[str, Any]] = {
            name: {"name": name, "composite": False} for name in ("rep", "manager", "administrator")
        }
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
        }
        self.groups: list[dict[str, Any]] = []
        self.group_mappings: dict[str, dict[str, Any]] = {}
        self.administrator_mappings: dict[str, Any] = {
            "realmMappings": [{"name": "default-roles-eko"}, {"name": "account-administrator"}],
            "clientMappings": {},
        }
        self.executions = [
            {"providerId": "auth-username-password-form", "requirement": "REQUIRED"},
            {"providerId": "auth-otp-form", "requirement": "REQUIRED"},
        ]

    def answer(self, path: str) -> Any:
        realm = "/admin/realms/eko"
        by_id = {item["id"]: item for item in self.clients.values()}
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
        if path.startswith(f"{realm}/clients/c1/roles/"):
            return self.application_roles.get(path.rsplit("/", 1)[1])
        if path.startswith(f"{realm}/clients/"):
            return by_id.get(path.rsplit("/", 1)[1])
        if path == f"{realm}/roles":
            return [
                {"name": name, "composite": bool(composites)}
                for name, composites in self.realm_role_composites.items()
            ] + [{"name": "offline_access", "composite": False}]
        if path.startswith(f"{realm}/roles/") and path.endswith("/composites"):
            return self.realm_role_composites.get(path.split("/")[-2])
        if path == f"{realm}/groups":
            return self.groups
        if path.startswith(f"{realm}/groups/") and path.endswith("/children"):
            return []
        if path.startswith(f"{realm}/groups/") and path.endswith("/role-mappings"):
            return self.group_mappings.get(path.split("/")[-2])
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
