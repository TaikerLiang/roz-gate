#!/usr/bin/env python3
"""One run's record, from its Harbor trial directory (#439) — no model.

    python3 account.py <trial dir> [--prices prices.json]

Reads only what the run left on the trusted side:
- `agent/drive.json` — outcome, submission (harbor_agents.py);
- `agent/pass-*.txt` / `agent/claude-code.txt` — Claude Code's stream-json; each
  pass's final `result` event carries its usage, `modelUsage` per model
  (sub-agents included) and `total_cost_usd`;
- `artifacts/judge/usage.jsonl` — every judge call (judge_proxy.py);
- `artifacts/harbor_shared/ask_human_metrics.json` — the sidecar's own log;
- `agent/calls.jsonl` — the holder's calls and gates (arms B, C);
- `result.json` — Harbor's verifier reward.

Coding-agent and judge usage are reported apart and never summed. The judge's
dollar cost is computed only from a price table the maintainer supplies
(`--prices`: {"<model>": {"input_per_mtok": x, "output_per_mtok": y}}), and
otherwise left `null`. The run is **not a measurement** when the judge was
fake, when any judge call failed (upstream answers a failed judge with a
non-answer the agent still sees: `infrastructure`), or when the sidecar log
is missing or malformed.
"""

import argparse
import glob
import json
import os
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


def coding_usage(trial):
    """Sum of every pass's final `result` event."""
    logs = sorted(glob.glob(os.path.join(trial, "agent", "pass-*.txt")))
    if not logs and os.path.exists(os.path.join(trial, "agent", "claude-code.txt")):
        logs = [os.path.join(trial, "agent", "claude-code.txt")]
    total = {k: 0 for k in USAGE_KEYS}
    total.update(cost_usd=0.0, passes=0, passes_without_result=0, models={})
    for path in logs:
        results = [r for r in jsonl(path) if r.get("type") == "result"]
        if not results:
            total["passes_without_result"] += 1
            continue
        r = results[-1]
        total["passes"] += 1
        total["cost_usd"] += float(r.get("total_cost_usd") or 0)
        per_model = r.get("modelUsage") or {}
        if per_model:
            for model, u in per_model.items():
                m = total["models"].setdefault(model, {k: 0 for k in USAGE_KEYS})
                for k, alias in (("input_tokens", "inputTokens"),
                                 ("cache_creation_input_tokens", "cacheCreationInputTokens"),
                                 ("cache_read_input_tokens", "cacheReadInputTokens"),
                                 ("output_tokens", "outputTokens")):
                    v = int(u.get(alias, u.get(k, 0)) or 0)
                    m[k] += v
                    total[k] += v
        else:
            u = r.get("usage") or {}
            for k in USAGE_KEYS:
                total[k] += int(u.get(k, 0) or 0)
    total["cost_usd"] = round(total["cost_usd"], 6)
    return total


def judge_usage(trial, prices=None):
    rows = jsonl(os.path.join(trial, "artifacts", "judge", "usage.jsonl"))
    start = [r for r in rows if r.get("event") == "start"]
    calls = [r for r in rows if "status" in r]
    out = {"config": start[-1] if start else None, "calls": len(calls),
           "failed_calls": sum(1 for r in calls if r.get("status") != 200),
           "prompt_tokens": sum(int(r.get("prompt_tokens") or 0) for r in calls),
           "completion_tokens": sum(int(r.get("completion_tokens") or 0) for r in calls),
           "models_reported": sorted({r.get("model_reported") for r in calls
                                      if r.get("model_reported")}),
           "fake": any(r.get("fake") for r in calls) or bool(start and start[-1].get("mode")
                                                             == "fake"),
           "cost_usd": None}
    model = (out["config"] or {}).get("model")
    if prices and model in prices:
        p = prices[model]
        out["cost_usd"] = round(out["prompt_tokens"] / 1e6 * p["input_per_mtok"]
                                + out["completion_tokens"] / 1e6 * p["output_per_mtok"], 6)
    return out


def account(trial, prices=None):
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
    outcome = drive.get("outcome") or ("agent_failed" if result.get("exception_info")
                                       else "completed")
    if judge["failed_calls"]:
        outcome = "infrastructure"
    if drive.get("applied") is False:          # no canonical tree reached the verifier
        outcome = "infrastructure"
        reasons.append("canonical submission did not apply: %s"
                       % (drive.get("apply_error") or "")[-120:])
    rewards = ((result.get("verifier_result") or {}).get("rewards") or {})
    if outcome == "completed" and drive.get("submission") == "submitted" and (
            result.get("exception_info") or rewards.get("reward") not in (0, 1)):
        outcome = "infrastructure"     # the verifier failed or timed out (codex, PR #444)
        reasons.append("verifier failed: %s" % ((result.get("exception_info") or {})
                                                .get("exception_type") or "no reward"))
    submission = drive.get("submission") or "none"
    if outcome != "completed":
        submission = "none"
    elif submission == "none":         # completed, yet no artifact was recorded
        submission = "missing_submission"
    reward = rewards.get("reward") if submission == "submitted" else None
    rec = score.run_record(outcome, submission, reward,
                           None if outcome == "completed" else None)
    records = jsonl(os.path.join(trial, "agent", "calls.jsonl"))
    return {"trial": os.path.basename(os.path.normpath(trial)), **rec,
            "measurement": rec["valid_measurement"] and not reasons,
            "not_a_measurement_because": reasons,
            "official_question_metrics": official,
            "supplemental": score.supplemental(sidecar, records) if official else None,
            "gates": [r for r in records if r.get("kind") == "gate"],
            "coding_agent_usage": coding_usage(trial),
            "judge_usage": judge,
            "drive": drive}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("trial")
    ap.add_argument("--prices")
    a = ap.parse_args()
    prices = read_json(a.prices) if a.prices else None
    print(json.dumps(account(a.trial, prices), indent=1))


if __name__ == "__main__":
    main()
