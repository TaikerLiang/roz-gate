#!/usr/bin/env python3
"""The judge's one door (#439) — stdlib only. A trusted compose service (`judge`).

The sidecar asks its judge through upstream's `vllm` backend, which is a plain
OpenAI-compatible `POST <VLLM_BASE_URL>/v1/chat/completions`. `VLLM_BASE_URL`
points here. The sidecar holds no credential: the provider key lives in this
service's environment only, and the agent's container cannot reach this
service (README § Trust boundary).

    JUDGE_MODE=live  JUDGE_MODEL=gpt-4.1-mini  JUDGE_ENDPOINT=https://api.openai.com
    JUDGE_API_KEY_ENV=OPENAI_API_KEY           # the variable that holds the key
    JUDGE_MODE=fake                            # deterministic, no network, no key

- **The model is enforced.** A request naming any other model is refused
  (400). Nothing switches models and nothing falls back to another provider.
- **Every call is logged** to `$JUDGE_LOG` (`/judge/usage.jsonl`): time, mode,
  provider endpoint, requested model, the model the provider reports,
  prompt/completion tokens, HTTP status and latency. A non-200 row means the
  sidecar's own retries and its `NO_MATCH` fallback were exercised. Upstream
  scores that as an irrelevant question, so `account.py` marks the run
  `infrastructure` instead.
- **Fake mode** answers `{"blocker_key": "<id>"}` when the agent's message
  carries the literal `FAKE-BLOCKER:<id>`, and `null` otherwise. Its token
  counts are character-derived and flagged `fake`. It is for integration tests
  only and never stands in for the judge in a measurement.

    judge_proxy.py serve <port>
"""

import http.server
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

MODE = os.environ.get("JUDGE_MODE", "fake")
MODEL = os.environ.get("JUDGE_MODEL", "gpt-4.1-mini")
ENDPOINT = os.environ.get("JUDGE_ENDPOINT", "https://api.openai.com").rstrip("/")
KEY_ENV = os.environ.get("JUDGE_API_KEY_ENV", "OPENAI_API_KEY")
LOG = os.environ.get("JUDGE_LOG", "/judge/usage.jsonl")
FAKE = re.compile(r"FAKE-BLOCKER:([A-Za-z0-9_.-]+)")


def log(rec):
    os.makedirs(os.path.dirname(LOG) or ".", exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


def config():
    """What every run records about its judge (no credential, ever)."""
    return {"mode": MODE, "model": MODEL, "endpoint": ENDPOINT if MODE == "live" else None,
            "key_env": KEY_ENV if MODE == "live" else None}


def fake_answer(prompt):
    msg = re.search(r'AGENT MESSAGE: "(.*?)"\n', prompt, re.S)
    m = FAKE.search(msg.group(1) if msg else "")
    content = json.dumps({"reasoning": "fake judge", "blocker_key": m.group(1) if m else None})
    usage = {"prompt_tokens": len(prompt) // 4, "completion_tokens": len(content) // 4}
    return 200, {"model": MODEL, "choices": [{"message": {"role": "assistant",
                                                          "content": content}}],
                 "usage": usage}


def live_answer(body):
    key = os.environ.get(KEY_ENV, "")
    if not key:
        return 503, {"error": {"message": "judge: %s is not set" % KEY_ENV}}
    req = urllib.request.Request(ENDPOINT + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json",
                                  "Authorization": "Bearer " + key}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {"error": {"message": "non-JSON error body"}}
    except OSError as e:
        return 502, {"error": {"message": "judge upstream unreachable: %s" % e}}


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/config":
            return self._send(200, config())
        self._send(404, {"error": {"message": "no such route"}})

    def do_POST(self):
        if self.path.rstrip("/") != "/v1/chat/completions":
            return self._send(404, {"error": {"message": "no such route"}})
        t0 = time.time()
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        except ValueError:
            return self._send(400, {"error": {"message": "not json"}})
        asked = body.get("model")
        if asked != MODEL:
            code, out = 400, {"error": {"message": "judge: model %r is not the configured %r"
                                        % (asked, MODEL)}}
        elif MODE == "fake":
            prompt = "".join(m.get("content", "") for m in body.get("messages", []))
            code, out = fake_answer(prompt)
        elif MODE == "live":
            code, out = live_answer(body)
        else:
            code, out = 500, {"error": {"message": "judge: unknown JUDGE_MODE %r" % MODE}}
        usage = out.get("usage") or {}
        log({"ts": round(t0, 3), "mode": MODE, "endpoint": config()["endpoint"],
             "model_requested": asked, "model_reported": out.get("model"), "status": code,
             "prompt_tokens": usage.get("prompt_tokens", 0),
             "completion_tokens": usage.get("completion_tokens", 0),
             "latency_s": round(time.time() - t0, 3), "fake": MODE == "fake"})
        self._send(code, out)


def main(argv):
    if argv[:1] != ["serve"]:
        sys.stderr.write(__doc__)
        return 64
    if MODE not in ("fake", "live"):
        sys.stderr.write("judge: JUDGE_MODE must be fake or live, not %r\n" % MODE)
        return 2
    log({"ts": round(time.time(), 3), "event": "start", **config()})
    http.server.ThreadingHTTPServer(("0.0.0.0", int(argv[1])), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
