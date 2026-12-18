"""EKO-2-03: pure checks of the P2 sign-in look of the login theme (ADR-0003 addendum draft of
2026-12-17, approved at gate 1 with ADR-0003-C58).

Every function works on the same `{theme-relative POSIX path: bytes}` mapping as
`tests.support.theme_checks`, or on the review record's text, so one rule set reads the
repository copy and planted one-violation fixtures. Each finding names the file or item it is
about; an empty list is the only pass.
"""

import hashlib
import posixpath
import re
from dataclasses import dataclass, field

from tests.support import theme_checks as tc

STYLESHEET_DIR = "login/resources/css"
# The OTP pages of the realm's flow: the code page and the enrolment page (C-1 A).
OTP_TEMPLATES = frozenset({"login-otp.ftl", "login-config-totp.ftl"})

# The P2 wording used verbatim (C-3 A); the claim and the lead are stylesheet text.
HEADING = "Witaj ponownie"
LEAD = "Zaloguj się na swoje konto w Eko CRM."
CLAIM = "Dobre relacje rosną z każdą rozmową."
BUTTON = "Zaloguj się"

# The prototype's demo values and demo-only texts (K-05); none may ship in the theme.
DEMO_VALUES = (
    "alex@eko.example",
    "ZielonePole!",
    "246810",
    # P2's address placeholder, split so this line itself holds no address (K-07 guard).
    "imie" + "@" + "firma.pl",
    "Prototyp P2",
    "Konto demonstracyjne",
    "Przywróć dane demo",
    "Wstaw kod",
    "Nie pamiętam hasła",
)

# --- Stylesheet parsing ----------------------------------------------------------------------

COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
STRING = re.compile(r"\"((?:[^\"\\\n]|\\.)*)\"|'((?:[^'\\\n]|\\.)*)'", re.DOTALL)
URL = re.compile(r"url\(\s*(?:\"([^\"]*)\"|'([^']*)'|([^)\s]*))\s*\)", re.IGNORECASE)
CONTENT = re.compile(r"(?<![-\w])content\s*:", re.IGNORECASE)
ESCAPE = re.compile(r"\\(?:([0-9a-fA-F]{1,6})\s?|(.))", re.DOTALL)


@dataclass(frozen=True)
class Rule:
    stylesheet: str
    selectors: tuple[str, ...]
    body: str


def stylesheets(files: dict[str, bytes]) -> dict[str, str]:
    return {
        name: content.decode("utf-8")
        for name, content in sorted(files.items())
        if name.endswith(".css")
    }


def rules(files: dict[str, bytes]) -> list[Rule]:
    """Every innermost `selector { declarations }` block, at-rule blocks unwrapped."""
    found: list[Rule] = []
    for name, text in stylesheets(files).items():
        for match in RULE.finditer(COMMENT.sub(" ", text)):
            prelude = match.group(1).strip()
            if prelude.startswith("@"):
                continue
            selectors = tuple(part.strip() for part in prelude.split(",") if part.strip())
            found.append(Rule(name, selectors, match.group(2)))
    return found


def unescape(value: str) -> str:
    def replace(match: re.Match[str]) -> str:
        if match.group(1):
            return chr(int(match.group(1), 16))
        return "" if match.group(2) == "\n" else match.group(2)

    return ESCAPE.sub(replace, value)


def declaration_value(body: str, start: int) -> str:
    """The value from `start` up to the `;` that ends it, strings skipped whole."""
    index = start
    while index < len(body):
        string = STRING.match(body, index)
        if string:
            index = string.end()
            continue
        if body[index] == ";":
            break
        index += 1
    return body[start:index]


def content_strings(body: str) -> list[str]:
    """Each string of each `content` declaration in a declaration block, unescaped."""
    found: list[str] = []
    for match in CONTENT.finditer(body):
        value = declaration_value(body, match.end())
        found.extend(
            unescape(m.group(1) if m.group(1) is not None else m.group(2) or "")
            for m in STRING.finditer(value)
        )
    return found


def generated_strings(files: dict[str, bytes]) -> list[tuple[Rule, str]]:
    """(rule, string) for every non-empty generated string."""
    return [(rule, text) for rule in rules(files) for text in content_strings(rule.body) if text]


# --- K-01: image references both ways ---------------------------------------------------------


def resolve_reference(stylesheet: str, reference: str) -> str | None:
    """The theme-relative path a `url()` in `stylesheet` names, or None when it cannot name a
    file of this theme (root-relative, scheme, data). Query and fragment are dropped."""
    target = reference.strip().split("#", 1)[0].split("?", 1)[0]
    if not target or target.startswith("/") or re.match(r"(?i)[a-z][a-z0-9+.-]*:", target):
        return None
    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(stylesheet), target))
    return None if resolved.startswith("../") or resolved == ".." else resolved


