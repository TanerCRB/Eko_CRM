"""EKO-5-02 K-06, the interface half (C-1 A; the addendum draft, section 6, ADR-0006-C36): the
`CalendarProvider` methods, `GrantRefused`, `ProviderUnavailable` and the neutral value types keep
the signatures recorded from PR #338's head (3f9cead, the EKO-5-01 interface); new members are
allowed. The four neutral event outcomes exist, are their own types, and are none of the link
outcomes. A planted change of a recorded signature fails the comparison.

ADR-0006-C36 as restated by EKO-5-03 (its addendum draft, section 4, Q-A2 A): the same, except
that `ProviderEvent` ends with exactly one added field telling an all-day event, and (amendment of
2026-12-14, R-03) `list_events` takes one required keyword-only instant, with no default.
"""

import dataclasses
import inspect
from typing import Any

# Recorded from `backend/app/integrations/calendar.py` at 3f9cead (EKO-5-01, PR #338).
RECORDED_METHODS = {
    "scopes": "(self) -> frozenset[str]",
    "consent_url": "(self, state: str, challenge: str) -> str",
    "exchange": "(self, code: str, verifier: str) -> app.integrations.calendar.Grant",
    "refresh": "(self, credential: str) -> None",
    "revoke": "(self, credential: str) -> None",
    "create_event": (
        "(self, credential: str, event_id: str, content: app.integrations.calendar.EventContent)"
        " -> app.integrations.calendar.EventVersion"
    ),
    "update_event": (
        "(self, credential: str, event_id: str, content: app.integrations.calendar.EventContent,"
        " version: str) -> app.integrations.calendar.EventVersion"
    ),
    "delete_event": "(self, credential: str, event_id: str) -> None",
    "read_event": (
        "(self, credential: str, event_id: str) -> app.integrations.calendar.ProviderEvent | None"
    ),
    "list_events": (
        "(self, credential: str, marker: str) -> list[app.integrations.calendar.ProviderEvent]"
    ),
}
RECORDED_EXCEPTIONS = {
    "GrantRefused": "(self, /, *args, **kwargs)",
    "ProviderUnavailable": "(self, retry_after: float | None = None) -> None",
}
RECORDED_TYPES = {
    "Grant": ["credential", "scopes", "revocable"],
    "EventContent": ["title", "description", "location", "starts_at", "ends_at", "marker"],
    "EventVersion": ["event_id", "version", "updated_at"],
    "ProviderEvent": [
        "event_id", "version", "starts_at", "ends_at", "cancelled", "updated_at", "marker",
    ],
}  # fmt: skip
NEW_OUTCOMES = ("EventExists", "VersionRefused", "EventGone", "EventRejected")
# EKO-5-03 (ADR-0006-C36 restated): exactly one field appended to `ProviderEvent`, last.
APPENDED_LAST = {"ProviderEvent": ["all_day"]}
# EKO-5-03 (ADR-0006-C36 as amended on 2026-12-14, R-03): the list's window bound, required and
# keyword-only; the recorded signature above stays as recorded at 3f9cead.
RESTATED_METHODS = {
    "list_events": (
        "(self, credential: str, marker: str, *, ends_after: datetime.datetime)"
        " -> list[app.integrations.calendar.ProviderEvent]"
    ),
}


def method_signatures(provider: Any) -> dict[str, str]:
    found = {}
    for name in RECORDED_METHODS:
        member = inspect.getattr_static(provider, name)
        function = member.fget if isinstance(member, property) else member
        assert callable(function), name
        found[name] = str(inspect.signature(function))
    return found


def test_eko502_k06_interface_signatures_unchanged() -> None:
    from app.integrations import calendar

    assert method_signatures(calendar.CalendarProvider) == {**RECORDED_METHODS, **RESTATED_METHODS}
    for name, recorded in RECORDED_EXCEPTIONS.items():
        assert str(inspect.signature(getattr(calendar, name).__init__)) == recorded, name
    for name, fields in RECORDED_TYPES.items():
        expected = fields + APPENDED_LAST.get(name, [])
        assert [f.name for f in dataclasses.fields(getattr(calendar, name))] == expected, name


def test_eko503_c36_the_appended_field_is_a_plain_flag() -> None:
    from app.integrations import calendar

    [appended] = [f for f in dataclasses.fields(calendar.ProviderEvent) if f.name == "all_day"]
    assert appended.type in (bool, "bool")


def test_eko503_c36_contrast_a_second_appended_field_fails_the_comparison() -> None:
    planted = [*RECORDED_TYPES["ProviderEvent"], "all_day", "time_zone"]
    assert planted != RECORDED_TYPES["ProviderEvent"] + APPENDED_LAST["ProviderEvent"]


def test_eko502_k06_the_new_outcomes_are_additive() -> None:
    from app.integrations import calendar

    for name in NEW_OUTCOMES:
        outcome = getattr(calendar, name)
        assert issubclass(outcome, Exception), name
        assert not issubclass(outcome, (calendar.GrantRefused, calendar.ProviderUnavailable)), name


def test_eko502_k06_contrast_a_planted_parameter_fails_the_comparison() -> None:
    class Planted:
        def update_event(
            self, credential: str, event_id: str, content: Any, version: str | None = None
        ) -> Any: ...

    planted = str(inspect.signature(Planted.update_event))
    assert planted != RECORDED_METHODS["update_event"]


def test_eko503_c36_contrast_a_list_bound_with_a_default_fails_the_comparison() -> None:
    from datetime import datetime

    class Planted:
        def list_events(
            self, credential: str, marker: str, *, ends_after: datetime | None = None
        ) -> Any: ...

    planted = str(inspect.signature(Planted.list_events))
    assert planted != RESTATED_METHODS["list_events"]
