#!/usr/bin/env python3
"""Regression tests for every accounting amendment of the SWE-Clar meter (#464).

    python3 tests/test_accounting.py            # all tests, against this checkout
    python3 tests/test_accounting.py TestX.test_y
    SWECLAR_DIR=<an older evals/external/swe-clar> python3 tests/test_accounting.py ...

No model, no network, no container: the meter runs as its own process in front
of a scripted local upstream, and every price comes from the fixture below, so a
test checks the meter's code, never `prices.json`. `tests/redproof.py` runs each
test against the revision before its amendment, where it must fail.
Needs httpx (the meter's one dependency).
"""

import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

warnings.simplefilter("ignore", ResourceWarning)  # the cut and dropped connections
CODE = Path(os.environ.get("SWECLAR_DIR") or Path(__file__).resolve().parents[1])
PRICES = {
    "models": {
        "claude-haiku-5-5": {
            "input": 0.10,
            "output": 0.50,
            "cache_write": 0.125,
            "cache_read": 0.01,
            "max_output": 64000,
            "over": {
                "prompt_tokens_above": 100000,
                "input": 0.50,
                "output": 2.50,
                "cache_write": 0.625,
                "cache_read": 0.05,
            },
        },
        "gpt-5.6-luna": {
            "input": 0.20,
            "output": 1.20,
            "cache_read": 0.02,
            "cache_write_30m": 0.25,
            "cache_write_12h": 0.50,
            "max_output": 128000,
            "over": {
                "prompt_tokens_above": 272000,
                "input": 0.40,
                "output": 1.80,
                "cache_read": 0.04,
                "cache_write_30m": 0.50,
                "cache_write_12h": 1.00,
            },
        },
        "chat-no-write-price": {
            "input": 0.20,
            "output": 1.20,
            "cache_read": 0.02,
            "max_output": 1000,
        },
        "luna-no-12h": {
            "input": 0.20,
            "output": 1.20,
            "cache_read": 0.02,
            "cache_write_30m": 0.25,
            "max_output": 1000,
        },
    }
}


class Upstream:
    """A local provider whose reply to each path is scripted by the test."""

    def __init__(self):
        self.hits, self.release = [], threading.Event()
        self.script = {}
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("content-length") or 0))
                outer.hits.append((self.path, json.loads(body)))
                kind, payload = outer.script[self.path]
                if kind == "drop":  # accepted, then closed before any response
                    self.close_connection = True
                    self.connection.shutdown(socket.SHUT_RDWR)
                    return
                if kind == "hang":
                    outer.release.wait(30)
                    return
                data = payload.encode()
                self.send_response(200)
                self.send_header(
                    "content-type", "text/event-stream" if kind != "json" else "application/json"
                )
                if kind == "cut":  # promises more than it sends, then closes
                    self.send_header("content-length", str(len(data) + 5000))
                    self.end_headers()
                    self.wfile.write(data)
                    self.wfile.flush()
                    self.close_connection = True
                    self.connection.shutdown(socket.SHUT_RDWR)
                    return
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.release.set()
        self.server.shutdown()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def sse(*events):
    return "".join("event: %s\ndata: %s\n\n" % (e.get("type", "x"), json.dumps(e)) for e in events)


def responses_done(usage):
    return sse(
        {"type": "response.created", "response": {}},
        {"type": "response.completed", "response": {"usage": usage}},
    )


class MeterCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="swe-clar-meter-test-"))
        (self.tmp / "prices.json").write_text(json.dumps(PRICES))
        self.ledger = self.tmp / "ledger.jsonl"
        self.up = Upstream()
        self.proc = None

    def tearDown(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        self.up.close()

    def start(self, cap, openai=None):
        portfile = self.tmp / "meter.port"
        portfile.unlink(missing_ok=True)
        self.proc = subprocess.Popen(
            [
                sys.executable,
                str(CODE / "meter.py"),
                "--prices",
                str(self.tmp / "prices.json"),
                "--cap-usd",
                str(cap),
                "--deadline",
                str(time.time() + 300),
                "--ledger",
                str(self.ledger),
                "--portfile",
                str(portfile),
                "--upstream",
                "openai=" + (openai or self.up.url),
                "--upstream",
                "anthropic=" + self.up.url,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(200):
            if portfile.exists() and portfile.read_text().strip():
                self.port = int(portfile.read_text())
                return
            time.sleep(0.05)
        self.fail("meter did not start")

    def post(self, path, body):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        c.request(
            "POST",
            path,
            body=json.dumps(body, separators=(",", ":")),
            headers={"content-type": "application/json"},
        )
        r = c.getresponse()
        data = r.read() if r.status != 200 else b""
        if r.status == 200:
            try:
                data = r.read()
            except (http.client.IncompleteRead, OSError):
                pass
        c.close()
        return r.status, data

    def rows(self):
        return (
            [json.loads(x) for x in self.ledger.read_text().splitlines()]
            if self.ledger.exists()
            else []
        )

    def priced(self):
        # a 502 reaches the client before the meter writes its row: wait for it
        for _ in range(100):
            rows = [r for r in self.rows() if "refused" not in r]
            if rows:
                return rows
            time.sleep(0.05)
        return rows

    def assert_fail_closed(self, row):
        self.assertFalse(row["complete"], row)
        self.assertGreater(row["cost_usd"], 0, row)
        # every later call is refused
        self.up.script["/v1/chat/completions"] = ("json", "{}")
        status, _ = self.post(
            "/judge/openai/v1/chat/completions",
            {"model": "gpt-5.6-luna", "max_tokens": 10, "messages": []},
        )
        self.assertEqual(status, 403)


CHAT = "/v1/chat/completions"
RESP = "/v1/responses"
MSG = "/v1/messages"


class TestReservation(MeterCase):
    """0f02f99: the reservation is a true upper bound (one token per body byte plus
    4096, at the dearest input or cache-write rate, long-context tier)."""

    def test_refuses_call_whose_worst_case_exceeds_cap(self):
        body = {
            "model": "claude-haiku-5-5",
            "max_tokens": 100,
            "messages": [{"role": "user", "content": "x" * 900}],
        }
        raw = len(json.dumps(body, separators=(",", ":")))
        worst = ((raw + 4096) * 0.625 + 100 * 2.50) / 1e6
        self.start(cap=worst * 0.98)
        self.up.script[MSG] = (
            "json",
            json.dumps({"usage": {"input_tokens": 300, "output_tokens": 10}}),
        )
        status, _ = self.post("/candidate/anthropic" + MSG, body)
        self.assertEqual(status, 403)
        self.assertEqual(self.up.hits, [], "a call over the cap must not be forwarded")


class TestUnknownUsage(MeterCase):
    """0f02f99: a stream cut off mid-response, or one whose usage never became
    final (Messages' message_start alone), is charged its reservation and stops
    the trial."""

    def test_cut_stream_is_charged_and_stops(self):
        self.start(cap=1.0)
        self.up.script[MSG] = (
            "cut",
            sse(
                {
                    "type": "message_start",
                    "message": {"usage": {"input_tokens": 50, "output_tokens": 1}},
                }
            ),
        )
        self.post(
            "/candidate/anthropic" + MSG,
            {"model": "claude-haiku-5-5", "max_tokens": 100, "stream": True, "messages": []},
        )
        row = self.priced()[0]
        self.assertAlmostEqual(row["cost_usd"], row.get("reserved_usd", row["cost_usd"]), places=6)
        self.assert_fail_closed(row)

    def test_message_start_alone_is_not_final(self):
        self.start(cap=1.0)
        self.up.script[MSG] = (
            "sse",
            sse(
                {
                    "type": "message_start",
                    "message": {"usage": {"input_tokens": 50, "output_tokens": 1}},
                }
            ),
        )
        self.post(
            "/candidate/anthropic" + MSG,
            {"model": "claude-haiku-5-5", "max_tokens": 100, "stream": True, "messages": []},
        )
        self.assert_fail_closed(self.priced()[0])


class TestStalePort(unittest.TestCase):
    """0f02f99: a resumed run never reads the previous meter's port file."""

    def test_start_meter_ignores_stale_port_file(self):
        sys.path.insert(0, str(CODE))
        import driver

        out = Path(tempfile.mkdtemp(prefix="swe-clar-port-test-"))
        stale = free_port()
        (out / "meter.port").write_text(str(stale))
        proc, port = driver.start_meter(
            out, 1.0, time.time() + 60, {"openai": "http://127.0.0.1:9"}
        )
        try:
            self.assertNotEqual(port, stale)
        finally:
            proc.kill()
            proc.wait()


class TestGradingWallTime(unittest.TestCase):
    """0f02f99: each grader subprocess is bounded by the wall time left, and an
    overrun stops grading with a recorded failure."""

    def test_grader_subprocess_has_timeout(self):
        sys.path.insert(0, str(CODE))
        import driver
        import grade

        trial = Path(tempfile.mkdtemp(prefix="swe-clar-grade-test-"))
        (trial / "grading").mkdir()
        limits = trial / "limits.json"
        limits.write_text(
            json.dumps(
                {
                    "approved_by": "test",
                    "grading_cap_usd_per_trial": 0.5,
                    "wall_seconds_per_trial": 120,
                }
            )
        )
        seen = []

        def fake_run(argv, **kw):
            seen.append(kw.get("timeout"))
            raise subprocess.TimeoutExpired(argv, kw.get("timeout") or 0)

        class Proc:
            def terminate(self):
                pass

            def wait(self, timeout=None):
                return 0

        fake_subprocess = types.SimpleNamespace(
            run=fake_run, TimeoutExpired=subprocess.TimeoutExpired
        )
        args = types.SimpleNamespace(
            trial=trial,
            upstream_repo=trial,
            limits=limits,
            model="m",
            base_url="https://api.openai.com/v1",
            key_env="K",
            upstream=[],
        )
        with (
            mock.patch.object(grade, "vendor_check", lambda *a: [], create=True),
            mock.patch.object(grade, "export", lambda *a: [trial / "grading" / "RU-1.json"]),
            mock.patch.object(
                grade,
                "aggregate",
                lambda t: {"rus": 1, "scored": 0, "task_score": None, "complete": False},
            ),
            mock.patch.object(grade, "subprocess", fake_subprocess),
            mock.patch.object(driver, "start_meter", lambda *a: (Proc(), 1)),
            mock.patch.object(driver, "cost_by_role", lambda p: {}),
        ):
            try:
                grade.run(args)
            except subprocess.TimeoutExpired:
                self.fail("a grader overrun escaped instead of stopping grading")
        self.assertTrue(seen and seen[0] is not None and 0 < seen[0] <= 120, seen)
        score = json.loads((trial / "grading" / "score.json").read_text())
        self.assertIn("wall-time", json.dumps(score["failures"]))


class TestResume(MeterCase):
    """18a448c: a meter started on an existing ledger keeps its spend and its stop."""

    def test_resumed_meter_keeps_spend(self):
        self.ledger.write_text(
            json.dumps({"role": "grader", "cost_usd": 0.95, "complete": True}) + "\n"
        )
        self.start(cap=1.0)
        self.up.script[CHAT] = (
            "json",
            json.dumps({"usage": {"prompt_tokens": 10, "completion_tokens": 5}}),
        )
        status, _ = self.post(
            "/grader/openai" + CHAT, {"model": "gpt-5.6-luna", "max_tokens": 30000, "messages": []}
        )
        self.assertEqual(status, 403)
        self.assertEqual(self.up.hits, [])

    def test_resumed_meter_keeps_stop(self):
        self.ledger.write_text(
            json.dumps({"role": "grader", "cost_usd": 0.01, "complete": False}) + "\n"
        )
        self.start(cap=1.0)
        self.up.script[CHAT] = (
            "json",
            json.dumps({"usage": {"prompt_tokens": 10, "completion_tokens": 5}}),
        )
        status, _ = self.post(
            "/grader/openai" + CHAT, {"model": "gpt-5.6-luna", "max_tokens": 10, "messages": []}
        )
        self.assertEqual(status, 403)


class TestResumeStrict(MeterCase):
    """Paul's decision of 2026-12-09, C: a resumed meter treats a row without
    `complete: true` (missing, null, false or invalid) as unknown usage: stopped."""

    def test_resumed_meter_stops_on_any_row_not_complete(self):
        for extra in ({}, {"complete": None}, {"complete": "true"}, {"complete": 1}):
            self.ledger.write_text(json.dumps({"role": "grader", "cost_usd": 0.01, **extra}) + "\n")
            self.start(cap=1.0)
            self.up.script[CHAT] = (
                "json",
                json.dumps({"usage": {"prompt_tokens": 10, "completion_tokens": 5}}),
            )
            status, _ = self.post(
                "/grader/openai" + CHAT, {"model": "gpt-5.6-luna", "max_tokens": 10, "messages": []}
            )
            self.assertEqual(status, 403, extra)
            self.proc.terminate()
            self.proc.wait(timeout=10)


class TestSigterm(MeterCase):
    """18a448c: a call in flight when the meter is stopped is written at its
    reservation, incomplete."""

    def test_inflight_call_charged_on_sigterm(self):
        self.start(cap=1.0)
        self.up.script[CHAT] = ("hang", None)
        t = threading.Thread(target=lambda: self._quiet_post(CHAT), daemon=True)
        t.start()
        for _ in range(100):
            if self.up.hits:
                break
            time.sleep(0.05)
        self.proc.send_signal(signal.SIGTERM)
        self.proc.wait(timeout=10)
        rows = self.priced()
        self.assertEqual(len(rows), 1, rows)
        self.assertFalse(rows[0]["complete"])
        self.assertGreater(rows[0]["cost_usd"], 0)

    def _quiet_post(self, path):
        try:
            self.post(
                "/judge/openai" + path, {"model": "gpt-5.6-luna", "max_tokens": 100, "messages": []}
            )
        except OSError:
            pass


class TestPreHeaderDrop(MeterCase):
    """bc16965: a connection dropped after the call was sent but before any
    response header may be billed: charged, incomplete. A connection that never
    opened was never seen by the provider: free."""

    def test_drop_before_headers_is_charged(self):
        self.start(cap=1.0)
        self.up.script[CHAT] = ("drop", None)
        self.post(
            "/judge/openai" + CHAT, {"model": "gpt-5.6-luna", "max_tokens": 100, "messages": []}
        )
        self.assert_fail_closed(self.priced()[0])

    def test_connection_refused_is_free(self):
        self.start(cap=1.0, openai="http://127.0.0.1:%d" % free_port())
        self.post(
            "/judge/openai" + CHAT, {"model": "gpt-5.6-luna", "max_tokens": 100, "messages": []}
        )
        row = self.priced()[0]
        self.assertEqual(row["cost_usd"], 0.0)
        self.assertTrue(row["complete"])


class TestResponses(MeterCase):
    """29eab33: Responses calls are priced from the terminal event (cached input at
    the cache-read price, reasoning inside output_tokens counted once), reserved
    from max_output_tokens, refused with server-side state, and unknown without a
    terminal usage."""

    def test_priced_from_terminal_event(self):
        self.start(cap=1.0)
        usage = {
            "input_tokens": 12000,
            "input_tokens_details": {"cached_tokens": 4000},
            "output_tokens": 500,
            "output_tokens_details": {"reasoning_tokens": 400},
        }
        self.up.script[RESP] = ("sse", responses_done(usage))
        self.post(
            "/client/openai" + RESP,
            {"model": "gpt-5.6-luna", "max_output_tokens": 1000, "stream": True, "input": []},
        )
        row = self.priced()[0]
        self.assertTrue(row["complete"], row)
        self.assertAlmostEqual(
            row["cost_usd"], (8000 * 0.20 + 4000 * 0.02 + 500 * 1.20) / 1e6, places=9
        )

    def test_no_terminal_event_is_unknown(self):
        self.start(cap=1.0)
        self.up.script[RESP] = (
            "sse",
            sse(
                {"type": "response.created", "response": {}},
                {"type": "response.output_text.delta", "delta": "hi"},
            ),
        )
        self.post(
            "/client/openai" + RESP,
            {"model": "gpt-5.6-luna", "max_output_tokens": 1000, "stream": True, "input": []},
        )
        self.assert_fail_closed(self.priced()[0])

    def test_server_side_state_refused(self):
        self.start(cap=1.0)
        self.up.script[RESP] = ("sse", responses_done({"input_tokens": 1, "output_tokens": 1}))
        for field, value in (("previous_response_id", "resp_1"), ("conversation", "conv_1")):
            status, _ = self.post(
                "/client/openai" + RESP,
                {"model": "gpt-5.6-luna", "max_output_tokens": 10, field: value, "input": []},
            )
            self.assertEqual(status, 403, field)
        self.assertEqual(self.up.hits, [])

    def test_reserves_max_output_tokens(self):
        # the price's max_output (128000 at 1.80) would not fit; 1000 does
        self.start(cap=0.05)
        self.up.script[RESP] = ("sse", responses_done({"input_tokens": 10, "output_tokens": 5}))
        status, _ = self.post(
            "/client/openai" + RESP,
            {"model": "gpt-5.6-luna", "max_output_tokens": 1000, "stream": True, "input": []},
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(self.up.hits), 1)


class TestCacheWrite(MeterCase):
    """Phase 3 prep: OpenAI cache writes are part of input_tokens and priced per
    TTL (pricing page, prompt-caching guide); any cache-write usage the meter
    cannot price fails closed; the reservation covers the dearest write price."""

    def test_responses_30m_write_priced(self):
        self.start(cap=1.0)
        usage = {
            "input_tokens": 12000,
            "output_tokens": 100,
            "input_tokens_details": {
                "cached_tokens": 4000,
                "cache_write_tokens": 7000,
                "cache_write_tokens_details": {"ttl_30m_tokens": 7000, "ttl_12h_tokens": 0},
            },
        }
        self.up.script[RESP] = ("sse", responses_done(usage))
        self.post(
            "/client/openai" + RESP,
            {"model": "gpt-5.6-luna", "max_output_tokens": 1000, "stream": True, "input": []},
        )
        row = self.priced()[0]
        self.assertTrue(row["complete"], row)
        self.assertAlmostEqual(
            row["cost_usd"], (1000 * 0.20 + 4000 * 0.02 + 7000 * 0.25 + 100 * 1.20) / 1e6, places=9
        )

    def test_responses_write_without_ttl_split_fails_closed(self):
        self.start(cap=1.0)
        usage = {
            "input_tokens": 12000,
            "output_tokens": 100,
            "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 7000},
        }
        self.up.script[RESP] = ("sse", responses_done(usage))
        self.post(
            "/client/openai" + RESP,
            {"model": "gpt-5.6-luna", "max_output_tokens": 1000, "stream": True, "input": []},
        )
        self.assert_fail_closed(self.priced()[0])

    def test_responses_unpriced_ttl_fails_closed(self):
        self.start(cap=1.0)
        usage = {
            "input_tokens": 12000,
            "output_tokens": 100,
            "input_tokens_details": {
                "cache_write_tokens": 7000,
                "cache_write_tokens_details": {"ttl_30m_tokens": 0, "ttl_12h_tokens": 7000},
            },
        }
        self.up.script[RESP] = ("sse", responses_done(usage))
        self.post(
            "/client/openai" + RESP,
            {"model": "luna-no-12h", "max_output_tokens": 100, "stream": True, "input": []},
        )
        self.assert_fail_closed(self.priced()[0])

    def test_messages_1h_write_fails_closed(self):
        self.start(cap=1.0)
        self.up.script[MSG] = (
            "json",
            json.dumps(
                {
                    "usage": {
                        "input_tokens": 10,
                        "output_tokens": 20,
                        "cache_creation_input_tokens": 5000,
                        "cache_creation": {
                            "ephemeral_5m_input_tokens": 0,
                            "ephemeral_1h_input_tokens": 5000,
                        },
                    }
                }
            ),
        )
        self.post(
            "/candidate/anthropic" + MSG,
            {"model": "claude-haiku-5-5", "max_tokens": 100, "messages": []},
        )
        self.assert_fail_closed(self.priced()[0])

    def test_reservation_covers_12h_write_price(self):
        body = {
            "model": "gpt-5.6-luna",
            "max_output_tokens": 100,
            "stream": True,
            "input": "y" * 4000,
        }
        raw = len(json.dumps(body, separators=(",", ":")))
        worst = ((raw + 4096) * 1.00 + 100 * 1.80) / 1e6
        self.start(cap=worst * 0.98)
        self.up.script[RESP] = ("sse", responses_done({"input_tokens": 10, "output_tokens": 5}))
        status, _ = self.post("/client/openai" + RESP, body)
        self.assertEqual(status, 403)
        self.assertEqual(self.up.hits, [])


def chat_usage(prompt, cached, written, completion=100):
    return {
        "usage": {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "prompt_tokens_details": {"cached_tokens": cached, "cache_write_tokens": written},
        }
    }


class TestChatCacheWrite(MeterCase):
    """R2 (Paul, 2026-12-07): gpt-5.6-luna Chat Completions cache writes are inside
    prompt_tokens (an accounting assumption from observed usage) and priced at the
    30-minute write price; ordinary = prompt - cached - written; anything
    inconsistent, unpriced or for another model fails closed."""

    def priced_chat(self, usage, model="gpt-5.6-luna", max_tokens=1000):
        self.start(cap=1.0)
        self.up.script[CHAT] = ("json", json.dumps(usage))
        self.post(
            "/judge/openai" + CHAT, {"model": model, "max_tokens": max_tokens, "messages": []}
        )
        return self.priced()[0]

    def assert_cost(self, row, expected):
        self.assertTrue(row["complete"], row)
        self.assertAlmostEqual(row["cost_usd"], round(expected / 1e6, 6), places=9)

    def test_zero_writes_unchanged(self):
        row = self.priced_chat(chat_usage(10000, 2000, 0))
        self.assert_cost(row, 8000 * 0.20 + 2000 * 0.02 + 100 * 1.20)

    def test_partial_writes(self):
        row = self.priced_chat(chat_usage(10000, 0, 3000))
        self.assert_cost(row, 7000 * 0.20 + 3000 * 0.25 + 100 * 1.20)

    def test_near_full_writes_smoke_shape(self):
        # the Phase 2 judge's shape: 2,374 of 2,377 prompt tokens written
        row = self.priced_chat(chat_usage(2377, 0, 2374, 1065))
        self.assert_cost(row, 3 * 0.20 + 2374 * 0.25 + 1065 * 1.20)

    def test_mixed_reads_and_writes(self):
        row = self.priced_chat(chat_usage(10000, 2000, 3000))
        self.assert_cost(row, 5000 * 0.20 + 2000 * 0.02 + 3000 * 0.25 + 100 * 1.20)

    def test_long_context(self):
        row = self.priced_chat(chat_usage(300000, 50000, 200000))
        self.assert_cost(row, 50000 * 0.40 + 50000 * 0.04 + 200000 * 0.50 + 100 * 1.80)

    def test_reservation_covers_all_input_written(self):
        # worst case the bound allows: every body byte (+4096) a token, all written
        body = {
            "model": "gpt-5.6-luna",
            "max_tokens": 1000,
            "messages": [{"role": "user", "content": "z" * 3000}],
        }
        raw = len(json.dumps(body, separators=(",", ":")))
        self.start(cap=1.0)
        self.up.script[CHAT] = ("json", json.dumps(chat_usage(raw + 4096, 0, raw + 4096, 1000)))
        self.post("/judge/openai" + CHAT, body)
        row = self.priced()[0]
        self.assertTrue(row["complete"], row)
        self.assertLessEqual(row["cost_usd"], row["reserved_usd"])

    def test_writes_plus_cached_above_prompt_fail_closed(self):
        self.assert_fail_closed(self.priced_chat(chat_usage(10000, 4000, 7000)))

    def test_invalid_counts_fail_closed(self):
        self.assert_fail_closed(self.priced_chat(chat_usage(10000, 0, -5)))

    def test_non_integer_counts_fail_closed(self):
        self.assert_fail_closed(self.priced_chat(chat_usage(10000, 0, "7000")))

    def test_missing_write_price_fails_closed(self):
        self.assert_fail_closed(
            self.priced_chat(
                chat_usage(10000, 0, 3000), model="chat-no-write-price", max_tokens=100
            )
        )

    def test_other_model_writes_fail_closed(self):
        # has a 30-minute price, but the assumption covers gpt-5.6-luna only
        self.assert_fail_closed(
            self.priced_chat(chat_usage(10000, 0, 3000), model="luna-no-12h", max_tokens=100)
        )


if __name__ == "__main__":
    unittest.main(verbosity=2, warnings="ignore")
