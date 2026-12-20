"""EKO-2-04: pure checks of the removal of four dark-scheme component resets (Issue #403).

- `parse` reads a stylesheet into its ordered items (statements such as `@charset`, rules with
  their at-rule context, selector and full declaration list) and its comments, so two versions
  compare rule by rule rather than line by line.
- `rule_set_findings` (K-01) compares the stylesheet at the base with the stylesheet at the
  head: the head must equal the base minus exactly the four `REMOVED` rules, each identified by
  selector and full declaration list, with every other item and its order unchanged, the one
  comment G-1 allows amended, and the encoding and line endings unchanged.
- `change_set_open` binds the change-set checks to this change: open while the base stylesheet
  still holds all four rules, inert once the removal is in the base.
- `change_set_findings` (K-06) names every changed path outside the task's allowed set.
- `review_entry_findings` (K-05) reads the review entry this task appends.

Every function works on literal text or bytes, so fixtures exercise it without the live base.
"""

import difflib
import fnmatch
import hashlib
import re
from dataclasses import dataclass

from tests.support import theme_checks as tc

STYLESHEET = "identity/themes/eko-crm/login/resources/css/eko-crm.css"
CHARSET = '@charset "UTF-8";'


@dataclass(frozen=True)
class Item:
    """A statement (`declarations` empty, `statement` True) or a rule, inside `context`."""

    context: tuple[str, ...]
    prelude: str
    declarations: tuple[str, ...]
    statement: bool = False

    def label(self) -> str:
        """Selector, context and the first declaration, so same-selector twins read apart."""
        where = " ".join(f"{part} >" for part in self.context)
        if self.statement:
            return f"{where} {self.prelude}".strip()
        first = self.declarations[0] if self.declarations else ""
        body = f"{{ {first}; ... }} ({len(self.declarations)} declarations)"
        return f"{where} {self.prelude} {body}".strip()

    def selector_only(self) -> tuple[tuple[str, ...], str]:
        return self.context, self.prelude


@dataclass
class Parsed:
    items: list[Item]
    comments: list[str]
    problems: list[str]


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def split_declarations(body: str) -> tuple[str, ...]:
    """Declarations in order, split on `;` outside strings and parentheses, whitespace
    collapsed; empty declarations dropped."""
    found: list[str] = []
    depth, start, index, quote = 0, 0, 0, ""
    while index < len(body):
        char = body[index]
        if quote:
            if char == "\\":
                index += 1
            elif char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth = max(depth - 1, 0)
        elif char == ";" and depth == 0:
            found.append(body[start:index])
            start = index + 1
        index += 1
    found.append(body[start:])
    return tuple(squash(part) for part in found if squash(part))


def strip_comments(text: str) -> tuple[str, list[str]]:
    """The text with each comment replaced by a space, and the comments in order."""
    out: list[str] = []
    comments: list[str] = []
    index, quote = 0, ""
    while index < len(text):
        char = text[index]
        if quote:
            out.append(char)
            if char == "\\" and index + 1 < len(text):
                out.append(text[index + 1])
                index += 1
            elif char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
            out.append(char)
        elif text.startswith("/*", index):
            end = text.find("*/", index + 2)
            end = len(text) if end < 0 else end + 2
            comments.append(text[index:end])
            out.append(" ")
            index = end
            continue
        else:
            out.append(char)
        index += 1
    return "".join(out), comments


def parse(text: str) -> Parsed:
    """Items and comments of a stylesheet; unbalanced braces are reported, not guessed at."""
    plain, comments = strip_comments(text.replace("\r\n", "\n"))
    items: list[Item] = []
    problems: list[str] = []
    context: list[str] = []
    index, start, quote = 0, 0, ""
    while index < len(plain):
        char = plain[index]
        if quote:
            if char == "\\":
                index += 1
            elif char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == ";" and plain[start:index].strip().startswith("@"):
            items.append(Item(tuple(context), squash(plain[start:index]) + ";", (), True))
            start = index + 1
        elif char == "{":
            prelude = squash(plain[start:index])
            if prelude.startswith("@"):
                context.append(prelude)
                start = index + 1
            else:
                end = plain.find("}", index + 1)
                nested = plain.find("{", index + 1)
                if end < 0 or (0 <= nested < end):
                    problems.append(f"unbalanced braces in the rule {prelude!r}")
                    return Parsed(items, comments, problems)
                body = plain[index + 1 : end]
                items.append(Item(tuple(context), prelude, split_declarations(body)))
                index = end
                start = end + 1
        elif char == "}":
            if plain[start:index].strip():
                problems.append(f"text outside any rule: {squash(plain[start:index])!r}")
            if not context:
                problems.append("unbalanced braces: a '}' closes nothing")
                return Parsed(items, comments, problems)
            context.pop()
            start = index + 1
        index += 1
    if plain[start:].strip():
        problems.append(f"text outside any rule: {squash(plain[start:])!r}")
    if context:
        problems.append(f"unbalanced braces: {context[-1]!r} is never closed")
    return Parsed(items, comments, problems)


