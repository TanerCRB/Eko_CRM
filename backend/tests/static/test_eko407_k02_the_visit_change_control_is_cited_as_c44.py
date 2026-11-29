"""EKO-4-07 K-02 and K-03 (#287; the ADR-0003 addendum of 2026-11-28, ADR-0003-C44): every file
that cites the visit-change control cites it as ADR-0003-C44 and carries no C43 token, while
EKO-3-09's duplicate-warning control, which legitimately keeps ADR-0003-C43, is still cited as
C43 in its three runtime tests and never as C44.

A token is the control's short name bounded by a non-alphanumeric character or a line edge, in
any case, so `_` and `-` are separators (`test_c43_x`, `ADR-0003-C43`) while hex digits around it
(a hash or a commit SHA holding "c43") are not a reference.
"""

import re
from pathlib import Path

import pytest

from tests.support.repo import REPO_ROOT

VISIT_CHANGE_CITERS = (
    "backend/app/api/visits.py",
    "backend/app/data/visits.py",
    "backend/app/domain/ownership.py",
    "backend/app/main.py",
    "backend/app/services/visits.py",
    "frontend/src/features/visits/VisitActions.tsx",
    "backend/tests/runtime/eko402/test_eko402_k04_only_the_owner_changes_a_visit.py",
    "backend/tests/static/test_eko402_adr0003_c44_a_change_takes_the_own_scope.py",
)
DUPLICATE_WARNING_TESTS = "backend/tests/runtime/eko309"
DUPLICATE_WARNING_CITERS = ("test_eko309_k03_*.py", "test_eko309_k04_*.py", "test_eko309_k05_*.py")


def tokens(text: str, name: str) -> list[str]:
    """Every occurrence of the control's short name `name` as a token, in any case."""
    return re.findall(rf"(?<![0-9A-Za-z]){name}(?![0-9A-Za-z])", text, flags=re.IGNORECASE)


def text_of(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def eko309_citers() -> list[Path]:
    found = []
    for pattern in DUPLICATE_WARNING_CITERS:
        [path] = sorted((REPO_ROOT / DUPLICATE_WARNING_TESTS).glob(pattern))
        found.append(path)
    return found


@pytest.mark.parametrize("relative", VISIT_CHANGE_CITERS)
def test_k02_the_visit_change_control_is_cited_as_c44_and_never_as_c43(relative: str) -> None:
    text = text_of(relative)
    assert tokens(text, "C44"), f"{relative} does not cite ADR-0003-C44"
    assert tokens(text, "C43") == [], f"{relative} still cites C43"


def test_k02_the_old_static_test_name_no_longer_exists() -> None:
    old = "backend/tests/static/test_eko402_adr0003_c43_a_change_takes_the_own_scope.py"
    assert not (REPO_ROOT / old).exists()


@pytest.mark.parametrize("path", eko309_citers(), ids=lambda path: path.name[:15])
def test_k03_the_duplicate_warning_control_keeps_c43_in_its_tests(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert tokens(text, "C43"), f"{path.name} no longer cites C43"
    assert tokens(text, "C44") == [], f"{path.name} cites C44"


def test_k02_contrast_the_separator_rule_finds_a_reference_and_not_a_hash() -> None:
    assert tokens("the accepted draft's ADR-0003-C43.", "C43") == ["C43"]
    assert tokens("def test_c43_every_change() -> None:", "C43") == ["c43"]
    assert tokens("// ADR-0003-C43\n", "C43") == ["C43"]
    assert tokens("sha256:0fc43a9e c43b 4c43", "C43") == []
    assert tokens("ADR-0003-C430", "C43") == []
