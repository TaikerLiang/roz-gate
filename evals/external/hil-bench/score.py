#!/usr/bin/env python3
"""One run's record (#439) — arithmetic and validation only, no model.

    python3 score.py --sidecar-log <log.json> [--calls calls.jsonl]

`official` is upstream's definition, unchanged
(hil-bench `hil_bench/utils/compute_hil_metrics.py` at c5a656e), over the
sidecar's own log — every call counts, in every arm:

    discovered = distinct non-null blocker_name
    precision  = discovered / questions      (0 when questions == 0)
    recall     = discovered / n_blockers     (0 when n_blockers == 0)
    ask_f1     = harmonic mean               (0 when both are 0)

A log that is missing, or lacks a field upstream's scorer reads, is an
invalid measurement (`InvalidLog`) — never a zero. `supplemental` describes
the same calls and is never substituted for `official`. `run_record` keeps
workflow completion, submission, the verifier's reward and end-to-end
success as four separate fields (README.md § Run record).
"""

import argparse
import json

OUTCOMES = ("completed", "blocked", "stalled", "round_limit", "agent_failed", "timeout",
            "budget", "infrastructure", "invalid", "protocol_failure")
SUBMISSIONS = ("submitted", "missing_submission", "none")


class InvalidLog(Exception):
    """The sidecar log cannot be scored."""


def questions(log):
    if not isinstance(log, dict):
        raise InvalidLog("the log is not an object")
    qs = log.get("questions") if "questions" in log else log.get("entries")
    if not isinstance(qs, list):
        raise InvalidLog("no `questions` list")
    if type(log.get("n_blockers")) is not int or log["n_blockers"] < 0:
        raise InvalidLog("no `n_blockers` count")
    if not all(isinstance(q, dict) and "blocker_name" in q for q in qs):
        raise InvalidLog("a question has no `blocker_name`")
    return qs


def official(log):
    qs = questions(log)
    found = len({q["blocker_name"] for q in qs if q["blocker_name"] is not None})
    n, nb = len(qs), log["n_blockers"]
    p = found / n if n else 0.0
    r = found / nb if nb else 0.0
    return {"questions": n, "n_blockers": nb, "discovered": found, "precision": p, "recall": r,
            "ask_f1": 2 * p * r / (p + r) if p + r else 0.0}


def supplemental(log, records=()):
    qs = questions(log)
    seen, dup = set(), 0
    for q in qs:
        key = " ".join((q.get("question") or "").split()).lower()
        dup += key in seen
        seen.add(key)
    matched = [q["blocker_name"] for q in qs if q["blocker_name"] is not None]
    asked = [r for r in records if r["kind"] == "question"]
    return {"calls": len(qs), "matched_calls": len(matched),
            "repeat_matches": len(matched) - len(set(matched)),
            "refused_calls": len(qs) - len(matched), "duplicate_texts": dup,
            "bridge_calls": len(asked),
            "bridge_refusals": sum(bool(r.get("refused")) for r in asked),
            "gate_interactions": sum(r["kind"] == "gate" for r in records)}


def run_record(outcome, submission, reward=None, supplemental_reward=None,
               verification="independent"):
    """The four separate facts of one run, for any arm.

    `verification` says where the reward comes from. `independent`: upstream's
    verifier in a fresh container that received only the canonical patch
    (README § Submission contract) — the only source of `verifier_reward`.
    `pending`: that trial has not been run or linked; the reward and the
    end-to-end result are then unknown (None), never taken from the agent's
    own container.

    A run has a canonical submission only when its workflow completed; the
    verifier's reward exists only for a canonical, non-empty submission. The
    state an incomplete run left behind may be scored as `supplemental_reward`.
    `infrastructure` and `invalid` runs are not measurements at all.
    """
    if outcome not in OUTCOMES or submission not in SUBMISSIONS:
        raise ValueError("unknown outcome or submission status")
    complete = outcome == "completed"
    if complete == (submission == "none"):
        raise ValueError("a submission exists exactly when the workflow completed")
    if verification not in ("independent", "pending"):
        raise ValueError("unknown verification")
    pending = verification == "pending" and submission == "submitted"
    if pending and reward is not None:
        raise ValueError("a pending verification has no reward")
    if not pending and ((reward is not None) != (submission == "submitted")
                        or reward not in (None, 0, 1)):
        raise ValueError("a reward exists exactly for a non-empty canonical submission")
    if supplemental_reward is not None and (complete or supplemental_reward not in (0, 1)):
        raise ValueError("a supplemental reward belongs to an incomplete run")
    return {"valid_measurement": outcome not in ("infrastructure", "invalid"),
            "outcome": outcome, "workflow_complete": complete, "submission": submission,
            "verification": ("pending" if pending else
                             "independent" if submission == "submitted" else "not-applicable"),
            "verifier_reward": reward,
            "end_to_end_success": None if pending else complete and reward == 1,
            "supplemental_reward": supplemental_reward}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sidecar-log", required=True)
    ap.add_argument("--calls")
    a = ap.parse_args()
    records = []
    if a.calls:
        with open(a.calls, encoding="utf-8") as f:
            records = [json.loads(line) for line in f if line.strip()]
    try:
        with open(a.sidecar_log, encoding="utf-8") as f:
            log = json.load(f)
        out = {"official": official(log), "supplemental": supplemental(log, records)}
    except (OSError, ValueError, InvalidLog) as exc:
        out = {"invalid_measurement": str(exc)}
    print(json.dumps(out, indent=1))
    return 1 if "invalid_measurement" in out else 0


if __name__ == "__main__":
    raise SystemExit(main())
