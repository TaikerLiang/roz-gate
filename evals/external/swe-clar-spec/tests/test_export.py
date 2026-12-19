#!/usr/bin/env python3
"""Langfuse payload files (`langfuse_payloads.py`, #479 PR 4): one trace per
run and per judgment, written and sent nowhere; evaluator-only text leaves
as its sha256 and length; the files are what evals/replay's exporter sends,
shown against a loopback server on 127.0.0.1 with throwaway keys.

    python3 evals/external/swe-clar-spec/tests/test_export.py
"""

import base64
import hashlib
import http.server
import json
import os
import sys
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from runs import CODE  # noqa: E402
from test_history import HistoryCase  # noqa: E402
from test_judge import RUN_ID  # noqa: E402

sys.path.insert(0, str(CODE))
import history  # noqa: E402
import langfuse_payloads  # noqa: E402
import ledger  # noqa: E402


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def spans_of(body):
    return [s for b in body["payloads"] for r in b["resourceSpans"] for x in r["scopeSpans"]
            for s in x["spans"]]  # fmt: skip


def attrs(span):
    return {a["key"]: next(iter(a["value"].values())) for a in span["attributes"]}


class TestPayloadFiles(HistoryCase):
    def written(self, judged=True):
        run_dir = self.a_run()
        directory = self.judge(run_dir) if judged else None
        dest = self.tmp / "payloads"
        index = langfuse_payloads.write(self.out(), dest)
        files = {e["file"]: json.loads((dest / e["file"]).read_text()) for e in index}
        return index, files, directory

    def test_one_trace_per_run_and_per_judgment(self):
        index, files, directory = self.written()
        self.assertEqual([(e["kind"], e["id"]) for e in index],
                         [("run", RUN_ID), ("judgment", directory.name)])  # fmt: skip
        run, judgment = files.values()
        self.assertNotEqual(run["trace_id"], judgment["trace_id"])
        root = attrs(spans_of(judgment)[0])
        self.assertEqual(root["langfuse.trace.metadata.run_trace_id"], run["trace_id"])
        made = json.loads((self.tmp / "payloads" / "exporter.json").read_text())
        replay = langfuse_payloads.REPLAY_EXPORTER.read_bytes()
        self.assertEqual(
            made, {"evals/replay/export_langfuse.py": hashlib.sha256(replay).hexdigest()}
        )

    def test_a_runs_trace_holds_its_calls_and_exchanges_in_order(self):
        _, files, _ = self.written(judged=False)
        (run,) = files.values()
        names = [s["name"] for s in spans_of(run)]
        calls = ["candidate call 1", "exchange B001", "client attempt 1", "supervisor attempt 1"]
        self.assertEqual(names, [RUN_ID, *calls, "candidate call 2"])
        spans = spans_of(run)
        root, first, talk = spans[0]["spanId"], attrs(spans[1]), attrs(spans[2])
        self.assertTrue(all(s.get("parentSpanId") == root for s in spans[1:3]))
        self.assertEqual(spans[3]["parentSpanId"], spans[2]["spanId"])
        self.assertIn("Which colour?", first["langfuse.observation.output"])
        self.assertEqual(talk["langfuse.observation.metadata.source"], "client_answer")
        self.assertEqual({s["name"]: s["value"] for s in run["scores"]},
                         {"outcome": "completed", "artifact_files": 2, "calls": 2})  # fmt: skip
        starts = [int(s["startTimeUnixNano"]) for s in spans[1:]]
        self.assertEqual(starts, sorted(starts))

    def test_evaluator_only_text_leaves_as_its_hash_and_length(self):
        _, files, directory = self.written()
        text = json.dumps(files)
        (run,) = history.read(self.out())["runs"]
        (attempt,) = run["events"][1]["attempts"]
        hidden = [v for v in attempt["evaluator_only"].values() if isinstance(v, str)]
        released = run["events"][1]["decision"]["final_response"]
        for secret in hidden:
            if secret != released:  # an approved draft is what the candidate read
                self.assertNotIn(json.dumps(secret)[1:-1], text)
        self.assertTrue([v for v in hidden if v != released])
        prompt = (directory / "record" / "prompt.txt").read_text()
        output = (directory / "record" / "output.txt").read_text()
        for secret in (prompt, output):
            self.assertNotIn(json.dumps(secret)[1:-1][:200], text)
            self.assertIn(sha(secret), text)
        self.assertIn('\\"length\\": %d' % len(prompt.encode()), text)

    def test_the_same_history_gives_the_same_files(self):
        self.written()
        again = self.tmp / "again"
        langfuse_payloads.write(self.out(), again)
        first = sorted((self.tmp / "payloads").iterdir())
        self.assertEqual([p.read_bytes() for p in first],
                         [(again / p.name).read_bytes() for p in first])  # fmt: skip

    def test_a_changed_run_or_an_existing_directory_writes_nothing(self):
        run_dir = self.a_run()
        dest = self.tmp / "payloads"
        dest.mkdir()
        with self.assertRaises(FileExistsError):
            langfuse_payloads.write(self.out(), dest)
        self.assertEqual(list(dest.iterdir()), [])
        os.chmod(run_dir / "outcome.json", 0o644)
        (run_dir / "outcome.json").write_text("{}")
        with self.assertRaises(ledger.Unreadable):
            langfuse_payloads.write(self.out(), self.tmp / "never")
        self.assertFalse((self.tmp / "never").exists())


class Recorder(http.server.BaseHTTPRequestHandler):
    seen = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        Recorder.seen.append((self.path, self.headers["Authorization"], json.loads(body)))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


class TestLoopback(HistoryCase):
    def test_the_files_are_what_the_replay_exporter_sends(self):
        run_dir = self.a_run()
        self.judge(run_dir)
        dest = self.tmp / "payloads"
        index = langfuse_payloads.write(self.out(), dest)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Recorder)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        Recorder.seen = []
        cfg = {
            "LANGFUSE_HOST": "http://127.0.0.1:%d" % server.server_address[1],
            "LANGFUSE_PUBLIC_KEY": "pk-loopback",
            "LANGFUSE_SECRET_KEY": "sk-loopback",
        }
        lf = langfuse_payloads.exporter()
        expected = []
        for entry in index:
            body = json.loads((dest / entry["file"]).read_text())
            lf.send(cfg, spans_of(body), body["scores"])
            expected += [("/api/public/otel/v1/traces", p) for p in body["payloads"]]
            expected += [("/api/public/scores", s) for s in body["scores"]]
        auth = "Basic " + base64.b64encode(b"pk-loopback:sk-loopback").decode()
        self.assertEqual({a for _, a, _ in Recorder.seen}, {auth})
        self.assertEqual([(p, b) for p, _, b in Recorder.seen], expected)


if __name__ == "__main__":
    unittest.main()