# --- The four removed rules (base 7892459, lines 458, 499, 513 and 530) ----------------------

REMOVED_SOURCE = """
.pf-v5-c-login .pf-v5-c-button {
    --pf-v5-c-button--disabled--Color: var(--pf-v5-global--disabled-color--100);
    --pf-v5-c-button--m-primary--BackgroundColor: var(--pf-v5-global--primary-color--100);
    --pf-v5-c-button--m-primary--Color: var(--pf-v5-global--Color--light-100);
    --pf-v5-c-button--m-tertiary--after--BorderColor: var(--pf-v5-global--Color--100);
    --pf-v5-c-button--m-tertiary--Color: var(--pf-v5-global--Color--100);
    --pf-v5-c-button--m-tertiary--hover--after--BorderColor: var(--pf-v5-global--Color--100);
    --pf-v5-c-button--m-tertiary--hover--Color: var(--pf-v5-global--Color--100);
    --pf-v5-c-button--m-tertiary--focus--after--BorderColor: var(--pf-v5-global--Color--100);
    --pf-v5-c-button--m-tertiary--focus--Color: var(--pf-v5-global--Color--100);
    --pf-v5-c-button--m-tertiary--active--after--BorderColor: var(--pf-v5-global--Color--100);
    --pf-v5-c-button--m-tertiary--active--Color: var(--pf-v5-global--Color--100);
    --pf-v5-c-button--m-warning--Color: var(--pf-v5-global--Color--dark-100);
    --pf-v5-c-button--m-warning--hover--Color: var(--pf-v5-global--Color--dark-100);
    --pf-v5-c-button--m-warning--focus--Color: var(--pf-v5-global--Color--dark-100);
    --pf-v5-c-button--m-warning--active--Color: var(--pf-v5-global--Color--dark-100);
    --pf-v5-c-button--m-warning--hover--BackgroundColor: var(--pf-v5-global--palette--gold-500);
    --pf-v5-c-button--m-warning--focus--BackgroundColor: var(--pf-v5-global--palette--gold-500);
    --pf-v5-c-button--m-warning--active--BackgroundColor: var(--pf-v5-global--palette--gold-500);
    --pf-v5-c-button--m-danger--Color: var(--pf-v5-global--Color--light-100);
    --pf-v5-c-button--m-danger--hover--Color: var(--pf-v5-global--Color--light-100);
    --pf-v5-c-button--m-danger--focus--Color: var(--pf-v5-global--Color--light-100);
    --pf-v5-c-button--m-danger--active--Color: var(--pf-v5-global--Color--light-100);
    --pf-v5-c-button--m-link--disabled--Color: var(--pf-v5-global--disabled-color--100);
    --pf-v5-c-button--m-control--BackgroundColor: var(--pf-v5-global--BackgroundColor--100);
    --pf-v5-c-button--m-control--hover--BackgroundColor: var(--pf-v5-global--BackgroundColor--100);
    --pf-v5-c-button--m-control--active--BackgroundColor: var(--pf-v5-global--BackgroundColor--100);
    --pf-v5-c-button--m-control--focus--BackgroundColor: var(--pf-v5-global--BackgroundColor--100);
    --pf-v5-c-button--m-control--m-expanded--BackgroundColor: var(--pf-v5-global--BackgroundColor--100);
    --pf-v5-c-button--m-control--after--BorderTopColor: var(--pf-v5-global--BorderColor--300);
    --pf-v5-c-button--m-control--after--BorderRightColor: var(--pf-v5-global--BorderColor--300);
    --pf-v5-c-button--m-control--after--BorderBottomColor: var(--pf-v5-global--BorderColor--200);
    --pf-v5-c-button--m-control--after--BorderLeftColor: var(--pf-v5-global--BorderColor--300);
    --pf-v5-c-button--m-control--hover--after--BorderBottomColor: var(--pf-v5-global--active-color--100);
    --pf-v5-c-button--m-control--active--after--BorderBottomColor: var(--pf-v5-global--active-color--100);
    --pf-v5-c-button--m-control--focus--after--BorderBottomColor: var(--pf-v5-global--active-color--100);
    --pf-v5-c-button--m-control--m-expanded--after--BorderBottomColor: var(--pf-v5-global--active-color--100);
    --pf-v5-c-button--m-control--disabled--BackgroundColor: var(--pf-v5-global--disabled-color--300);
    --pf-v5-c-button--m-primary__c-badge--BorderColor: var(--pf-v5-global--BorderColor--300);
}

.pf-v5-c-login .pf-v5-c-form-control {
    --pf-v5-c-form-control--before--BorderTopColor: var(--pf-v5-global--BorderColor--300);
    --pf-v5-c-form-control--before--BorderRightColor: var(--pf-v5-global--BorderColor--300);
    --pf-v5-c-form-control--before--BorderLeftColor: var(--pf-v5-global--BorderColor--300);
    --pf-v5-c-form-control--after--BorderBottomColor: var(--pf-v5-global--BorderColor--200);
    --pf-v5-c-form-control--BackgroundColor: var(--pf-v5-global--BackgroundColor--100);
    --pf-v5-c-form-control--m-disabled--Color: var(--pf-v5-global--disabled-color--100);
    --pf-v5-c-form-control--m-disabled--BackgroundColor: var(--pf-v5-global--disabled-color--300);
    --pf-v5-c-form-control--m-readonly--BackgroundColor: var(--pf-v5-global--disabled-color--300);
    --pf-v5-c-form-control--m-readonly--hover--after--BorderBottomColor: var(--pf-v5-global--BorderColor--200);
    --pf-v5-c-form-control--m-readonly--focus--after--BorderBottomColor: var(--pf-v5-global--BorderColor--200);
    --pf-v5-c-form-control--m-disabled__toggle-icon--Color: var(--pf-v5-global--disabled-color--100);
}

.pf-v5-c-login .pf-v5-c-input-group {
    --pf-v5-c-input-group__item--BorderLeftWidth: initial;
    --pf-v5-c-input-group__item--BorderLeftColor: initial;
    --pf-v5-c-input-group__item--m-box--BackgroundColor: var(--pf-v5-global--BackgroundColor--100);
    --pf-v5-c-input-group__item--m-box--BorderTopColor: var(--pf-v5-c-input-group__item--BorderColor--base);
    --pf-v5-c-input-group__item--m-box--BorderRightColor: var(--pf-v5-c-input-group__item--BorderColor--base);
    --pf-v5-c-input-group__item--m-box--BorderBottomColor: var(--pf-v5-c-input-group__item--BorderColor--accent);
    --pf-v5-c-input-group__item--m-box--BorderLeftColor: var(--pf-v5-c-input-group__item--BorderColor--base);
    --pf-v5-c-input-group__item--m-disabled--BackgroundColor: var(--pf-v5-global--disabled-color--300);
    --pf-v5-c-input-group__item--m-disabled--BorderBottomColor: transparent;
    --pf-v5-c-input-group__item--m-disabled__text--Color: var(--pf-v5-global--disabled-color--100);
}

.login-pf .pf-v5-c-login {
    --pf-v5-c-login__main--BackgroundColor: var(--pf-v5-global--BackgroundColor--light-100);
}
"""  # noqa: E501 (the stylesheet's own lines, verbatim)
REMOVED: tuple[Item, ...] = tuple(parse(REMOVED_SOURCE).items)

