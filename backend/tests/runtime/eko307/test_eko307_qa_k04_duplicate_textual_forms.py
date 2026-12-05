"""EKO-3-07 K-04, QA contrast (G-9 A, "each named once"; developer assumption A-04: a duplicate
is judged on the parsed identifier, not on its text): one customer named twice in two textual forms
of the same UUID is refused 422 repeating no submitted value, and nothing changes.

The K-04 tests send a duplicate only in one lower-case form, so a check comparing the submitted
strings instead of the identifiers passed them. Each case here pairs the canonical form with one
other form pydantic parses to the same UUID (upper case, no hyphens, braces, a `urn:uuid:` prefix);
the contrast sends that other form alone, so the only difference is the second naming. Runtime, on
real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import pytest

from tests.runtime.eko201.conftest import FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko307.conftest import (
    NOW,
    moved,
    owners,
    plant_customer,
    reassign,
    snapshot,
)

pytestmark = pytest.mark.runtime


def forms(identifier: str) -> dict[str, str]:
    return {
        "upper case": identifier.upper(),
        "no hyphens": identifier.replace("-", ""),
        "braces": "{" + identifier + "}",
        "urn": f"urn:uuid:{identifier}",
    }


class Scene:
    def __init__(self, crm: Crm, clock: FakeClock) -> None:
        assert clock.at == NOW
        self.crm = crm
        crm.login(REP_A, ["rep"])
        crm.login(REP_B, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.x = plant_customer(crm.pg, REP_A, "Gospodarstwo QA K04 X")


@pytest.fixture
def scene(crm: Crm, clock: FakeClock) -> Scene:
    return Scene(crm, clock)


def test_k04_qa_one_customer_named_in_two_textual_forms_is_422_and_changes_nothing(
    scene: Scene,
) -> None:
    before = snapshot(scene.crm.pg)
    for name, other in forms(scene.x).items():
        response = reassign(scene.manager, [scene.x, other], REP_B)
        assert response.status_code == 422, (name, response.text[:300])
        assert [error["type"] for error in response.json()["detail"]] == ["duplicate_identifier"]
        assert scene.x not in response.text.lower(), name
        assert scene.x.replace("-", "") not in response.text.lower(), name
        assert '"input"' not in response.text, name
    assert snapshot(scene.crm.pg) == before


@pytest.mark.parametrize("name", ["upper case", "no hyphens", "braces", "urn"])
def test_k04_qa_contrast_the_other_form_alone_moves_the_customer(scene: Scene, name: str) -> None:
    moved(reassign(scene.manager, [forms(scene.x)[name]], REP_B))
    assert owners(scene.crm.pg, "customer")[scene.x] == REP_B
