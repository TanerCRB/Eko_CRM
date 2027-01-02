"""ADR-0003-C35 (addendum of EKO-3-01, section 2; restated by the addendum of EKO-3-08): every
function under `backend/app/data/` that reads or changes rows of an owned table takes a visibility
scope as a required parameter with no default, or is on the closed system-read list held here,
and no module outside `backend/app/data/` refers to an owned table. A listed function returns no
column of an owned table and is reached from no module under `backend/app/api/` or
`backend/app/auth/`.

A function refers to an owned table when its body names an owned model or table, or names a
module-level value or function of its own module that does; the closure is taken to a fixed
point, so a helper or a column tuple cannot launder the reference. Each check returns the
violations it finds, so a planted source shows it failing.
"""

import ast
import re
from collections.abc import Mapping

# EKO-4-01 (ADR-0003-C42): the visit table is an owned table, its owner its own `owner_subject`.
# EKO-4-03 (ADR-0003-C45): the note table is an owned table, its owner its customer's owner.
# EKO-4-04 (ADR-0003-C47): the action table and its status-history table are owned tables, their
# scope owner the action's customer's owner.
OWNED_MODELS = frozenset(
    {
        "CustomerRow",
        "CustomerContactRow",
        "VisitRow",
        "NoteRow",
        "ActionRow",
        "ActionStatusChangeRow",
    }
)
OWNED_TABLES = frozenset(
    {"customer", "customer_contact", "visit", "note", "action", "action_status_change"}
)
# Owned table names that are also the name of a field of another record (the customer contact's
# `note`, CUS-1, since EKO-3-01, a request field outside `data` and a contact column inside it):
# the bare name, quoted or as an identifier, is not counted as a reference to the table; its model
# name and every SQL form still are.
FIELD_NAMED_TABLES = frozenset({"note"})
_NAMED_TABLES = OWNED_TABLES - FIELD_NAMED_TABLES
SCOPE_TYPES = frozenset({"VisibilityScope", "OwnedBy", "AllRecords"})
SCOPE_PARAMETER = "scope"
# ADR-0003 addendum of EKO-3-08 (Q-2 A): the closed system-read list, `path:function`. Adding an
# entry is a gate-1 decision of the task that adds it, on the Architect's impact map.
SYSTEM_READS = frozenset({"backend/app/data/staff.py:delete_unreferenced_copies"})
# ADR-0003 addendum of EKO-5-02 (Q-A1 A, ADR-0003-C35 restated): the closed calendar-sync read
# list, `path:function`. A listed function reads, by one visit named by a job's event record or for
# the worker's own queueing, only the columns of `CALENDAR_SYNC_COLUMNS`, writes no row of an owned
# table, takes no scope, and is reached only from the worker's job code. Adding an entry is a
# gate-1 decision of the task that adds it.
CALENDAR_SYNC_READS = frozenset(
    {
        "backend/app/data/calendar_events.py:read_sync_visit",
        "backend/app/data/calendar_events.py:end_stopped_jobs",
        "backend/app/data/calendar_events.py:queue_unmirrored_visits",
        # The ADR-0003 addendum of EKO-5-03 (Q-A7 A, ADR-0003-C35 restated): one read by one
        # owner's subject and two writes by one visit's identifier.
        "backend/app/data/calendar_events.py:read_owner_events",
        "backend/app/data/calendar_events.py:apply_provider_times",
        "backend/app/data/calendar_events.py:record_awaiting_decision",
        # EKO-4-11 (#393): the customer's archived state and owner, judged under a customer lock by
        # one visit's identifier before a create is sent; it writes no owned row.
        "backend/app/data/calendar_events.py:create_sent",
        # EKO-5-06 (#380): the visits earlier reassignments marked; it writes no owned row.
        "backend/app/data/calendar_events.py:move_marked_visits",
    }
)
# The owned columns a calendar-sync function may name: the visit's owner, times, own address and
# cancelled state, its customer's archived state, name and address (never the voivodeship or
# county), the primary contact's phone, and the keys that join them.
CALENDAR_SYNC_COLUMNS = frozenset(
    {
        "VisitRow.id", "VisitRow.customer_id", "VisitRow.owner_subject", "VisitRow.starts_at",
        "VisitRow.ends_at", "VisitRow.own_address", "VisitRow.cancelled",
        "CustomerRow.id", "CustomerRow.archived_at",
        "CustomerRow.name", "CustomerRow.street", "CustomerRow.postal_code",
        "CustomerRow.town", "CustomerRow.country",
        "CustomerContactRow.customer_id", "CustomerContactRow.kind",
        "CustomerContactRow.is_primary", "CustomerContactRow.value",
    }
)  # fmt: skip
# EKO-4-11 (#393): the only listed function that names the customer's owner, and all it may name.
CUSTOMER_JUDGEMENTS: dict[str, frozenset[str]] = {
    "create_sent": frozenset(
        {
            "VisitRow.id", "VisitRow.customer_id", "VisitRow.owner_subject",
            "CustomerRow.id", "CustomerRow.owner_subject", "CustomerRow.archived_at",
        }
    ),
}  # fmt: skip
# D-16 on #329, as later addenda extend it: the list is exactly these functions. Only the worker
# sweeps may read without a by-one-visit filter; they return a count or identifiers, never a row.
CALENDAR_SYNC_NAMES = frozenset(
    {
        "read_sync_visit", "end_stopped_jobs", "queue_unmirrored_visits",
        "read_owner_events", "apply_provider_times", "record_awaiting_decision",
        "create_sent", "move_marked_visits",
    }
)  # fmt: skip
WHOLE_TABLE_READS = frozenset({"end_stopped_jobs", "queue_unmirrored_visits", "move_marked_visits"})
# EKO-5-03 (Q-A7 A): the by-owner read filters on one owner's subject and names no customer column:
# only these visit columns.
BY_OWNER_READS: dict[str, frozenset[str]] = {
    "read_owner_events": frozenset(
        {
            "VisitRow.id", "VisitRow.owner_subject", "VisitRow.starts_at", "VisitRow.ends_at",
            "VisitRow.cancelled", "VisitRow.moved", "VisitRow.awaiting_decision",
        }
    ),
}  # fmt: skip
# EKO-5-03 (Q-A7 A): the only listed functions that write an owned row, each by one visit's
# identifier: the visit columns each may write, and the visit columns each may name. The owner
# column is named only in the locked select's owner condition (amendment of 2026-12-14, S-01);
# `NAMED_WRITES` never lets either write it.
NAMED_WRITES: dict[str, frozenset[str]] = {
    "apply_provider_times": frozenset({"starts_at", "ends_at", "moved"}),
    "record_awaiting_decision": frozenset({"awaiting_decision"}),
}
NAMED_WRITE_COLUMNS = frozenset(
    {
        "VisitRow.id", "VisitRow.cancelled", "VisitRow.awaiting_decision", "VisitRow.ends_at",
        "VisitRow.starts_at", "VisitRow.moved", "VisitRow.owner_subject",
    }
)  # fmt: skip
# The names a whole-table read's return annotation may hold: a count, or identifiers.
IDENTIFIER_RETURNS = frozenset(
    {"int", "UUID", "uuid", "list", "Sequence", "tuple", "frozenset", "set"}
)
# Calls and attributes whose result is a row or a mapping, never a count or an identifier.
ROW_RESULTS = frozenset(
    {"first", "one", "one_or_none", "fetchone", "fetchall", "mappings", "_asdict", "_mapping",
     "dict", "all"}
)  # fmt: skip
WRITE_CALLS = frozenset({"insert", "update", "delete"})
DATA_PREFIX = "backend/app/data/"
# The model module defines the owned tables; it holds no function that reads or changes them.
MODELS_MODULE = "backend/app/data/models.py"

