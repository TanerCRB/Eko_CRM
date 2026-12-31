"""EKO-2-07 (#436), ADR-0003-C65: a bootstrap rerun keeps every user's role mappings.

Before this task the import of an existing realm ran `partialImport` with OVERWRITE, which
deleted and re-created every exported role and the application client; every user lost each
mapping to them, `default-roles-eko` included (measured on Keycloak 26.8.1). The import now
takes only what the realm lacks, and the bootstrap's reconcile step applies what the export
changes on resources that already exist.

The carrier grants synthetic staff the application roles, a second administrator the realm
role, and a group membership; plants drift the reconcile step must undo (an export-owned field
of the application client, a composite dropped from the administrator realm role, an extra
default client scope); reruns the bootstrap; and reads everything back: the mappings, the
membership, the role and permission identifiers are unchanged and the drift is gone.
"""

from typing import Any, cast

import pytest

from tests.runtime.conftest import Composition
from tests.runtime.keycloak_client import RealmClient, prepare, run_bootstrap
from tests.support import eko112_fixtures as fixtures

pytestmark = pytest.mark.runtime

ADMINISTRATOR_REALM_ROLE = "account-administrator"
DROPPED_COMPOSITE = "query-groups"
EXTRA_SCOPE = "phone"
DEFAULT_DROPPED = "uma_authorization"
EXTRA_ATTRIBUTE = "access.token.lifespan"
EXTRA_REDIRECT = "/synthetic-elsewhere/*"
MAPPER = "given name"
UNKNOWN_ROLE = "eko207-synthetic-unknown"
# D2/D3 plants. Keycloak 26.8.1 refuses any composite change on a `realm-management` role with
# 403, even to the master administrator (measured), so the built-in composite plant goes on the
# `account` client's `manage-account`, which it accepts.
STRAY = "eko207-synthetic-stray"
STRAY_ROLE = "view-events"
BUILT_IN_HOST = "manage-account"
BUILT_IN_PLANT = "realm-admin"
# A role of its own on a client that carries none (`account-console`), composed of
# `realm-admin` and held by an account: the second security round's HIGH 1.
OTHER_CLIENT = "account-console"
OTHER_ROLE = "eko207-synthetic-role"
STAFF = {
    "eko207-synthetic-rep": ("client", "rep"),
    "eko207-synthetic-manager": ("client", "manager"),
    "eko207-synthetic-administrator": ("realm", ADMINISTRATOR_REALM_ROLE),
}
GROUP = "eko207-synthetic-group"
GROUP_MEMBER = "eko207-synthetic-rep"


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


def grant_staff(composition: Composition) -> None:
    master, token = breakglass(composition)
    try:
        application = client_named(master, token, "eko-backend")
        for username, (kind, role) in STAFF.items():
            master.admin_json(
                token,
                "POST",
                "users",
                json_body={
                    "username": username,
                    "email": f"{username}@example.org",
                    "firstName": "EKO207",
                    "lastName": "Synthetic",
                    "enabled": True,
                },
                expected=201,
                realm="eko",
            )
            user = user_named(master, token, username)
            if kind == "realm":
                body = master.admin_json(token, "GET", f"roles/{role}", realm="eko")
                path = f"users/{user['id']}/role-mappings/realm"
            else:
                body = master.admin_json(
                    token, "GET", f"clients/{application['id']}/roles/{role}", realm="eko"
                )
                path = f"users/{user['id']}/role-mappings/clients/{application['id']}"
            master.admin_json(token, "POST", path, json_body=[body], expected=204, realm="eko")
        master.admin_json(
            token, "POST", "groups", json_body={"name": GROUP}, expected=201, realm="eko"
        )
        group = one(
            master.admin_json(token, "GET", "groups", params={"search": GROUP}, realm="eko"),
            "group",
        )
        member = user_named(master, token, GROUP_MEMBER)
        master.admin_json(
            token, "PUT", f"users/{member['id']}/groups/{group['id']}", expected=204, realm="eko"
        )
    finally:
        master.close()


