#!/usr/bin/env python3
"""One run's record, from its Harbor trial directory (#439) — no model.

    python3 account.py <trial dir> [--verifier <verifier trial dir>] [--prices prices.json]

Reads only what the run left on the trusted side:
- `agent/drive.json` — outcome, submission, passes started (harbor_agents.py);
- `agent/pass-*.txt` (or, per pass, the container copy `agent/container-pass-N.log`) /
  `agent/claude-code.txt` — Claude Code's stream-json; each
  pass's final `result` event carries its usage, `modelUsage` per model
  (sub-agents included) and `total_cost_usd`;
- `artifacts/judge/usage.jsonl` — every judge call (judge_proxy.py);
- `artifacts/harbor_shared/ask_human_metrics.json` — the sidecar's own log;
- `agent/calls.jsonl` — the holder's calls and gates (arms B, C);
- `--verifier`: the independent verifier trial (`ApplySubmission`) — its
  `agent/verify.json` and `result.json`.

Three things are reported apart and never folded into one:

- **Is it a measurement?** Not when the judge was fake, a judge call failed
  or returned an invalid answer (upstream answers a failed judge with a
  non-answer the agent still sees: `infrastructure`), the sidecar log is
  missing or malformed, or the verifier trial does not match the run.
- **The reward.** `verifier_reward` comes only from the linked verifier
  trial: same origin, base, tree and patch SHA-256, a fresh container.
  Without `--verifier` it is `pending` — never the agent container's own
  score, which is kept as the diagnostic `sut_reward`.
- **Is the usage complete?** `usage_status` / `cost_status` are `complete`,
  `partial` or `unavailable`, for the coding agent and the judge separately.
  A pass with no final `result` event, a result without its fields, an
  unparseable judge row or a judge call without usage makes it `partial`.
  Observed usage is always kept, for failed and timed-out runs too, and
  `cost_comparable` is true only when both are complete: an incomplete cost
  is never a cost.

Coding-agent and judge usage are never summed. The judge's dollar cost is
computed only from a price table the maintainer supplies (`--prices`:
{"<model>": {"input_per_mtok": x, "output_per_mtok": y}}), else `null`.
A resumed session's `result` carries the session's running totals in
`modelUsage` and `total_cost_usd` (its top-level `usage` is the pass alone):
observed live in #439 Stage 1, arm B. So a pass that continues a session
already counted adds only its increase over that session's previous pass.
Whether every sub-agent call appears in `modelUsage` is not known from
synthetic records: `sessions` and `top_level_usage` are reported so live
calibration can check.
"""

import argparse
import glob
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import score  # noqa: E402

USAGE_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
              "output_tokens")


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def jsonl(path):
    rows = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        rows.append({"_unparseable": line[:80]})
    return rows


def number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x >= 0


def status_of(expected, observed, defects):
    if observed == 0:
        return "unavailable"
    if expected is not None and observed == expected and not defects:
        return "complete"
    return "partial"


ALIASES = (("input_tokens", "inputTokens"),
           ("cache_creation_input_tokens", "cacheCreationInputTokens"),
           ("cache_read_input_tokens", "cacheReadInputTokens"), ("output_tokens", "outputTokens"))


