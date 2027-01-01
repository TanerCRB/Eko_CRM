"""#435: one failed bootstrap of a shared composition ends the runtime session.

An inner pytest session uses the harness's own `running` and `keycloak_running` fixtures; only
the composition and the bootstrap are replaced, so no container starts.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.support.repo import REPO_ROOT

INNER = """
from pathlib import Path

import pytest

from tests.runtime import conftest, keycloak_client

running = conftest.running
keycloak_running = conftest.keycloak_running


class FakeComposition:
    def down(self):
        Path("composition-removed").touch()


@pytest.fixture(scope="session", autouse=True)
def stubs():
    patch = pytest.MonkeyPatch()
    patch.setattr(conftest, "new_composition", lambda factory, label: FakeComposition())
    patch.setattr(keycloak_client, "prepare", lambda composition: None)
    patch.setattr(keycloak_client, "listener_open", lambda composition, listener: True)

    def bootstrap(composition):
        assert {healthy}, "bootstrap exited 1, expected 0"

    patch.setattr(keycloak_client, "run_bootstrap", bootstrap)
    yield
    patch.undo()


def test_own_composition_broken_on_purpose():
    if not {healthy}:
        with pytest.raises(AssertionError):
            keycloak_client.run_bootstrap(None)


def test_shared({fixture}):
    pass


def test_after():
    Path("test-after-ran").touch()
"""


def inner_session(tmp_path: Path, fixture: str, healthy: bool) -> subprocess.CompletedProcess[str]:
    module = tmp_path / "test_inner.py"
    module.write_text(INNER.format(fixture=fixture, healthy=healthy), encoding="utf-8")
    settings = tmp_path / "pytest.ini"
    settings.write_text("[pytest]\n", encoding="utf-8")
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "--rootdir", str(tmp_path),
         "-c", str(settings), "-s", "-v", str(module)],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "backend"), "PYTEST_ADDOPTS": ""},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )  # fmt: skip


@pytest.mark.parametrize("fixture", ["running", "keycloak_running"])
def test_eko435_a_failed_shared_bootstrap_ends_the_session(tmp_path: Path, fixture: str) -> None:
    result = inner_session(tmp_path, fixture, healthy=False)
    assert result.returncode == 1, result.stdout + result.stderr
    # The failure is reported whole, the composition removed, and nothing runs after it.
    assert "1 passed, 1 error" in result.stdout, result.stdout
    assert "bootstrap exited 1, expected 0" in result.stdout
    assert "could not be bootstrapped (#435)" in result.stdout
    assert (tmp_path / "composition-removed").exists()
    assert not (tmp_path / "test-after-ran").exists()


@pytest.mark.parametrize("fixture", ["running", "keycloak_running"])
def test_eko435_contrast_a_healthy_bootstrap_runs_every_test(tmp_path: Path, fixture: str) -> None:
    result = inner_session(tmp_path, fixture, healthy=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "3 passed" in result.stdout, result.stdout
    assert (tmp_path / "test-after-ran").exists()
