#!/usr/bin/env python3
"""The `claude -p` and `codex exec` adapters, against the scripted fake CLIs (#479).

    python3 tests/test_cli.py

No model, no network, no container: `fake_cli/claude` and `fake_cli/codex`
play a script file. The codex event shapes used here are the adapter's
assumption (`cli_codex.parse_events`), not a verified schema.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

CODE = Path(os.environ.get("SPEC_EVAL_DIR") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(CODE))
import cli_claude  # noqa: E402
import cli_codex  # noqa: E402
import proc  # noqa: E402
import sandbox  # noqa: E402
from scripted import rollout  # noqa: E402

MODEL = "model-requested"
INIT = {"type": "system", "subtype": "init", "model": MODEL}
ASSISTANT = {
    "type": "assistant",
    "message": {"id": "msg-1", "model": MODEL, "usage": {"input_tokens": 3, "output_tokens": 4}},
}
RESULT = {
    "type": "result",
    "subtype": "success",
    "is_error": False,
    "result": "the answer",
    "usage": {
        "input_tokens": 11,
        "output_tokens": 22,
        "cache_read_input_tokens": 33,
        "output_tokens_details": {"thinking_tokens": 5},
    },
    "total_cost_usd": 0.25,
    "duration_ms": 900,
    "duration_api_ms": 700,
    "num_turns": 2,
}
THREAD = {"type": "thread.started", "thread_id": "thread-1"}
TURN = {"type": "turn.completed", "usage": {"input_tokens": 11, "output_tokens": 22}}
CODEX_OK = [{"emit": THREAD}, {"emit": TURN}, {"last_message": "the answer"}]


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="spec-eval-cli-"))
        self.n = 0

    def call(self, adapter, steps, **kw):
        self.n += 1
        script = self.tmp / f"script-{self.n}.json"
        script.write_text(json.dumps(steps))
        kw.setdefault("cli", [str(CODE / "fake_cli" / adapter.__name__.removeprefix("cli_"))])
        kw.setdefault("model", MODEL)
        kw.setdefault("timeout", 30)
        kw.setdefault("raw_path", self.tmp / f"call-{self.n}.jsonl")
        kw.setdefault("cwd", self.tmp)
        return adapter.run("the prompt", env_extra={"FAKE_CLI_SCRIPT": str(script)}, **kw)

    def claude(self, steps, **kw):
        return self.call(cli_claude, steps, **kw)

    def codex(self, steps, **kw):
        return self.call(cli_codex, steps, **kw)

    def recorded(self, run, steps, **kw):
        """The fake's own argv and stdin for one call."""
        log = self.tmp / f"record-{self.n}.json"
        record = run([{"record": str(log)}, *steps], **kw)
        return record, json.loads(log.read_text())


def gone(pidfile):
    """True once the process whose pid `pidfile` holds is dead: no longer there,
    a zombie (killed, and its parent has not reaped it: a container whose
    PID 1 does not reap orphans keeps it so), or the pid now another
    process's, which the fake's child is told from by the pidfile's path in
    its argv. `ps` reports both the same way on macOS and Linux; the child
    still alive counts as not gone, and only it is then killed."""
    pid = Path(pidfile).read_text()
    for _ in range(20):
        state = subprocess.run(
            ["ps", "-ww", "-o", "stat=,command=", "-p", pid], capture_output=True, text=True
        ).stdout.strip()
        if not state or state.startswith("Z") or str(pidfile) not in state:
            return True
        time.sleep(0.1)
    os.kill(int(pid), 9)
    return False


class TestRawEvents(Case):
    ODD = '{"type" :  "odd",\t"text": "caf\\u00e9 ☃"}\n\n  not json at all \n'

    def test_claude_raw_events_kept_byte_for_byte(self):
        r = self.claude([{"emit": INIT}, {"raw": self.ODD}, {"emit": RESULT}])
        expected = json.dumps(INIT) + "\n" + self.ODD + json.dumps(RESULT) + "\n"
        self.assertEqual(Path(r["raw_events"]).read_bytes(), expected.encode())

    def test_codex_raw_events_kept_byte_for_byte(self):
        r = self.codex([{"emit": THREAD}, {"raw": self.ODD}, {"emit": TURN}])
        expected = json.dumps(THREAD) + "\n" + self.ODD + json.dumps(TURN) + "\n"
        self.assertEqual(Path(r["raw_events"]).read_bytes(), expected.encode())

    def test_an_existing_raw_file_is_never_written_again(self):
        r = self.claude([{"emit": INIT}, {"emit": RESULT}])
        before = Path(r["raw_events"]).read_bytes()
        with self.assertRaises(FileExistsError):
            self.claude([{"emit": INIT}], raw_path=r["raw_events"])
        self.assertEqual(Path(r["raw_events"]).read_bytes(), before)

    def test_stderr_is_kept_beside_the_events(self):
        r = self.claude([{"stderr": "a warning\n"}, {"emit": INIT}, {"emit": RESULT}])
        self.assertEqual(Path(r["stderr"]).read_text(), "a warning\n")
        self.assertIsNone(r["error"])


