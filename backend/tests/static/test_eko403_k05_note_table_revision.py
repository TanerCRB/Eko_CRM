"""EKO-4-03, revision 0012 (ADR-0004 *Expand -> deploy -> contract*; ADR-0005-C1 and the EKO-4-03
ADR-0005 addendum; ADR-0006; ADR-0002-C13; ADR-0003-C45; K-05's schema edge and K-06's expand
step): the revision only creates the note table, on 0011. `id` is a UUID with no sequence,
identity or default the database evaluates; `customer_id` is NOT NULL with a foreign key to the
customer, `visit_id` nullable with a foreign key to the visit, neither with a cascading action;
`created_at` carries its offset and, like every column, has no database default; there is no
owner and no `updated_at` column; it sets no timeout and writes no row; and its docstring gives
every column its ADR-0005 category.

The runtime halves: the schema read of
`tests/runtime/eko403/test_eko403_k05_notes_survive_a_cancelled_visit.py` and the upgrade of
`tests/runtime/eko403/test_eko403_k06_upgrade_rewrites_no_visit_or_customer.py`.
"""

import ast
import re
from pathlib import Path

from tests.static.test_eko302_k06_expand_revision import VERSIONS, assigned, calls, upgrade

COLUMNS = {
    "id": "not personal data",
    "customer_id": "PD-C4",
    "visit_id": "PD-C4",
    "author_subject": "PD-C4",
    "text": "PD-C3",
    "by_manager": "PD-C4",
    "created_at": "PD-C4",
}
NULLABLE = {"visit_id"}
LINKS = {"customer_id": "customer.id", "visit_id": "visit.id"}
CATEGORY_LINE = re.compile(
    r"^- (?P<columns>.+): (?P<category>PD-C[1-4]|not personal data)\b", re.MULTILINE
)
NOTE_COLUMN = re.compile(r"`note\.(?P<column>[a-z_]+)`")
ISSUED = re.compile(r"Identity|Sequence|autoincrement|gen_random_uuid|uuid", re.IGNORECASE)
DEFAULTS = ("server_default", "default", "server_onupdate", "onupdate", "computed", "identity")


def revision() -> Path:
    [found] = VERSIONS.glob("0012_*.py")
    return found


def categories(source: str) -> dict[str, str]:
    docstring = (ast.get_docstring(ast.parse(source)) or "").replace("\n  ", " ")
    found: dict[str, str] = {}
    for line in CATEGORY_LINE.finditer(docstring):
        for column in NOTE_COLUMN.finditer(line.group("columns")):
            found[column.group("column")] = line.group("category")
    return found


def _keywords(call: ast.Call) -> dict[str | None, ast.expr]:
    return {k.arg: k.value for k in call.keywords}


def _is_true(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is True


def _foreign_key(call: ast.Call) -> tuple[str, str]:
    local, remote = (ast.literal_eval(a) for a in call.args[:2])
    return ",".join(local), ",".join(remote)


def violations(source: str) -> list[str]:
    body = ast.Module(body=[upgrade(ast.parse(source))], type_ignores=[])
    problems = []
    used = {
        node.func.attr
        for node in ast.walk(body)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "op"
    }
    if used - {"create_table", "create_index", "f"}:
        problems.append(f"operations other than creating the table: {sorted(used)}")
    tables = calls(body, "create_table")
    if [ast.literal_eval(t.args[0]) for t in tables] != ["note"]:
        return [*problems, "not exactly one created table, note"]
    [table] = tables
    columns: dict[str, ast.Call] = {}
    keys: list[ast.Call] = []
    for item in table.args[1:]:
        if not isinstance(item, ast.Call):
            problems.append(f"not a column or constraint: {ast.unparse(item)}")
            continue
        kind = ast.unparse(item.func)
        if kind == "sa.Column":
            columns[ast.literal_eval(item.args[0])] = item
        elif kind == "sa.ForeignKeyConstraint":
            keys.append(item)
    if set(columns) != set(COLUMNS):
        problems.append(f"columns: {sorted(columns)}")
    for name, column in columns.items():
        keywords = _keywords(column)
        if _is_true(keywords.get("nullable")) != (name in NULLABLE):
            problems.append(f"{name}: nullable is not {name in NULLABLE}")
        for key in DEFAULTS:
            if key in keywords:
                problems.append(f"{name}: {key}")
        text = ast.unparse(column)
        if ISSUED.search(text.replace("sa.Uuid()", "")):
            problems.append(f"{name}: a database-issued value")
        if name == "created_at" and "DateTime(timezone=True)" not in text:
            problems.append("created_at: not an instant with its offset")
        if name in ("id", "customer_id", "visit_id") and "sa.Uuid()" not in text:
            problems.append(f"{name}: not a UUID")
        if name == "author_subject" and "collation='C'" not in text:
            problems.append("author_subject: not compared byte-wise")
    if {_foreign_key(k) for k in keys} != set(LINKS.items()) or len(keys) != len(LINKS):
        problems.append(f"foreign keys: {sorted(_foreign_key(k) for k in keys)}")
    for foreign in keys:
        for action in ("ondelete", "onupdate"):
            if action in _keywords(foreign):
                problems.append(f"foreign key: {action}")
    if re.search(r"timeout|now\(|SET |UPDATE |INSERT |DELETE ", ast.unparse(body), re.IGNORECASE):
        problems.append("a timeout, a clock or a row change in the revision")
    found = categories(source)
    for name, category in COLUMNS.items():
        if found.get(name) != category:
            problems.append(f"{name}: not categorised {category}")
    return problems


def test_k05_revision_0012_only_creates_the_note_table_on_0011() -> None:
    source = revision().read_text(encoding="utf-8")
    assert violations(source) == []
    assert assigned(source, "revision") == ["0012"]
    assert assigned(source, "down_revision") == ["0011"]


def test_k05_contrast_a_planted_cascade_default_nullable_link_or_missing_category_is_found() -> (
    None
):
    source = revision().read_text(encoding="utf-8")
    for link in ('["customer.id"],', '["visit.id"],'):
        cascade = source.replace(link, f'{link} ondelete="CASCADE",')
        assert cascade != source
        assert "foreign key: ondelete" in violations(cascade)
    clock = source.replace(
        'sa.Column("created_at", sa.DateTime(timezone=True), nullable=False)',
        'sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), '
        "nullable=False)",
    )
    assert clock != source
    assert "created_at: server_default" in violations(clock)
    nullable_customer = source.replace(
        'sa.Column("customer_id", sa.Uuid(), nullable=False)',
        'sa.Column("customer_id", sa.Uuid(), nullable=True)',
    )
    assert nullable_customer != source
    assert "customer_id: nullable is not False" in violations(nullable_customer)
    owner = source.replace(
        'sa.Column("text", sa.Text(), nullable=False),',
        'sa.Column("text", sa.Text(), nullable=False),\n'
        '        sa.Column("owner_subject", sa.Text(collation="C"), nullable=False),',
    )
    assert owner != source
    assert any(p.startswith("columns:") for p in violations(owner))
    uncategorised = source.replace("`note.text`", "`note.txt`")
    assert uncategorised != source
    assert "text: not categorised PD-C3" in violations(uncategorised)
    altering = source.replace(
        "def upgrade() -> None:\n",
        'def upgrade() -> None:\n    op.add_column("visit", sa.Column("last_note", sa.Text()))\n',
    )
    assert any("other than creating" in p for p in violations(altering))
