#!/usr/bin/env python3
"""The spend policy, executable (#439) — arithmetic and refusal, no model.

    python3 budget.py check  --policy budget.json --ledger ledger.jsonl
    python3 budget.py record --ledger ledger.jsonl --arm c --task swe_11 < account.json

`budget.json` is the maintainer's, kept outside this repository; its shape is
`budget.example.json`. Nothing runs with a model until it names who approved
it, the model, the basis and every limit. `harbor_agents.py` calls `require()`
in each model arm's setup, so a run cannot start past it.

What is enforced, and by what:

- `per_pass_usd`, `max_turns_per_pass` — Claude Code itself
  (`--max-budget-usd`, `--max-turns`), set by the arm driver. Overshoot: one
  model call in flight. Both count the invocation, not the session: a pass
  resumed with `--continue` gets the full `per_pass_usd`, although its
  `total_cost_usd` reports the session's running total (probed live on
  Claude Code 2.1.333, #439 Stage 1: own cost 0.00100 under a 0.00141 cap
  with a session total of 0.00188 ended `success`). So the resumed pass's
  flags are the same as the first pass's.
- `per_run_usd` — the arm driver, before every further pass, from the
  finished passes' own `total_cost_usd`. Overshoot: one pass, up to
  `per_pass_usd`.
- `cap_usd` — `check`, before every attempt, from the ledger. Overshoot: one
  run, up to `per_run_usd + per_pass_usd`.
- judge calls, request size, completion tokens — `judge_proxy.py`
  (`judge.*`). No overshoot: a call past a bound is refused.

So `check` refuses an attempt unless `spent + per_run_usd + per_pass_usd`
fits under `cap_usd`: the worst case is reserved before it can happen. This
is a bounded policy, not a hard-dollar guarantee: the provider bills what it
bills, and nothing here can stop a call already sent.

A cost that is missing or incomplete is never read as free. A finished pass
with no valid `total_cost_usd` stops the run (`pass_cost` returns None), and
a ledger entry whose coding cost is not `complete` stops every further
attempt until the maintainer writes its `resolved_usd` by hand. The judge
is held to the same rule: calls whose usage is not `complete` have no cost,
only a lower bound, and stop further attempts until `resolved_judge_usd`.

`basis` says what the dollars are:
- `billed` — an API key; `total_cost_usd` is Claude Code's own estimate of the
  bill, and the provider's invoice is the truth;
- `api_equivalent` — a subscription; the same figure is what the usage would
  have cost on the API. It bounds quota consumption, it is not money spent.
The judge's dollars are always separate (`judge.cap_usd`, from the price
table given to `account.py`), and are never added to the coding agent's.
"""

import argparse
import json
import os
import sys

REQUIRED = ("approved_by", "model", "basis", "cap_usd", "per_run_usd", "per_pass_usd",
            "max_turns_per_pass")
JUDGE_REQUIRED = ("max_calls_per_run", "max_request_bytes", "max_completion_tokens", "cap_usd")
BASES = ("billed", "api_equivalent")


class Refused(Exception):
    """The policy does not allow the next step."""


def number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x >= 0


def load_policy(path):
    try:
        with open(path, encoding="utf-8") as f:
            p = json.load(f)
    except (OSError, ValueError) as e:
        raise Refused("no readable budget policy: %s" % e) from e
    if not isinstance(p, dict):
        raise Refused("the budget policy is not an object")
    missing = [k for k in REQUIRED if p.get(k) in (None, "")]
    judge = p.get("judge") if isinstance(p.get("judge"), dict) else {}
    missing += ["judge." + k for k in JUDGE_REQUIRED if judge.get(k) is None]
    if missing:
        raise Refused("the maintainer has not set: %s" % ", ".join(missing))
    if p["basis"] not in BASES:
        raise Refused("basis must be one of %s" % ", ".join(BASES))
    for k in ("cap_usd", "per_run_usd", "per_pass_usd"):
        if not number(p[k]) or p[k] <= 0:
            raise Refused("%s is not a positive amount" % k)
    if not (isinstance(p["max_turns_per_pass"], int) and p["max_turns_per_pass"] > 0):
        raise Refused("max_turns_per_pass is not a positive count")
    for k in JUDGE_REQUIRED:
        if not number(judge[k]) or judge[k] <= 0:
            raise Refused("judge.%s is not a positive number" % k)
    return p


def ledger(path):
    rows = []
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for i, line in enumerate(f, 1):
                if line.strip():
                    try:
                        rows.append(json.loads(line))
                    except ValueError as e:
                        raise Refused("ledger line %d is not JSON" % i) from e
    return rows