def plant_drift(composition: Composition) -> None:
    """Drift the reconcile step must undo on an existing realm: export-owned fields of the
    application client (a second redirect URI, a changed mapper, web origins, front-channel
    logout), a browser-flow override, a composite dropped from the administrator realm role
    and from `default-roles-eko`, and an extra default client scope. Plus two things it must
    refuse rather than undo: an attribute the export does not name and an unknown realm role."""
    master, token = breakglass(composition)
    try:
        application = client_named(master, token, "eko-backend")
        full = master.admin_json(token, "GET", f"clients/{application['id']}", realm="eko")
        flows = {
            item["alias"]: item["id"]
            for item in master.admin_json(token, "GET", "authentication/flows", realm="eko")
        }
        mappers = [dict(item) for item in full["protocolMappers"]]
        for mapper in mappers:
            if mapper["name"] == MAPPER:
                mapper["config"] = {**mapper["config"], "claim.name": "synthetic_claim"}
        full.update(
            frontchannelLogout=True,
            webOrigins=["https://elsewhere.example.org"],
            redirectUris=[*full["redirectUris"], EXTRA_REDIRECT],
            protocolMappers=mappers,
            authenticationFlowBindingOverrides={"browser": flows["browser"]},
            attributes={**full["attributes"], EXTRA_ATTRIBUTE: "86400"},
        )
        master.admin_json(
            token,
            "PUT",
            f"clients/{application['id']}",
            json_body=full,
            expected=204,
            realm="eko",
        )
        management = client_named(master, token, "realm-management")
        dropped = master.admin_json(
            token, "GET", f"clients/{management['id']}/roles/{DROPPED_COMPOSITE}", realm="eko"
        )
        master.admin_json(
            token,
            "DELETE",
            f"roles/{ADMINISTRATOR_REALM_ROLE}/composites",
            json_body=[dropped],
            expected=204,
            realm="eko",
        )
        default_dropped = master.admin_json(token, "GET", f"roles/{DEFAULT_DROPPED}", realm="eko")
        master.admin_json(
            token,
            "DELETE",
            "roles/default-roles-eko/composites",
            json_body=[default_dropped],
            expected=204,
            realm="eko",
        )
        scope = one(
            [
                item
                for item in master.admin_json(token, "GET", "client-scopes", realm="eko")
                if item["name"] == EXTRA_SCOPE
            ],
            f"client scope {EXTRA_SCOPE}",
        )
        master.admin_json(
            token,
            "PUT",
            f"clients/{application['id']}/default-client-scopes/{scope['id']}",
            expected=204,
            realm="eko",
        )
        master.admin_json(
            token, "POST", "roles", json_body={"name": UNKNOWN_ROLE}, expected=201, realm="eko"
        )
        master.admin_json(
            token,
            "POST",
            "users",
            json_body={
                "username": STRAY,
                "email": f"{STRAY}@example.org",
                "firstName": "EKO207",
                "lastName": "Synthetic",
                "enabled": True,
            },
            expected=201,
            realm="eko",
        )
        stray = user_named(master, token, STRAY)
        stray_role = master.admin_json(
            token, "GET", f"clients/{management['id']}/roles/{STRAY_ROLE}", realm="eko"
        )
        master.admin_json(
            token,
            "POST",
            f"users/{stray['id']}/role-mappings/clients/{management['id']}",
            json_body=[stray_role],
            expected=204,
            realm="eko",
        )
    finally:
        master.close()


def plant_built_in_composite(composition: Composition) -> None:
    """D3 plant, alone: a `realm-admin` composite on the built-in `account` role."""
    master, token = breakglass(composition)
    try:
        management = client_named(master, token, "realm-management")
        account = client_named(master, token, "account")
        planted = master.admin_json(
            token, "GET", f"clients/{management['id']}/roles/{BUILT_IN_PLANT}", realm="eko"
        )
        master.admin_json(
            token,
            "POST",
            f"clients/{account['id']}/roles/{BUILT_IN_HOST}/composites",
            json_body=[planted],
            expected=204,
            realm="eko",
        )
    finally:
        master.close()


