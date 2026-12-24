"""The pilot's execution history (#479, PR 4): what every run and every
judgment under `--out` did, in order, read from their sealed directories.

    h = history.read(out)            # {"runs": [...], "judgments": [...]}
    spec_eval.py history --out <dir> [--run <id>]

Derived on read, like the ledger: nothing here is stored, and a directory
that is not sealed, or not as it was sealed, is not skipped
(`ledger.Unreadable`). A run's events are its candidate calls (the prompt
kept beside each, what it answered, its session, usage and timing), its
dialogue's exchanges and the exchanges its limit stopped, and the
traceback of a run that ended on an exception. An exchange follows the
candidate turn it came from (`origin.turn`); one with no turn (arm C's
through the holder, before revision 6) follows the candidate's calls, in
the dialogue's own order, and says so (`placed`).

Text only the evaluator saw (the Client's drafts, the Supervisor's reviews,
the judge's prompt and output) is kept as it is here, marked
`evaluator_only`; it never leaves this machine as text
(`export_langfuse.py` sends its sha256 and length only).
"""

import json
from collections import Counter
from pathlib import Path

import arms
import bundle
import ledger

CALL = ("session_id", "resumed", "error", "requested_model", "reported_model", "cli_version",
        "usage", "timing")  # fmt: skip


def sealed(directory, kind):
    changed = bundle.verify(directory)
    if changed:
        raise ledger.Unreadable(f"{kind}/{directory.name}: " + "; ".join(changed))
    return directory


def jsonl(path):
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text().split("\n") if x]


def call_of(record):
    return {k: record.get(k) for k in CALL}


def exchange(record, kind):
    """One exchange, its calls' telemetry and its evaluator-only texts."""
    attempts = []
    for a in record["attempts"]:
        calls = {
            role: a[f"{role}_call"] for role in ("client", "supervisor") if a.get(f"{role}_call")
        }
        attempts.append(
            {
                "attempt": a["attempt"],
                **{role: call_of(c) for role, c in calls.items()},
                # the draft, the review and their verdicts: never shown to the candidate
                "evaluator_only": {
                    k: v
                    for k, v in a.items()
                    if k not in ("attempt", "client_call", "supervisor_call")
                },
            }
        )
    return {
        "kind": kind,
        "question_id": record["question_id"],
        "origin": record.get("origin"),
        "asked": record["asked"],
        "decision": record.get("decision"),
        "ended": record.get("ended"),
        "attempts": attempts,
    }


def run_events(directory):
    calls = json.loads((directory / "calls.json").read_text())
    events = []
    for n, record in enumerate(calls, 1):
        prompt = directory / "raw" / "claude" / f"{n:03d}.prompt.txt"
        events.append(
            {
                "kind": "candidate_call",
                "n": n,
                "prompt": prompt.read_text() if prompt.exists() else None,
                "response": record["output"]["text"],
                **call_of(record),
            }
        )
    talk = [exchange(r, "exchange") for r in jsonl(directory / "dialogue" / "exchanges.jsonl")]
    talk += [
        exchange(r, "partial_exchange") for r in jsonl(directory / "dialogue" / "partial.jsonl")
    ]
    turned = [e for e in talk if (e["origin"] or {}).get("turn")]
    rest = [{**e, "placed": "after the candidate's calls"} for e in talk if e not in turned]
    ordered = []
    for event in events:
        ordered.append(event)
        ordered += [e for e in turned if e["origin"]["turn"] == event["n"]]
    ordered += [e for e in turned if e["origin"]["turn"] > len(events)] + rest
    error = directory / arms.ERROR
    if error.exists():
        ordered.append({"kind": "error", "text": error.read_text()})
    return ordered


def run_entry(directory):
    manifest = json.loads((directory / "manifest.json").read_text())
    outcome = json.loads((directory / "outcome.json").read_text())
    return {
        "run_id": outcome["run_id"],
        "task": outcome["task"],
        "arm": outcome["arm"],
        "started": manifest.get("started"),
        "ended": manifest.get("ended"),
        "candidate_model": manifest.get("candidate_model"),
        "protocol": {
            k: manifest.get(k) for k in ("protocol_revision", "protocol_digest", "runtime_digest")
        },  # fmt: skip
        "outcome": outcome,
        "events": run_events(directory),
        "judgments": [],
    }


def judgment_entry(directory):
    record = json.loads((directory / "record" / "manifest.json").read_text())
    judged = directory / "record" / "judgment.json"
    units = json.loads(judged.read_text())["units"] if judged.exists() else []
    prompt, output = (directory / "record" / n for n in ("prompt.txt", "output.txt"))
    return {
        "judgment_id": record["judgment_id"],
        "run": record["run"],
        "status": record["status"],
        "error": record["error"],
        "integrity_violation": record["integrity_violation"],
        "problems": record["problems"],
        "explicit": record["explicit"],
        "judge_model": record["judge_model"],
        # what a tally may combine it with: judgments under the same four only
        "conditions": {
            "rubric_version": record["rubric"]["version"],
            "judge_model": record["judge_model"]["requested"],
            "protocol_digest": record.get("protocol_digest"),
            "runtime_digest": record.get("runtime_digest"),
        },
        "cli_version": record["cli_version"],
        "started": record["started"],
        "ended": record["ended"],
        "usage": record["usage"],
        "timing": record["timing"],
        "verdicts": dict(sorted(Counter(u["verdict"] for u in units).items())),
        "unit_verdicts": {u["ru_id"]: u["verdict"] for u in units},
        "evaluator_only": {
            "prompt": prompt.read_text() if prompt.exists() else None,
            "output": output.read_text() if output.exists() else None,
        },
    }


def read(out, run=None):
    """Every sealed run under `out` in its directory order (the schedule's),
    each with its judgments, and every judgment in its order. `run` keeps
    one run and its judgments."""
    root = Path(out)
    runs = [
        run_entry(sealed(d, "runs"))
        for d in (sorted((root / "runs").iterdir()) if (root / "runs").is_dir() else [])
    ]
    judgments = [
        judgment_entry(sealed(d, "judgments"))
        for d in (sorted((root / "judgments").iterdir()) if (root / "judgments").is_dir() else [])
    ]
    by_id = {r["run_id"]: r for r in runs}
    for j in judgments:
        if j["run"]["run_id"] in by_id:
            by_id[j["run"]["run_id"]]["judgments"].append(j["judgment_id"])
    if run is not None:
        runs = [r for r in runs if r["run_id"] == run]
        judgments = [j for j in judgments if j["run"]["run_id"] == run]
    return {"runs": runs, "judgments": judgments}
