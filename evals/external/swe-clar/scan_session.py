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

    for m in msgs:
        if m.get("role") != "client":
            add("candidate", m.get("model_trace"))
    for e in run.get("timeline", []):
        if e.get("kind") == "audit.completed":
            add("audit", e["body"].get("model_trace"))
    stats = {
        "candidate_rows": sum(r["role"] == "candidate" for r in rows),
        "audit_rows": sum(r["role"] == "audit" for r in rows),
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


if __name__ == "__main__":
    main()
