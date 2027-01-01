"""#435: the proxy container resolves the development auth hosts without any DNS server.

The bootstrap's gate probe runs `wget https://$AUTH_ADMIN_HOST:8443/…` inside the proxy container.
No service is called `auth-admin.localhost`, so Docker's resolver passed the question to the
host's DNS server, and a host whose server refuses `*.localhost` never opened the gate.
"""

from typing import Any

import pytest

DEVELOPMENT_HOSTS = {"auth.localhost", "auth-admin.localhost"}


def host_entries(service: dict[str, Any]) -> dict[str, set[str]]:
    """`extra_hosts` as rendered by Compose: `name=address` strings, or a mapping."""
    given = service.get("extra_hosts") or []
    if isinstance(given, dict):
        pairs = [
            (name, address)
            for name, addresses in given.items()
            for address in (addresses if isinstance(addresses, list) else [addresses])
        ]
    else:
        pairs = [(item.split("=", 1)[0], item.split("=", 1)[1]) for item in given]
    entries: dict[str, set[str]] = {}
    for name, address in pairs:
        entries.setdefault(name, set()).add(address)
    return entries


@pytest.mark.parametrize("profile", ["rendered_dev", "rendered_shared"])
def test_eko435_proxy_names_the_development_auth_hosts_itself(
    profile: str, request: pytest.FixtureRequest
) -> None:
    services = request.getfixturevalue(profile)["services"]
    # Exactly these two, on loopback: a deployment's own host names stay with its DNS.
    assert host_entries(services["proxy"]) == {name: {"127.0.0.1"} for name in DEVELOPMENT_HOSTS}


def test_eko435_the_entries_cover_the_hosts_the_gate_probes(rendered_dev: dict[str, Any]) -> None:
    from tests.support.repo import REPO_ROOT

    script = (REPO_ROOT / "scripts" / "dev-env.sh").read_text(encoding="utf-8")
    for variable, host in (
        ("AUTH_HOST", "auth.localhost"),
        ("AUTH_ADMIN_HOST", "auth-admin.localhost"),
    ):
        assert f'{variable}) echo "{host}"' in script
        assert host in host_entries(rendered_dev["services"]["proxy"])


def test_eko435_no_other_service_carries_host_entries(rendered_dev: dict[str, Any]) -> None:
    carriers = {name for name, s in rendered_dev["services"].items() if host_entries(s)}
    assert carriers == {"proxy"}
