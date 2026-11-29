"""EKO-3-12 K-04, contrast: the EKO-3-09 K-06 carrier now captures `sqlalchemy.engine` at DEBUG like
every other logger, and that capture is live inside the carrier itself. Its warned-edit scenario,
run as the carrier runs it on the server the carrier starts, with only the protection off, leaves
a marker in a `sqlalchemy.engine` result-row record, which the carrier's own leak check sees.

The carrier's claim tests run unchanged in `tests/runtime/eko309/`; its structural half (no level
other than DEBUG, no INFO exception, no #277 reference) is `tests/static/`'s K-04 check.
"""

import pytest

from tests.runtime.eko301.conftest import Crm
from tests.runtime.eko304.test_eko304_k06_literal_input_no_echo import logged_text
from tests.runtime.eko309.test_eko309_k06_a_warned_save_leaves_no_trace import (
    MARKERS,
    captured,
    pg,
    warned_edits,
)
from tests.runtime.eko312.conftest import row_leaks
from tests.support import log_lines as ll

pytestmark = pytest.mark.runtime

__all__ = ["pg"]


def test_k04_contrast_without_the_protection_the_carriers_warned_edit_leaks(
    unprotected_crm: Crm, caplog: pytest.LogCaptureFixture
) -> None:
    records, _ = captured(unprotected_crm, caplog, warned_edits)
    assert ll.leaks(logged_text(records), *MARKERS) != []
    assert row_leaks(records, MARKERS) != [], "the leak is not a result-row record's"
