"""EKO-1-43 K-01 and K-02: test-side observation of what one page does around a logout.

Instrumentation lives here, in the test, never in `frontend/src` (impact map, ADR-0005): a Chrome
DevTools session on the page records

- every main-frame navigation request with its initiator (the CDP initiator type and the top
  stack frames: function, script file, line and column of the shipped bundle), its answer or its
  cancellation;
- every main-frame commit (Playwright's `framenavigated`);
- every `/api/` request of the application origin: when it was sent, when its answer arrived and
  its status, or how it failed;
- the marks the test sets (the logout click, a release of a held request).

Times are wall-clock milliseconds relative to the first mark named `CLICK` (or the first event);
network times come from the browser's own timestamps. Values are redacted as they are recorded:
the two hosts become `<app>` and `<auth>`, every query value except `return_to` becomes
`<redacted>` (the callback's `code` and `state`, Keycloak's parameters), and no header or cookie
is read. When `EKO143_TRACE_DIR` names a directory (outside the repository), `write` puts the
trace there; otherwise nothing is written.
"""

import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from playwright.sync_api import Frame, Page

from tests.runtime.conftest import Composition

CLICK = "logout click"
TRACE_DIR = "EKO143_TRACE_DIR"
STACK_FRAMES = 6


@dataclass(frozen=True)
class Event:
    at: float  # seconds since the epoch
    kind: str
    text: str


class Trace:
    def __init__(self, page: Page, composition: Composition) -> None:
        env = composition.env
        self.hosts = {env["APP_HOST"]: "<app>", env["AUTH_HOST"]: "<auth>"}
        self.app_host = env["APP_HOST"]
        self.page = page
        self.events: list[Event] = []
        self.offset = 0.0  # wall clock minus the browser's monotonic network clock
        self.watched: dict[str, str] = {}  # CDP request id -> label
        self.cdp = page.context.new_cdp_session(page)
        tree: Any = self.cdp.send("Page.getFrameTree")
        self.main_frame = str(tree["frameTree"]["frame"]["id"])
        self.cdp.on("Network.requestWillBeSent", self._sent)
        self.cdp.on("Network.responseReceived", self._answered)
        self.cdp.on("Network.loadingFailed", self._failed)
        self.cdp.send("Network.enable")
        # Async stacks let a navigation's initiator reach past the awaited fetch to its caller.
        self.cdp.send("Debugger.enable")
        self.cdp.send("Debugger.setAsyncCallStackDepth", {"maxDepth": 16})
        page.on("framenavigated", self._committed)

    def redact(self, url: str) -> str:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https"):
            return parts.scheme + ":"
        host = self.hosts.get(parts.hostname or "", "<other>")
        pairs = parse_qsl(parts.query, keep_blank_values=True)
        query = "&".join(f"{k}={v if k == 'return_to' else '<redacted>'}" for k, v in pairs)
        return host + parts.path + (f"?{query}" if query else "")

    def mark(self, name: str) -> None:
        self.events.append(Event(time.time(), "mark", name))

    def _at(self, timestamp: float) -> float:
        return timestamp + self.offset

    def _sent(self, params: dict[str, Any]) -> None:
        self.offset = float(params["wallTime"]) - float(params["timestamp"])
        request = params["request"]
        url = str(request["url"])
        request_id = str(params["requestId"])
        at = float(params["wallTime"])
        if params.get("type") == "Document" and params.get("frameId") == self.main_frame:
            label = f"{request['method']} {self.redact(url)}"
            if "redirectResponse" in params:
                self.events.append(Event(at, "nav-redirect", f"-> {self.redact(url)}"))
            else:
                self.events.append(
                    Event(at, "nav-request", f"{label} initiator={initiator(params)}")
                )
            self.watched[request_id] = label
        elif urlsplit(url).hostname == self.app_host and urlsplit(url).path.startswith("/api/"):
            label = f"{request['method']} {self.redact(url)}"
            self.events.append(Event(at, "api-sent", label))
            self.watched[request_id] = label

    def _answered(self, params: dict[str, Any]) -> None:
        label = self.watched.get(str(params["requestId"]))
        if label is not None:
            status = params["response"]["status"]
            at = self._at(float(params["timestamp"]))
            self.events.append(Event(at, "answer", f"{status} {label}"))

    def _failed(self, params: dict[str, Any]) -> None:
        label = self.watched.get(str(params["requestId"]))
        if label is not None:
            reason = params.get("errorText", "")
            canceled = " (canceled)" if params.get("canceled") else ""
            at = self._at(float(params["timestamp"]))
            self.events.append(Event(at, "failed", f"{label}: {reason}{canceled}"))

    def _committed(self, frame: Frame) -> None:
        if frame == self.page.main_frame:
            self.events.append(Event(time.time(), "commit", self.redact(frame.url)))

    def lines(self, zero: str = CLICK) -> list[str]:
        ordered = sorted(self.events, key=lambda e: e.at)
        clicks = [e.at for e in ordered if e.kind == "mark" and e.text == zero]
        start = clicks[0] if clicks else (ordered[0].at if ordered else 0.0)
        return [f"{(e.at - start) * 1000:+10.1f} ms  {e.kind:<12} {e.text}" for e in ordered]

    def write(self, name: str, zero: str = CLICK) -> Path | None:
        directory = os.environ.get(TRACE_DIR)
        if not directory:
            return None
        target = Path(directory) / f"{name}.txt"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(self.lines(zero)) + "\n", encoding="utf-8")
        return target


def initiator(params: dict[str, Any]) -> str:
    """The CDP initiator of a request: its type and the top frames of its (async) stack."""
    found = params.get("initiator") or {}
    frames: list[str] = []
    stack = found.get("stack")
    while stack is not None and len(frames) < STACK_FRAMES:
        if stack.get("description"):
            frames.append(f"[{stack['description']}]")
        for call in stack.get("callFrames", []):
            if len(frames) >= STACK_FRAMES:
                break
            script = str(call.get("url", "")).rsplit("/", 1)[-1] or "<inline>"
            name = call.get("functionName") or "(anonymous)"
            frames.append(f"{name} at {script}:{call['lineNumber'] + 1}:{call['columnNumber'] + 1}")
        stack = stack.get("parent")
    return str(found.get("type", "?")) + (" " + " < ".join(frames) if frames else "")
