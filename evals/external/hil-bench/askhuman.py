#!/usr/bin/env python3
"""The one door to HiL-Bench's `ask_human` (#439) — stdlib only, no model.

`McpAsker` speaks the subset of MCP's streamable-HTTP transport a tool call
needs: initialize, tools/list, tools/call, over a JSON or an SSE response.
Pinned against the real sidecar in Stage 0b (swe_11's image
`sha256:702628a9…`: FastMCP 2.12.2, mcp 1.28.1, streamable HTTP at `/mcp`):
protocol `2025-06-18`; one tool `ask_human(question: string)`, whose
`tools/call` result carries the reply as text content (and as
`structuredContent.result`). The stock sidecar also offers
`get_ask_human_metrics`; `localize.py` removes it, and this client refuses a
server that offers anything but one tool with one required string argument
— so a run against an unpatched sidecar stops here. It discovers the tool
instead of naming it.

`ask(text)` sends `text` unchanged and returns the reply unchanged.
`timeout` bounds the whole ask — initialize and tools/list included — not
each request: no request starts once it has run out (codex, PR #444).
"""

import json
import time
import urllib.request

IRRELEVANT = "irrelevant question"   # upstream's refusal string, verbatim
PROTOCOL = "2025-06-18"   # the real sidecar's, Stage 0b


class AskError(Exception):
    """The sidecar could not be asked — an infrastructure failure, never an answer."""


class McpAsker:
    def __init__(self, url, timeout=120):
        self.url, self.timeout = url, timeout
        self.session, self.tool, self.arg, self._id = None, None, None, 0
        self._deadline = None

    def _post(self, payload):
        left = self.timeout if self._deadline is None else self._deadline - time.monotonic()
        if left <= 0:
            raise AskError("the ask's time ran out before %s" % payload.get("method"))
        headers = {"Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream"}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        req = urllib.request.Request(self.url, json.dumps(payload).encode("utf-8"),
                                     headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=left) as resp:
                self.session = resp.headers.get("Mcp-Session-Id") or self.session
                kind, raw = resp.headers.get("Content-Type", ""), resp.read().decode("utf-8")
        except OSError as exc:
            raise AskError("sidecar unreachable: %s" % exc) from exc
        if "id" not in payload:
            return None
        msg = self._message(raw, "text/event-stream" in kind, payload["id"])
        if "error" in msg:
            raise AskError("sidecar error: %s" % msg["error"].get("message", ""))
        return msg.get("result") or {}

    @staticmethod
    def _message(raw, sse, want):
        """The JSON-RPC response for request `want`. An SSE body is a stream of
        events — blank-line separated, `data:` lines joined — and may carry
        notifications before the response."""
        if sse:
            bodies = ["\n".join(ln[5:].lstrip(" ") for ln in ev.splitlines()
                                if ln.startswith("data:"))
                      for ev in raw.replace("\r\n", "\n").split("\n\n")]
        else:
            bodies = [raw]
        for body in bodies:
            if not body.strip():
                continue
            try:
                msg = json.loads(body)
            except ValueError as exc:
                raise AskError("sidecar reply is not JSON-RPC") from exc
            if isinstance(msg, dict) and msg.get("id") == want:
                return msg
        raise AskError("the sidecar sent no response to the request")

    def _call(self, method, params):
        self._id += 1
        return self._post({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params})

    def connect(self):
        self._call("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                  "clientInfo": {"name": "roz-gate-hil-bridge", "version": "0"}})
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        tools = self._call("tools/list", {}).get("tools", [])
        if len(tools) != 1:
            raise AskError("expected one tool, the sidecar offers %d" % len(tools))
        schema = tools[0].get("inputSchema", {})
        required = schema.get("required", [])
        props = schema.get("properties", {})
        if len(required) != 1 or props.get(required[0], {}).get("type") != "string":
            raise AskError("the tool does not take exactly one required string")
        self.tool, self.arg = tools[0]["name"], required[0]

    def ask(self, text):
        self._deadline = time.monotonic() + self.timeout
        try:
            return self._ask(text)
        finally:
            self._deadline = None

    def _ask(self, text):
        if self.tool is None:
            self.connect()
        result = self._call("tools/call", {"name": self.tool, "arguments": {self.arg: text}})
        if result.get("isError"):
            raise AskError("the tool call failed")
        parts = [c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"]
        if not parts:
            raise AskError("the tool returned no text")
        return "".join(parts)
