"""EKO-4-07 K-05 (#285; C-1, C-2): the dated records keep their printed text after the C44
renumbering. The ADR-0003 Numbering paragraph and the C44 heading of the 2026-11-28 addendum stay,
the EKO-4-02 draft keeps its printed C43, and the EKO-3-09 draft keeps C43 and gains no C44.

Content checks only, so they stay true after merge; the token rule is the K-02 test's.
"""

import re

from tests.support.repo import REPO_ROOT

DECISIONS = "docs/architecture/decisions/"
ADR_0003 = DECISIONS + "ADR-0003-identity-and-access.md"
EKO402_DRAFT = DECISIONS + "EKO-4-02-changing-visits-adr0003-addendum-draft-2026-11-28.md"
EKO309_DRAFT = (
    DECISIONS + "EKO-3-09-duplicate-warnings-adr0002-adr0003-addendum-draft-2026-11-28.md"
)
NUMBERING = "**Numbering.** The draft and the EKO-4-02 code and tests name this control C43"
C44_HEADING = "**New control ADR-0003-C44**"


def tokens(text: str, name: str) -> list[str]:
    return re.findall(rf"(?<![0-9A-Za-z]){name}(?![0-9A-Za-z])", text, flags=re.IGNORECASE)


def text_of(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def adr_problems(text: str) -> list[str]:
    found = []
    if NUMBERING not in text:
        found.append("the Numbering paragraph is gone")
    if C44_HEADING not in text:
        found.append("the C44 heading is gone")
    return found


def draft_problems(text: str) -> list[str]:
    found = []
    if not tokens(text, "C43"):
        found.append("no C43 cited")
    if tokens(text, "C44"):
        found.append("C44 cited")
    return found


def test_k05_adr_0003_keeps_the_numbering_paragraph_and_the_c44_heading() -> None:
    assert adr_problems(text_of(ADR_0003)) == []


def test_k05_the_eko_4_02_draft_keeps_its_printed_c43() -> None:
    assert draft_problems(text_of(EKO402_DRAFT)) == []


def test_k05_the_eko_3_09_draft_keeps_c43_and_gains_no_c44() -> None:
    assert draft_problems(text_of(EKO309_DRAFT)) == []


def test_k05_contrast_the_check_reports_a_rewritten_record() -> None:
    kept = f"{C44_HEADING} x\n\n{NUMBERING}, because y.\n"
    assert adr_problems(kept) == []
    assert adr_problems(kept.replace(NUMBERING, "")) == ["the Numbering paragraph is gone"]
    assert adr_problems(NUMBERING) == ["the C44 heading is gone"]
    assert draft_problems("cites ADR-0003-C43.") == []
    assert draft_problems("cites ADR-0003-C44.") == ["no C43 cited", "C44 cited"]
    assert draft_problems("cites C43 and C44") == ["C44 cited"]
