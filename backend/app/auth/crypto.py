"""Opaque identifiers, their stored hashes, PKCE, and sealing of stored tokens (ADR-0003 *Browser
flow*; key handling ADR-0004 *Secret handling*).

The primitives live in `app.core.crypto` since EKO-5-01, where the worker can reach them too
(ADR-0003 *Layers*: the worker does not depend on `auth`); `auth` keeps importing them from here.
"""

from app.core.crypto import (
    OPAQUE,
    SealBroken,
    Sealer,
    derive_key,
    digest,
    is_opaque,
    keyed_digest,
    new_opaque,
    new_verifier,
    pkce_challenge,
)

__all__ = [
    "OPAQUE",
    "SealBroken",
    "Sealer",
    "derive_key",
    "digest",
    "is_opaque",
    "keyed_digest",
    "new_opaque",
    "new_verifier",
    "pkce_challenge",
]
