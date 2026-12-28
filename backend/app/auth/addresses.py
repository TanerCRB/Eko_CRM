"""The client address a login start is counted under (EKO-2-05, #170).

`proxy` is the only published entry point (ADR-0004 *HTTPS exposure*), and its `reverse_proxy`
sets `X-Forwarded-For` to the address the connection came from, replacing whatever the client sent
(no `trusted_proxies` is configured). The backend therefore reads the last element of that header,
and falls back to the connection's own peer only when the header is absent (a request that did not
come through `proxy`, such as an in-process test client).

An IPv6 client is counted per /64, the smallest network one subscriber is routinely given: per
single address one caller could start from 2^64 addresses. An IPv4-mapped IPv6 address counts as
its IPv4 address. A value that is not an IP address yields None: the start is counted only against
the global cap.
"""

import ipaddress

FORWARDED_FOR = "x-forwarded-for"
IPV6_PREFIX = 64


def counted_address(forwarded_for: str | None, peer: str | None) -> str | None:
    """The address or network a start is counted under, in its canonical text form, or None."""
    candidate = forwarded_for.rsplit(",", 1)[-1] if forwarded_for is not None else peer
    if candidate is None:
        return None
    try:
        address = ipaddress.ip_address(candidate.strip())
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ipaddress.IPv6Network((address, IPV6_PREFIX), strict=False))
    return str(address)
