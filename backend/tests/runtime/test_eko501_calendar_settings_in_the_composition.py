"""EKO-5-01 runtime: `backend` and `worker` start with the four calendar settings, each refuses to
start without one of them naming it and never its value, and no other container holds them.

ADR-0006 *Secrets* ("a missing value stops its component"), ADR-0004-C10 and the K-02 edge of
#328 ("With the Google token encryption key or the Google OAuth client secret missing from the
environment, `backend` and the worker do not start").

One composition of its own, from no volumes: `backend` and `worker` brought up the documented way
(`up --build --wait`), every other service created and never started, so each container's
environment can be read. The refusal runs a second container of the shipped image on the
composition's network, with the running container's own environment minus (or emptying) one
setting, so the database is reachable and the only thing missing is that setting. Contrast: the
same run with nothing removed is still running after the same wait, with no configuration error.
"""

import json
import subprocess
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.runtime.conftest import UP_TIMEOUT_SECONDS, Composition, new_composition

pytestmark = pytest.mark.runtime

CALENDAR_SETTINGS = (
    "APP_CALENDAR_PROVIDER",
    "APP_GOOGLE_OAUTH_CLIENT_ID",
    "APP_GOOGLE_OAUTH_CLIENT_SECRET",
    "APP_GOOGLE_TOKEN_ENCRYPTION_KEY",
    # EKO-5-02 (D-5 on #329): the environment identifier, not a secret.
    "APP_CALENDAR_ENVIRONMENT_ID",
)
FROM_ENVIRONMENT_FILE = {
    "APP_GOOGLE_OAUTH_CLIENT_ID": "GOOGLE_OAUTH_CLIENT_ID",
    "APP_GOOGLE_OAUTH_CLIENT_SECRET": "GOOGLE_OAUTH_CLIENT_SECRET",
    "APP_GOOGLE_TOKEN_ENCRYPTION_KEY": "GOOGLE_TOKEN_ENCRYPTION_KEY",
    "APP_CALENDAR_ENVIRONMENT_ID": "CALENDAR_ENVIRONMENT_ID",
}
RECEIVERS = ("backend", "worker")
# Created, never started: their container environment is what Compose would run them with.
CREATED_ONLY = ("proxy", "frontend", "keycloak", "backup", "mailcatcher")
COMMANDS = {"backend": ["python", "-m", "app.serve"], "worker": ["python", "-m", "app.worker"]}
# A refusal comes within this; a started process is still running after it.
DECISION_SECONDS = 60
REFUSAL = "configuration error"


@pytest.fixture(scope="module")
def stack(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Composition]:
    composition = new_composition(tmp_path_factory, "eko501")
    try:
        up = composition.compose(
            "up", "--build", "--wait", "--wait-timeout", str(UP_TIMEOUT_SECONDS),
            *RECEIVERS, check=False, timeout=UP_TIMEOUT_SECONDS + 300,
        )  # fmt: skip
        if up.returncode != 0:
            logs = composition.compose("logs", "--tail", "40", *RECEIVERS, check=False).stdout
            raise AssertionError(f"up exited {up.returncode}\n{up.stderr[-3000:]}\n{logs[-6000:]}")
        composition.compose("create", *CREATED_ONLY, timeout=UP_TIMEOUT_SECONDS)
        yield composition
    finally:
        composition.down()


def env_names(composition: Composition, service: str) -> set[str]:
    return set(composition.container_env(service))


def all_containers(composition: Composition) -> dict[str, str]:
    """Service -> container id, for every container of the project, started or not."""
    out = composition.compose("ps", "-a", "--format", "json").stdout
    rows = [json.loads(line) for line in out.splitlines() if line.strip()]
    return {row["Service"]: row["ID"] for row in rows}


