"""EKO-5-02 fix round 1, R-04 (D-14 on #329; ADR-0006 *Retry*, *Logging*): a Calendar request
refused for any documented usage limit (`rateLimitExceeded`, `userRateLimitExceeded`,
`dailyLimitExceeded`, `quotaExceeded`) is a rate limit: `ProviderUnavailable` with the wait Google
asked, and its reason is logged as received. Contrast: a 403 `forbidden` is a rejection. Against
the Google test double on a local port; every value is synthetic.
"""

import logging
from collections.abc import Iterator

import pytest

from tests.support import google_double as gd
from tests.unit.test_eko502_c36_provider_outcomes import EVENT_ID, GRANT, adapter, content

LIMITS = {
    gd.RATE_LIMIT_403: "rateLimitExceeded",
    gd.USER_RATE_LIMIT_403: "userRateLimitExceeded",
    gd.DAILY_LIMIT_403: "dailyLimitExceeded",
    gd.QUOTA_403: "quotaExceeded",
}


@pytest.fixture
def double() -> Iterator[gd.Double]:
    with gd.DoubleServer() as running:
        running.redirect_uri = "https://app.test/google-link/callback"
        yield running


@pytest.mark.parametrize("mode", sorted(LIMITS))
def test_eko502_r04_every_usage_limit_is_a_rate_limit(
    double: gd.Double, mode: str, caplog: pytest.LogCaptureFixture
) -> None:
    from app.integrations.calendar import ProviderUnavailable

    caplog.set_level(logging.WARNING, logger="app.integrations.google.provider")
    double.calendar.script["insert"] = [mode]
    double.calendar.retry_after = "90"
    with pytest.raises(ProviderUnavailable) as raised:
        adapter(double).create_event(GRANT, EVENT_ID, content())
    assert raised.value.retry_after == 90.0
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert LIMITS[mode] in logged
    assert "unrecognised" not in logged


def test_eko502_r04_contrast_forbidden_is_a_rejection(double: gd.Double) -> None:
    from app.integrations.calendar import EventRejected

    double.calendar.script["insert"] = [gd.FORBIDDEN]
    with pytest.raises(EventRejected):
        adapter(double).create_event(GRANT, EVENT_ID, content())
