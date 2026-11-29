"""EKO-4-02 K-06, static half (ADR-0004 *Expand -> deploy -> contract* and its addendum of
2026-11-26 "An expand step adding a record state"; ADR-0002-C13; ADR-0005-C1, PD-C4): revision
0011, on 0010, only adds `visit.moved` and `visit.cancelled`, each a boolean NOT NULL with the
constant default `false`, so an `INSERT` naming neither (EKO-4-01's) stores a visit that is not
Moved and not Cancelled; no other default (none the database evaluates from its clock), no column
that could hold Planned or Held, no timeout and no row written; and its docstring gives both
PD-C4.

The runtime halves: `tests/runtime/eko402/test_eko402_k06_upgrade_rewrites_no_visit.py` (rows
planted at 0010 read back unchanged) and the amended no-state-column test of
`tests/runtime/eko401/test_eko401_k05_state_derived_from_the_clock.py`.
"""

import ast
import re
from pathlib import Path

from tests.static.test_eko302_k06_expand_revision import VERSIONS, assigned, calls, upgrade
from tests.static.test_eko401_k01_visit_table_revision import categories

EXPECTED = {"moved", "cancelled"}
CONSTANT_FALSE = "sa.false()"


def revision() -> Path:
    [found] = VERSIONS.glob("0011_*.py")
    return found


def added_columns(source: str) -> dict[str, ast.Call]:
    """Column name -> its `sa.Column(...)` call, for every `op.add_column` on `visit`."""
    body = ast.Module(body=[upgrade(ast.parse(source))], type_ignores=[])
    added: dict[str, ast.Call] = {}
    for call in calls(body, "add_column"):
        table, column = call.args
        if not (isinstance(table, ast.Constant) and table.value == "visit"):
            added[f"{ast.unparse(table)}.?"] = call
            continue
        assert isinstance(column, ast.Call)
        name = column.args[0]
        assert isinstance(name, ast.Constant) and isinstance(name.value, str)
        added[name.value] = column
    return added


def violations(source: str) -> list[str]:
    body = ast.Module(body=[upgrade(ast.parse(source))], type_ignores=[])
    problems = []
    added = added_columns(source)
    if set(added) != EXPECTED:
        problems.append(f"columns added: {sorted(added)}")
    for name, column in added.items():
        keywords = {k.arg: k.value for k in column.keywords}
        nullable = keywords.get("nullable")
        if not (isinstance(nullable, ast.Constant) and nullable.value is False):
            problems.append(f"{name}: not nullable=False")
        default = keywords.get("server_default")
        if default is None or ast.unparse(default) != CONSTANT_FALSE:
            problems.append(f"{name}: not the constant default false")
        for key in ("default", "server_onupdate", "onupdate", "computed", "identity"):
            if key in keywords:
                problems.append(f"{name}: {key}")
        if len(column.args) < 2 or ast.unparse(column.args[1]) != "sa.Boolean()":
            problems.append(f"{name}: not a boolean")
    used = {
        node.func.attr
        for node in ast.walk(body)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "op"
    }
    if used - {"add_column"}:
        problems.append(f"operations other than expand: {sorted(used)}")
    if re.search(r"timeout|now\(|SET |UPDATE |INSERT |DELETE ", ast.unparse(body), re.IGNORECASE):
        problems.append("a timeout, a clock or a row change in the revision")
    found = categories(source)
    for name in sorted(EXPECTED):
        if found.get(name) != "PD-C4":
            problems.append(f"{name}: not categorised PD-C4")
    return problems


def test_k06_revision_0011_adds_only_moved_and_cancelled_on_0010() -> None:
    source = revision().read_text(encoding="utf-8")
    assert violations(source) == []
    assert assigned(source, "revision") == ["0011"]
    assert assigned(source, "down_revision") == ["0010"]


def test_k06_contrast_a_planted_state_column_backfill_clock_or_missing_category_is_found() -> None:
    source = revision().read_text(encoding="utf-8")
    held = source.replace(
        "def upgrade() -> None:\n",
        "def upgrade() -> None:\n"
        '    op.add_column("visit", sa.Column("held", sa.Boolean(), nullable=False,'
        " server_default=sa.false()))\n",
    )
    assert any(p.startswith("columns added") for p in violations(held))
    backfill = source.replace(
        "def upgrade() -> None:\n",
        'def upgrade() -> None:\n    op.execute("UPDATE visit SET cancelled = true")\n',
    )
    assert any("expand" in p or "row change" in p for p in violations(backfill))
    assert CONSTANT_FALSE in source
    clock = source.replace(CONSTANT_FALSE, 'sa.text("now() < ends_at")', 1)
    assert any("constant default" in p for p in violations(clock))
    no_default = source.replace(f", server_default={CONSTANT_FALSE}", "", 1)
    assert no_default != source
    assert any("constant default" in p for p in violations(no_default))
    nullable = source.replace("nullable=False", "nullable=True", 1)
    assert any("nullable" in p for p in violations(nullable))
    uncategorised = source.replace("`visit.cancelled`", "`visit.canceled`")
    assert uncategorised != source
    assert "cancelled: not categorised PD-C4" in violations(uncategorised)
    elsewhere = source.replace('"visit", sa.Column("moved"', '"customer", sa.Column("moved"', 1)
    assert elsewhere != source
    assert any(p.startswith("columns added") for p in violations(elsewhere))