def coding_usage(trial, expected=None):
    """Every pass's final `result` event, validated; what is missing is counted.

    Per-model figures (`modelUsage`, sub-agents included) are the totals when
    present; the event's top-level `usage` is then reported beside them
    (`top_level_usage`) and never added — one or the other, not both."""
    # per pass, the container's own copy when the adapter made one (the host
    # mount is unreliable, #447), else the host log — one file per pass, never both
    agent, by_pass = os.path.join(trial, "agent"), {}
    for pattern, rx in (("pass-*.txt", r"pass-(\d+)\.txt$"),
                        ("container-pass-*.log", r"container-pass-(\d+)\.log$")):
        for path in glob.glob(os.path.join(agent, pattern)):
            m = re.search(rx, path)
            if m:
                by_pass[int(m.group(1))] = path      # the container copy is read second, wins
    logs = [by_pass[k] for k in sorted(by_pass)]
    if not logs and os.path.exists(os.path.join(trial, "agent", "claude-code.txt")):
        logs = [os.path.join(trial, "agent", "claude-code.txt")]
    total = {k: 0 for k in USAGE_KEYS}
    total.update(cost_usd=0.0, passes_expected=expected, passes_logged=len(logs), passes=0,
                 passes_without_result=0, results_invalid=0, unparseable_lines=0, models={},
                 top_level_usage={k: 0 for k in USAGE_KEYS}, sessions=[])
    cost_missing = 0
    seen = {}       # session id -> its running totals at its last counted pass
    for path in logs:
        rows = jsonl(path)
        total["unparseable_lines"] += sum(1 for r in rows if "_unparseable" in r)
        results = [r for r in rows if r.get("type") == "result"]
        if not results:
            total["passes_without_result"] += 1
            continue
        r = results[-1]
        per_model, top = r.get("modelUsage"), r.get("usage")
        models_ok = (isinstance(per_model, dict) and per_model and all(
            isinstance(u, dict) and all(number(u.get(alias, u.get(k))) for k, alias in ALIASES)
            for u in per_model.values()))
        top_ok = isinstance(top, dict) and all(number(top.get(k)) for k in USAGE_KEYS)
        if not models_ok and not top_ok:
            total["results_invalid"] += 1
            continue
        total["passes"] += 1
        sid = r.get("session_id")
        total["sessions"].append(sid)
        before = seen.get(sid) if sid else None
        now = seen[sid] = {"cost": 0.0, "models": {}}
        if number(r.get("total_cost_usd")):
            now["cost"] = float(r["total_cost_usd"])
            total["cost_usd"] += now["cost"] - (before["cost"] if before else 0.0)
        else:
            cost_missing += 1
        if top_ok:
            for k in USAGE_KEYS:
                total["top_level_usage"][k] += int(top[k])
        if models_ok:
            for model, u in per_model.items():
                m = total["models"].setdefault(model, {k: 0 for k in USAGE_KEYS})
                for k, alias in ALIASES:
                    v = int(u.get(alias, u.get(k)))
                    now["models"][(model, k)] = v
                    v -= before["models"].get((model, k), 0) if before else 0
                    m[k] += v
                    total[k] += v
        else:
            for k in USAGE_KEYS:
                total[k] += int(top[k])
    total["cost_usd"] = round(total["cost_usd"], 6)
    defects = (total["passes_without_result"] + total["results_invalid"]
               + total["unparseable_lines"])
    total["passes_missing"] = (None if expected is None
                               else max(0, expected - total["passes"]))
    total["usage_status"] = status_of(expected, total["passes"], defects)
    total["cost_status"] = ("unavailable" if total["passes"] == cost_missing
                            else "partial" if cost_missing else total["usage_status"])
    return total


def judge_usage(trial, prices=None):
    rows = jsonl(os.path.join(trial, "artifacts", "judge", "usage.jsonl"))
    start = [r for r in rows if r.get("event") == "start"]
    calls = [r for r in rows if "status" in r]
    served = [r for r in calls if r.get("status") == 200]
    no_usage = [r for r in calls if r.get("provider_called", True) and not (
        number(r.get("prompt_tokens")) and number(r.get("completion_tokens")))]
    out = {"config": start[-1] if start else None, "calls": len(calls),
           "failed_calls": len(calls) - len(served),
           "invalid_calls": sum(1 for r in calls if r.get("invalid")),
           "refused_calls": sum(1 for r in calls if r.get("refused")),
           "calls_without_usage": len(no_usage),
           "unparseable_rows": sum(1 for r in rows if "_unparseable" in r),
           "prompt_tokens": sum(int(r["prompt_tokens"]) for r in calls
                                if number(r.get("prompt_tokens"))),
           "completion_tokens": sum(int(r["completion_tokens"]) for r in calls
                                    if number(r.get("completion_tokens"))),
           "models_reported": sorted({r.get("model_reported") for r in calls
                                      if r.get("model_reported")}),
           "fake": any(r.get("fake") for r in calls) or bool(start and start[-1].get("mode")
                                                             == "fake"),
           "cost_usd": None}
    if not start:
        out["usage_status"] = "unavailable"
    elif out["unparseable_rows"] or no_usage:
        out["usage_status"] = "partial"
    else:
        out["usage_status"] = "complete"
    model = (out["config"] or {}).get("model")
    if prices and model in prices and out["usage_status"] != "unavailable":
        p = prices[model]
        out["cost_usd"] = round(out["prompt_tokens"] / 1e6 * p["input_per_mtok"]
                                + out["completion_tokens"] / 1e6 * p["output_per_mtok"], 6)
    out["cost_status"] = out["usage_status"] if out["cost_usd"] is not None else "unavailable"
    return out


def reward_of(result):
    r = ((result or {}).get("verifier_result") or {}).get("rewards") or {}
    return r.get("reward") if r.get("reward") in (0, 1) else None


