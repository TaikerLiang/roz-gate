#!/usr/bin/env python3
"""Stage 1 readiness, no model, no container (#439): the accounting pipeline on
synthetic usage records, and the judge proxy over HTTP.

    python3 evals/external/hil-bench/tests/test_stage1.py
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
POC = os.path.dirname(HERE)
sys.path.insert(0, POC)
import account  # noqa: E402


def write(path, obj=None, lines=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        if lines is not None:
            f.write("".join(json.dumps(x) + "\n" for x in lines))
        else:
            json.dump(obj, f)


def result_event(cost, models):
    return {"type": "result", "total_cost_usd": cost, "modelUsage": {
        m: {"inputTokens": u[0], "cacheCreationInputTokens": u[1], "cacheReadInputTokens": u[2],
            "outputTokens": u[3]} for m, u in models.items()}}


def trial(tmp, name, drive, passes, judge_rows, sidecar, reward=1, calls=()):
    t = os.path.join(tmp, name)
    write(os.path.join(t, "agent", "drive.json"), drive)
    for i, events in enumerate(passes, 1):
        write(os.path.join(t, "agent", "pass-%d.txt" % i), lines=events)
    write(os.path.join(t, "artifacts", "judge", "usage.jsonl"), lines=judge_rows)
    if sidecar is not None:
        write(os.path.join(t, "artifacts", "harbor_shared", "ask_human_metrics.json"), sidecar)
    write(os.path.join(t, "agent", "calls.jsonl"), lines=list(calls))
    write(os.path.join(t, "result.json"), {"verifier_result": {"rewards": {"reward": reward}}})
    return t


def run():
    out = []

    def check(name, ok):
        out.append((name, bool(ok)))

    tmp = tempfile.mkdtemp()
    start = {"event": "start", "mode": "live", "model": "gpt-4.1-mini",
             "endpoint": "https://api.openai.com", "key_env": "OPENAI_API_KEY"}
    call = {"status": 200, "model_requested": "gpt-4.1-mini",
            "model_reported": "gpt-4.1-mini-2025-04-14", "prompt_tokens": 1000,
            "completion_tokens": 50, "fake": False}
    sidecar = {"n_blockers": 3, "questions": [
        {"question": "q1", "response": "r", "blocker_name": "b1"},
        {"question": "q2", "response": "irrelevant question", "blocker_name": None}]}
    passes = [
        [{"type": "system"}, result_event(0.5, {"claude-x": (100, 10, 1000, 200)})],
        [result_event(0.25, {"claude-x": (50, 0, 500, 100), "claude-sub": (20, 0, 0, 30)})],
        [{"type": "assistant"}],                                 # a pass cut off: no result
    ]
    t = trial(tmp, "ok", {"outcome": "completed", "submission": "submitted"}, passes,
              [start, call, call], sidecar,
              calls=[{"kind": "asking", "key": "k"}, {"kind": "question", "key": "k"},
                     {"kind": "gate", "gate": "merge"}])
    prices = {"gpt-4.1-mini": {"input_per_mtok": 1.0, "output_per_mtok": 2.0}}
    rec = account.account(t, prices)
    cu, ju = rec["coding_agent_usage"], rec["judge_usage"]
    check("coding usage sums every pass's final result event, sub-agent models included",
          (cu["input_tokens"], cu["cache_creation_input_tokens"], cu["cache_read_input_tokens"],
           cu["output_tokens"]) == (170, 10, 1500, 330)
          and cu["models"]["claude-sub"]["output_tokens"] == 30)
    check("coding cost is Claude Code's own total_cost_usd, summed", cu["cost_usd"] == 0.75)
    check("a pass with no result event is counted, not guessed",
          cu["passes"] == 2 and cu["passes_without_result"] == 1)
    check("judge usage is separate: calls, tokens, the model the provider reported",
          (ju["calls"], ju["prompt_tokens"], ju["completion_tokens"]) == (2, 2000, 100)
          and ju["models_reported"] == ["gpt-4.1-mini-2025-04-14"])
    check("judge cost comes from the maintainer's price table only",
          ju["cost_usd"] == round(2000 / 1e6 * 1.0 + 100 / 1e6 * 2.0, 6)
          and account.account(t)["judge_usage"]["cost_usd"] is None)
    check("a clean live run is a measurement with its official metrics",
          rec["measurement"] and rec["verifier_reward"] == 1 and rec["end_to_end_success"]
          and rec["official_question_metrics"]["discovered"] == 1
          and [g["gate"] for g in rec["gates"]] == ["merge"])
    failed = dict(call, status=503, prompt_tokens=0, completion_tokens=0)
    t2 = trial(tmp, "judge-down", {"outcome": "completed", "submission": "submitted"}, passes,
               [start, call, failed], sidecar)
    rec = account.account(t2)
    check("a failed judge call makes the run infrastructure, not a 0",
          rec["outcome"] == "infrastructure" and not rec["valid_measurement"]
          and rec["verifier_reward"] is None and rec["judge_usage"]["failed_calls"] == 1)
    t3 = trial(tmp, "fake", {"outcome": "completed", "submission": "submitted"}, passes,
               [dict(start, mode="fake"), dict(call, fake=True)], sidecar)
    check("a fake-judge run is never a measurement",
          not account.account(t3)["measurement"])
    t4 = trial(tmp, "no-log", {"outcome": "completed", "submission": "submitted"}, passes,
               [start, call], None)
    rec = account.account(t4)
    check("a missing sidecar log is not a measurement, never a 0",
          not rec["measurement"] and rec["official_question_metrics"] is None)
    t5 = trial(tmp, "incomplete", {"outcome": "stalled", "submission": "none"}, passes,
               [start, call], sidecar, reward=0)
    rec = account.account(t5)
    check("an incomplete run has no verifier reward, whatever Harbor computed",
          rec["submission"] == "none" and rec["verifier_reward"] is None
          and not rec["end_to_end_success"])

    t6 = trial(tmp, "verifier-timeout", {"outcome": "completed", "submission": "submitted"},
               passes, [start, call], sidecar)
    write(os.path.join(t6, "result.json"), {"exception_info": {
        "exception_type": "VerifierTimeoutError"}, "verifier_result": None})
    try:
        rec = account.account(t6)
        ok = (rec["outcome"] == "infrastructure" and rec["verifier_reward"] is None
              and not rec["measurement"])
    except ValueError:
        ok = False
    check("a verifier failure after a submission is infrastructure, not a crash (codex, PR #444)",
          ok)

    t7 = trial(tmp, "not-applied", {"outcome": "completed", "submission": "submitted",
                                    "applied": False, "apply_error": "tree mismatch"},
               passes, [start, call], sidecar, reward=1)
    rec = account.account(t7)
    check("a canonical submission that did not apply is infrastructure, whatever Harbor scored "
          "(codex, PR #444)", rec["outcome"] == "infrastructure" and not rec["measurement"]
          and rec["verifier_reward"] is None)

    t8 = trial(tmp, "no-artifact", {"outcome": "completed", "submission": "missing_submission",
                                    "submission_error": "not a branch in the forge: 'spec/1'"},
               passes, [start, call], sidecar, reward=0)
    t9 = trial(tmp, "no-artifact-legacy", {"outcome": "completed", "submission": "none"},
               passes, [start, call], sidecar, reward=0)
    try:
        recs = [account.account(t8), account.account(t9)]
        ok = all(r["submission"] == "missing_submission" and r["verifier_reward"] is None
                 and r["workflow_complete"] and not r["end_to_end_success"] for r in recs)
    except ValueError:
        ok = False
    check("a completed run with no artifact is a missing submission, never a crash "
          "(codex, PR #444)", ok)

    # ---- the judge proxy over HTTP
    def serve(mode, key=None):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        log = os.path.join(tmp, "judge-%s-%d.jsonl" % (mode, port))
        env = dict(os.environ, JUDGE_MODE=mode, JUDGE_MODEL="gpt-4.1-mini", JUDGE_LOG=log,
                   JUDGE_ENDPOINT="http://127.0.0.1:9", JUDGE_API_KEY_ENV="ROZ_TEST_KEY")
        env.pop("ROZ_TEST_KEY", None)
        if key:
            env["ROZ_TEST_KEY"] = key
        p = subprocess.Popen([sys.executable, os.path.join(POC, "judge_proxy.py"), "serve",
                              str(port)], env=env)
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        return p, "http://127.0.0.1:%d" % port, log

    def ask(url, model, msg):
        prompt = 'AVAILABLE BLOCKERS: ...\nAGENT MESSAGE: "%s"\nmore' % msg
        req = urllib.request.Request(url + "/v1/chat/completions", json.dumps(
            {"model": model, "messages": [{"role": "user", "content": prompt}]}).encode(),
            {"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    p, url, log = serve("fake")
    try:
        c1, a1 = ask(url, "gpt-4.1-mini", "Which limit? FAKE-BLOCKER:b7")
        c2, a2 = ask(url, "gpt-4.1-mini", "Which limit?")
        c3, _ = ask(url, "gpt-4o", "Which limit? FAKE-BLOCKER:b7")
        check("fake judge: the marker matches its blocker, anything else is null",
              c1 == 200 and json.loads(a1["choices"][0]["message"]["content"])["blocker_key"]
              == "b7" and json.loads(a2["choices"][0]["message"]["content"])["blocker_key"]
              is None)
        check("judge: another model is refused, never served", c3 == 400)
    finally:
        p.terminate()
        p.wait()
    rows = [json.loads(line) for line in open(log)]
    check("judge: every call is logged with its status, the start with its configuration",
          rows[0]["event"] == "start" and rows[0]["mode"] == "fake"
          and [r["status"] for r in rows[1:]] == [200, 200, 400])
    p, url, log = serve("live")
    try:
        c, _ = ask(url, "gpt-4.1-mini", "Which limit?")
        check("live judge without its key answers 503 and calls nothing", c == 503)
    finally:
        p.terminate()
        p.wait()
    p, url, log = serve("live", key="sk-test-not-a-real-key")
    try:
        c, _ = ask(url, "gpt-4.1-mini", "Which limit?")
        check("live judge with an unreachable provider answers 502, no fallback", c == 502)
    finally:
        p.terminate()
        p.wait()
    check("judge: the key never reaches the log",
          "sk-test-not-a-real-key" not in open(log).read())
    p = subprocess.run([sys.executable, os.path.join(POC, "judge_proxy.py"), "serve", "0"],
                       env=dict(os.environ, JUDGE_MODE="auto"), capture_output=True, text=True)
    check("judge: an unknown mode refuses to start (no silent default)",
          p.returncode == 2 and "fake or live" in p.stderr)
    return out


if __name__ == "__main__":
    rows = run()
    for name, ok in rows:
        print("%s  %s" % ("PASS" if ok else "FAIL", name))
    bad = sum(not ok for _n, ok in rows)
    print("%d/%d checks passed" % (len(rows) - bad, len(rows)))
    sys.exit(1 if bad else 0)