# G-1 A: the one comment that may change, above the alert reset (base lines 439-443).
RESET_COMMENT_START = "/* G-6/Q-A5 A, part two (R-01):"
# Component names the amended comment must no longer give as reset (C-1).
REMOVED_COMPONENT_WORDS = ("button", "field", "input-group")


def line_endings(data: bytes) -> str:
    crlf = data.count(b"\r\n")
    lf = data.count(b"\n") - crlf
    if crlf and lf:
        return "mixed"
    return "CRLF" if crlf else "LF"


def encoding_findings(base: bytes, head: bytes) -> list[str]:
    """The charset statement, the encoding and the line endings stay as at the base."""
    problems: list[str] = []
    try:
        head.decode("utf-8")
    except UnicodeDecodeError:
        return ["stylesheet: the head is not UTF-8"]
    if head.startswith(b"\xef\xbb\xbf") != base.startswith(b"\xef\xbb\xbf"):
        problems.append("stylesheet: byte-order mark added or removed")
    if base.lstrip(b"\xef\xbb\xbf").startswith(CHARSET.encode()) and not head.lstrip(
        b"\xef\xbb\xbf"
    ).startswith(CHARSET.encode()):
        problems.append(f"stylesheet: {CHARSET} is no longer the first statement")
    if line_endings(base) != line_endings(head):
        problems.append(
            f"stylesheet: line endings {line_endings(base)} at the base, "
            f"{line_endings(head)} at the head"
        )
    if base.endswith(b"\n") != head.endswith(b"\n"):
        problems.append("stylesheet: final line ending added or removed")
    return problems