_TABLES = "|".join(sorted(OWNED_TABLES))
SQL_REFERENCE = re.compile(
    r"\b(?:FROM|JOIN|INTO|UPDATE|TABLE)\s+\"?(?:" + _TABLES + r")\b", re.IGNORECASE
)
OUTSIDE_REFERENCES = (
    re.compile(r"\b(?:" + "|".join(sorted(OWNED_MODELS)) + r")\b"),
    re.compile(r"[\"'](?:" + "|".join(sorted(_NAMED_TABLES)) + r")[\"']"),
    SQL_REFERENCE,
)


def _names(node: ast.AST) -> set[str]:
    found: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            found.add(child.id)
        elif isinstance(child, ast.Attribute):
            found.add(child.attr)
        elif isinstance(child, ast.Constant) and isinstance(child.value, str):
            if child.value in _NAMED_TABLES or SQL_REFERENCE.search(child.value):
                found.add("customer")
        elif isinstance(child, ast.alias):
            found.add((child.asname or child.name).rsplit(".", 1)[-1])
            found.add(child.name.rsplit(".", 1)[-1])
    return found


def _functions(tree: ast.Module) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    return [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]


def _module_bindings(tree: ast.Module) -> dict[str, ast.AST]:
    """Module-level names and what they are bound to: assignments, functions and classes."""
    bound: dict[str, ast.AST] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                for name in ast.walk(target):
                    if isinstance(name, ast.Name):
                        bound[name.id] = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.value is not None:
                bound[node.target.id] = node.value
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            bound[node.name] = node
    return bound


