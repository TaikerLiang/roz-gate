#!/usr/bin/env python3
"""Export, grade and aggregate one trial's clarification score (#464).

    python3 grade.py export    --trial <trial dir> --upstream-repo <SWE-Clar>
    python3 grade.py run       --trial <trial dir> --upstream-repo <SWE-Clar> --limits limits.json \
                               --model <judge model> --key-env <ENV> \
                               --base-url <https base, e.g. https://api.anthropic.com/v1>
    python3 grade.py aggregate --trial <trial dir>

Upstream ships the per-RU grader (`audit/grade_saved_answer.py`, the paper's
clarification score) but no exporter for its input. `export` builds one
request per requirement unit from the trial's saved audit answers, in the
shape upstream's tiered judge uses (`runtime/tiered_audit.py`):
target_ru_id, audit_question, reference_answer (upstream's own
`_reference_answer`), corresponding_tests (upstream's own `test_sources`)
and the whole candidate answer set.

The exporter reads the oracle, so it refuses a trial whose candidate stages
are not finished (cursor must be `coding.agent` or `completed` with an
`audit.completed` event). It runs in its own process, after the candidate's
last call.

`run` grades every request through `meter.py` (role `grader`) under
`limits.json`'s `grading_cap_usd_per_trial` and the same wall time as a
trial, then aggregates. `aggregate` scores correct 1 / partial 0.5 /
incorrect 0, averaged over the task's RUs; an RU flagged
`reference_conflict` is reported, not scored, as upstream requires.
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def session(trial):
    manifest = json.loads((trial / "manifest.json").read_text())
    return manifest, json.loads((trial / (manifest["session_id"] + ".json")).read_text())


def export(trial, upstream):
    manifest, run = session(trial)
    audits = [e for e in run.get("timeline", []) if e.get("kind") == "audit.completed"]
    if run.get("cursor") not in ("coding.agent", "completed") or not audits:
        raise SystemExit(
            f"trial not finished with stages 1 + 3 (cursor {run.get('cursor')!r}); "
            "refusing to read the oracle"
        )
    answers = audits[-1]["body"]["answers"]
    sys.path.insert(0, str(upstream / "harness"))
    from runtime.audit import _reference_answer
    from runtime.registry import load_registry
    from runtime.tiered_audit import test_sources

    task_root = upstream / "SWE-Clar/tasks" / manifest["task"]
    registry = load_registry(task_root)
    folder = trial / "grading" / "requests"
    folder.mkdir(parents=True, exist_ok=True)
    for slot in registry.slots:
        request = {
            "target_ru_id": slot.slot_id,
            "audit_question": slot.audit_question,
            "reference_answer": _reference_answer(slot),
            "corresponding_tests": test_sources(task_root, slot),
            "candidate_answers": answers,
        }
        (folder / (slot.slot_id + ".json")).write_text(
            json.dumps(request, indent=2, ensure_ascii=False) + "\n"
        )
    return sorted(folder.glob("*.json"))


def aggregate(trial):
    rows, conflicts = [], []
    for path in sorted((trial / "grading" / "judgments").glob("*.json")):
        verdict = json.loads(path.read_text())["verdict"]
        (conflicts if verdict["reference_conflict"] else rows).append(
            {"ru_id": verdict["ru_id"], "label": verdict["label"], "score": verdict["score"]}
        )
    expected = len(list((trial / "grading" / "requests").glob("*.json")))
    complete = len(rows) + len(conflicts) == expected and not conflicts
    result = {
        "rus": expected,
        "scored": len(rows),
        "reference_conflicts": conflicts,
        "task_score": round(sum(r["score"] for r in rows) / len(rows), 4) if rows else None,
        "complete": complete,
        "per_ru": rows,
    }
    (trial / "grading" / "score.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def run(args):
    from driver import KNOWN, cost_by_role, metered, start_meter

    requests = export(args.trial, args.upstream_repo)
    limits = json.loads(args.limits.read_text())
    if not limits.get("approved_by"):
        raise SystemExit("limits.json: approved_by is empty; no grading on unapproved limits")
    out = args.trial / "grading"
    judgments = out / "judgments"
    judgments.mkdir(exist_ok=True)
    upstreams = {**KNOWN, **dict(item.split("=", 1) for item in args.upstream)}
    deadline = time.time() + limits["wall_seconds_per_trial"]
    meter, port = start_meter(out, limits["grading_cap_usd_per_trial"], deadline, upstreams)
    base = metered(args.base_url, "grader", port)
    failures = []
    try:
        for request in requests:
            target = judgments / request.name
            if target.exists():
                continue
            left = deadline - time.time()
            if left <= 0:
                failures.append({"ru": request.stem, "error": "grading wall-time limit reached"})
                break
            try:
                done = subprocess.run(
                    [
                        sys.executable,
                        str(args.upstream_repo / "audit/grade_saved_answer.py"),
                        "--input",
                        str(request),
                        "--output",
                        str(target),
                        "--model",
                        args.model,
                        "--base-url",
                        base,
                        "--key-env",
                        args.key_env,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=left,
                )
            except subprocess.TimeoutExpired:
                failures.append({"ru": request.stem, "error": "grading wall-time limit reached"})
                break
            if done.returncode != 0:
                failures.append({"ru": request.stem, "error": (done.stderr or done.stdout)[-300:]})
    finally:
        meter.terminate()
        meter.wait(timeout=10)
    result = aggregate(args.trial)
    result["grader_cost"] = cost_by_role(out / "ledger.jsonl").get("grader", {})
    result["failures"] = failures
    (out / "score.json").write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {
                k: result[k]
                for k in ("rus", "scored", "task_score", "complete", "grader_cost", "failures")
            }
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["export", "run", "aggregate"])
    parser.add_argument("--trial", type=Path, required=True)
    parser.add_argument("--upstream-repo", type=Path)
    parser.add_argument("--limits", type=Path)
    parser.add_argument("--model")
    parser.add_argument("--base-url")
    parser.add_argument("--key-env")
    parser.add_argument("--upstream", action="append", default=[], help="provider=URL (tests only)")
    args = parser.parse_args()
    args.trial = args.trial.resolve()
    if args.upstream_repo:
        args.upstream_repo = args.upstream_repo.resolve()
    if args.command == "export":
        print(len(export(args.trial, args.upstream_repo)), "requests")
    elif args.command == "aggregate":
        print(json.dumps(aggregate(args.trial)))
    else:
        run(args)


if __name__ == "__main__":
    main()
