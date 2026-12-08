#!/usr/bin/env python3
"""Turn a live trial's session JSON into rows for probe_isolation's payload scan (#464).

    python3 scan_session.py <trial dir> <out.jsonl>

One row per candidate turn and per audit turn, built from upstream's own
`model_trace`: the system prompt plus every non-assistant message the model was
sent (user payload, tool results). Rows have probe_isolation's shape (role,
system, user_text, scan_text).

Supervisor-approved client replies are legitimate disclosure, so each client
message's text (raw and JSON-escaped once or twice) is cut out before the scan.
The counts go to `<out>.stats.json`.

Coverage is checked against the session's own step records, independently of the
rows: every candidate step (`coding_agent`/`candidate_action`) and audit step
(`audit_agent`/`audit_answer`) is a model call whose input must be scanned. A
succeeded candidate step must have its candidate message with a `model_trace`, a
succeeded audit step its `audit.completed` event with one, and a failed step its
trace in the step output. Client messages and every other timeline event
legitimately carry no trace. Any required trace that is missing makes
`coverage_complete` false and the exit code 1 (the rows are still written).
"""

import json
import sys
from pathlib import Path


def flatten(messages):
    parts = []
    for m in messages or []:
        if m.get("role") == "assistant":
            continue  # the model's own output, not its input
        c = m.get("content")
        if isinstance(c, str):
            parts.append(c)
        else:
            for item in c or []:
                if isinstance(item, dict) and isinstance(item.get("text"), str):
                    parts.append(item["text"])
    return "\n".join(parts)


def rows_of(run):
    msgs = run["dialogue"]["messages"]
    approved = [m["content"] for m in msgs if m.get("role") == "client" and m.get("content")]
    forms = set()
    for text in approved:
        once = json.dumps(text)[1:-1]
        forms.update((text, once, json.dumps(once)[1:-1]))
    forms = sorted((f for f in forms if f), key=len, reverse=True)
    rows, cut = [], 0

    def add(role, trace):
        nonlocal cut
        if not trace:
            return
        text = flatten(trace.get("messages"))
        for f in forms:
            n = text.count(f)
            if n:
                cut += n
                text = text.replace(f, " [approved-client-reply] ")
        system = (trace.get("request") or {}).get("system_prompt") or ""
        rows.append({"role": role, "system": system, "user_text": text, "scan_text": text})

    missing = []

    def required(role, trace, where):
        if isinstance(trace, dict) and trace:
            add(role, trace)
        else:
            missing.append(where)

    steps = run.get("steps") or []
    kinds = {
        "candidate": ("coding_agent", "candidate_action"),
        "audit": ("audit_agent", "audit_answer"),
    }
    expected = {}
    for role, (actor, action) in kinds.items():
        mine = [x for x in steps if (x.get("actor"), x.get("action_type")) == (actor, action)]
        expected[role] = {
            "succeeded": sum(x.get("status") == "succeeded" for x in mine),
            "failed": [x for x in mine if x.get("status") != "succeeded"],
        }
    candidates = [m for m in msgs if m.get("role") == "candidate"]
    for m in candidates:
        required("candidate", m.get("model_trace"), f"candidate message {m.get('message_id')}")
    audits = [e for e in run.get("timeline", []) if e.get("kind") == "audit.completed"]
    for e in audits:
        required("audit", (e.get("body") or {}).get("model_trace"), "audit.completed event")
    for role, found in (("candidate", len(candidates)), ("audit", len(audits))):
        if found != expected[role]["succeeded"]:
            missing.append(
                f"{role}: {expected[role]['succeeded']} succeeded steps, {found} records"
            )
        for x in expected[role]["failed"]:
            required(
                role, (x.get("output") or {}).get("model_trace"), f"failed step {x.get('step_id')}"
            )
    stats = {
        "candidate_rows": sum(r["role"] == "candidate" for r in rows),
        "audit_rows": sum(r["role"] == "audit" for r in rows),
        "expected_candidate_calls": expected["candidate"]["succeeded"]
        + len(expected["candidate"]["failed"]),
        "expected_audit_calls": expected["audit"]["succeeded"] + len(expected["audit"]["failed"]),
        "missing_traces": missing,
        "coverage_complete": not missing,
        "approved_client_replies": len(approved),
        "approved_spans_cut": cut,
    }
    return rows, stats


def main():
    trial, out = Path(sys.argv[1]), Path(sys.argv[2])
    manifest = json.loads((trial / "manifest.json").read_text())
    run = json.loads((trial / (manifest["session_id"] + ".json")).read_text())
    rows, stats = rows_of(run)
    out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    out.with_suffix(".stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats))
    return 0 if stats["coverage_complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
