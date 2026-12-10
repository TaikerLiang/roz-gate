#!/usr/bin/env python3
"""Turn a live trial's session JSON into rows for probe_isolation's payload scan (#464).

    python3 scan_session.py <trial dir> <out.jsonl>

One row per candidate turn and per audit turn, built from upstream's own
`model_trace`: the system prompt plus every non-assistant message the model was
sent (user payload, tool results). Rows have probe_isolation's shape (role,
system, user_text, scan_text).

Supervisor-approved client replies are legitimate disclosure, so they are cut
out before the scan, but only as the reply records themselves: in a `user`
message whose text is upstream's JSON payload, a record with role `client` whose
message_id and content match a client reply already in the dialogue when that
call was made (candidate turns: replies before the turn; failed steps: replies
whose client step came first; audit: all). Its content becomes
`[approved-client-reply]`; nothing else in any input is touched, so a reply's
text elsewhere (a tool result, an earlier turn, another field, the system prompt)
is still scanned. Where provenance cannot be established (a client reply without
a unique message_id, a client record that is not a reply given before the call
(no or an unknown message_id, a later reply, other content), or a non-JSON user
message carrying a reply's text, raw or JSON-escaped), the limitation is
recorded, `provenance_complete` is false and the exit code is 1.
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

EXEMPT = "[approved-client-reply]"


def exempt(value, available, problems):
    """Replace, in a parsed payload, the content of every client message record
    whose message_id and content match an available reply. Any other client record
    (no message_id, an unknown or not yet given reply, or other content) has no
    reliable provenance: it is left as it is and recorded in problems.
    Returns (value, count)."""
    if isinstance(value, dict):
        content, mid = value.get("content"), value.get("message_id")
        if value.get("role") == "client":
            if mid in available and isinstance(content, str) and available[mid] == content:
                return {**value, "content": EXEMPT}, 1
            problems.append(f"client record {mid!r} is not a reply given before this call")
        out, n = {}, 0
        for k, v in value.items():
            out[k], c = exempt(v, available, problems)
            n += c
        return out, n
    if isinstance(value, list):
        out, n = [], 0
        for v in value:
            item, c = exempt(v, available, problems)
            out.append(item)
            n += c
        return out, n
    return value, 0


def user_text(text, available, problems):
    """A user payload with its available client-reply records exempted. Text that is
    not a JSON payload gets no exemption; if it carries an available reply's text
    (raw or JSON-escaped), the reply's provenance cannot be established and that is
    recorded in problems."""
    try:
        payload = json.loads(text)
    except ValueError:
        forms = {r for r in available.values()}
        forms |= {json.dumps(r, ensure_ascii=a)[1:-1] for r in available.values() for a in (0, 1)}
        if any(form in text for form in forms):
            problems.append("a user message that is not a JSON payload carries a reply's text")
        return text, 0
    payload, n = exempt(payload, available, problems)
    return (json.dumps(payload, ensure_ascii=False), n) if n else (text, 0)


def flatten(messages, available, problems):
    """The model's input text and the number of reply records exempted in it. Only
    `user` messages are exempted; tool results and every other input are kept."""
    parts, cut = [], 0
    for m in messages or []:
        if m.get("role") == "assistant":
            continue  # the model's own output, not its input
        c = m.get("content")
        texts = (
            [c]
            if isinstance(c, str)
            else [
                i["text"] for i in c or [] if isinstance(i, dict) and isinstance(i.get("text"), str)
            ]
        )
        for text in texts:
            if m.get("role") == "user":
                text, n = user_text(text, available, problems)
                cut += n
            parts.append(text)
    return "\n".join(parts), cut


def rows_of(run):
    msgs = run["dialogue"]["messages"]
    approved = [m for m in msgs if m.get("role") == "client" and m.get("content")]
    rows, cut, limitations = [], 0, []
    ids = [m.get("message_id") for m in approved]
    if not all(ids) or len(set(ids)) != len(ids):
        limitations.append("a client reply has no unique message_id")

    def add(role, trace, available):
        nonlocal cut
        if not trace:
            return
        problems = []
        text, n = flatten(trace.get("messages"), available, problems)
        limitations.extend(f"{role} call: {x}" for x in problems)
        cut += n
        system = (trace.get("request") or {}).get("system_prompt") or ""
        rows.append({"role": role, "system": system, "user_text": text, "scan_text": text})

    missing = []

    def required(role, trace, where, available):
        if isinstance(trace, dict) and trace:
            add(role, trace, available)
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

    def replies(n=None):
        """The first n client replies (all if n is None), by message_id."""
        return {m.get("message_id"): m["content"] for m in approved[:n]}

    candidates, seen = [], 0
    for m in msgs:  # a candidate turn was made before every later reply
        if m.get("role") == "client" and m.get("content"):
            seen += 1
        elif m.get("role") == "candidate":
            candidates.append(m)
            required(
                "candidate",
                m.get("model_trace"),
                f"candidate message {m.get('message_id')}",
                replies(seen),
            )
    audits = [e for e in run.get("timeline", []) if e.get("kind") == "audit.completed"]
    for e in audits:
        required(
            "audit", (e.get("body") or {}).get("model_trace"), "audit.completed event", replies()
        )
    for role, found in (("candidate", len(candidates)), ("audit", len(audits))):
        if found != expected[role]["succeeded"]:
            missing.append(
                f"{role}: {expected[role]['succeeded']} succeeded steps, {found} records"
            )
        for x in expected[role]["failed"]:
            before = steps[: steps.index(x)]
            answered = sum(
                (y.get("actor"), y.get("action_type"), y.get("status"))
                == ("client_agent", "client_answer", "succeeded")
                for y in before
            )
            required(
                role,
                (x.get("output") or {}).get("model_trace"),
                f"failed step {x.get('step_id')}",
                replies(answered),
            )
    stats = {
        "candidate_rows": sum(r["role"] == "candidate" for r in rows),
        "audit_rows": sum(r["role"] == "audit" for r in rows),
        "expected_candidate_calls": expected["candidate"]["succeeded"]
        + len(expected["candidate"]["failed"]),
        "expected_audit_calls": expected["audit"]["succeeded"] + len(expected["audit"]["failed"]),
        "missing_traces": missing,
        "coverage_complete": not missing,
        "provenance_limitations": limitations,
        "provenance_complete": not limitations,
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
    return 0 if stats["coverage_complete"] and stats["provenance_complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