def plant_other_client_role(composition: Composition) -> None:
    master, token = breakglass(composition)
    try:
        management = client_named(master, token, "realm-management")
        other = client_named(master, token, OTHER_CLIENT)
        master.admin_json(
            token,
            "POST",
            f"clients/{other['id']}/roles",
            json_body={"name": OTHER_ROLE},
            expected=201,
            realm="eko",
        )
        planted = master.admin_json(
            token, "GET", f"clients/{management['id']}/roles/{BUILT_IN_PLANT}", realm="eko"
        )
        master.admin_json(
            token,
            "POST",
            f"clients/{other['id']}/roles/{OTHER_ROLE}/composites",
            json_body=[planted],
            expected=204,
            realm="eko",
        )
        role = master.admin_json(
            token, "GET", f"clients/{other['id']}/roles/{OTHER_ROLE}", realm="eko"
        )
        stray = user_named(master, token, STRAY)
        master.admin_json(
            token,
            "POST",
            f"users/{stray['id']}/role-mappings/clients/{other['id']}",
            json_body=[role],
            expected=204,
            realm="eko",
        )
    finally:
        master.close()


def other_client_roles(composition: Composition) -> list[str]:
    master, token = breakglass(composition)
    try:
        other = client_named(master, token, OTHER_CLIENT)
        return sorted(
            item["name"]
            for item in master.admin_json(token, "GET", f"clients/{other['id']}/roles", realm="eko")
        )
    finally:
        master.close()


def remove_other_client_role(composition: Composition) -> None:
    master, token = breakglass(composition)
    try:
        other = client_named(master, token, OTHER_CLIENT)
        master.admin_json(
            token,
            "DELETE",
            f"clients/{other['id']}/roles/{OTHER_ROLE}",
            expected=204,
            realm="eko",
        )
    finally:
        master.close()


def stray_state(composition: Composition) -> dict[str, Any]:
    master, token = breakglass(composition)
    try:
        stray = user_named(master, token, STRAY)
        mappings = master.admin_json(
            token, "GET", f"users/{stray['id']}/role-mappings", realm="eko"
        )
        account = client_named(master, token, "account")
        composites = master.admin_json(
            token, "GET", f"clients/{account['id']}/roles/{BUILT_IN_HOST}/composites", realm="eko"
        )
        return {
            "stray console roles": sorted(
                item["name"]
                for item in (
                    (mappings.get("clientMappings") or {}).get("realm-management") or {}
                ).get("mappings", [])
            ),
            "built-in composites": sorted(item["name"] for item in composites),
        }
    finally:
        master.close()


def remove_unknown_role_and_attribute(composition: Composition) -> None:
    """Operator action, first stage: the unknown role and the unnamed attribute removed by hand
    (an empty value removes an attribute)."""
    master, token = breakglass(composition)
    try:
        master.admin_json(token, "DELETE", f"roles/{UNKNOWN_ROLE}", expected=204, realm="eko")
        application = client_named(master, token, "eko-backend")
        full = master.admin_json(token, "GET", f"clients/{application['id']}", realm="eko")
        full["attributes"] = {**full["attributes"], EXTRA_ATTRIBUTE: ""}
        master.admin_json(
            token,
            "PUT",
            f"clients/{application['id']}",
            json_body=full,
            expected=204,
            realm="eko",
        )
    finally:
        master.close()


def remove_stray_holder(composition: Composition) -> None:
    """Operator action, second stage: the stray direct console role removed by hand."""
    master, token = breakglass(composition)
    try:
        management = client_named(master, token, "realm-management")
        stray = user_named(master, token, STRAY)
        stray_role = master.admin_json(
            token, "GET", f"clients/{management['id']}/roles/{STRAY_ROLE}", realm="eko"
        )
        master.admin_json(
            token,
            "DELETE",
            f"users/{stray['id']}/role-mappings/clients/{management['id']}",
            json_body=[stray_role],
            expected=204,
            realm="eko",
        )
    finally:
        master.close()


def remove_built_in_composite(composition: Composition) -> None:
    """Operator action, last stage: the composite added to a built-in role removed by hand."""
    master, token = breakglass(composition)
    try:
        management = client_named(master, token, "realm-management")
        account = client_named(master, token, "account")
        planted = master.admin_json(
            token, "GET", f"clients/{management['id']}/roles/{BUILT_IN_PLANT}", realm="eko"
        )
        master.admin_json(
            token,
            "DELETE",
            f"clients/{account['id']}/roles/{BUILT_IN_HOST}/composites",
            json_body=[planted],
            expected=204,
            realm="eko",
        )
    finally:
        master.close()


