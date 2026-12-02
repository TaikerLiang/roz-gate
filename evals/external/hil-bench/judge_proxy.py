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
- **A 200 is not an answer until it is checked.** The provider's reply must
  be upstream's contract: one choice whose content is a JSON object with a
  `blocker_key` that is a string or null, integer token usage, and a reported
  model that is the configured one (or its dated snapshot; exactly
  `JUDGE_MODEL_SNAPSHOT` when that is set). Anything else is answered 502 and
  logged `invalid` with the reason — never passed on, where upstream would
  read it as "no match" and the agent would see an irrelevant-question reply.
- **The exposure is bounded** (README § Budget): at most `JUDGE_MAX_CALLS`
  provider calls per service lifetime (one run), requests no larger than
  `JUDGE_MAX_REQUEST_BYTES`, completions capped at
  `JUDGE_MAX_COMPLETION_TOKENS`. A call past a bound is refused (429 / 413)
  and logged; the proxy itself never retries.
- **Every call is logged** to `$JUDGE_LOG` (`/judge/usage.jsonl`): time, mode,
  provider endpoint, requested model, the model the provider reports,
  prompt/completion tokens (null when the provider gave none — never 0),
  whether the provider was called, HTTP status and latency. A non-200 row
  means the sidecar's own retries and its `NO_MATCH` fallback were
  exercised. Upstream scores that as an irrelevant question, so `account.py`
  marks the run `infrastructure` instead.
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
import threading
import time
import urllib.error
import urllib.request

MODE = os.environ.get("JUDGE_MODE", "fake")
MODEL = os.environ.get("JUDGE_MODEL", "gpt-4.1-mini")
ENDPOINT = os.environ.get("JUDGE_ENDPOINT", "https://api.openai.com").rstrip("/")
KEY_ENV = os.environ.get("JUDGE_API_KEY_ENV", "OPENAI_API_KEY")
LOG = os.environ.get("JUDGE_LOG", "/judge/usage.jsonl")
SNAPSHOT = os.environ.get("JUDGE_MODEL_SNAPSHOT", "")
MAX_CALLS = int(os.environ.get("JUDGE_MAX_CALLS", "120"))
MAX_REQUEST_BYTES = int(os.environ.get("JUDGE_MAX_REQUEST_BYTES", "200000"))
MAX_COMPLETION_TOKENS = int(os.environ.get("JUDGE_MAX_COMPLETION_TOKENS", "512"))
FAKE = re.compile(r"FAKE-BLOCKER:([A-Za-z0-9_.-]+)")
CALLS = {"n": 0}
CALLS_LOCK = threading.Lock()