def _tainted(tree: ast.Module) -> set[str]:
    """Owned names, and every module-level name or method whose definition reaches one."""
    tainted = set(OWNED_MODELS | _NAMED_TABLES)
    bindings = _module_bindings(tree)
    methods = {
        f.name: f
        for c in tree.body
        if isinstance(c, ast.ClassDef)
        for f in c.body
        if isinstance(f, ast.FunctionDef | ast.AsyncFunctionDef)
    }
    candidates = {**methods, **bindings}
    changed = True
    while changed:
        changed = False
        for name, node in candidates.items():
            if name not in tainted and _names(node) & tainted:
                tainted.add(name)
                changed = True
    return tainted


def _scope_parameter(function: ast.FunctionDef | ast.AsyncFunctionDef) -> str | None:
    """Why the function's `scope` parameter does not qualify, or None when it does."""
    arguments = function.args
    positional = [*arguments.posonlyargs, *arguments.args]
    defaults: dict[str, ast.expr | None] = dict.fromkeys(a.arg for a in positional)
    for argument, default in zip(positional[len(positional) - len(arguments.defaults) :],
                                 arguments.defaults, strict=True):  # fmt: skip
        defaults[argument.arg] = default
    for keyword, keyword_default in zip(arguments.kwonlyargs, arguments.kw_defaults, strict=True):
        defaults[keyword.arg] = keyword_default
    every = {a.arg: a for a in [*positional, *arguments.kwonlyargs]}
    scope = every.get(SCOPE_PARAMETER)
    if scope is None:
        return "no scope parameter"
    if defaults[SCOPE_PARAMETER] is not None:
        return "the scope parameter has a default"
    if scope.annotation is None or not _names(scope.annotation) & SCOPE_TYPES:
        return "the scope parameter is not typed as a visibility scope"
    return None


def unscoped_functions(
    files: Mapping[str, str],
    system_reads: frozenset[str] = SYSTEM_READS,
    calendar_sync_reads: frozenset[str] = CALENDAR_SYNC_READS,
) -> list[str]:
    """`path:function: reason` for every function under `data` that reaches an owned table
    without a required, typed scope parameter and is on neither closed list."""
    problems = []
    for path, text in sorted(files.items()):
        if not path.startswith(DATA_PREFIX) or not path.endswith(".py") or path == MODELS_MODULE:
            continue
        tree = ast.parse(text)
        tainted = _tainted(tree)
        for function in _functions(tree):
            if not _names(function) & tainted:
                continue
            if f"{path}:{function.name}" in system_reads | calendar_sync_reads:
                continue
            reason = _scope_parameter(function)
            if reason is not None:
                problems.append(f"{path}:{function.name}: {reason}")
    return problems


# Calls whose arguments become the columns a statement returns.
COLUMN_CALLS = frozenset({"select", "returning", "add_columns", "with_only_columns", "column"})
LAYERS_THAT_MUST_NOT_REACH = ("backend/app/api/", "backend/app/auth/")


def _called(node: ast.Call) -> str:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return ""


def _returned_columns(function: ast.FunctionDef | ast.AsyncFunctionDef, tainted: set[str]) -> str:
    """Why the listed function may return a column of an owned table, or "" when it does not."""
    for node in ast.walk(function):
        if isinstance(node, ast.Call) and _called(node) in COLUMN_CALLS:
            arguments = [*node.args, *(k.value for k in node.keywords)]
            if any(_names(a) & tainted for a in arguments):
                return f"`{_called(node)}` names an owned table"
        elif isinstance(node, ast.Return) and node.value is not None:
            if _names(node.value) & tainted:
                return "it returns a value naming an owned table"
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if SQL_REFERENCE.search(node.value):
                return "raw SQL names an owned table"
    return ""


