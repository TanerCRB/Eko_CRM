"""EKO-2-03 K-01 and ADR-0003-C58 (static half): the P2 sign-in look as passive theme content.

- K-01: every PNG the theme ships is named by its stylesheet and every image the stylesheet
  names exists (case-sensitively); no OTP page template is overridden; the review record is
  unchanged up to the end of its 2026-11-13 entry and gains exactly one new last entry against
  Keycloak 26.8.1. The existing C29/C31 checks stay as they are and run on the same theme.
- C58: every non-empty string the stylesheets generate is listed verbatim in the latest review
  entry and the listing holds no other string; no rule generating text selects the heading, a
  label, field, button, link or message area; the parent hooks the stylesheets name are listed.

Each one-violation fixture is the unmodified theme with one change and must fail naming its item.
"""

from collections.abc import Callable

import pytest

from tests.static.test_k07_changeset import at_base
from tests.support import eko203_theme as t3
from tests.support import theme_checks as tc

Files = dict[str, bytes]
CSS = "login/resources/css/eko-crm.css"


@pytest.fixture
def theme() -> Files:
    return tc.repository_theme()


@pytest.fixture
def record() -> str:
    return tc.REVIEW_RECORD.read_text(encoding="utf-8")


def pngs(files: Files) -> list[str]:
    return sorted(name for name in files if name.endswith(".png"))


# K-01: image references both ways -------------------------------------------------------------


def test_k01_every_png_is_referenced_and_every_reference_exists(theme: Files) -> None:
    assert pngs(theme), "the theme ships no PNG (the P2 look needs the artwork and the mark)"
    assert t3.image_reference_findings(theme) == []
    referenced = {resolved for _, _, resolved in t3.image_references(theme)}
    assert referenced == set(pngs(theme))


def test_k01_the_unmodified_theme_still_passes_c29_and_c31(theme: Files, record: str) -> None:
    assert tc.theme_violations(theme) == []
    dockerfile = tc.DOCKERFILE.read_text(encoding="utf-8")
    assert tc.review_violations(theme, dockerfile, record) == []


def rename_on_disk(files: Files) -> Files:
    """The mutation: a shipped PNG renamed while the stylesheet still names the old name."""
    name = pngs(files)[0]
    renamed = name.replace(".png", "-renamed.png")
    return {**{k: v for k, v in files.items() if k != name}, renamed: files[name]}


def orphan(files: Files) -> Files:
    return {**files, "login/resources/img/eko203-orphan.png": files[pngs(files)[0]]}


def case_twin(files: Files) -> Files:
    """`Leaf.png` versus `leaf.png`: the file renamed by case only."""
    name = pngs(files)[0]
    head, _, base = name.rpartition("/")
    twin = f"{head}/{base[0].upper()}{base[1:]}"
    assert twin != name
    return {**{k: v for k, v in files.items() if k != name}, twin: files[name]}


def reference_renamed(files: Files) -> Files:
    text = files[CSS].decode("utf-8")
    name = pngs(files)[0].rsplit("/", 1)[-1]
    assert name in text
    return {**files, CSS: text.replace(name, "eko203-missing.png", 1).encode("utf-8")}


def root_relative(files: Files) -> Files:
    text = files[CSS].decode("utf-8")
    assert "url(../img/" in text
    return {**files, CSS: text.replace("url(../img/", "url(/img/", 1).encode("utf-8")}


@pytest.mark.parametrize(
    ("mutation", "named"),
    [
        pytest.param(rename_on_disk, CSS, id="png-renamed-on-disk"),
        pytest.param(orphan, "login/resources/img/eko203-orphan.png", id="orphan-png"),
        pytest.param(case_twin, CSS, id="case-only-twin"),
        pytest.param(reference_renamed, CSS, id="reference-to-no-file"),
        pytest.param(root_relative, CSS, id="root-relative-reference"),
    ],
)
def test_k01_one_reference_violation_is_named(
    theme: Files, mutation: Callable[[Files], Files], named: str
) -> None:
    assert t3.image_reference_findings(theme) == []
    changed = mutation(theme)
    assert tc.theme_violations(changed) == [], "C29 alone must not see this violation"
    found = t3.image_reference_findings(changed)
    assert any(item.startswith(f"{named}:") for item in found), found


