"""EKO-2-05 (#196): the proxy cuts a request body for /api/ one layer before the backend.

The shipped `proxy/Caddyfile` application site's `request_body /api/*` block runs, unchanged, in
the Caddy base image `proxy/Dockerfile` pins, in front of an upstream that records every byte it
receives (busybox `nc` in the same image: no further image is pulled). A body of exactly
`max_size` bytes reaches the upstream whole; one byte more is answered 413 by Caddy and never
reaches the upstream whole, whether sent with a `Content-Length` or chunked. In the composition
the backend's own 413 at 2 MiB answers first (`tests/runtime/eko301/test_eko301_r01_body_limit.py`),
which is why the block is exercised here against a recording upstream: it is the layer behind it.
The block's placement in the shipped file is carried on the static surface
(`tests/static/test_eko205_proxy_body_limit_placement.py`).
"""

import http.client
import ipaddress
import re
import subprocess
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.support.proxy_body_limit import app_site_request_body, size_in_bytes
from tests.support.repo import REPO_ROOT

pytestmark = pytest.mark.runtime

DOCKERFILE = REPO_ROOT / "proxy" / "Dockerfile"
CADDYFILE = REPO_ROOT / "proxy" / "Caddyfile"


def base_image() -> str:
    [line] = [
        x for x in DOCKERFILE.read_text(encoding="utf-8").splitlines() if x.startswith("FROM ")
    ]
    return line.split()[1]


def docker(*args: str, check: bool = True) -> str:
    done = subprocess.run(
        ["docker", *args], capture_output=True, text=True, timeout=180, check=False
    )
    if check and done.returncode != 0:
        raise AssertionError(f"docker {args[0]} failed: {done.stderr[-2000:]}")
    return done.stdout


@dataclass
class Bench:
    port: int
    upstream: str
    max_size: int

    def fresh_upstream(self) -> None:
        """One recorded connection per case: `nc -l` serves one connection and exits."""
        docker("exec", self.upstream, "sh", "-c", "pkill nc; : > /tmp/got", check=False)
        docker("exec", "-d", self.upstream, "sh", "-c", "sleep 900 | nc -l -p 9000 > /tmp/got")
        time.sleep(0.5)

    def received(self) -> tuple[bytes, bytes]:
        raw = docker("exec", self.upstream, "sh", "-c", "cat /tmp/got | od -An -v -tx1")
        data = bytes.fromhex("".join(raw.split()))
        head, separator, body = data.partition(b"\r\n\r\n")
        assert separator, f"the upstream received no request head: {head[:200]!r}"
        return head, body

    def received_body(self) -> int:
        head, body = self.received()
        if b"transfer-encoding: chunked" in head.lower():
            return len(dechunked(body))
        return len(body)

    def received_forwarded_for(self) -> list[str]:
        head, _ = self.received()
        return [
            line.split(b":", 1)[1].strip().decode("ascii")
            for line in head.split(b"\r\n")
            if line.lower().startswith(b"x-forwarded-for:")
        ]

    def post(
        self, body: bytes, chunked: bool = False, headers: dict[str, str] | None = None
    ) -> int:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=4)
        try:
            if chunked:
                connection.putrequest("POST", "/api/probe")
                connection.putheader("Transfer-Encoding", "chunked")
                connection.endheaders()
                step = 64 * 1024
                for start in range(0, len(body), step):
                    piece = body[start : start + step]
                    connection.send(b"%x\r\n%s\r\n" % (len(piece), piece))
                connection.send(b"0\r\n\r\n")
            else:
                connection.request("POST", "/api/probe", body=body, headers=headers or {})
            return connection.getresponse().status
        except (TimeoutError, OSError):
            # The recording upstream never answers: a body it took whole waits for a response.
            return 0
        finally:
            connection.close()


def dechunked(body: bytes) -> bytes:
    out, rest = b"", body
    while rest:
        size_line, _, rest = rest.partition(b"\r\n")
        size = int(size_line.split(b";")[0] or b"0", 16)
        if size == 0:
            break
        out, rest = out + rest[:size], rest[size + 2 :]
    return out