class TestTimeout(Case):
    def test_claude_timeout_kills_the_process_tree(self):
        pidfile = self.tmp / "child.pid"
        steps = [{"emit": INIT}, {"emit": ASSISTANT}, {"spawn": str(pidfile)}, {"sleep": 600}]
        r = self.claude(steps, timeout=1)
        self.assertEqual(r["error"], "timeout")
        self.assertLess(r["timing"]["wall_seconds"]["value"], 4)
        self.assertTrue(gone(pidfile))
        # what was printed before the timeout is still there
        self.assertIn(json.dumps(ASSISTANT).encode(), Path(r["raw_events"]).read_bytes())

    def test_codex_timeout_kills_the_process_tree(self):
        pidfile = self.tmp / "child.pid"
        r = self.codex([{"emit": THREAD}, {"spawn": str(pidfile)}, {"sleep": 600}], timeout=1)
        self.assertEqual(r["error"], "timeout")
        self.assertLess(r["timing"]["wall_seconds"]["value"], 4)
        self.assertTrue(gone(pidfile))

    def test_a_tree_that_ignores_sigterm_is_killed(self):
        pidfile = self.tmp / "child.pid"
        steps = [{"ignore_sigterm": True}, {"spawn": str(pidfile)}, {"sleep": 600}]
        with mock.patch.object(proc, "GRACE", 0.3):
            r = self.claude(steps, timeout=1)
        self.assertEqual(r["error"], "timeout")
        self.assertLess(r["timing"]["wall_seconds"]["value"], 4)
        self.assertTrue(gone(pidfile))

    def test_a_child_left_behind_by_a_finished_call_is_killed(self):
        pidfile = self.tmp / "child.pid"
        r = self.claude([{"emit": INIT}, {"spawn": str(pidfile)}, {"emit": RESULT}])
        self.assertIsNone(r["error"])
        self.assertTrue(gone(pidfile))