def _module_name(path: str) -> str:
    dotted = path.removeprefix("backend/").removesuffix(".py").removesuffix("/__init__")
    return dotted.replace("/", ".")


def _imported(tree: ast.Module) -> set[str]:
    """Every module an import statement may bind, `from a import b` read as `a` and `a.b`."""
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found |= {f"{node.module}.{alias.name}" for alias in node.names}
    return found


def _names_function(tree: ast.Module, name: str) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.alias) and name in (node.name.rsplit(".", 1)[-1], node.asname):
            return True
        if isinstance(node, ast.Attribute) and node.attr == name:
            return True
        if isinstance(node, ast.Name) and node.id == name:
            return True
    return False


def _reached(
    start: ast.Module, trees: Mapping[str, ast.Module], modules: Mapping[str, str]
) -> set[str]:
    """The paths of every application module `start` imports, directly or through others."""
    seen: set[str] = set()
    pending = [m for m in _imported(start) if m in modules]
    while pending:
        module = pending.pop()
        if module in seen:
            continue
        seen.add(module)
        pending += [m for m in _imported(trees[modules[module]]) if m in modules]
    return {modules[m] for m in seen}


def system_read_problems(
    files: Mapping[str, str], system_reads: frozenset[str] = SYSTEM_READS
) -> list[str]:
    """`path: reason` for a listed function that is missing, that may return a column of an
    owned table, or that a module under `backend/app/api/` or `backend/app/auth/` reaches: by
    naming it, or by importing, directly or through other modules, a module that names it."""
    problems = []
    trees = {
        path: ast.parse(text)
        for path, text in sorted(files.items())
        if path.startswith("backend/app/") and path.endswith(".py")
    }
    modules = {_module_name(path): path for path in trees}
    for entry in sorted(system_reads):
        path, _, name = entry.partition(":")
        if path not in trees:
            continue
        found = [f for f in _functions(trees[path]) if f.name == name]
        if not found:
            problems.append(f"{entry}: the listed function is not defined")
            continue
        tainted = _tainted(trees[path])
        for function in found:
            reason = _returned_columns(function, tainted)
            if reason:
                problems.append(f"{entry}: {reason}")
        holders = {p for p, tree in trees.items() if p != path and _names_function(tree, name)}
        for start, tree in trees.items():
            if not start.startswith(LAYERS_THAT_MUST_NOT_REACH):
                continue
            if start in holders:
                problems.append(f"{start}: names the system read {name}")
                continue
            through = sorted(_reached(tree, trees, modules) & holders)
            if through:
                problems.append(f"{start}: reaches the system read {name} through {through[0]}")
    return problems


def owned_functions(files: Mapping[str, str]) -> list[str]:
    """Every function under `data` that reaches an owned table: the check's non-vacuity."""
    found = []
    for path, text in sorted(files.items()):
        if not path.startswith(DATA_PREFIX) or not path.endswith(".py") or path == MODELS_MODULE:
            continue
        tree = ast.parse(text)
        tainted = _tainted(tree)
        found += [f"{path}:{f.name}" for f in _functions(tree) if _names(f) & tainted]
    return found


def outside_references(files: Mapping[str, str]) -> list[str]:
    """`path:line` for every reference to an owned model or table in `backend/app/` outside
    `backend/app/data/`."""
    problems = []
    for path, text in sorted(files.items()):
        if not path.startswith("backend/app/") or path.startswith(DATA_PREFIX):
            continue
        if not path.endswith(".py"):
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            if any(pattern.search(line) for pattern in OUTSIDE_REFERENCES):
                problems.append(f"{path}:{number}")
    return problems


# ADR-0003-C36 (addendum of EKO-3-04, Q-4 A) ------------------------------------------------------

SCOPE_VALUES = frozenset({"OwnedBy", "AllRecords"})
OWNERSHIP_MODULE = "backend/app/domain/ownership.py"
TYPE_CHECKS = frozenset({"isinstance", "issubclass"})


