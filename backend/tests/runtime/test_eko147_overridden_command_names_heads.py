"""EKO-1-47 (#127): on a two-head image every refused overridden command names every head.

On the EKO-1-24 variant image (the shipped image plus two sibling revisions), an operator's
override of migrate's command with a destination Alembic can resolve exits non-zero, applies
nothing, and prints the same "migrate refused:" line the pinned `upgrade head` prints, naming both
heads, instead of a nameless `migrate failed` error line. The contrast is the pinned command's own
line on the same image: unchanged, and identical to every overridden command's line. The unit
surface (`tests/unit/test_eko147_overridden_command_names_heads.py`) carries the one-head contrast
and the before-any-engine order; the EKO-1-11 and EKO-1-24 refusal tests stay untouched.
"""

import pytest

from tests.runtime.lab import Lab

pytestmark = pytest.mark.runtime

TWO_HEADS = ("t_sibling_a.py", "t_sibling_b.py")
HEADS_LINE = "migrate refused: the code's tree has 2 heads: ['t_sibling_a', 't_sibling_b']"

OVERRIDDEN = {
    "upgrade-heads": ("alembic", "upgrade", "heads"),
    "upgrade-sibling": ("alembic", "upgrade", "t_sibling_a"),
    "stamp-heads": ("alembic", "stamp", "heads"),
    "downgrade-base": ("alembic", "downgrade", "base"),
}


def refusal_lines(logs: str) -> list[str]:
    return [line for line in logs.splitlines() if line.startswith("migrate refused:")]


@pytest.mark.parametrize("case", sorted(OVERRIDDEN))
def test_eko147_k02_overridden_command_on_two_heads_names_every_head(lab: Lab, case: str) -> None:
    lab.at_head()
    before = lab.comparison_dump()
    code, logs = lab.run_migrate(
        lab.variant("two_heads", files=TWO_HEADS), command=OVERRIDDEN[case]
    )
    assert code != 0, logs
    assert refusal_lines(logs) == [HEADS_LINE], logs[-2000:]
    assert "migrate failed" not in logs, logs[-2000:]
    assert lab.comparison_dump() == before


def test_eko147_k02_contrast_pinned_upgrade_head_line_is_unchanged(lab: Lab) -> None:
    lab.at_head()
    before = lab.comparison_dump()
    code, logs = lab.run_migrate(lab.variant("two_heads", files=TWO_HEADS))
    assert code != 0, logs
    assert refusal_lines(logs) == [HEADS_LINE], logs[-2000:]
    assert lab.comparison_dump() == before