class TestSession(Case):
    def test_claude_creates_a_session_under_its_own_id(self):
        r, seen = self.recorded(self.claude, [{"emit": INIT}, {"emit": RESULT}])
        uuid.UUID(r["session_id"])
        at = seen["argv"].index("--session-id")
        self.assertEqual(seen["argv"][at + 1], r["session_id"])
        self.assertNotIn("--resume", seen["argv"])
        self.assertFalse(r["resumed"])

    def test_claude_continues_a_session(self):
        r, seen = self.recorded(self.claude, [{"emit": INIT}, {"emit": RESULT}], resume="sid-1")
        at = seen["argv"].index("--resume")
        self.assertEqual(seen["argv"][at + 1], "sid-1")
        self.assertNotIn("--session-id", seen["argv"])
        self.assertEqual(r["session_id"], "sid-1")
        self.assertTrue(r["resumed"])

    def test_claude_requested_and_reported_session_ids_are_recorded_apart(self):
        init = {**INIT, "session_id": "sid-1"}
        r = self.claude([{"emit": init}, {"emit": RESULT}], resume="sid-1")
        self.assertIsNone(r["error"])
        self.assertEqual(r["requested_session_id"], "sid-1")
        self.assertEqual(r["reported_session_id"], {"value": "sid-1", "class": "measured"})
        self.assertEqual(r["session_id"], "sid-1")

    def test_claude_session_id_not_reported_is_unavailable_not_a_mismatch(self):
        for kw in ({}, {"resume": "sid-1"}):
            r = self.claude([{"emit": INIT}, {"emit": RESULT}], **kw)
            self.assertIsNone(r["error"])
            self.assertEqual(r["reported_session_id"], {"value": None, "class": "unavailable"})
            self.assertEqual(r["session_id"], r["requested_session_id"])

    def test_claude_resume_into_another_session_is_a_mismatch(self):
        init = {**INIT, "session_id": "sid-other"}
        r = self.claude([{"emit": init}, {"emit": RESULT}], resume="sid-1")
        self.assertEqual(r["error"], "session_mismatch")
        self.assertEqual(r["requested_session_id"], "sid-1")
        self.assertEqual(r["reported_session_id"], {"value": "sid-other", "class": "measured"})
        self.assertEqual(r["session_id"], "sid-1")  # never the conflicting one

    def test_claude_new_session_under_another_id_is_a_mismatch(self):
        init = {**INIT, "session_id": "sid-other"}
        r = self.claude([{"emit": init}, {"emit": RESULT}])
        self.assertEqual(r["error"], "session_mismatch")
        uuid.UUID(r["requested_session_id"])

    def test_claude_session_mismatch_in_a_later_event(self):
        init = {**INIT, "session_id": "sid-1"}
        later = {**ASSISTANT, "session_id": "sid-other"}
        r = self.claude([{"emit": init}, {"emit": later}, {"emit": RESULT}], resume="sid-1")
        self.assertEqual(r["error"], "session_mismatch")
        self.assertEqual(r["session_ids_seen"], ["sid-1", "sid-other"])

    def test_session_mismatch_ranks_after_model_mismatch_and_before_timeout(self):
        other = {**INIT, "session_id": "sid-other"}
        r = self.claude([{"emit": other}, {"sleep": 600}], resume="sid-1", timeout=1)
        self.assertEqual(r["error"], "session_mismatch")
        both = {**other, "model": "model-other"}
        r = self.claude([{"emit": both}, {"emit": RESULT}], resume="sid-1")
        self.assertEqual(r["error"], "model_mismatch")

    def test_codex_resume_into_another_session_is_a_mismatch(self):
        other = {"type": "thread.started", "thread_id": "thread-other"}
        r = self.codex([{"emit": other}, *CODEX_OK[1:]], resume="thread-1")
        self.assertEqual(r["error"], "session_mismatch")
        self.assertEqual(r["requested_session_id"], "thread-1")
        self.assertEqual(r["reported_session_id"], {"value": "thread-other", "class": "measured"})
        self.assertEqual(r["session_id"], "thread-1")
        # the same id reported back is a good call
        r = self.codex(CODEX_OK, resume="thread-1")
        self.assertIsNone(r["error"])
        self.assertEqual(r["reported_session_id"], {"value": "thread-1", "class": "measured"})

    def test_codex_session_id_not_reported_on_resume_is_unavailable_not_a_mismatch(self):
        r = self.codex(CODEX_OK[1:], resume="thread-1")
        self.assertIsNone(r["error"])
        self.assertEqual(r["requested_session_id"], "thread-1")
        self.assertEqual(r["reported_session_id"], {"value": None, "class": "unavailable"})
        self.assertEqual(r["session_id"], "thread-1")

    def test_codex_two_session_ids_in_one_call_is_a_mismatch(self):
        other = {"type": "thread.started", "thread_id": "thread-other"}
        r = self.codex([CODEX_OK[0], {"emit": other}, *CODEX_OK[1:]])
        self.assertEqual(r["error"], "session_mismatch")
        self.assertIsNone(r["requested_session_id"])
        self.assertEqual(r["session_ids_seen"], ["thread-1", "thread-other"])

    def test_codex_reads_the_new_session_id_from_the_events(self):
        r, seen = self.recorded(self.codex, CODEX_OK)
        self.assertEqual(r["session_id"], "thread-1")
        self.assertNotIn("resume", seen["argv"])

    def test_codex_continues_a_session(self):
        steps = [{"emit": TURN}, {"last_message": "more"}]
        r, seen = self.recorded(self.codex, steps, resume="thread-1")
        self.assertEqual(seen["argv"][-3:], ["resume", "thread-1", "-"])
        self.assertEqual(r["session_id"], "thread-1")
        self.assertIsNone(r["error"])

    def test_the_prompt_goes_in_on_stdin_and_not_in_argv(self):
        for run, steps in (
            (self.claude, [{"emit": INIT}, {"emit": RESULT}]),
            (self.codex, CODEX_OK),
        ):
            r, seen = self.recorded(run, steps)
            self.assertEqual(seen["stdin"], "the prompt")
            self.assertNotIn("the prompt", seen["argv"])
            self.assertEqual(r["argv"][1:], seen["argv"])

    def test_the_model_is_explicit_and_there_is_no_fallback(self):
        _, seen = self.recorded(self.claude, [{"emit": INIT}, {"emit": RESULT}], effort="high")
        argv = seen["argv"]
        self.assertEqual(argv[argv.index("--model") + 1], MODEL)
        self.assertEqual(argv[argv.index("--effort") + 1], "high")
        self.assertEqual(argv[argv.index("--output-format") + 1], "stream-json")
        self.assertNotIn("--fallback-model", argv)
        _, seen = self.recorded(self.codex, CODEX_OK, effort="high")
        argv = seen["argv"]
        self.assertEqual(argv[argv.index("-m") + 1], MODEL)
        self.assertIn('model_reasoning_effort="high"', argv)

    def test_codex_runs_read_only_in_its_own_directory(self):
        _, seen = self.recorded(self.codex, CODEX_OK)
        argv = seen["argv"]
        self.assertEqual(argv[:2], ["exec", "--json"])
        self.assertEqual(argv[argv.index("-s") + 1], "read-only")
        self.assertEqual(argv[argv.index("-C") + 1], str(self.tmp))

    def test_the_cli_version_is_recorded(self):
        self.assertEqual(
            self.claude([{"emit": INIT}, {"emit": RESULT}])["cli_version"], "fake-claude 0.0.0"
        )
        self.assertEqual(self.codex(CODEX_OK)["cli_version"], "fake-codex 0.0.0")


