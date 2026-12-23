"""EKO-1-47 (#128): a revision identifier takes one form; the code's tree read refuses any other.

The rule (`schema_revision.REVISION_IDENTIFIER`): ASCII letters, digits and underscores, 1 to 32
characters. Every identifier the code's tree holds reaches the plain-text refusal lines, so a file
declaring one outside the rule refuses the whole tree, naming the file and never the identifier.
Planted violations prove the check; the contrasts prove the shipped tree, the test-only revisions
and an identifier at the length limit pass. K-03: rows read from `alembic_version` are shown
bounded in the same refusal lines.
"""

import shutil
from pathlib import Path

import pytest

from app.data.schema_revision import (
    NAMED_ROWS,
    REVISION_IDENTIFIER,
    DatabaseRevision,
    RevisionRefused,
    RevisionTree,
    check_migratable,
    check_servable,
    code_tree,
    tree_from_files,
)
from tests.support.repo import REPO_ROOT

VERSIONS = REPO_ROOT / "backend" / "migrations" / "versions"
FIXTURE_REVISIONS = REPO_ROOT / "backend" / "tests" / "runtime" / "revisions"
PLANTED = "t_planted.py"

BAD_IDENTIFIERS = {
    "newline": "t_bad\nmigrate refused: forged line",
    "carriage-return": "t_bad\rforged",
    "terminal-escape": "t_bad\x1b[2J",
    "nul": "t_bad\x00",
    "hyphen": "t-bad",
    "space": "t bad",
    "non-ascii-letter": "t_ład",
    "non-ascii-digit": "t_٣",
    "empty": "",
    "too-long": "t" * 33,
}


def revision_file(revision: str, parent: str | None) -> str:
    return (
        f"revision: str = {revision!r}\n"
        f"down_revision: str | None = {parent!r}\n"
        "branch_labels = None\n"
        "depends_on = None\n"
    )


def shipped_plus(root: Path, content: str) -> Path:
    versions = root / "versions"
    versions.mkdir()
    for path in sorted(VERSIONS.glob("*.py")):
        shutil.copyfile(path, versions / path.name)
    (versions / PLANTED).write_text(content, encoding="utf-8")
    return versions


@pytest.mark.parametrize("case", sorted(BAD_IDENTIFIERS))
def test_eko147_k01_revision_outside_the_rule_refuses_the_tree(tmp_path: Path, case: str) -> None:
    bad = BAD_IDENTIFIERS[case]
    versions = shipped_plus(tmp_path, revision_file(bad, code_tree().head))
    with pytest.raises(RevisionRefused) as refused:
        tree_from_files(versions)
    message = str(refused.value)
    assert message.startswith(f"{PLANTED!a}: a revision identifier outside"), message
    if bad:
        assert bad not in message, message
    assert "\n" not in message and "\r" not in message and "\x1b" not in message, message


@pytest.mark.parametrize("case", sorted(BAD_IDENTIFIERS))
def test_eko147_k01_parent_outside_the_rule_refuses_the_tree(tmp_path: Path, case: str) -> None:
    bad = BAD_IDENTIFIERS[case]
    versions = shipped_plus(tmp_path, revision_file("t_planted", bad))
    with pytest.raises(RevisionRefused) as refused:
        tree_from_files(versions)
    message = str(refused.value)
    assert message.startswith(f"{PLANTED!a}: a revision identifier outside"), message
    if bad:
        assert bad not in message, message


def test_eko147_k01_contrast_identifier_at_the_limit_is_read(tmp_path: Path) -> None:
    limit = "t_" + "9" * 30
    assert len(limit) == 32
    versions = shipped_plus(tmp_path, revision_file(limit, code_tree().head))
    assert tree_from_files(versions) == RevisionTree((*code_tree().revisions, limit))


def test_eko147_k01_contrast_every_letter_digit_and_underscore_is_read(tmp_path: Path) -> None:
    alphabet = ("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz", "_01234_56789")
    for index, identifier in enumerate(alphabet):
        # Indexed directories: the two letter cases name one directory on Windows.
        root = tmp_path / str(index)
        root.mkdir()
        versions = shipped_plus(root, revision_file(identifier, code_tree().head))
        assert tree_from_files(versions).head == identifier


def test_eko147_k01_contrast_the_shipped_tree_and_the_test_revisions_follow_the_rule() -> None:
    assert code_tree().revisions
    for revision in code_tree().revisions:
        assert REVISION_IDENTIFIER.fullmatch(revision), revision
    declared = [
        line.split("=", 1)[1].strip().strip("\"'")
        for path in sorted(FIXTURE_REVISIONS.glob("*.py"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.startswith(("revision", "down_revision")) and "None" not in line.split("=", 1)[1]
    ]
    assert declared
    for identifier in declared:
        assert REVISION_IDENTIFIER.fullmatch(identifier), identifier


def test_eko147_k01_edge_the_rule_is_a_full_match_not_a_prefix() -> None:
    assert REVISION_IDENTIFIER.fullmatch("t_ok")
    assert REVISION_IDENTIFIER.fullmatch("t_ok\n") is None
    assert REVISION_IDENTIFIER.fullmatch("t_ok;rm") is None


def test_eko147_k01_edge_a_file_without_a_revision_still_names_only_the_file(
    tmp_path: Path,
) -> None:
    versions = shipped_plus(tmp_path, "X = 1\n")
    with pytest.raises(RevisionRefused) as refused:
        tree_from_files(versions)
    assert str(refused.value) == f"{PLANTED!a}: no single revision and parent"


# The database-read side (security review finding 1): `alembic_version` rows reach the same
# plain-text refusal lines, and a row an older release, a restore or a manual stamp wrote is not
# bound by the tree's rule, so the refusal shows each row bounded and names at most NAMED_ROWS.


@pytest.mark.parametrize("case", sorted(set(BAD_IDENTIFIERS) - {"empty"}))
def test_eko147_k03_database_row_outside_the_rule_is_shown_escaped(case: str) -> None:
    bad = BAD_IDENTIFIERS[case]
    with pytest.raises(RevisionRefused) as refused:
        check_servable(DatabaseRevision((bad,), None), code_tree())
    message = str(refused.value)
    if not (bad.isascii() and bad.isprintable()):
        assert bad not in message, message
    assert message.isascii() and message.isprintable(), message
    assert ascii(bad)[:40] in message, message


def test_eko147_k03_contrast_row_in_the_rule_is_named_as_it_is() -> None:
    with pytest.raises(RevisionRefused) as refused:
        check_servable(DatabaseRevision(("0001",), None), code_tree())
    assert str(refused.value) == (
        f"database revision 0001 is older than the code's head ({code_tree().head})"
    )


def test_eko147_k03_edge_many_rows_are_cut_to_named_rows() -> None:
    rows = tuple(f"r{index}" for index in range(NAMED_ROWS + 4))
    with pytest.raises(RevisionRefused) as refused:
        check_migratable(DatabaseRevision(rows, None), code_tree())
    message = str(refused.value)
    assert message.startswith("database revision " + ", ".join(rows[:NAMED_ROWS]) + " and 4 more")
    assert rows[NAMED_ROWS] not in message, message


def test_eko147_k03_edge_exactly_named_rows_has_no_remainder() -> None:
    rows = tuple(f"r{index}" for index in range(NAMED_ROWS))
    with pytest.raises(RevisionRefused) as refused:
        check_migratable(DatabaseRevision(rows, None), code_tree())
    # The placement text itself says "more than one row": the rows are followed by it directly.
    assert "database revision " + ", ".join(rows) + " is " in str(refused.value)