@pytest.fixture(scope="module")
def bench(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Bench]:
    block = app_site_request_body(CADDYFILE.read_text(encoding="utf-8"))
    assert block is not None, "the application site has no request_body block for /api/*"
    directory: Path = tmp_path_factory.mktemp("eko205-proxy")
    caddyfile = directory / "Caddyfile"
    caddyfile.write_text(
        "{\n\tadmin off\n\tauto_https off\n}\n"
        f":8080 {{\n\troute {{\n{block.text}\n\t\treverse_proxy /api/* upstream:9000\n\t}}\n}}\n",
        encoding="utf-8",
    )
    tag = uuid.uuid4().hex[:8]
    network, upstream, caddy = f"eko205-{tag}", f"eko205-up-{tag}", f"eko205-caddy-{tag}"
    image = base_image()
    docker("network", "create", network)
    try:
        docker(
            "run", "-d", "--name", upstream, "--network", network, "--network-alias", "upstream",
            "--entrypoint", "sleep", image, "900",
        )  # fmt: skip
        docker(
            "run", "-d", "--name", caddy, "--network", network, "-p", "127.0.0.1::8080",
            "--entrypoint", "sleep", image, "900",
        )  # fmt: skip
        docker("cp", str(caddyfile), f"{caddy}:/etc/caddy/Caddyfile")
        docker(
            "exec",
            "-d",
            caddy,
            "caddy",
            "run",
            "--config",
            "/etc/caddy/Caddyfile",
            "--adapter",
            "caddyfile",
        )
        mapped = docker("port", caddy, "8080/tcp").strip().splitlines()[0]
        port = int(re.sub(r".*:", "", mapped))
        for _ in range(50):
            try:
                http.client.HTTPConnection("127.0.0.1", port, timeout=1).connect()
                break
            except OSError:
                time.sleep(0.2)
        yield Bench(port=port, upstream=upstream, max_size=size_in_bytes(block.max_size))
    finally:
        docker("rm", "-f", upstream, caddy, check=False)
        docker("network", "rm", network, check=False)


@pytest.mark.parametrize("chunked", [False, True], ids=["content-length", "chunked"])
def test_eko205_k05_a_body_at_the_limit_reaches_the_upstream_whole(
    bench: Bench, chunked: bool
) -> None:
    bench.fresh_upstream()
    status = bench.post(b"a" * bench.max_size, chunked=chunked)
    assert status != 413, status
    time.sleep(0.5)
    assert bench.received_body() == bench.max_size


@pytest.mark.parametrize("chunked", [False, True], ids=["content-length", "chunked"])
def test_eko205_k05_one_byte_more_is_413_at_the_proxy_and_never_reaches_the_upstream_whole(
    bench: Bench, chunked: bool
) -> None:
    bench.fresh_upstream()
    assert bench.post(b"a" * (bench.max_size + 1), chunked=chunked) == 413
    time.sleep(0.5)
    assert bench.received_body() <= bench.max_size


SPOOFED = "198.51.100.9"


def test_eko205_k02_proxy_replaces_a_client_sent_forwarded_for(bench: Bench) -> None:
    """The edge half of K-02: what the backend counts is the address `proxy` saw, never a value
    the client sent; the shipped site configures no `trusted_proxies`, nor does this bench."""
    bench.fresh_upstream()
    bench.post(b"{}", headers={"X-Forwarded-For": f"{SPOOFED}, {SPOOFED}"})
    time.sleep(0.5)
    forwarded = bench.received_forwarded_for()
    assert len(forwarded) == 1, forwarded
    assert SPOOFED not in forwarded[0], forwarded
    assert "," not in forwarded[0], forwarded
    ipaddress.ip_address(forwarded[0])


def test_eko205_k02_contrast_without_a_client_value_proxy_still_sets_one(bench: Bench) -> None:
    bench.fresh_upstream()
    bench.post(b"{}")
    time.sleep(0.5)
    [forwarded] = bench.received_forwarded_for()
    ipaddress.ip_address(forwarded)
