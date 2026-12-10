#!/usr/bin/env python3
"""Per-trial metering proxy: the external cost and wall-time limit (#464).

    python3 meter.py --prices prices.json --cap-usd 5 --deadline <epoch s> \
        --ledger trial/ledger.jsonl --portfile trial/meter.port \
        --upstream anthropic=https://api.anthropic.com --upstream openai=https://api.openai.com

Every model call of a trial, from every role, goes through this process. A
role's base_url is `http://127.0.0.1:<port>/<role>/<provider>`; the rest of
the path is forwarded to that provider unchanged, credentials included (they
are never read, stored or logged here).

Enforced outside the agent, identically for every arm:
- cost: before forwarding, the call's worst case (its declared max output at
  the output price, plus one input token per body byte and a fixed allowance
  at the dearest input or cache-write price, all at the long-context price)
  is reserved. A call whose reservation does not fit
  under `--cap-usd` beside what is spent and reserved is refused with 403.
  So the priced spend never passes the cap.
- wall time: a call starting after `--deadline` is refused with 403.
- unknown usage is never free: a successful response whose final usage cannot
  be read, or a forwarded call whose connection broke off (before or after
  the response headers), is charged its reservation, marked incomplete, and
  every later call is refused.

Routes priced: Anthropic Messages, Chat Completions, and OpenAI Responses
(`/responses`; usage from its terminal event, `max_output_tokens` reserved). A
Responses call that names server-side state (`previous_response_id`,
`conversation`) is refused: its input cannot be reserved from the body.

Each call appends one ledger row: role, provider, model, status, usage,
cost_usd, complete. A call still in flight when the meter is stopped (SIGTERM)
is written as incomplete at its reservation. A meter started on an existing
ledger (a resumed grading run) carries its spend and any stop forward. Prices
come from `prices.json` (USD per MTok).
"""

import argparse
import json
import os
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

ROLES = {"candidate", "audit", "client", "supervisor", "judge", "grader"}
OVERHEAD_TOKENS = 4096
CACHE_WRITE_PRICES = ("cache_write", "cache_write_30m", "cache_write_12h")
# Chat Completions cache writes are priced only for these models: an accounting
# assumption from observed usage, not a documented contract (Paul, 2026-12-07)
CHAT_CACHE_WRITE_MODELS = {"gpt-5.6-luna"}


def counts(*values):
    """Token counts as given, or None if any is not a non-negative integer."""
    if all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in values):
        return values
    return None


RESPONSES_TERMINAL = {"response.completed", "response.incomplete", "response.failed"}
HOP = {
    "connection",
    "keep-alive",
    "transfer-encoding",
    "content-length",
    "content-encoding",
    "host",
    "accept-encoding",
}