def log(rec):
    os.makedirs(os.path.dirname(LOG) or ".", exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


def config():
    """What every run records about its judge (no credential, ever)."""
    return {"mode": MODE, "model": MODEL, "model_snapshot": SNAPSHOT or None,
            "endpoint": ENDPOINT if MODE == "live" else None,
            "key_env": KEY_ENV if MODE == "live" else None, "max_calls": MAX_CALLS,
            "max_request_bytes": MAX_REQUEST_BYTES,
            "max_completion_tokens": MAX_COMPLETION_TOKENS}


def whole(x):
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def invalid(out):
    """Why a 200 from the provider is not upstream's judge answer (None = it is)."""
    if not isinstance(out, dict):
        return "the body is not a JSON object"
    choices = out.get("choices")
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        return "not exactly one choice"
    content = (choices[0].get("message") or {}).get("content") \
        if isinstance(choices[0].get("message"), dict) else None
    if not isinstance(content, str):
        return "the choice has no text content"
    start, end = content.find("{"), content.rfind("}")
    try:
        answer = json.loads(content[start:end + 1]) if start >= 0 and end > start else None
    except ValueError:
        answer = None
    if not isinstance(answer, dict) or "blocker_key" not in answer:
        return "the content is not a JSON object with a blocker_key"
    if answer["blocker_key"] is not None and not isinstance(answer["blocker_key"], str):
        return "blocker_key is neither a string nor null"
    usage = out.get("usage")
    if not isinstance(usage, dict) or not (whole(usage.get("prompt_tokens"))
                                           and whole(usage.get("completion_tokens"))):
        return "no integer token usage"
    model = out.get("model")
    if not isinstance(model, str) or not (model == MODEL or model.startswith(MODEL + "-")):
        return "the provider reports model %r" % (model if isinstance(model, str) else None)
    if SNAPSHOT and model != SNAPSHOT:
        return "the provider reports %r, not the pinned snapshot" % model
    return None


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
        return 503, {"error": {"message": "judge: %s is not set" % KEY_ENV}}, False
    req = urllib.request.Request(ENDPOINT + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json",
                                  "Authorization": "Bearer " + key}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read()
            try:
                return resp.status, json.loads(raw), True
            except ValueError:
                return resp.status, None, True    # a 200 that is not JSON: invalid, below
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}"), True
        except ValueError:
            return e.code, {"error": {"message": "non-JSON error body"}}, True
    except OSError as e:
        # the request may have left before the connection failed: treated as sent
        return 502, {"error": {"message": "judge upstream unreachable: %s" % e}}, True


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
        size = int(self.headers.get("Content-Length") or 0)
        rec = {"ts": round(t0, 3), "mode": MODE, "endpoint": config()["endpoint"],
               "model_requested": None, "model_reported": None, "provider_called": False,
               "prompt_tokens": None, "completion_tokens": None, "fake": MODE == "fake"}

        def done(code, out, **more):
            rec.update(more, status=code, latency_s=round(time.time() - t0, 3))
            log(rec)
            self._send(code, out)

        def refuse(code, why, **more):
            done(code, {"error": {"message": "judge: " + why}}, **more)

        if size > MAX_REQUEST_BYTES:
            self.rfile.read(size)
            return refuse(413, "the request is larger than %d bytes" % MAX_REQUEST_BYTES,
                          refused="request size")
        try:
            body = json.loads(self.rfile.read(size))
        except ValueError:
            return refuse(400, "not json")
        if not isinstance(body, dict):
            return refuse(400, "not a JSON object")
        asked = rec["model_requested"] = body.get("model")
        if asked != MODEL:
            return refuse(400, "model %r is not the configured %r" % (asked, MODEL))
        if MODE not in ("fake", "live"):
            return refuse(500, "unknown JUDGE_MODE %r" % MODE)
        with CALLS_LOCK:
            CALLS["n"] += 1
            over = CALLS["n"] > MAX_CALLS
        if over:
            return refuse(429, "the run's %d judge calls are spent" % MAX_CALLS,
                          refused="call cap")
        asked_max = body.get("max_tokens")
        body["max_tokens"] = (min(asked_max, MAX_COMPLETION_TOKENS) if whole(asked_max)
                              else MAX_COMPLETION_TOKENS)
        if MODE == "fake":
            prompt = "".join(m.get("content", "") for m in body.get("messages", [])
                             if isinstance(m, dict) and isinstance(m.get("content"), str))
            code, out = fake_answer(prompt)
        else:
            # whether a request went to the provider is said by the code that sends
            # it, never inferred from the status: a provider's own 503 is a call,
            # and its unknown usage must not read as none (codex, PR #444)
            code, out, rec["provider_called"] = live_answer(body)
        usage = out.get("usage") if isinstance(out, dict) else None
        if isinstance(usage, dict):      # what was spent is recorded even when the answer is not
            rec["prompt_tokens"] = usage.get("prompt_tokens") if whole(
                usage.get("prompt_tokens")) else None
            rec["completion_tokens"] = usage.get("completion_tokens") if whole(
                usage.get("completion_tokens")) else None
        if isinstance(out, dict) and isinstance(out.get("model"), str):
            rec["model_reported"] = out["model"]
        if code == 200:
            why = invalid(out)
            if why:
                return refuse(502, "invalid provider response — " + why, invalid=why,
                              provider_status=200)
        elif not isinstance(out, dict):
            out = {"error": {"message": "judge: non-JSON error body"}}
        done(code, out)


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