class TestOutput(Case):
    def test_claude_final_text_and_structured_output(self):
        result = {**RESULT, "structured_output": {"verdict": "correct"}}
        r = self.claude([{"emit": INIT}, {"emit": result}])
        self.assertIsNone(r["error"])
        self.assertEqual(r["output"]["text"], "the answer")
        self.assertEqual(r["output"]["structured"], {"verdict": "correct"})

    def test_codex_final_message_and_structured_output(self):
        schema = self.tmp / "schema.json"
        schema.write_text("{}")
        steps = [{"emit": THREAD}, {"emit": TURN}, {"last_message": '{"verdict": "missing"}'}]
        r, seen = self.recorded(self.codex, steps, schema=schema)
        self.assertIsNone(r["error"])
        self.assertEqual(r["output"]["structured"], {"verdict": "missing"})
        argv = seen["argv"]
        self.assertEqual(argv[argv.index("--output-schema") + 1], str(schema))
        self.assertEqual(argv[argv.index("-o") + 1], r["last_message"])

    def test_codex_relative_raw_path_with_another_working_directory(self):
        work = self.tmp / "work"
        work.mkdir()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.tmp)
        r = self.codex(CODEX_OK, raw_path="relative.jsonl", cwd=work)
        self.assertIsNone(r["error"])
        self.assertEqual(r["output"]["text"], "the answer")
        self.assertEqual(Path(r["last_message"]), (self.tmp / "relative.last").resolve())
        self.assertFalse((work / "relative.last").exists())

    def test_codex_existing_final_message_file_is_never_read_or_written(self):
        raw = self.tmp / "call.jsonl"
        stale = self.tmp / "call.last"
        stale.write_text("a stale answer")
        with self.assertRaises(FileExistsError):
            self.codex([{"emit": THREAD}, {"emit": TURN}], raw_path=raw)
        self.assertEqual(stale.read_text(), "a stale answer")
        self.assertFalse(raw.exists())  # refused before the child was launched

    def test_codex_structured_output_that_is_not_json_is_malformed(self):
        steps = [{"emit": THREAD}, {"emit": TURN}, {"last_message": "not json"}]
        r = self.codex(steps, schema=self.tmp / "schema.json")
        self.assertEqual(r["error"], "malformed_output")
        self.assertIsNone(r["output"]["structured"])