def image_references(files: dict[str, bytes]) -> list[tuple[str, str, str | None]]:
    """(stylesheet, reference as written, resolved theme path or None) for every `url()`."""
    found: list[tuple[str, str, str | None]] = []
    for name, text in stylesheets(files).items():
        for match in URL.finditer(COMMENT.sub(" ", text)):
            written = next(group for group in match.groups() if group is not None)
            found.append((name, written, resolve_reference(name, written)))
    return found


def image_reference_findings(files: dict[str, bytes]) -> list[str]:
    """Every PNG is referenced by a stylesheet and every reference names an existing file;
    names compare case-sensitively, as on the image's filesystem."""
    problems: list[str] = []
    referenced: set[str] = set()
    for stylesheet, written, resolved in image_references(files):
        if resolved is None or resolved not in files:
            problems.append(f"{stylesheet}: url({written}) names no file of the theme")
        else:
            referenced.add(resolved)
    for name in sorted(files):
        if name.endswith(".png") and name not in referenced:
            problems.append(f"{name}: not referenced by any stylesheet")
    return problems


def otp_template_findings(files: dict[str, bytes]) -> list[str]:
    return [
        f"{name}: overrides an OTP page template"
        for name in sorted(files)
        if name.rsplit("/", 1)[-1] in OTP_TEMPLATES
    ]


# --- K-05: demo values ------------------------------------------------------------------------


def demo_value_findings(files: dict[str, bytes]) -> list[str]:
    return [
        f"{name}: demo value {value!r}"
        for name, content in sorted(files.items())
        for value in DEMO_VALUES
        if value.encode("utf-8") in content
    ]


# --- K-01 / C31: the review record gains exactly one new last entry ---------------------------

LAST_ACCEPTED_ENTRY = "## 2026-11-13 — reviewed against Keycloak 26.8.1"
# SHA-256 of the record up to the end of the 2026-11-13 entry (LF line ends, one final LF),
# as on main at 378cbe2: the text before this task's entry must stay byte-identical.
ACCEPTED_PREFIX_SHA256 = "7a7ae3b60d3c1099f8cf4355928e1ef164f6e1167e7a8397af2d5dbef2eb22bc"
TASK_ENTRY = "## 2026-12-17 — reviewed against Keycloak 26.8.1"


def normalised(text: str) -> str:
    return text.replace("\r\n", "\n")


def split_after_accepted(record_text: str) -> tuple[str, list[str]]:
    """The record up to the end of the 2026-11-13 entry, and the entry headings after it."""
    text = normalised(record_text)
    lines = text.split("\n")
    assert LAST_ACCEPTED_ENTRY in lines, "the 2026-11-13 entry is missing"
    start = lines.index(LAST_ACCEPTED_ENTRY)
    later = [i for i in range(start + 1, len(lines)) if tc.ENTRY.match(lines[i])]
    end = later[0] if later else len(lines)
    prefix = "\n".join(lines[:end]).rstrip("\n") + "\n"
    return prefix, [lines[i] for i in later]


def change_set_open(base_record_text: str | None) -> bool:
    """True while the EKO-2-03 review entry is not yet in the base's record (the change set is
    still open); once merged, the change-set-bound half of the append-only check is inert."""
    return TASK_ENTRY not in normalised(base_record_text or "").split("\n")


def append_only_findings(record_text: str, *, merged: bool) -> list[str]:
    """The text up to the end of the 2026-11-13 entry is unchanged (always). While the change
    set is open, exactly the EKO-2-03 entry follows it; once merged, it is the first entry after
    it and later review entries (C31: every base or theme change) may follow (R-02)."""
    prefix, appended = split_after_accepted(record_text)
    problems: list[str] = []
    if hashlib.sha256(prefix.encode("utf-8")).hexdigest() != ACCEPTED_PREFIX_SHA256:
        problems.append("identity/theme-review.md: text up to the 2026-11-13 entry changed")
    if not merged and appended != [TASK_ENTRY]:
        problems.append(
            f"identity/theme-review.md: entries after 2026-11-13 are {appended}, "
            f"expected exactly [{TASK_ENTRY!r}]"
        )
    if merged and appended[:1] != [TASK_ENTRY]:
        problems.append(
            f"identity/theme-review.md: entries after 2026-11-13 are {appended}, "
            f"expected {TASK_ENTRY!r} first"
        )
    return problems


# --- ADR-0003-C58: generated text and the parent's hooks -------------------------------------

