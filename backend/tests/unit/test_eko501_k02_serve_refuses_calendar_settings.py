"""EKO-5-01 K-02 edge (ADR-0006 *Secrets*; ADR-0004-C10): the web entry point stops on a missing,
empty or invalid calendar setting before uvicorn starts any worker process. A check inside the
workers alone would be restarted by uvicorn's supervisor, and the `backend` container would keep
running. The refusal names the variable and never its value.
"""

from typing import Any

import pytest
import uvicorn

from app import serve
from tests.support.synthetic_auth import SYNTHETIC_CALENDAR_SETTINGS


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: calls.append({"app": app, **kw}))
    # The revision check needs a database; these tests are about the settings read before it.
    monkeypatch.setattr(serve, "refuse_unless_servable", lambda settings, process: None)
    monkeypatch.setenv("APP_DB_PASSWORD", "synthetic-serve-pw")
    monkeypatch.setenv("APP_DB_POOL_SIZE", "5")
    monkeypatch.setenv("APP_DB_MAX_OVERFLOW", "5")
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    for name, value in SYNTHETIC_CALENDAR_SETTINGS.items():
        monkeypatch.setenv(name, value)
    return calls


@pytest.mark.parametrize("name", sorted(SYNTHETIC_CALENDAR_SETTINGS))
@pytest.mark.parametrize("value", [None, "", "   "], ids=["missing", "empty", "blank"])
def test_eko501_k02_serve_stops_on_a_calendar_setting_before_spawning_workers(
    started: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch, name: str, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv(name)
    else:
        monkeypatch.setenv(name, value)
    with pytest.raises(SystemExit) as stopped:
        serve.main()
    assert name in str(stopped.value.code)
    assert started == []


def test_eko501_k02_serve_refuses_another_provider_without_naming_it(
    started: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_CALENDAR_PROVIDER", "provider-marker-k02-serve")
    with pytest.raises(SystemExit) as stopped:
        serve.main()
    assert "APP_CALENDAR_PROVIDER" in str(stopped.value.code)
    assert "provider-marker-k02-serve" not in str(stopped.value.code)
    assert started == []


def test_eko501_k02_contrast_serve_starts_with_every_calendar_setting(
    started: list[dict[str, Any]],
) -> None:
    serve.main()
    assert len(started) == 1