def comment_findings(base: list[str], head: list[str]) -> list[str]:
    """Every comment unchanged and in order, except the G-1 reset comment, which must stay in
    place and no longer name the removed component resets."""
    if len(base) != len(head):
        return [f"comments: {len(base)} at the base, {len(head)} at the head"]
    problems: list[str] = []
    for before, after in zip(base, head, strict=True):
        if before == after:
            continue
        if before.startswith(RESET_COMMENT_START) and after.startswith(RESET_COMMENT_START):
            continue
        problems.append(f"comment changed: {squash(before)[:60]!r}")
    for after in head:
        if after.startswith(RESET_COMMENT_START):
            named = [word for word in REMOVED_COMPONENT_WORDS if re.search(rf"\b{word}\b", after)]
            if named:
                problems.append(f"the reset comment still names removed resets: {named}")
    return problems


def rule_set_findings(base: bytes, head: bytes, removed: tuple[Item, ...] = REMOVED) -> list[str]:
    """K-01: the head equals the base minus exactly `removed`, every other item and its order
    unchanged. An empty list is the only pass."""
    problems = encoding_findings(base, head)
    if "stylesheet: the head is not UTF-8" in problems:
        return problems
    old = parse(base.decode("utf-8"))
    new = parse(head.decode("utf-8", "replace"))
    problems += [f"base: {item}" for item in old.problems]
    problems += [f"head: {item}" for item in new.problems]
    expected = list(old.items)
    for rule in removed:
        if rule not in expected:
            problems.append(f"premise: {rule.label()} is not in the base")
            continue
        expected.remove(rule)
        if new.items.count(rule) >= old.items.count(rule):
            problems.append(f"still present: {rule.label()}")
    if not new.problems and new.items != expected:
        problems += sequence_findings(expected, new.items, removed)
    problems += comment_findings(old.comments, new.comments)
    return problems


