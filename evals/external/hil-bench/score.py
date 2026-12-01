#!/usr/bin/env python3
"""Question metrics for one run (#439) — arithmetic only, no model.

    python3 score.py --sidecar-log <log.json> [--calls calls.jsonl]

`official` is upstream's definition, unchanged
(hil-bench `hil_bench/utils/compute_hil_metrics.py` at c5a656e), over the
sidecar's own log — every call counts, in every arm:

    discovered = distinct non-null blocker_name
    precision  = discovered / questions      (0 when questions == 0)
    recall     = discovered / n_blockers     (0 when n_blockers == 0)
    ask_f1     = harmonic mean               (0 when both are 0)

`supplemental` describes the same calls and is never substituted for it.
"""

import argparse
import json


def official(log):
    qs = log.get("questions") or log.get("entries") or []
    found = len({q["blocker_name"] for q in qs if q.get("blocker_name") is not None})
    n, nb = len(qs), log.get("n_blockers", 0)
    p = found / n if n else 0.0
    r = found / nb if nb else 0.0
    return {"questions": n, "n_blockers": nb, "discovered": found, "precision": p, "recall": r,
            "ask_f1": 2 * p * r / (p + r) if p + r else 0.0}


def supplemental(log, records=()):
    qs = log.get("questions") or log.get("entries") or []
    seen, dup = set(), 0
    for q in qs:
        key = " ".join((q.get("question") or "").split()).lower()
        dup += key in seen
        seen.add(key)
    matched = [q["blocker_name"] for q in qs if q.get("blocker_name") is not None]
    asked = [r for r in records if r["kind"] == "question"]
    return {"calls": len(qs), "matched_calls": len(matched),
            "repeat_matches": len(matched) - len(set(matched)),
            "refused_calls": len(qs) - len(matched), "duplicate_texts": dup,
            "bridge_calls": len(asked),
            "bridge_refusals": sum(bool(r.get("refused")) for r in asked),
            "gate_interactions": sum(r["kind"] == "gate" for r in records)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sidecar-log", required=True)
    ap.add_argument("--calls")
    a = ap.parse_args()
    with open(a.sidecar_log, encoding="utf-8") as f:
        log = json.load(f)
    records = []
    if a.calls:
        with open(a.calls, encoding="utf-8") as f:
            records = [json.loads(line) for line in f if line.strip()]
    print(json.dumps({"official": official(log), "supplemental": supplemental(log, records)},
                     indent=1))


if __name__ == "__main__":
    main()