class TestErrors(Case):
    def test_success_has_no_error(self):
        self.assertIsNone(self.claude([{"emit": INIT}, {"emit": RESULT}])["error"])
        self.assertIsNone(self.codex(CODEX_OK)["error"])

    def test_cli_missing(self):
        for run in (self.claude, self.codex):
            r = run([], cli=[str(self.tmp / "no-such-cli")])
            self.assertEqual(r["error"], "cli_missing")
            self.assertIsNone(r["cli_version"])
            self.assertIsNone(r["exit_code"])

    def test_nonzero_exit(self):
        r = self.claude([{"emit": INIT}, {"emit": RESULT}, {"exit": 3}])
        self.assertEqual((r["error"], r["exit_code"]), ("nonzero_exit", 3))
        r = self.codex([*CODEX_OK, {"exit": 3}])
        self.assertEqual((r["error"], r["exit_code"]), ("nonzero_exit", 3))

    def test_claude_malformed_output(self):
        r = self.claude([{"emit": INIT}, {"raw": "not json\n"}, {"emit": RESULT}])
        self.assertEqual((r["error"], r["malformed_lines"]), ("malformed_output", 1))
        # exit 0 without the final result event
        self.assertEqual(self.claude([{"emit": INIT}])["error"], "malformed_output")

    def test_claude_no_model_identity_reported_is_not_a_good_call(self):
        unavailable = {"value": None, "class": "unavailable"}
        bare = {"type": "system", "subtype": "init"}
        for init in (bare, *({**bare, "model": m} for m in (None, "", 5, ["x"], {"id": "x"}))):
            with self.subTest(init=init):
                r = self.claude([{"emit": init}, {"emit": ASSISTANT}, {"emit": RESULT}])
                self.assertEqual(r["error"], "model_unreported")
                self.assertEqual(r["reported_model"], unavailable)
        # no init event at all
        r = self.claude([{"emit": RESULT}])
        self.assertEqual((r["error"], r["reported_model"]), ("model_unreported", unavailable))

    def test_claude_a_later_init_event_without_a_model_identity(self):
        r = self.claude([{"emit": INIT}, {"emit": {**INIT, "model": None}}, {"emit": RESULT}])
        self.assertEqual(r["error"], "model_unreported")

    def test_claude_no_model_identity_does_not_hide_another_class(self):
        bare = {"type": "system", "subtype": "init", "model": None}
        other = {**ASSISTANT, "message": {**ASSISTANT["message"], "model": "model-other"}}
        # a conflicting identity is a mismatch, an absent one is not
        r = self.claude([{"emit": bare}, {"emit": other}, {"emit": RESULT}])
        self.assertEqual(r["error"], "model_mismatch")
        self.assertEqual(self.claude([{"sleep": 600}], timeout=1)["error"], "timeout")
        self.assertEqual(self.claude([{"emit": bare}, {"exit": 3}])["error"], "nonzero_exit")
        self.assertEqual(self.claude([{"emit": bare}])["error"], "malformed_output")

    def test_codex_malformed_output(self):
        r = self.codex([{"emit": THREAD}, {"raw": "[1, 2]\n"}, {"emit": TURN}, CODEX_OK[2]])
        self.assertEqual((r["error"], r["malformed_lines"]), ("malformed_output", 1))
        # exit 0 without a completed turn, a final message, or a session id
        self.assertEqual(self.codex([{"emit": THREAD}, CODEX_OK[2]])["error"], "malformed_output")
        self.assertEqual(
            self.codex([{"emit": THREAD}, {"emit": TURN}])["error"], "malformed_output"
        )
        self.assertEqual(self.codex([{"emit": TURN}, CODEX_OK[2]])["error"], "malformed_output")

    def test_auth(self):
        failed = {**RESULT, "is_error": True, "subtype": "error", "api_error_status": 401}
        r = self.claude([{"emit": INIT}, {"emit": failed}, {"exit": 1}])
        self.assertEqual(r["error"], "auth")
        r = self.claude([{"stderr": "Invalid API key · Please run /login\n"}, {"exit": 1}])
        self.assertEqual(r["error"], "auth")
        r = self.codex([{"stderr": "Not logged in. Run codex login\n"}, {"exit": 1}])
        self.assertEqual(r["error"], "auth")

    def test_codex_auth_failure_reported_in_its_events(self):
        # the shape of live smoke s2 (2026-12-20, the key under the wrong
        # name): the 401 is in the events, not on stderr
        status = "last status: 401 Unauthorized"
        retry = {"type": "error", "message": f"stream error: exceeded retry limit, {status}; "
                 "retrying 1/5 in 218ms…"}  # fmt: skip
        failed = {"type": "turn.failed", "error": {"message": f"exceeded retry limit, {status}"}}
        empty = "Warning: no last agent message; wrote empty content to final-message.txt\n"
        start = [{"emit": THREAD}, {"emit": {"type": "turn.started"}}]
        end = [{"stderr": empty}, {"last_message": ""}, {"exit": 1}]
        for events in ([retry, failed], [failed], [retry]):
            r = self.codex([*start, *[{"emit": e} for e in events], *end])
            self.assertEqual(r["error"], "auth")
        other = {
            "type": "turn.failed",
            "error": {"message": "exceeded retry limit, last status: 500"},
        }
        r = self.codex([*start, {"emit": other}, *end])
        self.assertEqual(r["error"], "nonzero_exit")

    def test_codex_credit_failure_is_quota_not_a_failure_of_the_call(self):
        # attempt 1 of the pilot (2026-12-20): the account ran dry. One call
        # retried inside codex and still completed its turn (exit 0, was
        # error_result); another failed and exited 1 (was nonzero_exit)
        said = ("stream disconnected before completion: You have no credits remaining. Add "
                "credits to continue using the API at https://platform.openai.com/settings/"
                "organization/billing/.")  # fmt: skip
        error = {"type": "error", "message": said}
        failed = {"type": "turn.failed", "error": {"message": said}}
        start = [{"emit": THREAD}, {"emit": {"type": "turn.started"}}]
        done = [{"emit": {"type": "item.completed"}}, {"emit": TURN}, {"last_message": "x"}]
        for steps in (
            [*start, {"emit": error}, *done],
            [*start, {"emit": error}, {"emit": failed}, {"exit": 1}],
            [*start, {"emit": failed}, {"exit": 1}],
            [{"stderr": "Error: insufficient_quota\n"}, {"exit": 1}],
            [{"stderr": "You exceeded your current quota, please check your plan\n"}, {"exit": 1}],
        ):
            r = self.codex(steps)
            self.assertEqual(r["error"], "quota")
            self.assertNotIn(r["error"], proc.INTEGRITY)

    def test_codex_spend_limit_is_quota(self):
        # revision 12: run 20 of the ten-task expansion (2026-12-30), the API
        # key at its configured spend limit, in error events codex retried
        # past and then completed its turn (was error_result)
        said = ("stream error: stream disconnected before completion: Your API key has reached "
                "its configured spend limit. Update your limit at https://platform.openai.com/"
                "goto/api-keys/.; retrying 1/5 in 195ms")  # fmt: skip
        error = {"type": "error", "message": said}
        start = [{"emit": THREAD}, {"emit": {"type": "turn.started"}}]
        done = [{"emit": {"type": "item.completed"}}, {"emit": TURN}, {"last_message": "x"}]
        for steps in (
            [*start, *[{"emit": error}] * 4, *done],
            [
                *start,
                {"emit": error},
                {"emit": {"type": "turn.failed", "error": error}},
                {"exit": 1},
            ],
        ):
            r = self.codex(steps)
            self.assertEqual(r["error"], "quota")
            self.assertNotIn(r["error"], proc.INTEGRITY)

    def test_error_result(self):
        failed = {**RESULT, "is_error": True, "subtype": "error_during_execution"}
        r = self.claude([{"emit": INIT}, {"emit": failed}])
        self.assertEqual(r["error"], "error_result")
        self.assertEqual(r["output"]["result_subtype"], "error_during_execution")
        r = self.codex([{"emit": THREAD}, {"emit": {"type": "turn.failed"}}, CODEX_OK[2]])
        self.assertEqual(r["error"], "error_result")

    def test_claude_model_mismatch(self):
        other = {**INIT, "model": "model-other"}
        r = self.claude([{"emit": other}, {"emit": RESULT}])
        self.assertEqual(r["error"], "model_mismatch")
        self.assertEqual(r["reported_model"], {"value": "model-other", "class": "measured"})
        self.assertEqual(r["requested_model"], MODEL)
        # it outranks every other class: a run on the wrong model is never just a timeout
        r = self.claude([{"emit": other}, {"sleep": 600}], timeout=1)
        self.assertEqual(r["error"], "model_mismatch")

    LIMITED = "API Error: 400 You have reached your specified workspace API usage limits. Later."

    def synthetic(self, text=LIMITED, content=None):
        """The CLI's stand-in for a reply it never got (revision 13)."""
        blocks = [{"type": "text", "text": text}] if content is None else content
        return {"type": "assistant", "message": {"id": "s-1", "model": "<synthetic>",
                                                 "content": blocks}}  # fmt: skip

    def test_claude_usage_limit_is_a_limit_outside_the_run_not_a_mismatch(self):
        # revision 13: four arm C runs of the ten-task expansion (2026-12-30)
        failed = {**RESULT, "is_error": True, "result": self.LIMITED}
        for steps in (
            [{"emit": INIT}, {"emit": self.synthetic()}, {"emit": failed}, {"exit": 1}],
            [{"emit": INIT}, {"emit": ASSISTANT}, {"emit": self.synthetic()}, {"emit": failed}],
            [{"emit": INIT}, {"emit": self.synthetic(content=[self.LIMITED])}, {"emit": failed}],
            [{"emit": INIT}, {"emit": self.synthetic(content=self.LIMITED)}, {"emit": failed}],
        ):
            r = self.claude(steps)
            self.assertEqual(r["error"], "usage_limit")
            self.assertNotIn(r["error"], proc.INTEGRITY)
        self.assertTrue(cli_claude.usage_limited([INIT, self.synthetic()], MODEL))

    def test_claude_usage_limit_beside_a_real_other_model_is_a_mismatch(self):
        other = {**ASSISTANT, "message": {**ASSISTANT["message"], "model": "model-other"}}
        usage = {**RESULT, "modelUsage": {MODEL: {}, "model-other": {}}}
        for steps in (
            [{"emit": INIT}, {"emit": other}, {"emit": self.synthetic()}, {"emit": RESULT}],
            [{"emit": {**INIT, "model": "model-other"}}, {"emit": self.synthetic()},
             {"emit": RESULT}],
            [{"emit": INIT}, {"emit": self.synthetic()}, {"emit": usage}],
            # a synthetic message that is not the usage limit
            [{"emit": INIT}, {"emit": self.synthetic("API Error: 500 overloaded")},
             {"emit": RESULT}],
            [{"emit": INIT}, {"emit": self.synthetic(content=[{"text": 5}, 7, None])},
             {"emit": RESULT}],
            # Codex on #542: every synthetic message must be the limit, and
            # there must be one
            [{"emit": INIT}, {"emit": {**RESULT, "modelUsage": {MODEL: {}, "<synthetic>": {}}}}],
            [{"emit": INIT}, {"emit": self.synthetic("API Error: 500 overloaded")},
             {"emit": self.synthetic()}, {"emit": RESULT}],
            [{"emit": INIT}, {"emit": self.synthetic()},
             {"emit": self.synthetic("API Error: 500 overloaded")}, {"emit": RESULT}],
        ):  # fmt: skip
            r = self.claude(steps)
            self.assertEqual(r["error"], "model_mismatch")
        # and it does not hide a session that is not the one asked for
        mixed = {**INIT, "session_id": "sid-other"}
        r = self.claude([{"emit": mixed}, {"emit": self.synthetic()}, {"emit": RESULT}],
                        resume="sid-1")  # fmt: skip
        self.assertEqual(r["error"], "session_mismatch")

    def test_claude_model_mismatch_in_an_assistant_message(self):
        other = {**ASSISTANT, "message": {**ASSISTANT["message"], "model": "model-other"}}
        r = self.claude([{"emit": INIT}, {"emit": ASSISTANT}, {"emit": other}, {"emit": RESULT}])
        self.assertEqual(r["error"], "model_mismatch")
        self.assertEqual(r["models_seen"], ["model-other", MODEL])
        r = self.claude([{"emit": INIT}, {"emit": ASSISTANT}, {"emit": RESULT}])
        self.assertIsNone(r["error"])

    def test_claude_model_mismatch_in_a_later_init_event(self):
        other = {**INIT, "model": "model-other"}
        r = self.claude([{"emit": INIT}, {"emit": other}, {"emit": RESULT}])
        self.assertEqual(r["error"], "model_mismatch")
        self.assertEqual(r["models_seen"], ["model-other", MODEL])

    def test_claude_model_mismatch_in_the_result_s_model_usage(self):
        result = {**RESULT, "modelUsage": {MODEL: {}, "model-other": {}}}
        r = self.claude([{"emit": INIT}, {"emit": result}])
        self.assertEqual(r["error"], "model_mismatch")
        self.assertEqual(r["models_seen"], ["model-other", MODEL])
        result = {**RESULT, "modelUsage": {MODEL: {}}}
        self.assertIsNone(self.claude([{"emit": INIT}, {"emit": result}])["error"])

    def test_codex_model_mismatch(self):
        other = {"type": "session.configured", "model": "model-other"}
        r = self.codex([{"emit": THREAD}, {"emit": other}, {"emit": TURN}, CODEX_OK[2]])
        self.assertEqual(r["error"], "model_mismatch")

    def test_codex_model_mismatch_in_a_later_event(self):
        same = {"type": "session.configured", "model": MODEL}
        other = {"type": "turn.started", "model": "model-other"}
        r = self.codex([{"emit": same}, {"emit": THREAD}, {"emit": other}, *CODEX_OK[1:]])
        self.assertEqual(r["error"], "model_mismatch")
        self.assertEqual(r["models_seen"], [MODEL, "model-other"])
        self.assertEqual(r["reported_model"], {"value": MODEL, "class": "measured"})

    def test_codex_model_not_reported_is_unavailable_never_assumed(self):
        r = self.codex(CODEX_OK)
        self.assertEqual(r["reported_model"], {"value": None, "class": "unavailable"})
        same = {"type": "session.configured", "model": MODEL}
        r = self.codex([{"emit": same}, *CODEX_OK])
        self.assertEqual(r["reported_model"], {"value": MODEL, "class": "measured"})
        self.assertIsNone(r["error"])


