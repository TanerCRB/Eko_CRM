"""EKO-5-01 K-06, backend half (ADR-0005 *What may appear in logs*; ADR-0006 *Logging*,
ADR-0006-C14; ADR-0003: no token reaches the SPA): no token, authorization code, PKCE verifier
or `state` leaves the backend except where ADR-0006 requires it, and no Calendar API request is
sent.

The double issues the code and tokens from marker values, and its error answers carry a marker in
their message. One scenario runs the whole flow: start, complete, a refused completion, status,
the worker's check (answered, then failed), unlink with a revocation that fails and is retried.
The markers appear in no captured log record of any logger, in no queued job row, and in no API
body or header but the `state` and the challenge in the start answer. Runtime, on real PostgreSQL
18, the OIDC stub and the Google test double; every value is synthetic.
"""

import logging
from datetime import timedelta

import httpx
import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko303.test_eko303_k06_no_nip_in_any_log import every_logger_at_debug
from tests.runtime.eko501.conftest import (
    LINK_REFUSED,
    LINKED,
    Links,
    complete,
    job_rows,
    start,
    started,
    status,
    unlink,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

MARK = "mk6x501"
CODE = f"code-{MARK}"
REFRESH = f"refresh-{MARK}"
ACCESS = f"access-{MARK}"
ERROR_TEXT = f"google-says-{MARK}"


def visible(response: httpx.Response) -> str:
    headers = "\n".join(f"{k}: {v}" for k, v in response.headers.multi_items())
    return f"{response.status_code}\n{headers}\n{response.text}"


def logged(records: list[logging.LogRecord]) -> str:
    formatter = logging.Formatter("%(name)s %(levelname)s %(message)s")
    return "\n".join(formatter.format(r) + " " + repr(vars(r)) for r in records)


def full_flow(links: Links) -> tuple[list[httpx.Response], httpx.Response, str]:
    """Every operation once, refusals and double errors included; the answers, the start answer
    and the `state` of the completed link."""
    rep = links.login(REP_A, ["rep"])
    links.double.error_description = ERROR_TEXT
    answers: list[httpx.Response] = []
    first = start(rep)
    begun = started(first)
    code = links.double.issue(
        begun.challenge,
        code=CODE,
        refresh_token=REFRESH,
        access_token=ACCESS,
        extra={"id_token": f"id-{MARK}"},
    )
    answers.append(refused := complete(rep, code, f"wrong-{MARK}"))
    assert (refused.status_code, refused.json()) == LINK_REFUSED
    again = started(start(rep))
    answers.append(start(rep))
    reissued = links.double.issue(again.challenge, code=f"{CODE}-2", refresh_token=REFRESH,
                                  access_token=ACCESS)  # fmt: skip
    answers.append(done := complete(rep, reissued, again.state))
    assert (done.status_code, done.json()) == (200, LINKED)
    answers.append(status(rep))
    links.clock.advance(minutes=2)
    links.worker_step()
    links.double.refresh_mode = gd.SERVER_ERROR
    links.clock.advance(minutes=2)
    links.worker_step()
    links.double.refresh_mode = gd.ACCEPT
    links.double.revoke_mode = gd.SERVER_ERROR
    unlinked_at = links.clock.now()
    answers.append(unlink(rep))
    links.clock.at = unlinked_at + timedelta(seconds=30)
    links.worker_step()
    links.double.revoke_mode = gd.INVALID_GRANT
    links.clock.at = unlinked_at + timedelta(seconds=90)
    links.worker_step()
    answers.append(status(rep))
    return answers, first, again.state


def test_eko501_k06_secrets_reach_no_log_or_answer(
    links: Links, caplog: pytest.LogCaptureFixture
) -> None:
    every_logger_at_debug(caplog)
    caplog.set_level(logging.DEBUG, logger="httpx")
    caplog.set_level(logging.DEBUG, logger="httpcore")
    jobs_seen: list[str] = []

    answers, first, state = full_flow(links)
    jobs_seen.extend(job_rows(links.pg))

    verifiers = [r.form["code_verifier"] for r in links.double.exchanges()]
    secrets = [MARK, CODE, REFRESH, ACCESS, ERROR_TEXT, state, *verifiers]
    text = logged(caplog.records)
    for secret in secrets:
        assert secret not in text, secret
        for answer in answers:
            assert secret not in visible(answer), (secret, answer.request.url)
    begun = started(first)
    assert begun.state not in text and begun.challenge not in text
    # The start answer is the one that carries `state` and the challenge, in its URL only.
    assert begun.state in first.text and begun.challenge in first.text
    assert MARK not in first.text
    # Contrast: the markers did flow to the double, and the log capture is live.
    assert any(r.form.get("code") == f"{CODE}-2" for r in links.double.exchanges())
    assert REFRESH in [r.form.get("refresh_token") for r in links.double.refreshes()]
    assert REFRESH in links.double.revoked_tokens()
    assert any(
        getattr(getattr(r, "eko_request", None), "route", None) == "/api/calendar-link/complete"
        for r in caplog.records
    )


def test_eko501_k06_no_secret_in_a_queued_job_row(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    begun = started(start(rep))
    code = links.double.issue(begun.challenge, refresh_token=REFRESH, access_token=ACCESS)
    assert complete(rep, code, begun.state).status_code == 200
    links.double.revoke_mode = gd.SERVER_ERROR
    links.double.error_description = ERROR_TEXT
    assert unlink(rep).status_code == 200
    [job] = job_rows(links.pg)
    for secret in (MARK, REFRESH, ACCESS, ERROR_TEXT):
        assert secret not in job


def test_eko501_k06_only_oauth_endpoints_are_called(links: Links) -> None:
    full_flow(links)
    received = links.double.requests()
    assert received
    assert {r.path for r in received} == {gd.TOKEN_PATH, gd.REVOKE_PATH}
    grants = {r.form.get("grant_type") for r in received if r.path == gd.TOKEN_PATH}
    assert grants == {"authorization_code", "refresh_token"}
