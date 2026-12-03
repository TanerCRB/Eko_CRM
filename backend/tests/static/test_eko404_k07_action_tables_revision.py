"""EKO-4-04, revision 0013 (ADR-0004 *Expand -> deploy -> contract*; ADR-0005-C1 and the EKO-4-04
ADR-0005 addendum, ADR-0005-C26; ADR-0006; ADR-0002-C13; the EKO-4-04 addendum's ADR-0003-C47;
K-07's "the new revision only adds tables" and K-05's "Overdue is never stored"): the revision
only creates the `action` and `action_status_change` tables, on 0012. Every identifier is a UUID
with no sequence, identity or default the database evaluates; every link is NOT NULL with a
foreign key and no cascading action, so erasure finds every action by its customer and its note
and every status change by its action; every instant carries its offset and, like every column,
has no database default; no column holds Overdue; it sets no timeout and writes no row; and its
docstring gives every column its ADR-0005 category.

The runtime half: `tests/runtime/eko404/test_eko404_k07_upgrade_adds_only_the_action_tables.py`.
"""

import ast
import re
from pathlib import Path

from tests.static.test_eko302_k06_expand_revision import VERSIONS, assigned, calls, upgrade

COLUMNS = {
    "action": {
        "id": "not personal data",
        "note_id": "PD-C4",
        "customer_id": "PD-C4",
        "owner_subject": "PD-C4",
        "author_subject": "PD-C4",
        "description": "PD-C3",
        "due_date": "PD-C4",
        "status": "PD-C4",
        "by_manager": "PD-C4",
        "created_at": "PD-C4",
    },
    "action_status_change": {
        "id": "not personal data",
        "action_id": "PD-C4",
        "position": "PD-C4",
        "from_status": "PD-C4",
        "to_status": "PD-C4",
        "changer_subject": "PD-C4",
        "by_manager": "PD-C4",
        "changed_at": "PD-C4",
    },
}
NULLABLE = {("action", "due_date")}
LINKS = {
    "action": {("note_id", "note.id"), ("customer_id", "customer.id")},
    "action_status_change": {("action_id", "action.id")},
}
UUIDS = {"id", "note_id", "customer_id", "action_id"}
INSTANTS = {"created_at", "changed_at"}
SUBJECTS = {"owner_subject", "author_subject", "changer_subject"}
CATEGORY_LINE = re.compile(
    r"^- (?P<columns>.+): (?P<category>PD-C[1-4]|not personal data)\b", re.MULTILINE
)
COLUMN = re.compile(r"`(?P<table>action|action_status_change)\.(?P<column>[a-z_]+)`")
ISSUED = re.compile(r"Identity|Sequence|autoincrement|gen_random_uuid|uuid", re.IGNORECASE)
DEFAULTS = ("server_default", "default", "server_onupdate", "onupdate", "computed", "identity")


def revision() -> Path:
    [found] = VERSIONS.glob("0013_*.py")
    return found


def categories(source: str) -> dict[tuple[str, str], str]:
    docstring = (ast.get_docstring(ast.parse(source)) or "").replace("\n  ", " ")
    found: dict[tuple[str, str], str] = {}
    for line in CATEGORY_LINE.finditer(docstring):
        for column in COLUMN.finditer(line.group("columns")):
            found[(column.group("table"), column.group("column"))] = line.group("category")
    return found


def _keywords(call: ast.Call) -> dict[str | None, ast.expr]:
    return {k.arg: k.value for k in call.keywords}