def _annotations(tree: ast.Module) -> set[int]:
    """The ids of every node inside a type annotation."""
    roots: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation is not None:
            roots.append(node.annotation)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.returns:
            roots.append(node.returns)
        elif isinstance(node, ast.AnnAssign):
            roots.append(node.annotation)
    return {id(child) for root in roots for child in ast.walk(root)}


def _type_checked(tree: ast.Module) -> set[int]:
    """The ids of the class side of `isinstance`/`issubclass` and of a `case` class pattern."""
    roots: list[ast.AST] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in TYPE_CHECKS
            and len(node.args) == 2
        ):
            roots.append(node.args[1])
        elif isinstance(node, ast.MatchClass):
            roots.append(node.cls)
    return {id(child) for root in roots for child in ast.walk(root)}


def scope_constructions(
    files: Mapping[str, str], everywhere: bool = False
) -> list[tuple[str, int]]:
    """`(path, line)` for every use of `OwnedBy` or `AllRecords` under `backend/app/` that could
    build a scope value: a call, or the class handed on as a value (an alias, a default, a
    factory). A type annotation, an import and the class side of `isinstance` or of a `case`
    pattern only name the type. The ownership module itself is left out unless `everywhere`."""
    found = []
    for path, text in sorted(files.items()):
        if not path.startswith("backend/app/") or not path.endswith(".py"):
            continue
        if path == OWNERSHIP_MODULE and not everywhere:
            continue
        tree = ast.parse(text)
        aliases = set(SCOPE_VALUES)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                aliases |= {a.asname for a in node.names if a.name in SCOPE_VALUES and a.asname}
        named_only = _annotations(tree) | _type_checked(tree)
        for node in ast.walk(tree):
            if id(node) in named_only:
                continue
            if isinstance(node, ast.Name) and node.id in aliases and isinstance(node.ctx, ast.Load):
                found.append((path, node.lineno))
            elif isinstance(node, ast.Attribute) and node.attr in SCOPE_VALUES:
                found.append((path, node.lineno))
    return found


# The calendar-sync read list (ADR-0003-C35 as restated by EKO-5-02, Q-A1 A) -----------------------


def _aliases(nodes: list[ast.AST]) -> dict[str, str]:
    """Names bound to an owned model or to `aliased(<owned model>)`, and the model each stands for,
    so an alias cannot launder a column."""
    found = {model: model for model in OWNED_MODELS}
    for node in nodes:
        for child in ast.walk(node):
            if not isinstance(child, ast.Assign):
                continue
            value = child.value
            if isinstance(value, ast.Call) and _called(value) == "aliased" and value.args:
                value = value.args[0]
            if isinstance(value, ast.Name) and value.id in OWNED_MODELS:
                for target in child.targets:
                    if isinstance(target, ast.Name):
                        found[target.id] = value.id
    return found


def _owned_columns(node: ast.AST, aliases: Mapping[str, str]) -> set[str]:
    """Every `OwnedModel.column` the node names, through an alias too."""
    found = set()
    for child in ast.walk(node):
        if (
            isinstance(child, ast.Attribute)
            and isinstance(child.value, ast.Name)
            and child.value.id in aliases
        ):
            found.add(f"{aliases[child.value.id]}.{child.attr}")
    return found


def _module_closure(tree: ast.Module, start: ast.AST) -> list[ast.AST]:
    """The node and every module-level binding it names, to a fixed point."""
    bindings = _module_bindings(tree)
    seen: dict[str, ast.AST] = {}
    pending = list(_names(start))
    while pending:
        name = pending.pop()
        if name in seen or name not in bindings:
            continue
        seen[name] = bindings[name]
        pending += list(_names(bindings[name]))
    return [start, *seen.values()]