def spent(rows):
    """(coding dollars, judge dollars). Refuses on any entry whose cost is not known."""
    coding = judge = 0.0
    for i, r in enumerate(rows, 1):
        if number(r.get("resolved_usd")):
            coding += r["resolved_usd"]
        elif r.get("coding_cost_status") == "complete" and number(r.get("coding_usd")):
            coding += r["coding_usd"]
        else:
            raise Refused("ledger entry %d (%s) has no complete coding cost; the maintainer "
                          "writes its resolved_usd before any further attempt"
                          % (i, r.get("trial")))
        # a judge figure priced from partial usage is a lower bound, not a cost: a
        # failed provider call with unknown usage would read as 0.0 (codex, PR #444)
        if number(r.get("resolved_judge_usd")):
            judge += r["resolved_judge_usd"]
        elif not r.get("judge_calls"):
            pass
        elif r.get("judge_usage_status") == "complete" and number(r.get("judge_usd")):
            judge += r["judge_usd"]
        else:
            raise Refused("ledger entry %d (%s) made judge calls with no complete cost; the "
                          "maintainer writes its resolved_judge_usd before any further attempt"
                          % (i, r.get("trial")))
    return round(coding, 6), round(judge, 6)


def check(policy_path, ledger_path, model=None):
    """The allowance for one more attempt, or Refused."""
    p = load_policy(policy_path)
    if model is not None and model != p["model"]:
        raise Refused("the run's model %r is not the approved %r" % (model, p["model"]))
    coding, judge = spent(ledger(ledger_path))
    reserve = p["per_run_usd"] + p["per_pass_usd"]
    if coding + reserve > p["cap_usd"]:
        raise Refused("coding spend %.2f + worst case of one more run %.2f exceeds the cap %.2f"
                      % (coding, reserve, p["cap_usd"]))
    if judge >= p["judge"]["cap_usd"]:
        raise Refused("judge spend %.2f has reached its cap %.2f" % (judge, p["judge"]["cap_usd"]))
    return {"approved_by": p["approved_by"], "model": p["model"], "basis": p["basis"],
            "spent_usd": coding, "judge_spent_usd": judge, "cap_usd": p["cap_usd"],
            "per_run_usd": p["per_run_usd"], "per_pass_usd": p["per_pass_usd"],
            "max_turns_per_pass": p["max_turns_per_pass"], "judge": p["judge"]}


def require(model=None):
    """For a model arm's setup: the allowance, from $ROZ_BUDGET_POLICY and
    $ROZ_BUDGET_LEDGER. Raises Refused when either is unset or says no."""
    policy, led = os.environ.get("ROZ_BUDGET_POLICY"), os.environ.get("ROZ_BUDGET_LEDGER")
    if not policy or not led:
        raise Refused("ROZ_BUDGET_POLICY and ROZ_BUDGET_LEDGER must name the maintainer's "
                      "policy and the ledger")
    return check(policy, led, model)


def pass_cost(log_path):
    """A finished pass's own `total_cost_usd`, or None when it cannot be known."""
    last = None
    try:
        with open(log_path, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and row.get("type") == "result":
                    last = row
    except OSError:
        return None
    cost = (last or {}).get("total_cost_usd")
    return float(cost) if number(cost) else None


class RunMeter:
    """`per_run_usd`, checked by the driver before every further pass."""

    def __init__(self, allowance):
        self.limit, self.spent, self.unknown = allowance["per_run_usd"], 0.0, False

    def add(self, log_path):
        cost = pass_cost(log_path)
        if cost is None:
            self.unknown = True
        else:
            self.spent += cost

    def stop(self):
        """None to go on; else the outcome the run ends with."""
        if self.unknown:
            return "infrastructure"        # a pass's cost is unknown: never treated as free
        return "budget" if self.spent >= self.limit else None


def entry(account, arm, task):
    cu, ju, acc = account["coding_agent_usage"], account["judge_usage"], account["accounting"]
    return {"trial": account["trial"], "arm": arm, "task": task, "outcome": account["outcome"],
            "coding_usd": cu["cost_usd"], "coding_cost_status": acc["coding_cost"],
            "judge_usd": ju["cost_usd"], "judge_calls": ju["calls"],
            "judge_usage_status": acc["judge"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--policy", required=True)
    c.add_argument("--ledger", required=True)
    c.add_argument("--model")
    r = sub.add_parser("record")
    r.add_argument("--ledger", required=True)
    r.add_argument("--arm", required=True)
    r.add_argument("--task", required=True)
    a = ap.parse_args()
    try:
        if a.cmd == "check":
            print(json.dumps(check(a.policy, a.ledger, a.model), indent=1))
        else:
            row = entry(json.load(sys.stdin), a.arm, a.task)
            with open(a.ledger, "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            print(json.dumps(row))
    except Refused as e:
        sys.stderr.write("budget: refused — %s\n" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