def verification(trial, drive, verifier):
    """("pending" | "independent", reward, problems) for a submitted run."""
    if not verifier:
        return "pending", None, []
    v = read_json(os.path.join(verifier, "agent", "verify.json"))
    result = read_json(os.path.join(verifier, "result.json"), {})
    problems = []
    if not isinstance(v, dict):
        return "independent", None, ["the verifier trial left no verify.json"]
    try:
        with open(os.path.join(trial, "agent", "submission.patch"), "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
    except OSError:
        sha = None
    name = os.path.basename(os.path.normpath(trial))
    for what, got, want in (("origin", v.get("origin"), name),
                            ("patch", v.get("patch_sha256"), sha),
                            ("tree", v.get("tree"), drive.get("tree")),
                            ("base", v.get("base"), drive.get("base"))):
        if not want or got != want:
            problems.append("the verifier trial's %s is not this run's" % what)
    if v.get("fresh") is not True:
        problems.append("the verifier trial did not start from a fresh container")
    reward = reward_of(result)
    if result.get("exception_info") or reward is None:
        problems.append("the verifier failed: %s" % ((result.get("exception_info") or {})
                                                     .get("exception_type") or "no reward"))
    return "independent", None if problems else reward, problems


def account(trial, prices=None, verifier=None):
    drive = read_json(os.path.join(trial, "agent", "drive.json"), {})
    result = read_json(os.path.join(trial, "result.json"), {})
    judge = judge_usage(trial, prices)
    sidecar = read_json(os.path.join(trial, "artifacts", "harbor_shared",
                                     "ask_human_metrics.json"))
    reasons = []
    try:
        official = score.official(sidecar) if sidecar is not None else None
        if official is None:
            reasons.append("sidecar log missing")
    except score.InvalidLog as e:
        official = None
        reasons.append("sidecar log malformed: %s" % e)
    if judge["config"] is None:
        reasons.append("judge log missing")
    if judge["fake"]:
        reasons.append("fake judge (integration only)")
    outcome = drive.get("outcome")
    if not outcome:
        # no driver record: the adapter stopped before a pass (budget refused, the
        # manifest drifted from the pins, setup failed) or broke afterwards. The arm
        # was not observed, so this is never its functional failure (codex, PR #444)
        outcome = "infrastructure"
        reasons.append("no driver record: the arm did not run or the adapter failed (%s)"
                       % ((result.get("exception_info") or {}).get("exception_type")
                          or "no exception recorded"))
    if judge["failed_calls"]:
        outcome = "infrastructure"
        reasons.append("%d judge call(s) failed or were invalid" % judge["failed_calls"])
    if drive.get("applied") is False:          # the canonical patch does not rebuild its tree
        outcome = "infrastructure"
        reasons.append("canonical submission did not apply: %s"
                       % (drive.get("apply_error") or "")[-120:])
    submission = drive.get("submission") or "none"
    if outcome != "completed":
        submission = "none"
    elif submission == "none":         # completed, yet no artifact was recorded
        submission = "missing_submission"
    how, reward = "independent", None
    if submission == "submitted":
        how, reward, problems = verification(trial, drive, verifier)
        if problems:
            outcome, submission, reward = "infrastructure", "none", None
            reasons.extend(problems)
    rec = score.run_record(outcome, submission, reward, verification=how)
    records = jsonl(os.path.join(trial, "agent", "calls.jsonl"))
    coding = coding_usage(trial, drive.get("passes_started"))
    return {"trial": os.path.basename(os.path.normpath(trial)), **rec,
            "measurement": rec["valid_measurement"] and not reasons,
            "not_a_measurement_because": reasons,
            "sut_reward": reward_of(result),          # the agent container's own score: diagnostic
            "protocol_compliance": drive.get("protocol"),
            "official_question_metrics": official,
            "supplemental": score.supplemental(sidecar, records) if official else None,
            "gates": [r for r in records if r.get("kind") == "gate"],
            "coding_agent_usage": coding,
            "judge_usage": judge,
            "accounting": {"coding": coding["usage_status"], "coding_cost": coding["cost_status"],
                           "judge": judge["usage_status"], "judge_cost": judge["cost_status"],
                           "cost_comparable": (coding["cost_status"] == "complete"
                                               and judge["usage_status"] == "complete"
                                               and not judge["fake"])},
            "drive": drive}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("trial")
    ap.add_argument("--prices")
    ap.add_argument("--verifier", help="the independent verifier trial's directory")
    a = ap.parse_args()
    prices = read_json(a.prices) if a.prices else None
    print(json.dumps(account(a.trial, prices, a.verifier), indent=1))


if __name__ == "__main__":
    main()