class TestTelemetry(Case):
    def test_claude_usage_and_timing_are_labelled(self):
        r = self.claude([{"emit": INIT}, {"emit": ASSISTANT}, {"emit": RESULT}])
        u, t = r["usage"], r["timing"]
        self.assertEqual(u["input_tokens"], {"value": 11, "class": "measured"})
        self.assertEqual(u["output_tokens"], {"value": 22, "class": "measured"})
        self.assertEqual(u["cache_read_input_tokens"], {"value": 33, "class": "measured"})
        self.assertEqual(u["thinking_tokens"], {"value": 5, "class": "measured"})
        self.assertEqual(u["num_turns"], {"value": 2, "class": "measured"})
        self.assertEqual(u["cost_usd_estimate"], {"value": 0.25, "class": "derived"})
        self.assertEqual(t["duration_ms"], {"value": 900, "class": "measured"})
        self.assertEqual(t["duration_api_ms"], {"value": 700, "class": "measured"})
        self.assertEqual(t["wall_seconds"]["class"], "measured")
        self.assertEqual(r["models_seen"], [MODEL])

    def test_a_field_the_cli_did_not_report_is_unavailable_not_zero(self):
        r = self.claude([{"emit": INIT}, {"emit": RESULT}])
        self.assertEqual(
            r["usage"]["cache_creation_input_tokens"], {"value": None, "class": "unavailable"}
        )
        bare = {k: v for k, v in RESULT.items() if k not in ("usage", "total_cost_usd")}
        r = self.claude([{"emit": INIT}, {"emit": bare}])
        for k in ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd_estimate"):
            self.assertEqual(r["usage"][k], {"value": None, "class": "unavailable"}, k)
        r = self.codex(CODEX_OK)
        self.assertEqual(r["usage"]["input_tokens"], {"value": 11, "class": "measured"})
        for k in ("cached_input_tokens", "reasoning_output_tokens", "cost_usd_estimate"):
            self.assertEqual(r["usage"][k], {"value": None, "class": "unavailable"}, k)

    def test_claude_usage_of_a_call_cut_short_is_partial(self):
        again = {
            **ASSISTANT,
            "message": {**ASSISTANT["message"], "usage": {"input_tokens": 3, "output_tokens": 9}},
        }
        other = {**ASSISTANT, "message": {**ASSISTANT["message"], "id": "msg-2"}}
        steps = [{"emit": INIT}, {"emit": ASSISTANT}, {"emit": again}, {"emit": other}]
        r = self.claude([*steps, {"sleep": 600}], timeout=1)
        # the last usage of each message, summed: 3 + 3 in, 9 + 4 out
        self.assertEqual(r["usage"]["input_tokens"], {"value": 6, "class": "partial"})
        self.assertEqual(r["usage"]["output_tokens"], {"value": 13, "class": "partial"})
        self.assertEqual(r["usage"]["cost_usd_estimate"], {"value": None, "class": "unavailable"})
        self.assertEqual(r["timing"]["duration_ms"], {"value": None, "class": "unavailable"})

    def test_codex_usage_of_a_call_cut_short_is_partial(self):
        r = self.codex([{"emit": THREAD}, {"emit": TURN}, {"sleep": 600}], timeout=1)
        self.assertEqual(r["usage"]["input_tokens"], {"value": 11, "class": "partial"})
        r = self.codex([{"emit": THREAD}, {"sleep": 600}], timeout=1)
        self.assertEqual(r["usage"]["input_tokens"], {"value": None, "class": "unavailable"})


