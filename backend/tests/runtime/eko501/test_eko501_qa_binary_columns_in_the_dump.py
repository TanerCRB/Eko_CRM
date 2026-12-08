"""EKO-5-01 K-02, QA addition (ADR-0006 *Token storage*; ADR-0005-C1): the refresh token is stored
only as ciphertext, read through the binary columns of the whole database.

`pg_dump` writes a `bytea` value as hexadecimal text (`\\x6261...`), so a text search of the dump
for a plaintext value never sees one stored in a binary column: the token column itself is one.
QA's mutation EKO-5-01-M07 (store the refresh token unsealed) left the dump search in
`test_eko501_k02_link_stores_only_the_listed_items` green; that test failed only at its later
decryption step. Here every hexadecimal `bytea` literal of the dump is decoded and searched for
each bait value, and the contrast shows the decoding reaches the stored token. Runtime, on real
PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

import re

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko501.conftest import (
    LINKED,
    Links,
    database_dump,
    link,
    stored_token,
)

pytestmark = pytest.mark.runtime

REFRESH = "qa-bait-refresh-token-k02"
ACCESS = "qa-bait-access-token-k02"
# A `bytea` value in `COPY` text: the hex prefix, its backslash escaped once or not at all.
BYTEA = re.compile(r"\\{1,2}x([0-9a-fA-F]+)")


def binary_values(dump: str) -> list[bytes]:
    return [bytes.fromhex(found) for found in BYTEA.findall(dump) if len(found) % 2 == 0]


def test_eko501_qa_k02_no_plaintext_token_in_any_binary_column(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    done = link(links, rep, refresh_token=REFRESH, access_token=ACCESS)
    assert (done.status_code, done.json()) == (200, LINKED), done.text[:300]

    values = binary_values(database_dump(links.pg))

    sealed = stored_token(links.pg, REP_A)
    # Contrast: the decoding sees the link's own binary column, so a plaintext there is visible.
    assert sealed is not None and sealed in values
    for bait in (REFRESH, ACCESS):
        planted = bait.encode("utf-8")
        assert not any(planted in value for value in values), bait


def test_eko501_qa_k02_contrast_the_decoding_finds_a_known_plaintext() -> None:
    """The decoder itself: a dump line holding a plaintext as `bytea` hex is found."""
    line = "1\t\\\\x" + REFRESH.encode("utf-8").hex() + "\tlinked\n"
    assert REFRESH.encode("utf-8") in binary_values(line)
