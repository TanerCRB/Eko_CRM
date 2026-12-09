"""EKO-5-01: the calendar settings come from the composition, to `backend` and `worker` only.

ADR-0006 *Secrets* (a missing value stops its component), ADR-0004-C9/C10 (every secret required,
no default), the architect's impact map (only `backend` and `worker` get the four settings; the
narrower reading of the ADR-0004 2026-10-27 addendum's "whole backend environment file").

Both rendered profiles:
- `backend` and `worker` receive exactly the four calendar settings; the provider name is the
  release literal `google`, the client id and both secrets come from the environment file;
- no other service names any of them, nor the environment file's three Google names, as a key
  or inside a value;
- the two secrets are colon-less required interpolations of the declared ADR-0004 secret names
  (the form the OIDC and session secrets use), the client id a `:?` required interpolation;
- a file without one of the three Google names is refused by Compose naming it;
- the rendered values pass the backend's own `CalendarSettings`, and an empty value is refused
  by it naming the setting and never the value;
- `scripts/dev-env.sh` writes a fresh URL-safe base64 32-byte token key and a synthetic client id.
"""

import base64
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.support.repo import render, write_synthetic_env

CALENDAR_SETTINGS = {
    "APP_CALENDAR_PROVIDER",
    "APP_GOOGLE_OAUTH_CLIENT_ID",
    "APP_GOOGLE_OAUTH_CLIENT_SECRET",
    "APP_GOOGLE_TOKEN_ENCRYPTION_KEY",
    # EKO-5-02 (D-5 on #329): the environment identifier, not a secret.
    "APP_CALENDAR_ENVIRONMENT_ID",
}
# Container setting -> the environment file's name for it.
FROM_ENVIRONMENT_FILE = {
    "APP_GOOGLE_OAUTH_CLIENT_ID": "GOOGLE_OAUTH_CLIENT_ID",
    "APP_GOOGLE_OAUTH_CLIENT_SECRET": "GOOGLE_OAUTH_CLIENT_SECRET",
    "APP_GOOGLE_TOKEN_ENCRYPTION_KEY": "GOOGLE_TOKEN_ENCRYPTION_KEY",
    "APP_CALENDAR_ENVIRONMENT_ID": "CALENDAR_ENVIRONMENT_ID",
}
SECRETS = ("APP_GOOGLE_OAUTH_CLIENT_SECRET", "APP_GOOGLE_TOKEN_ENCRYPTION_KEY")
RECEIVERS = ("backend", "worker")
URLSAFE_32 = re.compile(r"[A-Za-z0-9_-]{43}=?")


def env_values(path: Path) -> dict[str, str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line)


def environment(service: dict[str, Any]) -> dict[str, Any]:
    value = service.get("environment") or {}
    if isinstance(value, list):
        return dict(item.split("=", 1) if "=" in item else (item, None) for item in value)
    assert isinstance(value, dict)
    return value


@pytest.fixture(params=["dev", "shared"])
def rendered(request: pytest.FixtureRequest, synthetic_env: Path) -> dict[str, Any]:
    result: dict[str, Any] = render(synthetic_env, dev_profile=request.param == "dev")
    return result


@pytest.mark.parametrize("service", RECEIVERS)
def test_eko501_backend_and_worker_receive_the_four_calendar_settings(
    rendered: dict[str, Any], synthetic_env: Path, service: str
) -> None:
    env = env_values(synthetic_env)
    received = environment(rendered["services"][service])
    assert CALENDAR_SETTINGS <= set(received), sorted(CALENDAR_SETTINGS - set(received))
    assert received["APP_CALENDAR_PROVIDER"] == "google"
    for setting, name in FROM_ENVIRONMENT_FILE.items():
        # Compared, never shown: a mismatch names the setting only.
        assert (received[setting] == env[name]) is True, setting


def test_eko501_backend_and_worker_receive_the_same_values(rendered: dict[str, Any]) -> None:
    backend = environment(rendered["services"]["backend"])
    worker = environment(rendered["services"]["worker"])
    differing = [
        name for name in sorted(CALENDAR_SETTINGS) if backend.get(name) != worker.get(name)
    ]
    assert differing == []


def test_eko501_no_other_service_receives_or_names_them(rendered: dict[str, Any]) -> None:
    names = CALENDAR_SETTINGS | set(FROM_ENVIRONMENT_FILE.values())
    leaked = {}
    for service_name, service in rendered["services"].items():
        if service_name in RECEIVERS:
            continue
        found = sorted(
            name
            for key, value in environment(service).items()
            for name in names
            if name == key or name in str(value or "")
        )
        if found:
            leaked[service_name] = found
    assert leaked == {}
    # The negative half above is not vacuous: the shared profile alone has six other services.
    assert len(set(rendered["services"]) - set(RECEIVERS)) >= 6