class TestCredentialIsolation(Case):
    SECRETS = {
        "OPENAI_API_KEY": "sk-test-not-a-key",
        "ANTHROPIC_API_KEY": "sk-ant-test-not-a-key",
        "CLAUDE_CODE_OAUTH_TOKEN": "test-not-a-token",
        "AWS_SECRET_ACCESS_KEY": "test-not-a-secret",
        "UNRELATED_SETTING": "test-not-a-setting",
    }
    # set by the OS or the interpreter in any child, whatever it is given
    AMBIENT = {"__CF_USER_TEXT_ENCODING", "LC_CTYPE"}

    def names(self, run, steps, **kw):
        with mock.patch.dict(os.environ, self.SECRETS):
            r = run([{"env": True}, *steps], **kw)
        raw = Path(r["raw_events"]).read_text()
        for value in self.SECRETS.values():
            self.assertNotIn(value, raw + json.dumps(r))
        return set(json.loads(raw.splitlines()[0])["names"]) - self.AMBIENT

    def test_the_child_inherits_nothing_but_the_allow_list(self):
        allowed = {*proc.BASE_ENV, "FAKE_CLI_SCRIPT"}
        self.assertLessEqual(self.names(self.claude, [{"emit": INIT}, {"emit": RESULT}]), allowed)
        self.assertLessEqual(self.names(self.codex, CODEX_OK), allowed)

    def test_only_the_named_credential_variable_is_passed(self):
        steps = [{"emit": INIT}, {"emit": RESULT}]
        names = self.names(self.claude, steps, env_allow=["ANTHROPIC_API_KEY"])
        self.assertIn("ANTHROPIC_API_KEY", names)
        self.assertFalse(names & (set(self.SECRETS) - {"ANTHROPIC_API_KEY"}))
        names = self.names(self.codex, CODEX_OK, env_allow=["OPENAI_API_KEY"])
        self.assertIn("OPENAI_API_KEY", names)
        self.assertFalse(names & (set(self.SECRETS) - {"OPENAI_API_KEY"}))


