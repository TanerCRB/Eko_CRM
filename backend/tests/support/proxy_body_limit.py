"""The application site's request-body limit in `proxy/Caddyfile` (EKO-2-05, #196), read as text.

`app_site_request_body` returns the `request_body /api/* { max_size ... }` block of the
`{$APP_HOST}` site, or None; `placement_violations` names what is wrong with where it stands and
what it allows, against the backend's own `REQUEST_BODY_LIMIT`.
"""

import re
from dataclasses import dataclass

# The margin above the backend's limit: small enough that the proxy is a real bound, large enough
# that a request the backend refuses with its own 413 is never cut short at the proxy.
MAX_MARGIN = 128 * 1024

_UNITS = {"": 1, "B": 1, "KiB": 1024, "MiB": 1024 * 1024, "KB": 1000, "MB": 1000 * 1000}
_BLOCK = re.compile(
    r"^(?P<text>[ \t]*request_body[ \t]+/api/\*[ \t]*\{[ \t]*\n"
    r"[ \t]*max_size[ \t]+(?P<size>\S+)[ \t]*\n[ \t]*\})",
    re.M,
)


@dataclass(frozen=True)
class RequestBody:
    text: str
    max_size: str


def app_site(caddyfile: str) -> str | None:
    """The `{$APP_HOST} { ... }` site's body, up to its closing brace at column zero."""
    match = re.search(r"^\{\$APP_HOST\} \{\n(?P<body>.*?)^\}", caddyfile, re.M | re.S)
    return match.group("body") if match else None


def app_site_request_body(caddyfile: str) -> RequestBody | None:
    site = app_site(caddyfile.replace("\r\n", "\n"))
    if site is None:
        return None
    match = _BLOCK.search(site)
    return RequestBody(match.group("text"), match.group("size")) if match else None


def size_in_bytes(size: str) -> int:
    match = re.fullmatch(r"(\d+)([A-Za-z]*)", size)
    if match is None or match.group(2) not in _UNITS:
        raise ValueError(f"not a size this check reads: {size!r}")
    return int(match.group(1)) * _UNITS[match.group(2)]


def placement_violations(caddyfile: str, backend_limit: int) -> list[str]:
    site = app_site(caddyfile.replace("\r\n", "\n"))
    if site is None:
        return ["no {$APP_HOST} site"]
    block = app_site_request_body(caddyfile)
    if block is None:
        return ["the application site has no `request_body /api/* { max_size ... }` block"]
    problems = []
    size = size_in_bytes(block.max_size)
    if size < backend_limit:
        problems.append(f"max_size {size} is below the backend's limit {backend_limit}")
    if size > backend_limit + MAX_MARGIN:
        problems.append(f"max_size {size} is more than {MAX_MARGIN} bytes above the backend's")
    route = re.search(r"^\troute \{\n(?P<body>.*?)^\t\}", site, re.M | re.S)
    if route is None or block.text not in route.group("body"):
        problems.append("the request_body block is not inside the site's route")
    else:
        body = route.group("body")
        proxy = body.find("reverse_proxy /api/*")
        if proxy == -1 or body.find(block.text) > proxy:
            problems.append("the request_body block does not come before `reverse_proxy /api/*`")
    return problems