def _writes_owned(function: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    for node in ast.walk(function):
        if isinstance(node, ast.Call) and _called(node) in WRITE_CALLS and node.args:
            if _names(node.args[0]) & (OWNED_MODELS | _NAMED_TABLES):
                return f"`{_called(node)}` writes an owned table"
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if re.search(r"\b(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+\"?(?:" + _TABLES + r")\b",
                         node.value, re.IGNORECASE):  # fmt: skip
                return "raw SQL writes an owned table"
    return ""


def _owned_writes(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    """Why the function writes an owned row other than by `update(VisitRow)...values(<named
    keywords>)`, and, for each such update, `VisitRow.<column>` for every column it writes."""
    found: list[str] = []
    updates: set[int] = set()
    for node in ast.walk(function):
        if not (isinstance(node, ast.Call) and _called(node) == "values"):
            continue
        receiver = node.func.value if isinstance(node.func, ast.Attribute) else None
        while isinstance(receiver, ast.Call | ast.Attribute):
            if isinstance(receiver, ast.Call) and _called(receiver) == "update" and receiver.args:
                target = _names(receiver.args[0]) & (OWNED_MODELS | _NAMED_TABLES)
                if target:
                    updates.add(id(receiver))
                    if target != {"VisitRow"}:
                        found.append(f"`update` writes the owned table {sorted(target)[0]}")
                    for keyword in node.keywords:
                        if keyword.arg is None:
                            found.append("`values` takes columns it does not name")
                        else:
                            found.append(f"VisitRow.{keyword.arg}")
                break
            receiver = receiver.func if isinstance(receiver, ast.Call) else receiver.value
    for node in ast.walk(function):
        if isinstance(node, ast.Call) and _called(node) in WRITE_CALLS and node.args:
            if id(node) in updates:
                continue
            if _names(node.args[0]) & (OWNED_MODELS | _NAMED_TABLES):
                found.append(f"`{_called(node)}` writes an owned table")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if re.search(r"\b(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+\"?(?:" + _TABLES + r")\b",
                         node.value, re.IGNORECASE):  # fmt: skip
                found.append("raw SQL writes an owned table")
    return found


def _named_write_problems(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    """A named write writing anything but its own visit columns (EKO-5-03, ADR-0003-C35)."""
    allowed = {f"VisitRow.{column}" for column in NAMED_WRITES[function.name]}
    found = _owned_writes(function)
    problems = [f"writes {item}, beyond its columns" for item in found if item.startswith(
        "VisitRow.") and item not in allowed]  # fmt: skip
    problems += [item for item in found if not item.startswith("VisitRow.")]
    if not any(item in allowed for item in found):
        problems.append("writes none of its columns")
    return problems


def _filters_by_owner(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Whether the function compares an `owner_subject` column for equality with one of its own
    parameters: the by-owner filter of the calendar-sync by-owner read (EKO-5-03)."""
    parameters = {a.arg for a in [*function.args.posonlyargs, *function.args.args,
                                  *function.args.kwonlyargs]} - {"self", "cls"}  # fmt: skip
    for node in ast.walk(function):
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq):
            sides = (node.left, node.comparators[0])
            for column, other in (sides, sides[::-1]):
                if (
                    isinstance(column, ast.Attribute)
                    and column.attr == "owner_subject"
                    and isinstance(other, ast.Name)
                    and other.id in parameters
                ):
                    return True
    return False


def calendar_sync_problems(
    files: Mapping[str, str], calendar_sync_reads: frozenset[str] = CALENDAR_SYNC_READS
) -> list[str]:
    """`path: reason` for a listed function that is missing, writes an owned row (but the two
    named writes, each only its own visit columns), names an owned column outside its stated set,
    takes a scope, reads without its filter, or that a module under `backend/app/api/` or
    `backend/app/auth/`, or any module they reach (a service a request reaches), names."""
    problems = []
    trees = {
        path: ast.parse(text)
        for path, text in sorted(files.items())
        if path.startswith("backend/app/") and path.endswith(".py")
    }
    modules = {_module_name(path): path for path in trees}
    request_reached: set[str] = set()
    for start, tree in trees.items():
        if start.startswith(LAYERS_THAT_MUST_NOT_REACH):
            request_reached |= {start, *_reached(tree, trees, modules)}
    for entry in sorted(calendar_sync_reads):
        path, _, name = entry.partition(":")
        if path not in trees:
            problems.append(f"{entry}: the listed module does not exist")
            continue
        found = [f for f in _functions(trees[path]) if f.name == name]
        if not found:
            problems.append(f"{entry}: the listed function is not defined")
            continue
        for function in found:
            if name in NAMED_WRITES:
                problems += [f"{entry}: {r}" for r in _named_write_problems(function)]
            else:
                reason = _writes_owned(function)
                if reason:
                    problems.append(f"{entry}: {reason}")
            columns = {**BY_OWNER_READS, **CUSTOMER_JUDGEMENTS}.get(
                name, NAMED_WRITE_COLUMNS if name in NAMED_WRITES else CALENDAR_SYNC_COLUMNS
            )
            closure = _module_closure(trees[path], function)
            aliases = _aliases([trees[path], function])
            named = set().union(*(_owned_columns(n, aliases) for n in closure))
            for column in sorted(named - columns):
                problems.append(f"{entry}: names {column}, outside the calendar-sync columns")
            if _scope_parameter(function) is None:
                problems.append(f"{entry}: takes a visibility scope")
            if name in WHOLE_TABLE_READS:
                problems += [f"{entry}: {r}" for r in _returns_more_than_identifiers(function)]
            elif name in BY_OWNER_READS:
                if not _filters_by_owner(function):
                    problems.append(f"{entry}: reads without a by-owner filter")
            elif name in CUSTOMER_JUDGEMENTS:
                # It also filters its event record by identifier, which says nothing of the visit.
                if not _filters_by_one_parameter(function, "VisitRow"):
                    problems.append(f"{entry}: reads without a by-one-visit filter")
            elif not _filters_by_one_parameter(function):
                problems.append(f"{entry}: reads without a by-one-visit filter")
        if name not in CALENDAR_SYNC_NAMES:
            problems.append(
                f"{entry}: not one of the eight functions the list holds "
                "(D-16, EKO-5-03, EKO-4-11, EKO-5-06)"
            )
        for holder in sorted(request_reached):
            if holder != path and _names_function(trees[holder], name):
                problems.append(f"{holder}: a module a request reaches names {name}")
    return problems


def _filters_by_one_parameter(
    function: ast.FunctionDef | ast.AsyncFunctionDef, table: str | None = None
) -> bool:
    """Whether the function compares an `id` or `visit_id` column for equality with one of its own
    parameters: the by-one-visit filter of a calendar-sync read (D-16 on #329). With `table`, only
    that table's column counts."""
    parameters = {a.arg for a in [*function.args.posonlyargs, *function.args.args,
                                  *function.args.kwonlyargs]} - {"self", "cls"}  # fmt: skip

    def column(node: ast.AST) -> bool:
        if not isinstance(node, ast.Attribute) or node.attr not in ("id", "visit_id"):
            return False
        return table is None or (isinstance(node.value, ast.Name) and node.value.id == table)

    def parameter(node: ast.AST) -> bool:
        return isinstance(node, ast.Name) and node.id in parameters

    for node in ast.walk(function):
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq):
            left, right = node.left, node.comparators[0]
            if (column(left) and parameter(right)) or (column(right) and parameter(left)):
                return True
    return False


def _returns_more_than_identifiers(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    """Why a whole-table read may return more than a count or identifiers: its return annotation
    names another type, or a returned value is a row, a mapping or a tuple (D-16 on #329)."""
    found = []
    if function.returns is None:
        found.append("no return annotation")
    else:
        names = {n.id if isinstance(n, ast.Name) else n.attr for n in ast.walk(function.returns)
                 if isinstance(n, ast.Name | ast.Attribute)}  # fmt: skip
        other = sorted(names - IDENTIFIER_RETURNS)
        if other:
            found.append(f"its return annotation names {', '.join(other)}")
    for node in ast.walk(function):
        if not isinstance(node, ast.Return) or node.value is None:
            continue
        for part in ast.walk(node.value):
            if isinstance(part, ast.Dict | ast.Tuple):
                found.append("it returns a mapping or a tuple")
            elif isinstance(part, ast.Call) and _called(part) in ROW_RESULTS:
                if not _after_scalars(part):
                    found.append(f"it returns the result of `{_called(part)}`")
            elif isinstance(part, ast.Attribute) and part.attr == "_mapping":
                found.append(f"it returns `{part.attr}`")
    return found


def _after_scalars(call: ast.Call) -> bool:
    """Whether the call is taken on a `.scalars()` result: one column, so identifiers or a count."""
    receiver = call.func.value if isinstance(call.func, ast.Attribute) else None
    while isinstance(receiver, ast.Call | ast.Attribute):
        if isinstance(receiver, ast.Call) and _called(receiver) == "scalars":
            return True
        receiver = receiver.func if isinstance(receiver, ast.Call) else receiver.value
    return False