class TestCodexCopyOut(Case):
    """A codex call whose final message cannot be copied out of its place
    (the container gone, say) ran all the same: it is recorded, and counted."""

    def place(self, error):
        class Unfetchable(sandbox.Local):
            def get(self, path, dest, kind="-d"):
                Path(dest).write_text("half a message")  # what a failed copy may leave
                raise error

        place = Unfetchable(self.tmp / f"place-{self.n}", [], "work")
        place.start()
        return place

    def test_a_call_whose_message_cannot_be_copied_out_is_recorded_with_its_usage(self):
        for error in (subprocess.CalledProcessError(1, ["docker", "cp"]), OSError("gone")):
            record = self.codex(CODEX_OK, place=self.place(error))
            self.assertEqual(record["error"], "output_unretrieved")
            self.assertNotIn(record["error"], proc.INTEGRITY)
            self.assertIsNone(record["output"]["text"])
            self.assertEqual(record["exit_code"], 0)
            self.assertEqual(
                (record["usage"]["input_tokens"], record["usage"]["output_tokens"]),
                ({"value": 11, "class": "measured"}, {"value": 22, "class": "measured"}),
            )
            self.assertTrue(Path(record["raw_events"]).is_file())

    def test_an_integrity_violation_still_comes_first(self):
        other = {**THREAD, "model": "another-model"}
        steps = [{"emit": other}, {"emit": TURN}, {"last_message": "the answer"}]
        error = subprocess.CalledProcessError(1, ["docker", "cp"])
        self.assertEqual(self.codex(steps, place=self.place(error))["error"], "model_mismatch")


class TestCodexRollout(Case):
    """No codex event carries a model: the model is read from the session's
    rollout file, copied out of the evaluator's place after each call."""

    def run_in_place(self, steps, **kw):
        place = sandbox.Local(self.tmp / f"place-{self.n + 1}", [], "work")
        place.start()
        return self.codex(steps, place=place, **kw), place

    def test_a_model_that_matches_is_measured_and_the_file_kept_beside_the_raw_events(self):
        r, _ = self.run_in_place([rollout("thread-1", MODEL), *CODEX_OK])
        self.assertIsNone(r["error"])
        self.assertEqual(r["reported_model"], {"value": MODEL, "class": "measured"})
        kept = Path(r["raw_events"]).with_suffix(".rollout")
        self.assertEqual(r["rollout"], str(kept))
        self.assertIn('"turn_context"', kept.read_text())

    def test_a_model_that_differs_is_a_model_mismatch(self):
        r, _ = self.run_in_place([rollout("thread-1", MODEL, "model-other"), *CODEX_OK])
        self.assertEqual(r["error"], "model_mismatch")
        self.assertIn(r["error"], proc.INTEGRITY)
        self.assertEqual(r["models_seen"], [MODEL, "model-other"])

    def test_no_model_in_the_file_is_unavailable_not_an_error(self):
        r, _ = self.run_in_place([rollout("thread-1", None), *CODEX_OK])
        self.assertIsNone(r["error"])
        self.assertEqual(r["reported_model"], {"value": None, "class": "unavailable"})
        self.assertIsNotNone(r["rollout"])

    def test_no_file_is_unavailable_not_an_error(self):
        r, _ = self.run_in_place(CODEX_OK)
        self.assertIsNone(r["error"])
        self.assertEqual(r["reported_model"], {"value": None, "class": "unavailable"})
        self.assertIsNone(r["rollout"])
        self.assertFalse(Path(r["raw_events"]).with_suffix(".rollout").exists())

    def test_only_this_session_s_file_is_read(self):
        steps = [rollout("thread-0", "model-other"), rollout("thread-1", MODEL), *CODEX_OK]
        r, _ = self.run_in_place(steps)
        self.assertIsNone(r["error"])
        self.assertNotIn("thread-0", Path(r["rollout"]).read_text())

    def test_two_files_for_one_session_are_neither_read(self):
        second = rollout("thread-1", "model-other")
        second["write"]["path"] = second["write"]["path"].replace("T03-33-14", "T04-00-00")
        r, _ = self.run_in_place([rollout("thread-1", MODEL), second, *CODEX_OK])
        self.assertIsNone(r["error"])
        self.assertEqual((r["rollout"], r["models_seen"]), (None, []))

    def test_a_resumed_call_reads_the_resumed_session_s_file(self):
        r, _ = self.run_in_place([rollout("thread-1", "model-other"), *CODEX_OK[1:]],
                                 resume="thread-1")  # fmt: skip
        self.assertEqual(r["error"], "model_mismatch")


if __name__ == "__main__":
    unittest.main(verbosity=2)
