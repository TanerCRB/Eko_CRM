"""EKO-5-01 K-07 configuration half, and K-02's secrets edge (the draft addendum's section 1,
ADR-0006-C29; ADR-0006 *Secrets*; ADR-0004-C9, C10; C-1 A): the running application offers exactly
one provider, Google; a configured provider name other than `google`, empty included, stops
`backend` and the worker at start, and so does a missing or empty Google client identifier, client
secret or token encryption key. The refusal names the variable and never its value.

In process: `create_app()` and the worker's `run()` read their settings before they touch a
database, so no server is needed. Every value is synthetic (ADR-0005).
"""

import threading

import pytest

from tests.support.synthetic_auth import SYNTHETIC_CALENDAR_SETTINGS

PROVIDER = "APP_CALENDAR_PROVIDER"
SECRETS = (
    "APP_GOOGLE_OAUTH_CLIENT_ID",
    "APP_GOOGLE_OAUTH_CLIENT_SECRET",
    "APP_GOOGLE_TOKEN_ENCRYPTION_KEY",
)


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    monkeypatch.setenv("APP_DB_PASSWORD", "synthetic-eko501-unit")
    monkeypatch.setenv("APP_DB_POOL_SIZE", "1")
    monkeypatch.setenv("APP_DB_MAX_OVERFLOW", "0")
    monkeypatch.setenv("WEB_CONCURRENCY", "1")
    for name, value in SYNTHETIC_CALENDAR_SETTINGS.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


def backend_stops(variable: str) -> None:
    from app.main import create_app

    with pytest.raises(SystemExit) as stopped:
        create_app()
    assert variable in str(stopped.value.code), stopped.value.code


def worker_stops(variable: str) -> None:
    from app.worker import run

    with pytest.raises(SystemExit) as stopped:
        run(threading.Event())
    assert variable in str(stopped.value.code), stopped.value.code


@pytest.mark.parametrize("value", ["", " ", "fake", "Google", "google ", "icloud", "caldav"])
def test_eko501_k07_other_provider_configuration_stops_start(
    env: pytest.MonkeyPatch, value: str
) -> None:
    env.setenv(PROVIDER, value)
    backend_stops(PROVIDER)
    worker_stops(PROVIDER)


def test_eko501_k07_contrast_google_starts_and_a_missing_name_stops(
    env: pytest.MonkeyPatch,
) -> None:
    from app.main import create_app

    app = create_app()
    assert app.state.calendar_provider is not None
    stop = threading.Event()
    stop.set()
    from app.worker import run

    assert run(stop) == 0
    env.delenv(PROVIDER)
    backend_stops(PROVIDER)
    worker_stops(PROVIDER)


@pytest.mark.parametrize("variable", SECRETS)
@pytest.mark.parametrize("value", [None, "", "   "], ids=["missing", "empty", "blank"])
def test_eko501_k02_missing_secret_stops_backend_and_worker(
    env: pytest.MonkeyPatch, variable: str, value: str | None
) -> None:
    if value is None:
        env.delenv(variable)
    else:
        env.setenv(variable, value)
    backend_stops(variable)
    worker_stops(variable)


@pytest.mark.parametrize(
    "value",
    ["c2hvcnQ", "not base64 at all!", "AgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgIC"],
    ids=["too-short", "not-base64", "too-long"],
)
def test_eko501_k02_a_token_key_that_is_not_32_bytes_stops_start(
    env: pytest.MonkeyPatch, value: str
) -> None:
    env.setenv("APP_GOOGLE_TOKEN_ENCRYPTION_KEY", value)
    backend_stops("APP_GOOGLE_TOKEN_ENCRYPTION_KEY")
    worker_stops("APP_GOOGLE_TOKEN_ENCRYPTION_KEY")


def test_eko501_k02_the_refusal_never_names_the_value(env: pytest.MonkeyPatch) -> None:
    env.setenv(PROVIDER, "provider-value-k02-marker")
    from app.main import create_app

    with pytest.raises(SystemExit) as stopped:
        create_app()
    assert "provider-value-k02-marker" not in str(stopped.value.code)
