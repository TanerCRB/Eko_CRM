"""EKO-2-05 (#170) K-02: the address a login start is counted under, and how it is stored.

`counted_address` reads the last `X-Forwarded-For` element (the one `proxy` sets), falls back to
the peer only when the header is absent, counts IPv6 per /64 and IPv4-mapped IPv6 as IPv4, and
yields None for anything that is not an IP address. `keyed_digest` under `derive_key` is what is
stored: stable for one key, different under another, and never the address itself.
"""

import pytest

from app.auth.addresses import IPV6_PREFIX, counted_address
from app.core.crypto import derive_key, keyed_digest

KEY = b"k" * 32


@pytest.mark.parametrize(
    ("forwarded_for", "peer", "counted"),
    [
        ("203.0.113.7", None, "203.0.113.7"),
        ("203.0.113.7", "10.0.0.2", "203.0.113.7"),
        ("198.51.100.1, 203.0.113.7", None, "203.0.113.7"),
        ("198.51.100.1,203.0.113.7 ", None, "203.0.113.7"),
        (None, "10.0.0.2", "10.0.0.2"),
        ("2001:db8:1:2:aaaa:bbbb:cccc:dddd", None, "2001:db8:1:2::/64"),
        ("2001:db8:1:2::1", None, "2001:db8:1:2::/64"),
        ("::ffff:203.0.113.7", None, "203.0.113.7"),
    ],
)
def test_eko205_k02_counted_address(
    forwarded_for: str | None, peer: str | None, counted: str
) -> None:
    assert counted_address(forwarded_for, peer) == counted


@pytest.mark.parametrize(
    ("forwarded_for", "peer"),
    [
        (None, None),
        (None, "testclient"),
        ("unknown", None),
        ("", None),
        ("203.0.113.7, not-an-address", None),
        # A header that names nothing is not replaced by the peer: the header is what proxy sets.
        ("garbage", "10.0.0.2"),
    ],
)
def test_eko205_k02_no_ip_address_counts_nothing(
    forwarded_for: str | None, peer: str | None
) -> None:
    assert counted_address(forwarded_for, peer) is None


def test_eko205_k02_ipv6_networks_differ_past_the_prefix() -> None:
    assert IPV6_PREFIX == 64
    assert counted_address("2001:db8:1:2::1", None) != counted_address("2001:db8:1:3::1", None)


def test_eko205_k02_keyed_digest_is_stable_and_key_bound() -> None:
    address_key = derive_key(KEY, "login-start client address")
    first = keyed_digest(address_key, "203.0.113.7")
    assert first == keyed_digest(address_key, "203.0.113.7")
    assert len(first) == 64 and int(first, 16) >= 0
    assert "203.0.113.7" not in first
    assert first != keyed_digest(address_key, "203.0.113.8")
    assert first != keyed_digest(derive_key(KEY, "another purpose"), "203.0.113.7")
    assert first != keyed_digest(derive_key(b"j" * 32, "login-start client address"), "203.0.113.7")


def test_eko205_k02_derived_key_is_not_the_server_key() -> None:
    derived = derive_key(KEY, "login-start client address")
    assert derived != KEY
    assert len(derived) == 32
