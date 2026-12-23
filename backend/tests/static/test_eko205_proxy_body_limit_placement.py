"""EKO-2-05 (#196) K-05, static half: the shipped `proxy/Caddyfile` cuts /api/ request bodies in
the application site's route, before `reverse_proxy /api/*`, at or just above the backend's own
`REQUEST_BODY_LIMIT`. Each planted violation of the real file is found; the real file passes. The
runtime half runs the block in the pinned Caddy image
(`tests/runtime/test_eko205_proxy_body_limit.py`).
"""

import pytest

from app.main import REQUEST_BODY_LIMIT
from tests.support.proxy_body_limit import (
    MAX_MARGIN,
    app_site_request_body,
    placement_violations,
    size_in_bytes,
)
from tests.support.repo import REPO_ROOT

CADDYFILE = (REPO_ROOT / "proxy" / "Caddyfile").read_text(encoding="utf-8").replace("\r\n", "\n")
BLOCK = "\t\trequest_body /api/* {\n\t\t\tmax_size 2112KiB\n\t\t}\n"


def test_eko205_k05_the_shipped_caddyfile_places_the_limit() -> None:
    assert placement_violations(CADDYFILE, REQUEST_BODY_LIMIT) == []
    block = app_site_request_body(CADDYFILE)
    assert block is not None
    assert REQUEST_BODY_LIMIT < size_in_bytes(block.max_size) <= REQUEST_BODY_LIMIT + MAX_MARGIN


def test_eko205_k05_the_block_text_is_the_expected_one() -> None:
    assert BLOCK in CADDYFILE


PLANTS = {
    "removed": lambda text: text.replace(BLOCK, ""),
    "below the backend's limit": lambda text: text.replace("max_size 2112KiB", "max_size 1MiB"),
    "far above the backend's limit": lambda text: text.replace(
        "max_size 2112KiB", "max_size 64MiB"
    ),
    "after reverse_proxy": lambda text: text.replace(BLOCK, "").replace(
        "\t\treverse_proxy /api/* backend:8000\n",
        "\t\treverse_proxy /api/* backend:8000\n" + BLOCK,
    ),
    "on another site": lambda text: text.replace(BLOCK, "").replace(
        "\t\timport no_account_console\n\t\t@public",
        "\t\timport no_account_console\n" + BLOCK + "\t\t@public",
    ),
    "another path": lambda text: text.replace("request_body /api/* {", "request_body /other/* {"),
}


@pytest.mark.parametrize("plant", sorted(PLANTS))
def test_eko205_k05_planted_violation_is_found(plant: str) -> None:
    planted = PLANTS[plant](CADDYFILE)
    assert planted != CADDYFILE, f"the plant {plant!r} changed nothing"
    assert placement_violations(planted, REQUEST_BODY_LIMIT) != []


@pytest.mark.parametrize(
    ("size", "expected"),
    [("2112KiB", 2112 * 1024), ("2MiB", 2 * 1024 * 1024), ("10B", 10), ("2097152", 2097152)],
)
def test_eko205_k05_sizes_read(size: str, expected: int) -> None:
    assert size_in_bytes(size) == expected


def test_eko205_k05_an_unread_unit_is_refused() -> None:
    with pytest.raises(ValueError):
        size_in_bytes("2GiB")


@pytest.mark.parametrize("name", ["Caddyfile", "Caddyfile.admin", "Caddyfile.closed"])
def test_eko205_k02_no_proxy_trusts_a_client_sent_forwarded_for(name: str) -> None:
    """The backend counts the last `X-Forwarded-For` element as the client address; that holds
    only while no listener trusts an upstream to set it (`trusted_proxies`, `client_ip_headers`)."""
    text = (REPO_ROOT / "proxy" / name).read_text(encoding="utf-8")
    assert "trusted_proxies" not in text
    assert "client_ip_headers" not in text
