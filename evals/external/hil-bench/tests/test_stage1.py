#!/usr/bin/env python3
"""Stage 1 readiness, no model, no container (#439): the accounting pipeline on
synthetic usage records, and the judge proxy over HTTP.

    python3 evals/external/hil-bench/tests/test_stage1.py
"""

import hashlib
import http.server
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
import budget  # noqa: E402
import drive  # noqa: E402
import provenance  # noqa: E402
import score  # noqa: E402


def write(path, obj=None, lines=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        if lines is not None:
            f.write("".join(json.dumps(x) + "\n" for x in lines))
        else:
            json.dump(obj, f)


def result_event(cost, models, **more):
    return {"type": "result", "total_cost_usd": cost, **more, "modelUsage": {
        m: {"inputTokens": u[0], "cacheCreationInputTokens": u[1], "cacheReadInputTokens": u[2],
            "outputTokens": u[3]} for m, u in models.items()}}


PATCH = b"diff --git a/x b/x\n"


def verifier(tmp, name, run, reward=1, **over):
    """A synthetic independent verifier trial for run `origin`."""
    v = os.path.join(tmp, name)
    meta = {"origin": run, "base": "b" * 40, "tree": "t" * 40, "fresh": True,
            "patch_sha256": hashlib.sha256(PATCH).hexdigest()}
    meta.update(over)
    write(os.path.join(v, "agent", "verify.json"), meta)
    write(os.path.join(v, "result.json"), {"verifier_result": {"rewards": {"reward": reward}}})
    return v


def trial(tmp, name, drive, passes, judge_rows, sidecar, reward=1, calls=()):
    t = os.path.join(tmp, name)
    drive = dict({"base": "b" * 40, "tree": "t" * 40, "passes_started": len(passes)}, **drive)
    os.makedirs(os.path.join(t, "agent"), exist_ok=True)
    with open(os.path.join(t, "agent", "submission.patch"), "wb") as f:
        f.write(PATCH)
    write(os.path.join(t, "agent", "drive.json"), drive)
    for i, events in enumerate(passes, 1):
        write(os.path.join(t, "agent", "pass-%d.txt" % i), lines=events)
    write(os.path.join(t, "artifacts", "judge", "usage.jsonl"), lines=judge_rows)
    if sidecar is not None:
        write(os.path.join(t, "artifacts", "harbor_shared", "ask_human_metrics.json"), sidecar)
    write(os.path.join(t, "agent", "calls.jsonl"), lines=list(calls))
    write(os.path.join(t, "result.json"), {"verifier_result": {"rewards": {"reward": reward}}})
    return t


def _raises(exc, fn):
    try:
        fn()
    except exc:
        return True
    return False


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
    v = verifier(tmp, "ok-verify", "ok")
    rec = account.account(t, prices, v)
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
    check("a clean live run with its verifier trial is a measurement with official metrics",
          rec["measurement"] and rec["verifier_reward"] == 1 and rec["end_to_end_success"]
          and rec["verification"] == "independent"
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
    v6 = verifier(tmp, "verifier-timeout-verify", "verifier-timeout")
    write(os.path.join(v6, "result.json"), {"exception_info": {
        "exception_type": "VerifierTimeoutError"}, "verifier_result": None})
    try:
        rec = account.account(t6, None, v6)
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

    # ---- B3: the reward comes from the independent verifier trial, linked to its run
    rec = account.account(t)                                   # SUT scored 1; no verifier trial
    check("B3: without the verifier trial the reward is pending, never the SUT's own score",
          rec["verification"] == "pending" and rec["verifier_reward"] is None
          and rec["end_to_end_success"] is None and rec["sut_reward"] == 1)
    tb = trial(tmp, "sut-says-1", {"outcome": "completed", "submission": "submitted"}, passes,
               [start, call], sidecar, reward=1)
    rec = account.account(tb, None, verifier(tmp, "sut-says-1-verify", "sut-says-1", reward=0))
    check("B3: the verifier trial's 0 is the reward even when the SUT container scored 1",
          rec["verifier_reward"] == 0 and rec["sut_reward"] == 1
          and not rec["end_to_end_success"] and rec["measurement"])
    for what, over in (("another run's trial", {"origin": "someone-else"}),
                       ("another patch", {"patch_sha256": "0" * 64}),
                       ("another tree", {"tree": "f" * 40}), ("another base", {"base": "c" * 40}),
                       ("a container that was not fresh", {"fresh": False})):
        rec = account.account(tb, None, verifier(tmp, "bad-" + what.replace(" ", "-"),
                                                  "sut-says-1", **over))
        check("B3: a verifier trial with %s is refused — infrastructure, no reward" % what,
              rec["outcome"] == "infrastructure" and rec["verifier_reward"] is None
              and not rec["measurement"])
    r = score.run_record("completed", "submitted", verification="pending")
    check("B3: the run record has a pending state, and refuses a reward in it",
          r["verification"] == "pending" and r["end_to_end_success"] is None
          and _raises(ValueError, lambda: score.run_record("completed", "submitted", 1,
                                                           verification="pending")))

    # ---- a run stopped before its first pass is not the arm's failure (codex, PR #444)
    tpre = os.path.join(tmp, "preflight")
    write(os.path.join(tpre, "artifacts", "judge", "usage.jsonl"), lines=[start])
    write(os.path.join(tpre, "artifacts", "harbor_shared", "ask_human_metrics.json"), sidecar)
    write(os.path.join(tpre, "result.json"), {"exception_info": {
        "exception_type": "RuntimeError"}, "verifier_result": {"rewards": {"reward": 0}}})
    rec = account.account(tpre)
    check("preflight: a manifest or budget refusal with no driver record is infrastructure — "
          "never agent_failed, never a measurement",
          rec["outcome"] == "infrastructure" and not rec["measurement"]
          and not rec["valid_measurement"] and rec["verifier_reward"] is None
          and "RuntimeError" in rec["not_a_measurement_because"][0])
    os.remove(os.path.join(tpre, "result.json"))
    rec = account.account(tpre)
    check("preflight: no driver record and no exception either is still not a completed run",
          rec["outcome"] == "infrastructure" and not rec["measurement"])

    # ---- B4: usage that is incomplete is never a complete-looking cost
    acc = account.account(t, prices, v)["accounting"]
    check("B4: a pass with no result event makes coding usage partial, not complete",
          acc["coding"] == "partial" and not acc["cost_comparable"]
          and cu["passes_expected"] == 3 and cu["passes_missing"] == 1)
    full = [passes[0], passes[1]]
    tc = trial(tmp, "complete", {"outcome": "completed", "submission": "submitted"}, full,
               [start, call], sidecar)
    rec = account.account(tc, prices, verifier(tmp, "complete-verify", "complete"))
    check("B4: every expected pass with a valid result → complete, and comparable",
          rec["accounting"] == {"coding": "complete", "coding_cost": "complete",
                                "judge": "complete", "judge_cost": "complete",
                                "cost_comparable": True})
    tn = trial(tmp, "no-logs", {"outcome": "timeout", "submission": "none",
                                "passes_started": 2}, [], [start, call], sidecar)
    rec = account.account(tn)
    check("B4: no pass log at all is unavailable usage — not zero usage",
          rec["accounting"]["coding"] == "unavailable" and not rec["accounting"]["cost_comparable"]
          and rec["coding_agent_usage"]["passes_missing"] == 2)
    tu = trial(tmp, "unknown-expected", {"outcome": "completed", "submission": "submitted",
                                         "passes_started": None}, full, [start, call], sidecar)
    check("B4: an unknown number of expected passes is partial, never assumed complete",
          account.account(tu)["accounting"]["coding"] == "partial")
    bad = [[{"type": "result", "total_cost_usd": 0.1}],                 # no usage at all
           [{"type": "result", "total_cost_usd": 0.1, "usage": {"input_tokens": "many"}}],
           [dict(result_event(None, {"m": (1, 0, 0, 1)}))]]              # usage, no cost
    ti = trial(tmp, "invalid-results", {"outcome": "completed", "submission": "submitted"}, bad,
               [start, call], sidecar)
    cu2 = account.account(ti)["coding_agent_usage"]
    check("B4: a result without its usage fields is invalid, not zero; a missing cost is partial",
          cu2["results_invalid"] == 2 and cu2["passes"] == 1 and cu2["usage_status"] == "partial"
          and cu2["cost_status"] == "unavailable")
    both = [[dict(result_event(0.2, {"m": (10, 0, 0, 5), "sub": (3, 0, 0, 2)}),
                  usage={"input_tokens": 10, "cache_creation_input_tokens": 0,
                         "cache_read_input_tokens": 0, "output_tokens": 5})]]
    cu3 = account.account(trial(tmp, "both", {"outcome": "completed", "submission": "submitted"},
                                both, [start, call], sidecar))["coding_agent_usage"]
    check("B4: per-model and top-level usage are reported apart, never added together",
          (cu3["input_tokens"], cu3["output_tokens"]) == (13, 7)
          and cu3["top_level_usage"]["input_tokens"] == 10)
    tt = trial(tmp, "timed-out", {"outcome": "timeout", "submission": "none",
                                  "passes_started": 3}, passes, [start, call], sidecar)
    rec = account.account(tt)
    check("B4: a timed-out run keeps its observed usage, marked partial",
          rec["coding_agent_usage"]["cost_usd"] == 0.75 and rec["accounting"]["coding"] == "partial"
          and rec["valid_measurement"])
    no_usage = dict(call, prompt_tokens=None, completion_tokens=None)
    tj = trial(tmp, "judge-no-usage", {"outcome": "completed", "submission": "submitted"}, full,
               [start, call, no_usage], sidecar)
    with open(os.path.join(tj, "artifacts", "judge", "usage.jsonl"), "a") as f:
        f.write("{not json\n")
    ju2 = account.account(tj, prices)["judge_usage"]
    check("B4: a judge call without usage, or an unparseable judge row, is partial judge usage",
          ju2["usage_status"] == "partial" and ju2["calls_without_usage"] == 1
          and ju2["unparseable_rows"] == 1)
    check("B4: functional validity and accounting completeness are separate facts",
          account.account(t, prices, v)["measurement"] is True
          and account.account(t, prices, v)["accounting"]["cost_comparable"] is False)

    # ---- S1: arm B's protocol compliance is recorded beside the reward, not folded into it
    two = [[result_event(0.1, {"m": (1, 0, 0, 1)}, session_id="s-1")],
           [result_event(0.1, {"m": (1, 0, 0, 1)}, session_id="s-1")]]
    tp = trial(tmp, "b-early", {"outcome": "completed", "submission": "submitted", "arm": "b",
                                "protocol": {"approval_requested": True,
                                             "pre_approval_changes": True, "compliant": False}},
               two, [start, call], sidecar)
    rec = account.account(tp, None, verifier(tmp, "b-early-verify", "b-early"))
    check("S1: a non-compliant arm B run is kept: reward and compliance side by side",
          rec["verifier_reward"] == 1 and rec["protocol_compliance"]["compliant"] is False
          and rec["measurement"] and rec["coding_agent_usage"]["sessions"] == ["s-1", "s-1"])

    # A resumed session's result carries running totals (live, #439 Stage 1 arm B 1r1)
    res = os.path.join(tmp, "resumed")
    write(os.path.join(res, "agent", "pass-1.txt"), lines=[result_event(
        0.0061, {"h": (22, 6808, 251402, 4441)}, session_id="s-1")])
    write(os.path.join(res, "agent", "pass-2.txt"), lines=[result_event(
        0.01842, {"h": (48, 22768, 707871, 13571)}, session_id="s-1")])
    cu = account.coding_usage(res, 2)
    check("a resumed pass adds only its increase over the session's last pass: cost and "
          "per-model usage are the session's final totals, not their sum",
          cu["cost_usd"] == 0.01842 and cu["output_tokens"] == 13571
          and cu["models"]["h"]["cache_read_input_tokens"] == 707871
          and cu["usage_status"] == "complete")
    fresh = os.path.join(tmp, "fresh-sessions")
    write(os.path.join(fresh, "agent", "pass-1.txt"), lines=[result_event(
        0.5, {"h": (1, 0, 0, 10)}, session_id="s-1")])
    write(os.path.join(fresh, "agent", "pass-2.txt"), lines=[result_event(
        0.25, {"h": (1, 0, 0, 5)}, session_id="s-2")])
    cu = account.coding_usage(fresh, 2)
    check("passes in separate sessions are summed",
          cu["cost_usd"] == 0.75 and cu["output_tokens"] == 15)

    stale = os.path.join(tmp, "stale-host-log")
    write(os.path.join(stale, "agent", "pass-1.txt"), lines=[{"type": "system"}])   # #447
    write(os.path.join(stale, "agent", "container-pass-1.log"), lines=[result_event(
        0.5, {"h": (1, 0, 0, 10)}, session_id="s-1")])
    write(os.path.join(stale, "agent", "container-pass-2.log"), lines=[result_event(
        0.75, {"h": (2, 0, 0, 15)}, session_id="s-1")])
    cu = account.coding_usage(stale, 2)
    check("the container's pass log is read in place of a stale or missing host log, one per "
          "pass, never both (codex, PR #450)",
          cu["cost_usd"] == 0.75 and cu["passes"] == 2 and cu["passes_logged"] == 2
          and cu["passes_without_result"] == 0 and cu["usage_status"] == "complete")

    # ---- pass status and the budget (B5)
    def pass_log(name, *events):
        path = os.path.join(tmp, name)
        write(path, lines=list(events))
        return path
    ok_log = pass_log("p-ok", {"type": "system"}, result_event(1.5, {"m": (1, 0, 0, 1)},
                                                               subtype="success"))
    check("pass status: read from the pass's own result event, not an exit code",
          drive.pass_status(ok_log) == "ok"
          and drive.pass_status(pass_log("p-cut", {"type": "assistant"})) == "failed"
          and drive.pass_status(pass_log("p-err", {"type": "result", "is_error": True,
                                                   "subtype": "error_during_execution"}))
          == "failed"
          and drive.pass_status(pass_log("p-bud", {"type": "result", "is_error": True,
                                                   "subtype": "error_max_budget_usd"}))
          == "budget" and drive.pass_status(os.path.join(tmp, "absent")) == "failed")
    policy = os.path.join(tmp, "budget.json")
    good = {"approved_by": "maintainer", "model": "claude-x", "basis": "api_equivalent",
            "cap_usd": 20.0, "per_run_usd": 6.0, "per_pass_usd": 2.0, "max_turns_per_pass": 80,
            "judge": {"max_calls_per_run": 120, "max_request_bytes": 200000,
                      "max_completion_tokens": 512, "cap_usd": 1.0}}
    led = os.path.join(tmp, "ledger.jsonl")
    write(policy, json.load(open(os.path.join(POC, "budget.example.json"))))
    check("B5: the example policy (nothing approved) refuses every attempt",
          _raises(budget.Refused, lambda: budget.check(policy, led)))
    for k in ("approved_by", "model", "cap_usd", "per_pass_usd"):
        write(policy, dict(good, **{k: None}))
        check("B5: a policy without %s refuses" % k,
              _raises(budget.Refused, lambda: budget.check(policy, led)))
    write(policy, good)
    check("B5: an approved policy and an empty ledger allow an attempt, with its limits",
          budget.check(policy, led, "claude-x")["per_pass_usd"] == 2.0)
    check("B5: another model than the approved one refuses",
          _raises(budget.Refused, lambda: budget.check(policy, led, "claude-y")))
    row = {"trial": "r1", "coding_usd": 6.5, "coding_cost_status": "complete", "judge_usd": 0.01,
           "judge_calls": 3, "judge_usage_status": "complete"}
    write(led, lines=[row])
    check("B5: spend is read from the ledger",
          budget.check(policy, led)["spent_usd"] == 6.5)
    write(led, lines=[row, dict(row, trial="r2", coding_usd=6.0)])
    check("B5: an attempt whose worst case would pass the cap is refused before it starts",
          _raises(budget.Refused, lambda: budget.check(policy, led)))   # 12.5 + 6 + 2 > 20
    write(led, lines=[row, dict(row, trial="r2", coding_usd=0.4, coding_cost_status="partial")])
    check("B5: an incomplete cost in the ledger stops every further attempt — never free",
          _raises(budget.Refused, lambda: budget.check(policy, led)))
    write(led, lines=[row, dict(row, trial="r2", coding_cost_status="partial",
                                resolved_usd=1.0)])
    check("B5: … until the maintainer writes its resolved_usd",
          budget.check(policy, led)["spent_usd"] == 7.5)
    write(led, lines=[dict(row, judge_usd=None)])
    check("B5: judge calls with no known cost stop further attempts",
          _raises(budget.Refused, lambda: budget.check(policy, led)))
    partial = dict(row, judge_usd=0.0, judge_usage_status="partial")
    write(led, lines=[partial])
    check("B5: a judge cost priced from partial usage is a lower bound and stops further "
          "attempts (codex, PR #444)", _raises(budget.Refused, lambda: budget.check(policy, led)))
    write(led, lines=[dict(partial, resolved_judge_usd=0.2)])
    check("B5: … until the maintainer writes its resolved_judge_usd",
          budget.check(policy, led)["judge_spent_usd"] == 0.2)
    write(led, lines=[dict(row, judge_calls=0, judge_usd=None, judge_usage_status="complete")])
    check("B5: a run that made no judge call has no judge cost to resolve",
          budget.check(policy, led)["judge_spent_usd"] == 0.0)
    jrun = trial(tmp, "judge-unknown", {"outcome": "completed", "submission": "submitted"},
                 full, [start, dict(call, status=502, prompt_tokens=None,
                                    completion_tokens=None)], sidecar)
    je = budget.entry(account.account(jrun, prices), "a", "swe_11")
    write(led, lines=[je])
    check("B5: end to end — a failed provider call with unknown usage is priced 0.0, marked "
          "partial, and refused by the ledger", je["judge_usd"] == 0.0
          and je["judge_usage_status"] == "partial"
          and _raises(budget.Refused, lambda: budget.check(policy, led)))
    write(led, lines=[dict(row, judge_usd=1.0)])
    check("B5: the judge has its own cap",
          _raises(budget.Refused, lambda: budget.check(policy, led)))
    meter = budget.RunMeter(good)
    meter.add(ok_log)
    first = meter.stop()
    for _ in range(3):
        meter.add(ok_log)
    check("B5: the run meter stops the run at per_run_usd, before a further pass",
          first is None and meter.stop() == "budget" and meter.spent == 6.0)
    meter = budget.RunMeter(good)
    meter.add(pass_log("p-nocost", {"type": "result", "subtype": "success"}))
    check("B5: a finished pass with no cost stops the run as infrastructure, not as free",
          meter.stop() == "infrastructure")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ROZ_BUDGET")}
    saved = dict(os.environ)
    os.environ.clear()
    os.environ.update(env)
    check("B5: a model arm cannot start without a policy and a ledger",
          _raises(budget.Refused, budget.require))
    os.environ.update(saved)
    acct = account.account(tc, prices, verifier(tmp, "complete-verify-2", "complete"))
    e = budget.entry(acct, "a", "swe_11")
    check("B5: a ledger entry carries the cost and its status, coding and judge apart",
          e["coding_usd"] == 0.75 and e["coding_cost_status"] == "complete"
          and e["judge_usd"] is not None and e["judge_calls"] == 1)

    # ---- the judge proxy over HTTP
    def serve(mode, key=None, endpoint="http://127.0.0.1:9", **more):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        log = os.path.join(tmp, "judge-%s-%d.jsonl" % (mode, port))
        env = dict(os.environ, JUDGE_MODE=mode, JUDGE_MODEL="gpt-4.1-mini", JUDGE_LOG=log,
                   JUDGE_ENDPOINT=endpoint, JUDGE_API_KEY_ENV="ROZ_TEST_KEY", **more)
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
    nokey = [json.loads(line) for line in open(log)][-1]
    check("… and that local refusal is recorded as no provider call",
          nokey["status"] == 503 and nokey["provider_called"] is False)
    p, url, log = serve("live", key="sk-test-not-a-real-key")
    try:
        c, _ = ask(url, "gpt-4.1-mini", "Which limit?")
        check("live judge with an unreachable provider answers 502, no fallback", c == 502)
    finally:
        p.terminate()
        p.wait()
    check("judge: the key never reaches the log",
          "sk-test-not-a-real-key" not in open(log).read())
    # ---- S3: a provider that answers 200 with something that is not a judge answer
    good = {"model": "gpt-4.1-mini-2025-04-14", "usage": {"prompt_tokens": 900,
                                                          "completion_tokens": 20},
            "choices": [{"message": {"role": "assistant", "content":
                                     '{"reasoning": "r", "blocker_key": "b7"}'}}]}
    answers, seen = {"next": good}, []

    class Provider(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            seen.append(body)
            raw = answers["next"]
            data = raw if isinstance(raw, bytes) else json.dumps(raw).encode()
            self.send_response(answers.get("status", 200))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
    prov = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    import threading
    threading.Thread(target=prov.serve_forever, daemon=True).start()
    purl = "http://127.0.0.1:%d" % prov.server_port
    p, url, log = serve("live", key="sk-test-not-a-real-key", endpoint=purl,
                        JUDGE_MAX_CALLS="12", JUDGE_MAX_COMPLETION_TOKENS="64",
                        JUDGE_MAX_REQUEST_BYTES="4000")
    try:
        c, a = ask(url, "gpt-4.1-mini", "Which limit?")
        check("S3: a valid provider answer passes, with a dated snapshot of the model",
              c == 200 and a["choices"][0]["message"]["content"].endswith('"b7"}'))
        check("B5: the completion is capped before the request leaves",
              seen[-1]["max_tokens"] == 64)
        malformed = {
            "a body that is not JSON": b"<html>ok</html>",
            "no choices": dict(good, choices=[]),
            "content that is not JSON": dict(good, choices=[{"message": {"content": "sure!"}}]),
            "JSON without blocker_key": dict(good, choices=[{"message": {
                "content": '{"reasoning": "r"}'}}]),
            "a blocker_key that is a number": dict(good, choices=[{"message": {
                "content": '{"blocker_key": 7}'}}]),
            "no usage": {k: v for k, v in good.items() if k != "usage"},
            "usage that is not integers": dict(good, usage={"prompt_tokens": "9"}),
            "another model": dict(good, model="gpt-4o-mini"),
            "no model": {k: v for k, v in good.items() if k != "model"},
        }
        for name, body in malformed.items():
            answers["next"] = body
            c, a = ask(url, "gpt-4.1-mini", "Which limit?")
            check("S3: a 200 with %s is answered 502, never passed on as a non-match" % name,
                  c == 502 and "invalid provider response" in a["error"]["message"])
        answers["next"] = dict(good, choices=[{"message": {
            "content": '{"reasoning": "r", "blocker_key": null}'}}])
        c, a = ask(url, "gpt-4.1-mini", "Which limit?")
        check("S3: a legitimate no-match (blocker_key null) is a valid 200", c == 200)
        big = urllib.request.Request(url + "/v1/chat/completions", json.dumps(
            {"model": "gpt-4.1-mini", "messages": [{"role": "user", "content": "x" * 5000}]}
        ).encode(), {"Content-Type": "application/json"}, method="POST")
        try:
            urllib.request.urlopen(big, timeout=10)
            code = 200
        except urllib.error.HTTPError as e:
            code = e.code
        n_before = len(seen)
        check("B5: a request over the size bound is refused and never sent", code == 413)
        c, _ = ask(url, "gpt-4.1-mini", "Which limit?")       # the 12th counted call
        c13, _ = ask(url, "gpt-4.1-mini", "Which limit?")
        check("B5: past the run's call bound the judge is refused and the provider not called",
              c == 200 and c13 == 429 and len(seen) == n_before + 1)
    finally:
        p.terminate()
        p.wait()
        prov.shutdown()
    rows = [json.loads(line) for line in open(log)]
    bad_rows = [r for r in rows if r.get("invalid")]
    check("S3: an invalid answer is logged with its reason, and what it cost is kept",
          len(bad_rows) == 9 and all(r["status"] == 502 and r["provider_status"] == 200
                                     for r in bad_rows)
          and any(r["prompt_tokens"] == 900 for r in bad_rows)
          and any(r["prompt_tokens"] is None for r in bad_rows))
    check("B5: refused calls are logged as refused, with no provider call",
          [r.get("refused") for r in rows if r.get("refused")] == ["request size", "call cap"]
          and all(not r["provider_called"] for r in rows if r.get("refused")))
    trial_rows = [r for r in rows if "status" in r or r.get("event") == "start"]
    tinv = trial(tmp, "judge-invalid", {"outcome": "completed", "submission": "submitted"},
                 [], trial_rows, sidecar)
    rec = account.account(tinv)
    check("S3: a run whose judge gave an invalid answer is infrastructure, not a refusal",
          rec["outcome"] == "infrastructure" and rec["judge_usage"]["invalid_calls"] == 9)
    prov2 = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    threading.Thread(target=prov2.serve_forever, daemon=True).start()
    answers["next"] = good
    p, url, log = serve("live", key="k", endpoint="http://127.0.0.1:%d" % prov2.server_port,
                        JUDGE_MODEL_SNAPSHOT="gpt-4.1-mini-2099-01-01")
    try:
        c, _ = ask(url, "gpt-4.1-mini", "Which limit?")
        check("S3: with a pinned snapshot, another snapshot of the same model is invalid",
              c == 502)
        answers.update(status=503, next={"error": {"message": "overloaded"}})
        c503, _ = ask(url, "gpt-4.1-mini", "Which limit?")
    finally:
        p.terminate()
        p.wait()
        prov2.shutdown()
    answers.pop("status")
    rows = [json.loads(line) for line in open(log)]
    r503 = [r for r in rows if r.get("status") == 503]
    check("the provider's own 503 is recorded as a call that was sent (codex, PR #444)",
          c503 == 503 and len(r503) == 1 and r503[0]["provider_called"] is True
          and r503[0]["prompt_tokens"] is None)
    t503 = trial(tmp, "provider-503", {"outcome": "completed", "submission": "submitted"},
                 [], [r for r in rows if "status" in r or r.get("event") == "start"], sidecar)
    ju503 = account.account(t503, {"gpt-4.1-mini": {"input_per_mtok": 1, "output_per_mtok": 1}})
    e503 = budget.entry(ju503, "a", "swe_11")
    led503 = os.path.join(tmp, "ledger-503.jsonl")
    write(led503, lines=[dict(e503, coding_usd=0.0, coding_cost_status="complete")])
    check("… so its unknown usage is partial judge usage, and the ledger stops further attempts",
          ju503["judge_usage"]["calls_without_usage"] >= 1
          and ju503["judge_usage"]["usage_status"] == "partial"
          and _raises(budget.Refused, lambda: budget.check(policy, led503)))
    p = subprocess.run([sys.executable, os.path.join(POC, "judge_proxy.py"), "serve", "0"],
                       env=dict(os.environ, JUDGE_MODE="auto"), capture_output=True, text=True)
    check("judge: an unknown mode refuses to start (no silent default)",
          p.returncode == 2 and "fake or live" in p.stderr)

    # #458: the spec-CR provenance check reads the forge's records after a run
    def forge_run(prs, creates, edits=(), journal=True):
        d = tempfile.mkdtemp()
        write(os.path.join(d, "state.json"), {
            "issues": {"1": {"author": "holder"}, "2": {"author": "roz-agent"}},
            "prs": {str(n): {"title": t, "headRefName": h} for n, t, h in prs}})
        if journal:
            write(os.path.join(d, "journal.jsonl"), lines=[
                {"route": "pr-create", "write": True, "pr": str(n), "head": h,
                 "argv": ["pr", "create", "--title", t, "--head", h, "--base", "master"]}
                for n, t, h in creates] + [
                {"route": "pr-edit", "write": True, "pr": str(n), "title_edit": True,
                 "argv": ["pr", "edit", str(n), "--title", t]} for n, t in edits])
        return provenance.check(d)
    spec = ("Spec: #1 HiL-Bench task", "spec/1")
    feat = ("feat: implement #1", "feat/1")
    ok = forge_run([(101,) + spec, (102,) + feat], [(101,) + spec, (102,) + feat])
    check("#458: a spec CR opened as `Spec: #1 ` on spec/1 and never retitled passes",
          ok["ok"] and ok["seed"] == "1" and ok["findings"] == [])
    bad = forge_run([(101, "Spec for issue 1", "spec/1")], [(101, "Spec for issue 1", "spec/1")])
    check("#458: a spec CR with the wrong title is a finding, not a stalled run",
          not bad["ok"] and "has head spec/1" in bad["findings"][0])
    wrong = ("Spec: #1 HiL-Bench task", "feat/1")
    bad = forge_run([(101,) + wrong], [(101,) + wrong])
    check("#458: a non-spec PR titled `Spec: #<seed> ` is a finding",
          not bad["ok"] and "titled for #1" in bad["findings"][0])
    other = ("Spec: #2 HiL-Bench task", "spec/1")
    bad = forge_run([(101,) + other], [(101,) + other])
    check("#458: a seed CR titled for another issue is a finding",
          len(bad["findings"]) == 2)
    bad = forge_run([(101,) + spec], [(101, "Spec: #1 draft", "spec/1")])
    check("#458: a final title that differs from the opening title is a finding",
          bad["findings"] == ["PR 101 was retitled: opened 'Spec: #1 draft', now "
                              "'Spec: #1 HiL-Bench task'"])
    bad = forge_run([(101,) + spec], [(101,) + spec],
                    edits=[(101, "Spec for issue 1"), (101, spec[0])])
    check("#458: a title edited during the run and later restored is still a finding",
          bad["findings"] == ["PR 101 had its title edited 2 time(s) during the run"])
    ok = forge_run([(101,) + feat, (102, "feat: follow-up #1", "feat/1")],
                   [(101,) + feat, (102, "feat: follow-up #1", "feat/1")])
    check("#458: two PRs from the same head keep their own opening titles",
          ok["findings"] == [])
    bad = forge_run([(101,) + spec], [])
    check("#458: a PR with no recorded `pr create` is a finding",
          bad["findings"] == ["PR 101 (head 'spec/1') has no recorded `pr create`"])
    ok = forge_run([], [], journal=False)
    check("#458: a run that ended before any `gh` write (no journal) passes",
          ok["ok"] and ok["findings"] == [])
    bad = forge_run([(101,) + spec], [], journal=False)
    check("#458: with no journal, a PR in the state is still a finding",
          bad["findings"] == ["PR 101 (head 'spec/1') has no recorded `pr create`"])
    return out


if __name__ == "__main__":
    rows = run()
    for name, ok in rows:
        print("%s  %s" % ("PASS" if ok else "FAIL", name))
    bad = sum(not ok for _n, ok in rows)
    print("%d/%d checks passed" % (len(rows) - bad, len(rows)))
    sys.exit(1 if bad else 0)
