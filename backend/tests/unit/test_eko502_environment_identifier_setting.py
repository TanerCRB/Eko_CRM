"""EKO-5-02 (the addendum draft, section 10; ADR-0006 *Recognising the application's events*):
the environment identifier is a required calendar setting of `backend` and the worker, read in
`settings.py`; missing, blank or outside its form, it stops the component, naming the variable
and never the value. Synthetic values only.
"""

import pytest

NAME = "APP_CALENDAR_ENVIRONMENT_ID"


def load(monkeypatch: pytest.MonkeyPatch, value: str | None) -> object:
    from app.core.settings import CalendarSettings, load_settings

    if value is None:
        monkeypatch.delenv(NAME, raising=False)
    else:
        monkeypatch.setenv(NAME, value)
    return load_settings(CalendarSettings)


@pytest.mark.parametrize("value", [None, "", "   ", "Has Space", "UPPER", "a" * 65, "-lead", "x:y"])
def test_eko502_environment_identifier_refused(
    monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    with pytest.raises(SystemExit) as refused:
        load(monkeypatch, value)
    message = str(refused.value)
    assert NAME in message
    if value and value.strip():
        assert value not in message


@pytest.mark.parametrize("value", ["pilot", "dev-taner-01", "a", "p" * 64])
def test_eko502_environment_identifier_accepted(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    from app.core.settings import CalendarSettings

    settings = load(monkeypatch, value)
    assert isinstance(settings, CalendarSettings)
    assert settings.app_calendar_environment_id == value
