"""#435: the Keycloak bootstrap opens both gates on a host whose DNS knows no `*.localhost`.

The proxy container gets a DNS server that never answers (TEST-NET-1), which Docker's resolver
asks for every name that is not a service. Before the fix the gate's `wget` ended in
`bad address`, the 420 s deadline passed and the run failed closed. The contrast: a name with no
entry of its own does not resolve in the same container.
"""

from pathlib import Path

import pytest

from tests.runtime.conftest import Composition
from tests.runtime.keycloak_client import listener_open, prepare, run_bootstrap

pytestmark = pytest.mark.runtime

DEAD_DNS = "192.0.2.1"


def test_eko435_bootstrap_opens_both_gates_without_a_dns_server(
    fresh: Composition, tmp_path: Path
) -> None:
    override = tmp_path / "dead-dns.yaml"
    override.write_text(f'services:\n  proxy:\n    dns: ["{DEAD_DNS}"]\n', encoding="utf-8")
    fresh.extra_files.append(override)
    prepare(fresh)
    assert fresh.inspect("proxy")["HostConfig"]["Dns"] == [DEAD_DNS]
    unknown = fresh.compose("exec", "-T", "proxy", "getent", "hosts", "app.localhost", check=False)
    assert unknown.returncode != 0, f"a name without an entry resolved: {unknown.stdout!r}"

    run_bootstrap(fresh)

    # The bootstrap re-creates Keycloak only: the proxy it probed is still the one above.
    assert fresh.inspect("proxy")["HostConfig"]["Dns"] == [DEAD_DNS]
    assert listener_open(fresh, "admin")
    assert listener_open(fresh, "auth")
