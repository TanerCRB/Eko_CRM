"""EKO-3-12 K-04, structural half: the EKO-3-09 K-06 carrier
(`tests/runtime/eko309/test_eko309_k06_a_warned_save_leaves_no_trace.py`) captures every logger at
DEBUG, `sqlalchemy.engine` included. Its capture sets no logger to a level other than DEBUG, no
line keeps `sqlalchemy.engine` records at INFO or above, and no text refers to #277.

Contrast: the carrier's capture as it stood before EKO-3-12 (the INFO exception and its #277
reference) fails the same check. The carrier's own tests passing is the runtime half.
"""

import ast

from tests.support.repo import REPO_ROOT

CARRIER = (
    REPO_ROOT
    / "backend"
    / "tests"
    / "runtime"
    / "eko309"
    / "test_eko309_k06_a_warned_save_leaves_no_trace.py"
)
CAPTURE = "every_logger_captured"
# The capture as merged by EKO-3-09 (#254 S-1 B), restated as the contrast.
INFO_EXCEPTION = '''
import logging


def every_logger_captured(caplog):
    """Every listed logger at DEBUG but `sqlalchemy.engine`, at INFO (#254 S-1 B; #277)."""
    caplog.set_level(logging.DEBUG)
    for name in logging.root.manager.loggerDict:
        level = logging.INFO if name.startswith("sqlalchemy.engine") else logging.DEBUG
        caplog.set_level(level, logger=name)


def captured(records):
    assert not any(r.levelno < logging.INFO for r in records)
'''


def _is_debug(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "DEBUG"
        and isinstance(node.value, ast.Name)
        and node.value.id == "logging"
    )


def problems(text: str) -> list[str]:
    found = []
    if "#277" in text:
        found.append("a reference to #277")
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "INFO":
            found.append(f"line {node.lineno}: logging.INFO, an exception to the DEBUG capture")
    captures = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == CAPTURE]
    if len(captures) != 1:
        return [*found, f"{CAPTURE} is not defined once"]
    calls = [
        n
        for n in ast.walk(captures[0])
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "set_level"
    ]
    if not calls:
        found.append(f"{CAPTURE} sets no level")
    for call in calls:
        level = call.args[0] if call.args else None
        if level is None or not _is_debug(level):
            found.append(f"line {call.lineno}: a level other than logging.DEBUG")
    return found


def test_k04_the_carrier_captures_every_logger_at_debug() -> None:
    assert problems(CARRIER.read_text(encoding="utf-8")) == []


def test_k04_contrast_the_info_exception_fails_the_check() -> None:
    found = problems(INFO_EXCEPTION)
    assert "a reference to #277" in found
    assert any("logging.INFO" in problem for problem in found)
    assert any("a level other than logging.DEBUG" in problem for problem in found)