class Meter:
    def __init__(self, prices, cap, deadline, ledger):
        self.prices, self.cap, self.deadline, self.ledger = prices, cap, deadline, ledger
        self.spent = 0.0
        self.reserved = 0.0
        self.blocked = None
        self.inflight = {}
        self.closing = False
        self.lock = threading.Lock()
        # A resumed run (grade.py run again) continues the same ledger: what was
        # spent stays spent, and an earlier unknown-usage stop stays a stop.
        if ledger.exists():
            for line in ledger.read_text().splitlines():
                row = json.loads(line)
                self.spent += row.get("cost_usd") or 0.0
                if row.get("complete") is not True:
                    self.blocked = "a previous call's usage could not be read; trial stopped"

    def price(self, model):
        if model not in self.prices:
            raise KeyError(f"no price for model {model!r}")
        return self.prices[model]

    @staticmethod
    def tier(price, prompt_tokens):
        over = price.get("over")
        if over and prompt_tokens > over["prompt_tokens_above"]:
            return {**price, **{k: v for k, v in over.items() if k != "prompt_tokens_above"}}
        return price

    def reservation(self, model, body_bytes, max_out):
        """An upper bound: no tokenizer makes more tokens than bytes, plus room for
        the provider's own tool-use prompt; every input token at the dearest input
        rate (cache write included), all at the long-context tier."""
        p = self.price(model)
        worst = self.tier(p, 10**9)
        rate = max(worst.get(k, 0.0) for k in ("input",) + CACHE_WRITE_PRICES)
        return ((body_bytes + OVERHEAD_TOKENS) * rate + max_out * worst["output"]) / 1e6

    def cost(self, model, usage, responses=False):
        """Price by usage shape: Messages fields, Chat Completions fields (OpenAI or
        Anthropic's compatibility route), or OpenAI Responses fields, where
        input_tokens includes the cached tokens and output_tokens includes the
        reasoning tokens (output_tokens_details.reasoning_tokens is not added).

        Returns None for usage it cannot price, so the call fails closed:
        - Responses cache writes are part of input_tokens (OpenAI prompt-caching
          guide) and priced per TTL (cache_write_30m, cache_write_12h); writes whose
          TTL split is missing or does not add up, or a TTL with no price, are None;
        - Chat Completions `prompt_tokens_details.cache_write_tokens` (gpt-5.6-luna
          only): counted inside prompt_tokens and priced at the 30-minute write
          price, the only TTL Chat Completions offers. That they sit inside
          prompt_tokens is an accounting assumption from the observed usage
          (writes of 2,374 of 2,377 prompt tokens), not a documented contract
          (ruled 2026-12-07). Writes for another model, writes plus cached tokens
          above prompt_tokens, or no 30-minute price are None;
        - any count that is not a non-negative integer is None;
        - Messages 1-hour cache writes (`cache_creation.ephemeral_1h_input_tokens`)
          have no price here, so any non-zero count is None."""
        p = self.price(model)
        if responses:
            details = usage.get("input_tokens_details") or {}
            ok = counts(
                usage.get("input_tokens") or 0,
                details.get("cached_tokens") or 0,
                details.get("cache_write_tokens") or 0,
                usage.get("output_tokens") or 0,
            )
            if ok is None:
                return None
            prompt, cached, written, _ = ok
            t = self.tier(p, prompt)
            writes = 0.0
            if written:
                ttl = details.get("cache_write_tokens_details") or {}
                split = {
                    "cache_write_30m": ttl.get("ttl_30m_tokens") or 0,
                    "cache_write_12h": ttl.get("ttl_12h_tokens") or 0,
                }
                if (
                    counts(*split.values()) is None
                    or sum(split.values()) != written
                    or any(n and k not in t for k, n in split.items())
                ):
                    return None
                writes = sum(n * t[k] for k, n in split.items() if n)
            ordinary = prompt - cached - written
            if ordinary < 0:
                return None
            return (
                ordinary * t["input"]
                + cached * t.get("cache_read", t["input"])
                + writes
                + (usage.get("output_tokens") or 0) * t["output"]
            ) / 1e6
        if "prompt_tokens" not in usage:
            if (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens"):
                return None
            cw = usage.get("cache_creation_input_tokens") or 0
            cr = usage.get("cache_read_input_tokens") or 0
            fresh = usage.get("input_tokens") or 0
            t = self.tier(p, fresh + cw + cr)
            return (
                fresh * t["input"]
                + cw * t.get("cache_write", t["input"] * 1.25)
                + cr * t.get("cache_read", t["input"])
                + (usage.get("output_tokens") or 0) * t["output"]
            ) / 1e6
        details = usage.get("prompt_tokens_details") or {}
        ok = counts(
            usage.get("prompt_tokens") or 0,
            details.get("cached_tokens") or 0,
            details.get("cache_write_tokens") or 0,
            usage.get("completion_tokens") or 0,
        )
        if ok is None:
            return None
        prompt, cached, written, completion = ok
        t = self.tier(p, prompt)
        if cached + written > prompt:
            return None
        if written and (model not in CHAT_CACHE_WRITE_MODELS or "cache_write_30m" not in t):
            return None
        return (
            (prompt - cached - written) * t["input"]
            + cached * t.get("cache_read", t["input"])
            + written * t.get("cache_write_30m", 0.0)
            + completion * t["output"]
        ) / 1e6

    def admit(self, amount, call):
        with self.lock:
            if self.blocked:
                return self.blocked
            if time.time() > self.deadline:
                return "trial wall-time limit reached"
            if self.spent + self.reserved + amount > self.cap:
                return (
                    f"trial cost limit: spent {self.spent:.4f} + reserved {self.reserved:.4f} "
                    f"+ this call {amount:.4f} > cap {self.cap:.2f} USD"
                )
            self.reserved += amount
            self.inflight[id(call)] = (amount, call)
            return None

    def settle(self, amount, row, call):
        with self.lock:
            if self.closing:
                return  # shutdown already charged this call its reservation
            self.inflight.pop(id(call), None)
            self.reserved -= amount
            self.spent += row["cost_usd"]
            if not row["complete"]:
                self.blocked = "a previous call's usage could not be read; trial stopped"
            row["spent_usd"] = round(self.spent, 6)
            with self.ledger.open("a") as f:
                f.write(json.dumps(row) + "\n")

    def shutdown(self, *_):
        """On SIGTERM (the driver's wall-time stop, grading's timeout): every call
        still in flight was forwarded and may be billed, so it is charged its
        reservation, marked incomplete, and written before the process exits."""
        with self.lock:
            self.closing = True
            with self.ledger.open("a") as f:
                for amount, call in self.inflight.values():
                    self.spent += amount
                    row = {
                        **call,
                        "status": None,
                        "interrupted": "meter stopped before the response finished",
                        "cost_usd": round(amount, 6),
                        "complete": False,
                        "spent_usd": round(self.spent, 6),
                    }
                    f.write(json.dumps(row) + "\n")
        os._exit(0)


def merge_usage(text, usage):
    """Read usage from a JSON body or SSE stream; later events refine earlier ones.
    Returns True only if a final usage figure was seen: Messages' message_delta,
    a Chat Completions or Responses body or chunk carrying usage, or a Responses
    stream's terminal event (response.completed, .incomplete or .failed) with
    usage. message_start's usage is provisional (its output count is not the
    call's); a Responses stream that ends without a terminal usage is unknown."""
    final = False

    def take(obj):
        nonlocal final
        if obj.get("type") == "message_start":
            usage.update(obj.get("message", {}).get("usage") or {})
        elif obj.get("type") == "message_delta":
            usage.update({k: v for k, v in (obj.get("usage") or {}).items() if v is not None})
            final = final or bool(obj.get("usage"))
        elif obj.get("type") in RESPONSES_TERMINAL:
            terminal = (obj.get("response") or {}).get("usage")
            if isinstance(terminal, dict):
                usage.update(terminal)
                final = True
        elif isinstance(obj.get("usage"), dict):
            usage.update(obj["usage"])
            final = True

    stripped = text.strip()
    if stripped.startswith("{"):
        try:
            take(json.loads(stripped))
        except json.JSONDecodeError:
            pass
        return final
    for line in text.splitlines():
        if line.startswith("data:"):
            try:
                take(json.loads(line[5:].strip()))
            except json.JSONDecodeError:
                continue
    return final


def handler(meter, upstreams, client):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def refuse(self, role, provider, model, reason):
            body = json.dumps(
                {
                    "type": "error",
                    "error": {"type": "permission_error", "message": "swe-clar meter: " + reason},
                }
            ).encode()
            self.send_response(403)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            with meter.lock, meter.ledger.open("a") as f:
                f.write(
                    json.dumps(
                        {
                            "ts": time.time(),
                            "role": role,
                            "provider": provider,
                            "model": model,
                            "status": 403,
                            "refused": reason,
                            "cost_usd": 0.0,
                            "complete": True,
                        }
                    )
                    + "\n"
                )

        def do_POST(self):
            parts = self.path.lstrip("/").split("/", 2)
            if len(parts) < 3 or parts[0] not in ROLES or parts[1] not in upstreams:
                self.send_error(404)
                return
            role, provider, rest = parts
            raw = self.rfile.read(int(self.headers.get("content-length") or 0))
            try:
                body = json.loads(raw)
                model = body["model"]
                responses = rest.rstrip("/").endswith("responses")
                # Server-side conversation state would add input the body does not
                # show, so its cost could not be reserved: refused, never rewritten.
                for field in ("previous_response_id", "conversation"):
                    if body.get(field):
                        raise ValueError(f"{field} (server-side state) cannot be reserved")
                max_out = int(
                    body.get("max_tokens")
                    or body.get("max_completion_tokens")
                    or body.get("max_output_tokens")
                    or meter.price(model)["max_output"]
                )
                reserve = meter.reservation(model, len(raw), max_out)
            except (ValueError, KeyError, TypeError) as error:
                self.refuse(role, provider, None, f"unpriceable request: {error}")
                return
            started = time.time()
            call = {"ts": started, "role": role, "provider": provider, "model": model}
            reason = meter.admit(reserve, call)
            if reason:
                self.refuse(role, provider, model, reason)
                return
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
            headers["accept-encoding"] = "identity"
            usage, chunks, status, interrupted = {}, [], 0, False
            try:
                with client.stream(
                    "POST", upstreams[provider] + "/" + rest, content=raw, headers=headers
                ) as response:
                    status = response.status_code
                    self.send_response(status)
                    for k, v in response.headers.items():
                        if k.lower() not in HOP:
                            self.send_header(k, v)
                    self.send_header("connection", "close")
                    self.end_headers()
                    for chunk in response.iter_raw():
                        chunks.append(chunk)
                        self.wfile.write(chunk)
                        self.wfile.flush()
            except (httpx.HTTPError, OSError) as error:
                # Not connected: the provider never saw the call. Anything later
                # (a drop before or during the response) may have been billed.
                interrupted = not isinstance(error, (httpx.ConnectError, httpx.ConnectTimeout))
                status = status or 502
                if not chunks:
                    try:
                        self.send_error(502, str(error)[:200])
                    except OSError:
                        pass
            final = merge_usage(b"".join(chunks).decode("utf-8", "replace"), usage)
            # An interrupted 200 or one with no final usage is unknown, never free.
            known = (
                final
                and not interrupted
                and any(usage.get(k) for k in ("output_tokens", "completion_tokens"))
            )
            priced = meter.cost(model, usage, responses) if status == 200 and known else None
            if priced is not None:
                cost, complete = priced, True
            elif status == 200 or interrupted:
                # unknown, unpriced or cut-off usage is never free
                cost, complete = reserve, False
            else:
                cost, complete = 0.0, True
            meter.settle(
                reserve,
                {
                    "ts": started,
                    "seconds": round(time.time() - started, 2),
                    "role": role,
                    "provider": provider,
                    "model": model,
                    "status": status,
                    "usage": usage,
                    "cost_usd": round(cost, 6),
                    "reserved_usd": round(reserve, 6),
                    "complete": complete,
                },
                call,
            )
            self.close_connection = True

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices", type=Path, required=True)
    parser.add_argument("--cap-usd", type=float, required=True)
    parser.add_argument("--deadline", type=float, required=True, help="Unix time")
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--portfile", type=Path, required=True)
    parser.add_argument("--upstream", action="append", required=True, help="provider=https://base")
    args = parser.parse_args()
    prices = json.loads(args.prices.read_text())["models"]
    upstreams = dict(item.split("=", 1) for item in args.upstream)
    meter = Meter(prices, args.cap_usd, args.deadline, args.ledger)
    signal.signal(signal.SIGTERM, meter.shutdown)
    client = httpx.Client(timeout=httpx.Timeout(900.0, connect=30.0))
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), handler(meter, {k: v.rstrip("/") for k, v in upstreams.items()}, client)
    )
    args.portfile.write_text(str(server.server_address[1]))
    server.serve_forever()


if __name__ == "__main__":
    main()