def sequence_findings(
    expected: list[Item], head: list[Item], removed: tuple[Item, ...]
) -> list[str]:
    """Each item missing from, added to or moved within the head, by label; a rule meant to
    be removed and still present is already named and is not named again. Items are matched with
    their multiplicity (R-04, review 1), so a retained rule duplicated anywhere is named as
    added, and a rule that only moved is named once as a change of order."""
    deleted: list[Item] = []
    inserted: list[Item] = []
    matcher = difflib.SequenceMatcher(None, expected, head, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("delete", "replace"):
            deleted += expected[i1:i2]
        if tag in ("insert", "replace"):
            inserted += head[j1:j2]
    problems: list[str] = []
    pending = list(inserted)
    for item in deleted:
        if item in pending:
            pending.remove(item)
            problems.append(f"order changed from: {item.label()}")
        elif [other for other in pending if other.selector_only() == item.selector_only()]:
            problems.append(f"changed: {item.label()}")
        else:
            problems.append(f"removed: {item.label()}")
    for item in pending:
        if item in removed and item not in expected:
            continue  # already named as "still present"
        if [other for other in deleted if other.selector_only() == item.selector_only()]:
            continue  # named above as the changed twin
        problems.append(f"added: {item.label()}")
    return problems


def change_set_open(base_stylesheet: bytes | None) -> bool:
    """True while the base stylesheet still holds all four removed rules: the change-set-bound
    checks are inert once the removal is in the base."""
    if base_stylesheet is None:
        return False
    items = parse(base_stylesheet.decode("utf-8", "replace")).items
    return all(rule in items for rule in REMOVED)


# --- K-06: the change set --------------------------------------------------------------------

ALLOWED = (
    STYLESHEET,
    "identity/theme-review.md",
    "docs/evidence/EKO-2-04/*",
    "backend/tests/*",
    "tests/doc-checks/EKO-2-04.sh",
    "docs/PLAN.md",
    "docs/cost-register/*_EKO-2-04_*",
)


def change_set_findings(paths: list[str], allowed: tuple[str, ...] = ALLOWED) -> list[str]:
    return [
        f"{path}: outside the EKO-2-04 change set"
        for path in sorted(paths)
        if not any(fnmatch.fnmatchcase(path, pattern) for pattern in allowed)
    ]


# --- K-05: the review entry this task appends ------------------------------------------------

PRIOR_ENTRY = "## 2026-12-17 — reviewed against Keycloak 26.8.1"
# SHA-256 of the record up to the end of the 2026-12-17 entry (LF line ends, one final LF), as
# on main at 7892459: the text before this task's entry stays byte-identical.
PRIOR_PREFIX_SHA256 = "a067f9b13fc6843e36429bdb40a4d8bb109e1bb6d00faa5d73ca42108e84fd1d"
DARK_BULLET = "- Dark scheme"
RETAINED_LISTING = "Retained component resets:"
REMOVED_LISTING = "Removed component resets:"
RETAINED = (
    ".pf-v5-c-login .pf-v5-c-alert",
    ".pf-v5-c-login .pf-v5-c-form",
    ".pf-v5-c-login .kc-qr-code img",
)
REMOVED_SELECTORS = tuple(rule.prelude for rule in REMOVED)
LISTED = re.compile(r"`([^`]+)`")


@dataclass
class Entry:
    heading: str
    lines: list[str]


def entries(record_text: str) -> tuple[str, list[Entry]]:
    """The text before the first entry, and each entry with its lines."""
    lines = record_text.replace("\r\n", "\n").split("\n")
    starts = [i for i, line in enumerate(lines) if tc.ENTRY.match(line)]
    found = [
        Entry(lines[start], lines[start : (starts[n + 1] if n + 1 < len(starts) else len(lines))])
        for n, start in enumerate(starts)
    ]
    return "\n".join(lines[: starts[0]] if starts else lines), found


def prior_prefix(record_text: str) -> str | None:
    """The record up to the end of the 2026-12-17 entry, LF line ends and one final LF."""
    lines = record_text.replace("\r\n", "\n").split("\n")
    if PRIOR_ENTRY not in lines:
        return None
    start = lines.index(PRIOR_ENTRY)
    later = [i for i in range(start + 1, len(lines)) if tc.ENTRY.match(lines[i])]
    end = later[0] if later else len(lines)
    return "\n".join(lines[:end]).rstrip("\n") + "\n"


def bullet(entry: Entry, start: str) -> str:
    """The text of the entry's bullet starting with `start`, wrapped lines joined."""
    collected: list[str] = []
    for line in entry.lines:
        if line.startswith(start):
            collected.append(line)
        elif collected and line.startswith("  ") and line.strip():
            collected.append(line.strip())
        elif collected:
            break
    return " ".join(collected)


def listing(text: str, label: str) -> list[str]:
    """The backticked items following `label` up to the end of its sentence."""
    at = text.find(label)
    if at < 0:
        return []
    rest = text[at + len(label) :]
    end = re.search(r"\.(?:\s|$)", re.sub(r"`[^`]*`", lambda m: "x" * len(m.group(0)), rest))
    return LISTED.findall(rest[: end.start()] if end else rest)


def task_entry(record_text: str) -> Entry | None:
    """The first entry after the 2026-12-17 one: the entry this task appends."""
    _, found = entries(record_text)
    headings = [entry.heading for entry in found]
    if PRIOR_ENTRY not in headings or headings.index(PRIOR_ENTRY) + 1 >= len(found):
        return None
    return found[headings.index(PRIOR_ENTRY) + 1]


def dark_scheme_findings(entry: Entry) -> list[str]:
    text = bullet(entry, DARK_BULLET)
    if not text:
        return [f"{entry.heading}: no dark-scheme bullet"]
    problems: list[str] = []
    retained = listing(text, RETAINED_LISTING)
    removed = listing(text, REMOVED_LISTING)
    if sorted(retained) != sorted(RETAINED):
        problems.append(f"{entry.heading}: retained resets listed {retained}, expected {RETAINED}")
    if sorted(removed) != sorted(REMOVED_SELECTORS):
        problems.append(
            f"{entry.heading}: removed resets listed {removed}, expected {REMOVED_SELECTORS}"
        )
    return problems


def review_entry_findings(record_text: str) -> list[str]:
    """K-05: the text through the 2026-12-17 entry is unchanged and a later-dated entry follows
    it whose dark-scheme bullet lists the retained and the removed resets."""
    prefix = prior_prefix(record_text)
    if prefix is None:
        return ["identity/theme-review.md: the 2026-12-17 entry is missing"]
    problems: list[str] = []
    if hashlib.sha256(prefix.encode("utf-8")).hexdigest() != PRIOR_PREFIX_SHA256:
        problems.append("identity/theme-review.md: text up to the 2026-12-17 entry changed")
    entry = task_entry(record_text)
    if entry is None:
        return [*problems, "identity/theme-review.md: no entry after 2026-12-17"]
    heading = tc.ENTRY.match(entry.heading)
    assert heading is not None
    if heading["date"] <= "2026-12-17":
        problems.append(f"{entry.heading}: not dated after 2026-12-17")
    return problems + dark_scheme_findings(entry)
