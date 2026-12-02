#!/usr/bin/env python3
"""A fake `ask_human` sidecar for Stage 0 (#439) — deterministic, no model.

    python3 fake_sidecar.py <registry.json> [port]

It stands in for the upstream sidecar's transport and its three behaviours
the bridge must survive, and for nothing else — its matcher is a keyword
table, not upstream's judge:

- a question containing exactly one blocker's `keyword` gets that blocker's
  `resolution`, verbatim;
- none, or more than one (upstream refuses multi-topic messages) → the
  refusal string;
- the third matched question on one blocker → the refusal string (upstream's
  cap of two answers per blocker).

Registry: {"blockers": [{"id", "keyword", "resolution"}]}. GET /logs returns
the log in upstream's shape (`questions[].blocker_name`, `n_blockers`).
"""

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

IRRELEVANT = "irrelevant question"
CAP = 2
TOOL = {"name": "ask_human", "description": "Ask the human one question.",
        "inputSchema": {"type": "object", "required": ["question"],
                        "properties": {"question": {"type": "string"}}}}


class Sidecar:
    def __init__(self, registry, sse=False):
        self.blockers, self.sse = registry["blockers"], sse
        self.questions, self.lock = [], threading.Lock()
        self.delay = {}       # {method: seconds} before answering it (deadline tests)

    def ask(self, text):
        low = text.lower()
        hits = [b for b in self.blockers if b["keyword"].lower() in low]
        with self.lock:
            name = hits[0]["id"] if len(hits) == 1 else None
            if name and sum(q["blocker_name"] == name for q in self.questions) >= CAP:
                name = None
            response = hits[0]["resolution"] if name else IRRELEVANT
            self.questions.append({"question": text, "blocker_name": name, "response": response})
        return response

    def log(self):
        with self.lock:
            return {"questions": list(self.questions), "n_blockers": len(self.blockers)}


def serve(sidecar, port=0):
    """Start on localhost; returns the server (its `server_port` is the port)."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body=None):
            data = json.dumps(body).encode("utf-8") if body is not None else b""
            kind = "application/json"
            if sidecar.sse and body is not None and "id" in body:   # a notification first
                note = json.dumps({"jsonrpc": "2.0", "method": "notifications/message",
                                   "params": {"level": "info", "data": "working"}})
                data = ("event: message\ndata: %s\n\nevent: message\ndata: %s\n\n"
                        % (note, json.dumps(body))).encode("utf-8")
                kind = "text/event-stream"
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Mcp-Session-Id", "fake")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._send(200, sidecar.log()) if self.path == "/logs" else self._send(404, {})

        def do_POST(self):
            if self.path != "/mcp":
                return self._send(404, {})
            msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
            if "id" not in msg:
                return self._send(202)
            method, params = msg.get("method"), msg.get("params") or {}
            time.sleep(sidecar.delay.get(method, 0))
            if method == "initialize":
                result = {"protocolVersion": params.get("protocolVersion"),
                          "capabilities": {"tools": {}},
                          "serverInfo": {"name": "fake-ask-human", "version": "0"}}
            elif method == "tools/list":
                result = {"tools": [TOOL]}
            elif method == "tools/call" and params.get("name") == TOOL["name"]:
                text = sidecar.ask(params.get("arguments", {}).get("question", ""))
                result = {"content": [{"type": "text", "text": text}]}
            else:
                return self._send(200, {"jsonrpc": "2.0", "id": msg["id"],
                                        "error": {"code": -32601, "message": "no such method"}})
            self._send(200, {"jsonrpc": "2.0", "id": msg["id"], "result": result})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as f:
        srv = serve(Sidecar(json.load(f)), int(sys.argv[2]) if len(sys.argv) > 2 else 8000)
    print("fake ask_human on http://127.0.0.1:%d/mcp" % srv.server_port, flush=True)
    threading.Event().wait()