def state(container: str) -> dict[str, Any]:
    out = subprocess.run(
        ["docker", "inspect", "-f", "{{json .State}}", container],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    loaded: dict[str, Any] = json.loads(out)
    return loaded


def run_detached(
    composition: Composition, service: str, env: dict[str, str], env_file: Path
) -> tuple[str, dict[str, Any], str]:
    """Start one more container of `service`'s image on the project network; return its name,
    its state once it exited or `DECISION_SECONDS` passed, and its combined output."""
    image = composition.inspect(service)["Config"]["Image"]
    env_file.write_text("".join(f"{k}={v}\n" for k, v in env.items()), encoding="utf-8")
    name = f"{composition.project}-{service}-probe-{uuid.uuid4().hex[:6]}"
    subprocess.run(
        [
            "docker", "run", "-d", "--name", name, "--network", f"{composition.project}_default",
            "--env-file", str(env_file), image, *COMMANDS[service],
        ],
        capture_output=True, text=True, check=True, timeout=120,
    )  # fmt: skip
    deadline = time.monotonic() + DECISION_SECONDS
    current = state(name)
    while current["Status"] != "exited" and time.monotonic() < deadline:
        time.sleep(2)
        current = state(name)
    logs = subprocess.run(
        ["docker", "logs", name], capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    return name, current, logs.stdout + logs.stderr


def remove(name: str) -> None:
    subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False)


@pytest.mark.parametrize("service", RECEIVERS)
def test_eko501_backend_and_worker_start_with_the_four_settings(
    stack: Composition, service: str
) -> None:
    inspected = stack.inspect(service)
    current = inspected["State"]
    assert current["Running"] is True
    assert inspected["RestartCount"] == 0
    if service == "backend":
        assert current["Health"]["Status"] == "healthy"
    else:
        # The worker has no health check: it has passed its settings once it logs its start.
        deadline = time.monotonic() + DECISION_SECONDS
        while "worker started" not in stack.compose("logs", "worker").stdout:
            assert time.monotonic() < deadline, "worker never logged its start"
            time.sleep(2)
    env = stack.container_env(service)
    assert set(CALENDAR_SETTINGS) <= set(env)
    assert env["APP_CALENDAR_PROVIDER"] == "google"
    file_values = stack.env
    for setting, name in FROM_ENVIRONMENT_FILE.items():
        assert (env[setting] == file_values[name]) is True, setting


def test_eko501_only_backend_and_worker_containers_hold_the_settings(stack: Composition) -> None:
    containers = all_containers(stack)
    expected = {*RECEIVERS, *CREATED_ONLY, "postgres", "migrate"}
    assert expected <= set(containers), sorted(expected - set(containers))
    secret_values = {stack.env[name] for name in FROM_ENVIRONMENT_FILE.values()}
    holders = {}
    for service, container in containers.items():
        out = subprocess.run(
            ["docker", "inspect", "-f", "{{json .Config.Env}}", container],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        pairs = [item.split("=", 1) for item in json.loads(out)]
        by_name = sorted(name for name, _ in pairs if name in CALENDAR_SETTINGS)
        # A value under another name counts too, so a renamed key cannot hide one.
        by_value = sorted(name for name, value in pairs if value in secret_values)
        if by_name or by_value:
            holders[service] = (by_name, by_value)
    assert sorted(holders) == sorted(RECEIVERS)


@pytest.mark.parametrize("mode", ["missing", "empty"])
@pytest.mark.parametrize("setting", CALENDAR_SETTINGS)
@pytest.mark.parametrize("service", RECEIVERS)
def test_eko501_each_setting_absent_stops_the_service_naming_it_only(
    stack: Composition, tmp_path: Path, service: str, setting: str, mode: str
) -> None:
    env = stack.container_env(service)
    values = {name: env[name] for name in CALENDAR_SETTINGS}
    if mode == "missing":
        del env[setting]
    else:
        env[setting] = ""
    name, current, output = run_detached(stack, service, env, tmp_path / "probe.env")
    try:
        assert current["Status"] == "exited", f"{service} still running without {setting}"
        assert current["ExitCode"] != 0
        assert REFUSAL in output
        assert setting in output
        # The provider's value is the release word `google`, which the setting's own name holds.
        shown = [n for n, value in values.items() if value != "google" and value in output]
        assert shown == []
    finally:
        remove(name)


@pytest.mark.parametrize("service", RECEIVERS)
def test_eko501_contrast_with_all_four_the_same_run_keeps_running(
    stack: Composition, tmp_path: Path, service: str
) -> None:
    env = stack.container_env(service)
    name, current, output = run_detached(stack, service, env, tmp_path / "probe.env")
    try:
        assert current["Status"] == "running"
        assert REFUSAL not in output
    finally:
        remove(name)