def secret_status(composition: Composition) -> int:
    """The token endpoint with the deployment's client secret and a bogus code: 400 when the
    client authenticates (the code is refused), 401 when the secret is wrong."""
    client = RealmClient(composition, "eko")
    try:
        response = client.request(
            "POST",
            "/realms/eko/protocol/openid-connect/token",
            data={
                "grant_type": "authorization_code",
                "code": "synthetic-code",
                "redirect_uri": "https://app.example.org/api/auth/callback",
                "client_id": "eko-backend",
                "client_secret": composition.env["OIDC_CLIENT_SECRET"],
            },
        )
        return response.status_code
    finally:
        client.close()


def state(composition: Composition) -> dict[str, Any]:
    master, token = breakglass(composition)
    try:
        application = client_named(master, token, "eko-backend")
        full = master.admin_json(token, "GET", f"clients/{application['id']}", realm="eko")
        mappings: dict[str, Any] = {}
        for username in STAFF:
            user = user_named(master, token, username)
            body = master.admin_json(token, "GET", f"users/{user['id']}/role-mappings", realm="eko")
            mappings[username] = {
                "realm": sorted(item["name"] for item in body.get("realmMappings") or []),
                "clients": {
                    name: sorted(item["name"] for item in entry["mappings"])
                    for name, entry in (body.get("clientMappings") or {}).items()
                },
            }
        member = user_named(master, token, GROUP_MEMBER)
        groups = sorted(
            item["name"]
            for item in master.admin_json(token, "GET", f"users/{member['id']}/groups", realm="eko")
        )
        composites = sorted(
            item["name"]
            for item in master.admin_json(
                token, "GET", f"roles/{ADMINISTRATOR_REALM_ROLE}/composites", realm="eko"
            )
        )
        scopes = sorted(
            item["name"]
            for item in master.admin_json(
                token, "GET", f"clients/{application['id']}/default-client-scopes", realm="eko"
            )
        )
        role_ids = {
            "realm:" + name: master.admin_json(token, "GET", f"roles/{name}", realm="eko")["id"]
            for name in ("default-roles-eko", ADMINISTRATOR_REALM_ROLE)
        } | {
            "eko-backend:" + name: master.admin_json(
                token, "GET", f"clients/{application['id']}/roles/{name}", realm="eko"
            )["id"]
            for name in ("rep", "manager", "administrator")
        }
        permissions = client_named(master, token, "admin-permissions")
        authorization = {
            item["name"]: item["id"]
            for item in master.admin_json(
                token,
                "GET",
                f"clients/{permissions['id']}/authz/resource-server/policy",
                realm="eko",
            )
        }
        default_composites = sorted(
            item["name"]
            for item in master.admin_json(
                token, "GET", "roles/default-roles-eko/composites", realm="eko"
            )
        )
        realm_roles = sorted(
            item["name"] for item in master.admin_json(token, "GET", "roles", realm="eko")
        )
        mapper = next(item for item in full["protocolMappers"] if item["name"] == MAPPER)
        return {
            "application id": application["id"],
            "frontchannel logout": full.get("frontchannelLogout"),
            "web origins": full.get("webOrigins"),
            "redirect uris": full.get("redirectUris"),
            "mapper claim": mapper["config"].get("claim.name"),
            "flow overrides": full.get("authenticationFlowBindingOverrides"),
            "extra attribute": (full.get("attributes") or {}).get(EXTRA_ATTRIBUTE),
            "default composites": default_composites,
            "realm roles": realm_roles,
            "mappings": mappings,
            "groups": groups,
            "administrator composites": composites,
            "default scopes": scopes,
            "role ids": role_ids,
            "authorization": authorization,
        }
    finally:
        master.close()


GRANTED = {
    "eko207-synthetic-rep": {"realm": ["default-roles-eko"], "clients": {"eko-backend": ["rep"]}},
    "eko207-synthetic-manager": {
        "realm": ["default-roles-eko"],
        "clients": {"eko-backend": ["manager"]},
    },
    "eko207-synthetic-administrator": {
        "realm": sorted(["default-roles-eko", ADMINISTRATOR_REALM_ROLE]),
        "clients": {},
    },
}
ALLOW_LIST = {
    "eko112-application-administrator",
    "eko112-map-account-administrator",
    "eko112-map-manager",
    "eko112-map-rep",
}