def test_eko501_secrets_are_required_interpolations_without_default(
    compose_source: dict[str, Any], secret_inventory: set[str]
) -> None:
    for service in RECEIVERS:
        declared = compose_source["services"][service]["environment"]
        assert declared["APP_CALENDAR_PROVIDER"] == "google", service
        for setting in SECRETS:
            name = FROM_ENVIRONMENT_FILE[setting]
            assert name in secret_inventory
            # Colon-less, as APP_OIDC_CLIENT_SECRET and APP_SESSION_ENCRYPTION_KEY (EKO-2-01 A-01).
            pattern = re.escape("${" + name) + r"\?[^}]+\}"
            assert re.fullmatch(pattern, declared[setting]), (service, setting)
        client = declared["APP_GOOGLE_OAUTH_CLIENT_ID"]
        assert re.fullmatch(r"\$\{GOOGLE_OAUTH_CLIENT_ID:\?[^}]+\}", client), service
        for setting in CALENDAR_SETTINGS:
            assert ":-" not in str(declared[setting]) and "-}" not in str(declared[setting])


def without(path: Path, name: str, target: Path) -> Path:
    lines = path.read_text(encoding="utf-8").splitlines()
    target.write_text(
        "".join(f"{line}\n" for line in lines if not line.startswith(f"{name}=")), encoding="utf-8"
    )
    return target


@pytest.mark.parametrize("name", sorted(FROM_ENVIRONMENT_FILE.values()))
@pytest.mark.parametrize("dev_profile", [True, False], ids=["dev", "shared"])
def test_eko501_rendering_without_a_google_value_is_refused_naming_it(
    synthetic_env: Path, tmp_path: Path, name: str, dev_profile: bool
) -> None:
    values = env_values(synthetic_env)
    env_file = without(synthetic_env, name, tmp_path / "missing.env")
    with pytest.raises(subprocess.CalledProcessError) as refused:
        render(env_file, dev_profile=dev_profile)
    message = refused.value.stderr or ""
    assert name in message
    assert values[name] not in message


def test_eko501_contrast_the_full_file_renders(synthetic_env: Path) -> None:
    assert "backend" in render(synthetic_env, dev_profile=False)["services"]


@pytest.mark.parametrize("service", RECEIVERS)
def test_eko501_rendered_values_pass_the_backends_calendar_settings(
    rendered: dict[str, Any], monkeypatch: pytest.MonkeyPatch, service: str
) -> None:
    from app.core.settings import CalendarSettings

    for name in CALENDAR_SETTINGS:
        monkeypatch.delenv(name, raising=False)
    for name, value in environment(rendered["services"][service]).items():
        monkeypatch.setenv(name, str(value))
    settings = CalendarSettings()
    assert settings.app_calendar_provider == "google"
    assert len(settings.token_key()) == 32


@pytest.mark.parametrize("setting", sorted(CALENDAR_SETTINGS))
def test_eko501_an_empty_setting_is_refused_by_the_backend_naming_it_only(
    rendered: dict[str, Any], monkeypatch: pytest.MonkeyPatch, setting: str
) -> None:
    from app.core.settings import CalendarSettings, load_settings

    received = environment(rendered["services"]["worker"])
    for name, value in received.items():
        monkeypatch.setenv(name, str(value))
    monkeypatch.setenv(setting, "")
    with pytest.raises(SystemExit) as refused:
        load_settings(CalendarSettings)
    message = str(refused.value)
    assert setting in message
    leaked = [name for name in sorted(CALENDAR_SETTINGS) if str(received[name]) in message]
    assert leaked == []


def test_eko501_dev_env_writes_a_fresh_url_safe_32_byte_token_key(tmp_path: Path) -> None:
    keys = []
    for label in ("one", "two"):
        values = env_values(write_synthetic_env(tmp_path / f"{label}.env"))
        key = values["GOOGLE_TOKEN_ENCRYPTION_KEY"]
        assert URLSAFE_32.fullmatch(key), "not url-safe base64 of 32 bytes"
        assert len(base64.urlsafe_b64decode(key + "=" * (-len(key) % 4))) == 32
        # A key of its own, never the session key's value.
        assert key != values["SESSION_ENCRYPTION_KEY"]
        keys.append(key)
    assert keys[0] != keys[1]


def test_eko501_dev_env_writes_synthetic_google_values_only(tmp_path: Path) -> None:
    values = env_values(write_synthetic_env(tmp_path / "synthetic.env"))
    # Reserved `.invalid` names a client no Google project issues (RFC 2606).
    assert values["GOOGLE_OAUTH_CLIENT_ID"].endswith(".invalid")
    assert values["GOOGLE_OAUTH_CLIENT_SECRET"].startswith("synthetic-")
