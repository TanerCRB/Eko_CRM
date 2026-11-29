"""EKO-3-12 K-03, QA: the application engine's records at INFO keep their arguments, so the
statement log is the engine's own and not a stripped copy of it.

The developer's K-03 test accepts a hidden-parameters notice by the pattern `[...] [SQL
parameters hidden ...]`, which the notice's unformatted template `[%s] [SQL parameters hidden
...]` also matches. A protection that dropped every record's arguments, at INFO too (QA mutation
EKO-3-12/M-06), passed it: the statements' SQL text is the message itself and needs no argument.
Here every notice must carry its statistics argument and show it interpolated (`[generated in
...]`, `[cached since ...]`), as SQLAlchemy writes it with `hide_parameters` on.

Contrast: the notice's template as a stripped record would carry it fails the same check.
"""

import logging
import re

import pytest

from tests.runtime.eko301.conftest import Crm
from tests.runtime.eko312.conftest import HIDDEN_PARAMETERS, customer_reads, engine_records

pytestmark = pytest.mark.runtime

FORMATTED_NOTICE = re.compile(
    r"\[(?:generated in|cached since|dialect|no key|insertmanyvalues|raw sql)[^\]]*\] "
    + re.escape(HIDDEN_PARAMETERS)
)


def stripped(message: str) -> bool:
    return "%s" in message or "%r" in message or not FORMATTED_NOTICE.fullmatch(message)


def test_qa_k03_every_hidden_parameters_notice_keeps_its_statistics(
    crm: Crm, caplog: pytest.LogCaptureFixture
) -> None:
    run = customer_reads(crm, caplog)
    notices = [
        r
        for r in engine_records(run.records)
        if r.levelno >= logging.INFO and HIDDEN_PARAMETERS in str(r.msg)
    ]
    assert notices, "no hidden-parameters notice: the check would be vacuous"
    assert [r.getMessage()[:80] for r in notices if not r.args or stripped(r.getMessage())] == []


def test_qa_k03_contrast_a_stripped_notice_fails_the_check() -> None:
    assert stripped(f"[%s] {HIDDEN_PARAMETERS}")
    assert not stripped(f"[generated in 0.00031s] {HIDDEN_PARAMETERS}")
    assert not stripped(f"[cached since 1.2s ago] {HIDDEN_PARAMETERS}")