def _is_true(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is True


def _foreign_key(call: ast.Call) -> tuple[str, str]:
    local, remote = (ast.literal_eval(a) for a in call.args[:2])
    return ",".join(local), ",".join(remote)


def _table_problems(table: str, created: ast.Call) -> list[str]:
    problems = []
    columns: dict[str, ast.Call] = {}
    keys: list[ast.Call] = []
    for item in created.args[1:]:
        if not isinstance(item, ast.Call):
            problems.append(f"{table}: not a column or constraint: {ast.unparse(item)}")
            continue
        kind = ast.unparse(item.func)
        if kind == "sa.Column":
            columns[ast.literal_eval(item.args[0])] = item
        elif kind == "sa.ForeignKeyConstraint":
            keys.append(item)
    if set(columns) != set(COLUMNS[table]):
        problems.append(f"{table} columns: {sorted(columns)}")
    for name, column in columns.items():
        keywords = _keywords(column)
        nullable = (table, name) in NULLABLE
        if _is_true(keywords.get("nullable")) != nullable:
            problems.append(f"{table}.{name}: nullable is not {nullable}")
        for key in DEFAULTS:
            if key in keywords:
                problems.append(f"{table}.{name}: {key}")
        text = ast.unparse(column)
        if ISSUED.search(text.replace("sa.Uuid()", "")):
            problems.append(f"{table}.{name}: a database-issued value")
        if name in INSTANTS and "DateTime(timezone=True)" not in text:
            problems.append(f"{table}.{name}: not an instant with its offset")
        if name in UUIDS and "sa.Uuid()" not in text:
            problems.append(f"{table}.{name}: not a UUID")
        if name in SUBJECTS and "collation='C'" not in text:
            problems.append(f"{table}.{name}: not compared byte-wise")
        if name == "due_date" and "sa.Date()" not in text:
            problems.append(f"{table}.due_date: not a calendar date")
        if "overdue" in name:
            problems.append(f"{table}.{name}: Overdue stored")
    found = {_foreign_key(k) for k in keys}
    if found != LINKS[table] or len(keys) != len(LINKS[table]):
        problems.append(f"{table} foreign keys: {sorted(found)}")
    for foreign in keys:
        for action in ("ondelete", "onupdate"):
            if action in _keywords(foreign):
                problems.append(f"{table} foreign key: {action}")
    return problems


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
        problems.append(f"operations other than creating the tables: {sorted(used)}")
    tables = {ast.literal_eval(t.args[0]): t for t in calls(body, "create_table")}
    if sorted(tables) != sorted(COLUMNS) or len(calls(body, "create_table")) != len(COLUMNS):
        return [*problems, f"not exactly the two action tables: {sorted(tables)}"]
    for table, created in tables.items():
        problems += _table_problems(table, created)
    if re.search(r"timeout|now\(|SET |UPDATE |INSERT |DELETE ", ast.unparse(body), re.IGNORECASE):
        problems.append("a timeout, a clock or a row change in the revision")
    found = categories(source)
    for table, columns in COLUMNS.items():
        for name, category in columns.items():
            if found.get((table, name)) != category:
                problems.append(f"{table}.{name}: not categorised {category}")
    return problems


def test_k07_revision_0013_only_creates_the_action_tables_on_0012() -> None:
    source = revision().read_text(encoding="utf-8")
    assert violations(source) == []
    assert assigned(source, "revision") == ["0013"]
    assert assigned(source, "down_revision") == ["0012"]


def test_k07_contrast_a_planted_cascade_default_overdue_nullable_link_or_alter_is_found() -> None:
    source = revision().read_text(encoding="utf-8")
    for link in ('["note.id"],', '["customer.id"],', '["action.id"],'):
        cascade = source.replace(link, f'{link} ondelete="CASCADE",')
        assert cascade != source, link
        assert any(p.endswith("foreign key: ondelete") for p in violations(cascade)), link
    clock = source.replace(
        'sa.Column("created_at", sa.DateTime(timezone=True), nullable=False)',
        'sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), '
        "nullable=False)",
    )
    assert clock != source
    assert "action.created_at: server_default" in violations(clock)
    overdue = source.replace(
        'sa.Column("due_date", sa.Date(), nullable=True),',
        'sa.Column("due_date", sa.Date(), nullable=True),\n'
        '        sa.Column("overdue", sa.Boolean(), nullable=False),',
    )
    assert overdue != source
    assert "action.overdue: Overdue stored" in violations(overdue)
    nullable_note = source.replace(
        'sa.Column("note_id", sa.Uuid(), nullable=False)',
        'sa.Column("note_id", sa.Uuid(), nullable=True)',
    )
    assert nullable_note != source
    assert "action.note_id: nullable is not False" in violations(nullable_note)
    uncategorised = source.replace("`action.description`", "`action.desc`")
    assert uncategorised != source
    assert "action.description: not categorised PD-C3" in violations(uncategorised)
    altering = source.replace(
        "def upgrade() -> None:\n",
        'def upgrade() -> None:\n    op.add_column("note", sa.Column("actions", sa.Integer()))\n',
    )
    assert any("other than creating" in p for p in violations(altering))