@pytest.mark.parametrize(
    ("written", "resolved"),
    [
        ("../img/mark.png", "login/resources/img/mark.png"),
        ("'../img/mark.png'", None),  # quotes are stripped by the url() parser, not here
        ("../img/mark.png?v=1", "login/resources/img/mark.png"),
        ("../img/mark.png#frag", "login/resources/img/mark.png"),
        ("../css/../img/mark.png", "login/resources/img/mark.png"),
        ("/img/mark.png", None),
        ("data:image/png;base64,AAAA", None),
        ("../../../../x.png", None),
    ],
)
def test_k01_reference_resolution_edges(written: str, resolved: str | None) -> None:
    if written.startswith("'"):
        css = f".x {{ background: url({written}); }}".encode()
        refs = t3.image_references({CSS: css})
        assert [item[2] for item in refs] == ["login/resources/img/mark.png"]
        return
    assert t3.resolve_reference(CSS, written) == resolved


def test_k01_an_empty_theme_passes_the_reference_test_and_is_not_proof_alone() -> None:
    assert t3.image_reference_findings({}) == []


# K-01: no OTP template ----------------------------------------------------------------------


def test_k01_no_otp_page_template_is_overridden(theme: Files) -> None:
    assert t3.otp_template_findings(theme) == []
    assert tc.overridden_templates(theme) == set()


@pytest.mark.parametrize("template", sorted(t3.OTP_TEMPLATES))
def test_k01_a_planted_otp_template_is_named(theme: Files, template: str) -> None:
    planted = {**theme, f"login/{template}": b"<#import 'template.ftl' as layout>\n"}
    assert t3.otp_template_findings(planted) == [
        f"login/{template}: overrides an OTP page template"
    ]


# K-01: the review record gains exactly one new last entry -------------------------------------


def test_k01_review_record_is_append_only_with_exactly_one_new_entry(record: str) -> None:
    """While this change set is open (its entry is not in the base), the record gains exactly
    the one EKO-2-03 entry; once merged, later review entries may follow it (R-02), while the
    text up to the 2026-11-13 entry and the order stay guarded."""
    merged = not t3.change_set_open(at_base("identity/theme-review.md"))
    assert t3.append_only_findings(record, merged=merged) == []
    if not merged:
        assert tc.latest_review_entry(record).version == "26.8.1"


def synthetic_entry(heading: str) -> str:
    return f"\n{heading}\n\n- Overridden templates: none.\n"


@pytest.fixture
def accepted_prefix(record: str) -> str:
    prefix, _ = t3.split_after_accepted(record)
    return prefix


def test_k01_append_only_on_the_pre_merge_base(accepted_prefix: str) -> None:
    """Base without the EKO-2-03 entry (the change set open): exactly one new entry."""
    base = accepted_prefix
    assert t3.change_set_open(base)
    merged = not t3.change_set_open(base)
    one = accepted_prefix + synthetic_entry(t3.TASK_ENTRY)
    assert t3.append_only_findings(one, merged=merged) == []
    later = one + synthetic_entry("## 2027-03-01 — reviewed against Keycloak 26.9.0")
    assert t3.append_only_findings(later, merged=merged) != []
    assert t3.append_only_findings(accepted_prefix, merged=merged) != []


def test_k01_append_only_on_the_post_merge_base(accepted_prefix: str) -> None:
    """Base holding the EKO-2-03 entry (merged): a later upgrade entry is allowed; dropping
    or replacing the EKO-2-03 entry, or editing the accepted text, still fails."""
    base = accepted_prefix + synthetic_entry(t3.TASK_ENTRY)
    assert not t3.change_set_open(base)
    merged = not t3.change_set_open(base)
    later = base + synthetic_entry("## 2027-03-01 — reviewed against Keycloak 26.9.0")
    assert t3.append_only_findings(base, merged=merged) == []
    assert t3.append_only_findings(later, merged=merged) == []
    dropped = accepted_prefix + synthetic_entry("## 2027-03-01 — reviewed against Keycloak 26.9.0")
    assert t3.append_only_findings(dropped, merged=merged) != []
    edited = later.replace("Login theme review record", "Login theme record", 1)
    assert edited != later
    assert "identity/theme-review.md: text up to the 2026-11-13 entry changed" in (
        t3.append_only_findings(edited, merged=merged)
    )


def test_k01_change_set_open_reads_only_the_entry_heading() -> None:
    assert t3.change_set_open(None)
    assert t3.change_set_open("# record\n\n" + t3.LAST_ACCEPTED_ENTRY + "\n")
    assert not t3.change_set_open("# record\r\n\r\n" + t3.TASK_ENTRY + "\r\n")


