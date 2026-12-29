"""EKO-2-06 (#171): the U-02 disproof is tied to the Keycloak base it was observed on.

EKO-2-01 relies on Keycloak's logout endpoint accepting a rotated-out refresh token of a live
session (U-02): the runtime carrier
`test_u02_back_channel_logout_with_a_rotated_out_refresh_token` asserts the observation
`U02_OBSERVED`, recorded against one pinned base. The disproof holds only for that base, so the
carrier records the base too (`U02_OBSERVED_BASE`), and this static check (which runs on every
pull request, unlike the runtime suite) fails as soon as the Keycloak `FROM` of
`identity/Dockerfile` names any other base. A base change therefore cannot merge until the
recorded base is updated, which the Dockerfile's duty says follows a re-run of the carrier against
the new base (re-recording both constants and the evidence). The check cannot see the re-run
itself; it makes the duty impossible to miss. The
constant is read from the carrier's source, never imported, so the check needs no runtime
dependency. A second check keeps the duty discoverable: the Dockerfile's base comment names it.
"""

import ast
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.support.repo import REPO_ROOT
from tests.support.theme_checks import DOCKERFILE

CARRIER = REPO_ROOT / "backend" / "tests" / "runtime" / "test_eko201_keycloak_login.py"
CARRIER_TEST = "test_u02_back_channel_logout_with_a_rotated_out_refresh_token"
KEYCLOAK_IMAGE = "quay.io/keycloak/keycloak:"

Plant = Callable[[str, str], tuple[str, str]]


def keycloak_base(dockerfile: str) -> str | None:
    """The reference of the one `FROM` line that names the official Keycloak image."""
    references = [
        line.split()[1]
        for line in dockerfile.splitlines()
        if line.strip().upper().startswith("FROM ") and len(line.split()) > 1
    ]
    found = [reference for reference in references if reference.startswith(KEYCLOAK_IMAGE)]
    return found[0] if len(found) == 1 else None


def observed_base(carrier: str) -> str | None:
    """The literal value of `U02_OBSERVED_BASE` in the carrier module, or None."""
    for node in ast.parse(carrier).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "U02_OBSERVED_BASE"
            for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            return value if isinstance(value, str) else None
    return None


def mismatch(dockerfile: str, carrier: str) -> list[str]:
    """Empty when the carrier was observed on the base the Dockerfile builds from."""
    base, observed = keycloak_base(dockerfile), observed_base(carrier)
    if base is None:
        return ["identity/Dockerfile names no single Keycloak base"]
    if observed is None:
        return ["the U-02 carrier records no U02_OBSERVED_BASE"]
    if f"def {CARRIER_TEST}(" not in carrier:
        return [f"the U-02 carrier {CARRIER_TEST} is gone"]
    if base != observed:
        return [f"Keycloak base {base} differs from the U-02 observation base {observed}"]
    return []


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_the_u02_observation_was_recorded_on_the_pinned_keycloak_base() -> None:
    assert mismatch(read(DOCKERFILE), read(CARRIER)) == []


def test_the_dockerfile_base_comment_names_the_u02_rerun_duty() -> None:
    text = read(DOCKERFILE)
    header = text[: text.index("\nFROM ")]
    for named in (CARRIER_TEST, "U02_OBSERVED_BASE", "test_eko206_u02_observed_base.py"):
        assert named in header, named


def _rebase(d: str, change: Callable[[str, str], tuple[str, str]]) -> str:
    """The Dockerfile with its Keycloak base's (tag, digest) changed; derived from the live
    base, so the plant still bites after a legitimate upgrade re-records both sides."""
    base = keycloak_base(d)
    assert base is not None, "fixture premise"
    name_tag, digest = base.split("@", 1)
    name, tag = name_tag.rsplit(":", 1)
    tag, digest = change(tag, digest)
    return d.replace(base, f"{name}:{tag}@{digest}", 1)


def _digest(d: str, c: str) -> tuple[str, str]:
    return _rebase(d, lambda tag, _: (tag, "sha256:" + "0" * 64)), c


def _version(d: str, c: str) -> tuple[str, str]:
    return _rebase(d, lambda tag, digest: (f"{tag}-changed", digest)), c


def _no_record(d: str, c: str) -> tuple[str, str]:
    return d, c.replace("U02_OBSERVED_BASE = (", "U02_SEEN_BASE = (", 1)


def _no_carrier(d: str, c: str) -> tuple[str, str]:
    return d, c.replace(f"def {CARRIER_TEST}(", "def test_u02_renamed(", 1)


def _no_from(d: str, c: str) -> tuple[str, str]:
    return d.replace("FROM quay.io/keycloak/", "FROM example.test/keycloak/", 1), c


@pytest.mark.parametrize(
    ("plant", "expected"),
    [
        pytest.param(_digest, "differs from the U-02 observation base", id="base-digest-changed"),
        pytest.param(_version, "differs from the U-02 observation base", id="base-version-changed"),
        pytest.param(_no_record, "records no U02_OBSERVED_BASE", id="observation-base-removed"),
        pytest.param(_no_carrier, f"{CARRIER_TEST} is gone", id="carrier-removed"),
        pytest.param(_no_from, "names no single Keycloak base", id="keycloak-from-gone"),
    ],
)
def test_each_contrast_fails_naming_the_gap(plant: Plant, expected: str) -> None:
    dockerfile, carrier = read(DOCKERFILE), read(CARRIER)
    assert mismatch(dockerfile, carrier) == [], "fixture premise"
    changed = plant(dockerfile, carrier)
    assert changed != (dockerfile, carrier), "the plant changed nothing"
    found = mismatch(*changed)
    assert len(found) == 1 and expected in found[0], found