def test_eko207_k01_bootstrap_rerun_keeps_role_mappings_and_reconciles_drift(
    fresh: Composition,
) -> None:
    prepare(fresh)
    run_bootstrap(fresh)
    grant_staff(fresh)
    before = state(fresh)
    plant_drift(fresh)

    # Premise: the grants exist, the allow-list is in place, and each plant took effect.
    planted = state(fresh)
    assert planted["mappings"] == GRANTED, planted["mappings"]
    assert planted["groups"] == [GROUP], planted["groups"]
    assert ALLOW_LIST <= set(planted["authorization"]), planted["authorization"]
    assert planted["frontchannel logout"] is True, planted
    assert planted["web origins"] == ["https://elsewhere.example.org"], planted
    assert EXTRA_REDIRECT in planted["redirect uris"], planted
    assert planted["mapper claim"] == "synthetic_claim", planted
    assert planted["flow overrides"], planted
    assert planted["extra attribute"] == "86400", planted
    assert DEFAULT_DROPPED not in planted["default composites"], planted
    assert UNKNOWN_ROLE in planted["realm roles"], planted
    assert DROPPED_COMPOSITE not in planted["administrator composites"], planted
    assert EXTRA_SCOPE in planted["default scopes"], planted
    planted_stray = stray_state(fresh)
    assert planted_stray == {
        "stray console roles": [STRAY_ROLE],
        "built-in composites": [],
    }, planted_stray

    # The unknown role and the unnamed attribute fail the rerun closed (the settings-drift
    # exit, public listener closed); the rerun still loses nothing a user holds and undoes
    # everything the export owns.
    run_bootstrap(fresh, expected=7)
    closed = state(fresh)
    assert closed["mappings"] == GRANTED, closed["mappings"]
    assert closed["groups"] == [GROUP], closed["groups"]
    assert closed["extra attribute"] == "86400", closed
    assert UNKNOWN_ROLE in closed["realm roles"], closed
    assert not closed["flow overrides"], closed
    assert closed["redirect uris"] == before["redirect uris"], closed
    # D2/D3: a stray holder and a built-in composite are refused, never stripped.
    assert stray_state(fresh) == planted_stray

    # Each refusal stands on its own. With the unknown role and the attribute gone, the stray
    # holder alone fails the rerun closed (D2); with it gone and a built-in composite planted,
    # that composite alone does (D3); with it gone too, the rerun succeeds.
    remove_unknown_role_and_attribute(fresh)
    run_bootstrap(fresh, expected=7)
    assert stray_state(fresh) == planted_stray
    remove_stray_holder(fresh)
    plant_built_in_composite(fresh)
    built_in_planted = {"stray console roles": [], "built-in composites": [BUILT_IN_PLANT]}
    assert stray_state(fresh) == built_in_planted
    run_bootstrap(fresh, expected=7)
    assert stray_state(fresh) == built_in_planted
    remove_built_in_composite(fresh)
    # A role of its own on a client that carries none, held by an account: refused alone too.
    plant_other_client_role(fresh)
    assert other_client_roles(fresh) == [OTHER_ROLE]
    run_bootstrap(fresh, expected=7)
    assert other_client_roles(fresh) == [OTHER_ROLE]
    remove_other_client_role(fresh)
    run_bootstrap(fresh)

    after = state(fresh)
    # C65: nothing a user holds is lost, and nothing the rerun keeps is re-created.
    assert after["mappings"] == GRANTED, after["mappings"]
    assert after["groups"] == [GROUP], after["groups"]
    assert after["application id"] == before["application id"]
    assert after["role ids"] == before["role ids"]
    assert after["authorization"] == before["authorization"]
    # The export's state is back on the existing resources.
    assert after["frontchannel logout"] is False, after
    assert after["web origins"] == [], after
    assert after["redirect uris"] == before["redirect uris"], after
    assert after["mapper claim"] == before["mapper claim"], after
    assert not after["flow overrides"], after
    assert after["extra attribute"] is None, after
    assert after["default composites"] == before["default composites"], after
    assert DEFAULT_DROPPED in after["default composites"], after
    assert after["realm roles"] == before["realm roles"], after
    assert after["administrator composites"] == before["administrator composites"], after
    assert DROPPED_COMPOSITE in after["administrator composites"], after
    assert after["default scopes"] == before["default scopes"], after
    assert EXTRA_SCOPE not in after["default scopes"], after
    assert stray_state(fresh) == {"stray console roles": [], "built-in composites": []}
    # The deployment's secret still authenticates the application client after the rewrite.
    assert secret_status(fresh) == 400
