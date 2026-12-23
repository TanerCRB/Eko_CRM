"""K-07 static half: the real tree is exactly {0001, 0002, 0003, 0004}; nothing adds a revision
location, so the test-only revisions under backend/tests/ are reachable only through a variant
image."""

from typing import Any

import pytest

from tests.support import migration_checks as mc
from tests.support.repo import REPO_ROOT

ALEMBIC_INI = (REPO_ROOT / "backend" / "alembic.ini").read_text(encoding="utf-8")
VERSIONS = REPO_ROOT / "backend" / "migrations" / "versions"
TEST_REVISIONS = REPO_ROOT / "backend" / "tests" / "runtime" / "revisions"


def real_tree_files() -> list[str]:
    return sorted(p.name for p in VERSIONS.iterdir() if p.is_file() and p.suffix == ".py")


def test_adr0002_c2_real_tree_holds_exactly_the_seven_revision_files() -> None:
    files = real_tree_files()
    assert len(files) == 19
    assert files[0].startswith("0001_")
    assert files[1].startswith("0002_")
    assert files[2].startswith("0003_")
    assert files[3].startswith("0004_")
    assert files[4].startswith("0005_")
    assert files[5].startswith("0006_")
    assert files[6].startswith("0007_")
    assert files[7].startswith("0008_")
    assert files[8].startswith("0009_")
    assert files[9].startswith("0010_")
    assert files[10].startswith("0011_")
    assert files[11].startswith("0012_")
    assert files[12].startswith("0013_")
    assert files[13].startswith("0014_")
    assert files[14].startswith("0015_")
    assert files[15].startswith("0016_")
    assert files[16].startswith("0017_")
    assert files[17].startswith("0018_")
    assert files[18].startswith("0019_")
    assert not set(files) & {p.name for p in TEST_REVISIONS.glob("*.py")}


def test_adr0002_c2_backend_build_context_excludes_the_test_revisions() -> None:
    ignored = (REPO_ROOT / "backend" / ".dockerignore").read_text(encoding="utf-8").split()
    assert "tests" in ignored


@pytest.mark.parametrize("profile", ["dev", "shared"])
def test_adr0002_c2_no_revision_location_is_added(
    profile: str, rendered_dev: dict[str, Any], rendered_shared: dict[str, Any]
) -> None:
    rendered = rendered_dev if profile == "dev" else rendered_shared
    assert mc.version_location_violations(ALEMBIC_INI, rendered) == []


def test_adr0002_c2_revision_location_check_fails_on_version_locations_in_alembic_ini(
    rendered_shared: dict[str, Any],
) -> None:
    planted = ALEMBIC_INI.replace(
        "prepend_sys_path = .\n", "prepend_sys_path = .\nversion_locations = tests/runtime\n"
    )
    assert planted != ALEMBIC_INI
    assert mc.version_location_violations(planted, rendered_shared) != []


def test_adr0002_c2_revision_location_check_fails_on_a_moved_script_location(
    rendered_shared: dict[str, Any],
) -> None:
    planted = ALEMBIC_INI.replace("%(here)s/migrations", "%(here)s/tests/runtime")
    assert mc.version_location_violations(planted, rendered_shared) != []


def test_adr0002_c2_revision_location_check_fails_on_a_service_setting_it(
    rendered_shared: dict[str, Any],
) -> None:
    services = dict(rendered_shared["services"])
    services["migrate"] = {
        **services["migrate"],
        "command": ["alembic", "-x", "version_locations=tests/runtime", "upgrade", "head"],
    }
    assert mc.version_location_violations(ALEMBIC_INI, {"services": services}) != []