def fold_into_accepted_entry(record: str) -> str:
    """The new keys added to the 2026-11-13 entry instead of a new one."""
    text = t3.normalised(record)
    prefix, _ = t3.split_after_accepted(text)
    at = prefix.rfind("`code-copy-failure`.")  # the last listing: the 2026-11-13 entry's
    assert at > prefix.index(t3.LAST_ACCEPTED_ENTRY)
    folded = prefix[:at] + "`code-copy-failure`, `doLogIn`." + prefix[at + 20 :]
    assert folded != prefix
    return folded


def test_k01_keys_folded_into_the_accepted_entry_pass_c31_shape_but_fail_append_only(
    theme: Files, record: str
) -> None:
    folded = fold_into_accepted_entry(record)
    found = t3.append_only_findings(folded, merged=False)
    assert "identity/theme-review.md: text up to the 2026-11-13 entry changed" in found
    assert any("entries after 2026-11-13 are []" in item for item in found), found


def test_k01_a_second_appended_entry_fails(record: str) -> None:
    doubled = t3.normalised(record) + "\n## 2026-12-18 — reviewed against Keycloak 26.8.1\n"
    found = t3.append_only_findings(doubled, merged=False)
    assert any("entries after 2026-11-13" in item for item in found)


# ADR-0003-C58: generated text and hooks -------------------------------------------------------


def test_c58_generated_text_is_listed_and_never_on_a_heading_or_control(
    theme: Files, record: str
) -> None:
    assert t3.generated_text_findings(theme, record) == []
    produced = {text for _, text in t3.generated_strings(theme)}
    assert {t3.CLAIM, t3.LEAD} <= produced


def test_c58_every_hook_the_stylesheets_name_is_listed(theme: Files, record: str) -> None:
    assert t3.hook_listing_findings(theme, record) == []
    assert '[data-page-id="login-login"]' in t3.stylesheet_hooks(theme)


def with_css(files: Files, extra: str) -> Files:
    return {**files, CSS: files[CSS] + extra.encode("utf-8")}


C58_FIXTURES = [
    ("unlisted-string", '\n#kc-header::after { content: "Nowy tekst"; }\n', "'Nowy tekst'"),
    ("on-page-title", '\n#kc-page-title::after { content: "Witaj ponownie"; }\n', "page heading"),
    ("on-label", '\n.pf-v5-c-form__group label::before { content: "eko"; }\n', "a label"),
    ("on-button", '\n#kc-login::after { content: "eko"; }\n', "a button"),
    ("on-link", '\n#kc-form a::after { content: "eko"; }\n', "a link"),
    ("on-alert", '\n.pf-v5-c-alert__title::before { content: "eko"; }\n', "message area"),
]


@pytest.mark.parametrize(
    ("extra", "named"),
    [pytest.param(extra, named, id=fixture_id) for fixture_id, extra, named in C58_FIXTURES],
)
def test_c58_each_one_violation_fixture_fails_naming_its_item(
    theme: Files, record: str, extra: str, named: str
) -> None:
    found = t3.generated_text_findings(with_css(theme, extra), record)
    assert any(named in item for item in found), found


def test_c58_a_listed_string_no_stylesheet_generates_fails(theme: Files, record: str) -> None:
    # The latest entry's listing, the one `latest_entry_listings` reads (EKO-2-04 S-1).
    head, listing, tail = t3.normalised(record).rpartition(t3.GENERATED_LISTING)
    text = head + listing + " `Nieużywany tekst`," + tail
    found = t3.generated_text_findings(theme, text)
    assert "listed text 'Nieużywany tekst': not generated by any stylesheet" in found


def test_c58_an_unlisted_and_a_stale_hook_fail(theme: Files, record: str) -> None:
    extra = with_css(theme, "\n#kc-eko203-unlisted { color: red; }\n")
    assert "hook #kc-eko203-unlisted: named by a stylesheet, not listed" in (
        t3.hook_listing_findings(extra, record)
    )
    # The latest entry's listing, the one `latest_entry_listings` reads (EKO-2-04 S-1).
    head, listing, tail = t3.normalised(record).rpartition(t3.HOOK_LISTING)
    stale = head + listing + " `#kc-stale`," + tail
    assert "hook #kc-stale: listed, named by no stylesheet" in t3.hook_listing_findings(
        theme, stale
    )


def test_c58_css_escapes_and_alternative_text_are_read() -> None:
    css = b'.x::before { content: "a\\0105 b" / ""; } .y::after{content:\'c;d\'}'
    assert [text for _, text in t3.generated_strings({CSS: css})] == ["aąb", "c;d"]