GENERATED_LISTING = "- Generated stylesheet text:"
HOOK_LISTING = "- Parent hooks:"
LISTED = re.compile(r"`([^`]+)`")


@dataclass
class EntryListings:
    generated: list[str] = field(default_factory=list)
    hooks: list[str] = field(default_factory=list)
    has_generated: bool = False
    has_hooks: bool = False


def latest_entry_listings(record_text: str) -> EntryListings:
    """The two C58 listings of the last review entry (wrapped items continue indented)."""
    listings = EntryListings()
    current: list[str] | None = None
    for line in normalised(record_text).split("\n"):
        if tc.ENTRY.match(line):
            listings = EntryListings()
            current = None
            continue
        stripped = line.strip()
        if stripped.startswith(GENERATED_LISTING):
            listings.has_generated = True
            current = listings.generated
            current.extend(LISTED.findall(stripped[len(GENERATED_LISTING) :]))
        elif stripped.startswith(HOOK_LISTING):
            listings.has_hooks = True
            current = listings.hooks
            current.extend(LISTED.findall(stripped[len(HOOK_LISTING) :]))
        elif current is not None and line.startswith("  ") and stripped:
            current.extend(LISTED.findall(stripped))
        else:
            current = None
    return listings


# A rule generating text must never select the heading, a label, a field, a button, a link or
# Keycloak's message areas (addendum bullet 2).
FORBIDDEN_SUBJECTS = (
    ("the page heading", re.compile(r"#kc-page-title(?![-\w])")),
    ("a label", re.compile(r"(?:^|[\s>+~])label(?![-\w])")),
    ("an input", re.compile(r"(?:^|[\s>+~])input(?![-\w])")),
    ("a button", re.compile(r"(?:^|[\s>+~])button(?![-\w])|\.pf-v5-c-button(?![-\w])|#kc-login")),
    ("a link", re.compile(r"(?:^|[\s>+~])a(?![-\w])")),
    (
        "a message area",
        re.compile(
            r"\.pf-v5-c-alert|\.kc-feedback-text|#input-error|\.pf-v5-c-helper-text"
            r"|\.pf-v5-c-form__helper-text"
        ),
    ),
)
COMBINATOR = re.compile(r"\s*[>+~]\s*|\s+")
PSEUDO_ELEMENT = re.compile(r"::?(?:before|after|marker)\b")


def subject(selector: str) -> str:
    """The compound selector the rule styles (the last one), pseudo-elements removed."""
    parts = [part for part in COMBINATOR.split(selector.strip()) if part]
    return " " + PSEUDO_ELEMENT.sub("", parts[-1]) if parts else ""


def generated_text_findings(files: dict[str, bytes], record_text: str) -> list[str]:
    listings = latest_entry_listings(record_text)
    problems: list[str] = []
    if not listings.has_generated:
        problems.append("identity/theme-review.md: latest entry lacks the generated-text listing")
    generated = generated_strings(files)
    produced = {text for _, text in generated}
    for text in sorted(produced - set(listings.generated)):
        problems.append(f"generated text {text!r}: not listed in the latest review entry")
    for text in sorted(set(listings.generated) - produced):
        problems.append(f"listed text {text!r}: not generated by any stylesheet")
    for rule, text in generated:
        for selector in rule.selectors:
            for label, pattern in FORBIDDEN_SUBJECTS:
                if pattern.search(subject(selector)):
                    problems.append(
                        f"{rule.stylesheet}: generated text {text!r} on {label} ({selector})"
                    )
    return problems


HOOK_TOKEN = re.compile(r"#[-\w]+|\.[-\w]+|\[data-page-id=\"[^\"]+\"\]")


def stylesheet_hooks(files: dict[str, bytes]) -> set[str]:
    """Every id, class and `data-page-id` value a selector of the theme's stylesheets names."""
    found: set[str] = set()
    for rule in rules(files):
        for selector in rule.selectors:
            cleaned = re.sub(r"\[data-page-id='([^']+)'\]", r'[data-page-id="\1"]', selector)
            found.update(HOOK_TOKEN.findall(cleaned))
    return found


def hook_listing_findings(files: dict[str, bytes], record_text: str) -> list[str]:
    listings = latest_entry_listings(record_text)
    if not listings.has_hooks:
        return ["identity/theme-review.md: latest entry lacks the parent-hook listing"]
    named, listed = stylesheet_hooks(files), set(listings.hooks)
    return [
        f"hook {hook}: named by a stylesheet, not listed" for hook in sorted(named - listed)
    ] + [f"hook {hook}: listed, named by no stylesheet" for hook in sorted(listed - named)]
