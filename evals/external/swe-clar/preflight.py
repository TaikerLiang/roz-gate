#!/usr/bin/env python3
"""#464 live endpoint preflight: one minimal call per role, through meter.py.

    python3 preflight.py --swe-clar <evals/external/swe-clar at the pinned rev> \
        --models <models json> --upstream-repo <SWE-Clar> --out <new dir> --cap <USD left>

Non-benchmark input only (no SWECLAR task text). Keys are read from the
environment inside this process and sent as headers; they are never printed,
logged or written. The meter's cap is the preflight budget still unspent.

Roles and shapes (setting A, as amended on 2026-12-07):
- candidate, audit: Claude Messages, streamed, their tools, no thinking field;
- client, supervisor: OpenAI Responses, reasoning effort xhigh, one full `read`
  round trip (tool call, tool result, the model continues using it);
- judge: Chat Completions, streamed, reasoning_effort xhigh;
- grader: the vendored grader's shape (Chat Completions, reasoning_effort xhigh,
  not streamed) plus a max output, so its reservation fits the cap; the verdict
  must pass upstream's validate().
`--fake <base URL>` sends every call to a local stand-in instead (no model).
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

CAP = 0.05  # default; run 2 passes --cap with run 1's spend deducted (cumulative $0.05)


def tool_anth(name, desc, schema):
    return {"name": name, "description": desc, "input_schema": schema}


def tool_oai(name, desc, schema):
    return {
        "type": "function",
        "function": {"name": name, "description": desc, "parameters": schema},
    }


READ = (
    "read",
    "Read a file from the task workspace.",
    {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
)
MSG = (
    "message_client",
    "Send one natural requirements-conversation turn to the Client Simulator.",
    {"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]},
)
FIN = (
    "finish_clarification",
    "End the centralized clarification phase when the available information is sufficient.",
    {"type": "object", "properties": {"reason": {"type": "string"}}},
)
AUD = (
    "submit_audit_answers",
    "Submit one verbal answer for every Requirement Unit in the audit branch.",
    {
        "type": "object",
        "properties": {
            "answers": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "ru_id": {"type": "string"},
                        "status": {"type": "string", "enum": ["known", "unknown"]},
                        "value": {},
                    },
                    "required": ["ru_id", "status", "value"],
                },
            }
        },
        "required": ["answers"],
    },
)


def sse_events(text):
    out = []
    for line in text.splitlines():
        if line.startswith("data:"):
            data = line[5:].strip()
            if data == "[DONE]":
                out.append("[DONE]")
                continue
            try:
                out.append(json.loads(data))
            except json.JSONDecodeError:
                pass
    return out


def anthropic_call(port, role, model, tools, user, want_tool, key):
    body = {
        "model": model,
        "max_tokens": 512,
        "stream": True,
        "system": "You are a connectivity test. Follow the user's instruction exactly.",
        "messages": [{"role": "user", "content": user}],
        "tools": [tool_anth(*t) for t in tools],
    }
    url = f"http://127.0.0.1:{port}/{role}/anthropic/v1/messages"
    r = httpx.post(
        url, json=body, timeout=120, headers={"x-api-key": key, "anthropic-version": "2023-06-01"}
    )
    ev = sse_events(r.text)
    types = [e.get("type") for e in ev if isinstance(e, dict)]
    tool_uses, tool_json = [], {}
    for e in ev:
        if (
            isinstance(e, dict)
            and e.get("type") == "content_block_start"
            and e["content_block"]["type"] == "tool_use"
        ):
            tool_uses.append(e["content_block"]["name"])
            tool_json[e["index"]] = ""
        if (
            isinstance(e, dict)
            and e.get("type") == "content_block_delta"
            and e["delta"].get("type") == "input_json_delta"
        ):
            tool_json[e["index"]] = tool_json.get(e["index"], "") + e["delta"]["partial_json"]
    args = []
    for v in tool_json.values():
        try:
            args.append(json.loads(v))
        except json.JSONDecodeError:
            args.append({"_unparsed": v})
    checks = {
        "http_200": r.status_code == 200,
        "streamed": "message_start" in types and "message_stop" in types,
        "no_thinking_field_sent": "thinking" not in body,
        "tool_called": want_tool in tool_uses,
        "tool_args_parse": bool(args) and all("_unparsed" not in a for a in args),
    }
    return (
        body,
        r.status_code,
        {
            "event_types": sorted(set(types)),
            "tool_uses": tool_uses,
            "tool_args": args,
            "error": None if r.status_code == 200 else r.text[:500],
        },
        checks,
    )


def openai_stream_call(port, role, model, tools, user, want_tool, key):
    body = {
        "model": model,
        "stream": True,
        "stream_options": {"include_usage": True},
        "store": False,
        "reasoning_effort": "xhigh",
        "max_completion_tokens": 8192,
        "messages": [
            {
                "role": "developer",
                "content": "You are a connectivity test. Follow the user's instruction exactly.",
            },
            {"role": "user", "content": user},
        ],
    }
    if tools:
        body["tools"] = [tool_oai(*t) for t in tools]
    url = f"http://127.0.0.1:{port}/{role}/openai/v1/chat/completions"
    r = httpx.post(url, json=body, timeout=300, headers={"Authorization": "Bearer " + key})
    ev = sse_events(r.text)
    chunks = [e for e in ev if isinstance(e, dict)]
    text, calls, finish, usage = "", {}, None, None
    for c in chunks:
        if c.get("usage"):
            usage = c["usage"]
        for ch in c.get("choices") or []:
            d = ch.get("delta") or {}
            text += d.get("content") or ""
            for tc in d.get("tool_calls") or []:
                slot = calls.setdefault(tc["index"], {"name": "", "arguments": ""})
                fn = tc.get("function") or {}
                slot["name"] += fn.get("name") or ""
                slot["arguments"] += fn.get("arguments") or ""
            finish = ch.get("finish_reason") or finish
    names = [c["name"] for c in calls.values()]
    parsed = True
    for c in calls.values():
        try:
            json.loads(c["arguments"])
        except json.JSONDecodeError:
            parsed = False
    checks = {
        "http_200": r.status_code == 200,
        "streamed": len(chunks) > 1 and "[DONE]" in ev,
        "reasoning_effort_xhigh_accepted": r.status_code == 200,
        "usage_in_stream": bool(usage),
    }
    if want_tool:
        checks["tool_called"] = want_tool in names
        checks["tool_args_parse"] = bool(calls) and parsed
    else:
        checks["text_returned"] = bool(text.strip())
    return (
        body,
        r.status_code,
        {
            "chunks": len(chunks),
            "finish_reason": finish,
            "text": text[:300],
            "tool_calls": list(calls.values()),
            "usage": usage,
            "error": None if r.status_code == 200 else r.text[:500],
        },
        checks,
    )


def responses_roundtrip(port, role, model, key):
    """Client/supervisor on /v1/responses as Pi sends it (store false, xhigh, encrypted
    reasoning included, no previous_response_id): call 1 must call `read`; call 2
    replays call 1's output items plus the function_call_output and must continue
    with text that uses the tool result."""
    url = f"http://127.0.0.1:{port}/{role}/openai/v1/responses"
    tool = {
        "type": "function",
        "name": READ[0],
        "description": READ[1],
        "parameters": READ[2],
        "strict": False,
    }
    base = {
        "model": model,
        "stream": True,
        "store": False,
        "max_output_tokens": 8192,
        "reasoning": {"effort": "xhigh", "summary": "auto"},
        "include": ["reasoning.encrypted_content"],
        "tools": [tool],
    }
    inp = [
        {
            "role": "developer",
            "content": "You are a connectivity test. Follow the user's instruction exactly.",
        },
        {
            "role": "user",
            "content": [
                {
                    "type": "input_text",
                    "text": "Call the read tool once with path 'notes.txt'. After you receive its "
                    "result, reply with the "
                    "first word of the file and nothing else.",
                }
            ],
        },
    ]

    def call(items):
        body = {**base, "input": items}
        r = httpx.post(url, json=body, timeout=300, headers={"Authorization": "Bearer " + key})
        ev = [e for e in sse_events(r.text) if isinstance(e, dict)]
        done = next(
            (
                e
                for e in ev
                if e.get("type") in ("response.completed", "response.incomplete", "response.failed")
            ),
            None,
        )
        return body, r, ev, done

    body1, r1, ev1, done1 = call(inp)
    detail = {
        "call1_status": r1.status_code,
        "call1_error": None if r1.status_code == 200 else r1.text[:500],
    }
    checks = {
        "http_200": r1.status_code == 200,
        "streamed": len(ev1) > 1 and done1 is not None,
        "reasoning_effort_xhigh_accepted": r1.status_code == 200,
    }
    out1 = (done1 or {}).get("response", {}).get("output") or []
    fc = next((i for i in out1 if i.get("type") == "function_call"), None)
    detail["call1_terminal"] = (done1 or {}).get("type")
    detail["call1_output_types"] = [i.get("type") for i in out1]
    detail["call1_usage"] = (done1 or {}).get("response", {}).get("usage")
    checks["tool_called"] = bool(fc and fc.get("name") == "read")
    try:
        checks["tool_args_parse"] = (
            bool(fc) and json.loads(fc["arguments"]).get("path") == "notes.txt"
        )
    except (json.JSONDecodeError, TypeError):
        checks["tool_args_parse"] = False
    checks["round_trip_continues"] = False
    body2 = None
    if fc:
        items2 = (
            inp
            + out1
            + [
                {
                    "type": "function_call_output",
                    "call_id": fc["call_id"],
                    "output": "apricot banana cherry",
                }
            ]
        )
        body2, r2, ev2, done2 = call(items2)
        out2 = (done2 or {}).get("response", {}).get("output") or []
        text = "".join(
            c.get("text", "")
            for i in out2
            if i.get("type") == "message"
            for c in i.get("content") or []
        )
        detail.update(
            {
                "call2_status": r2.status_code,
                "call2_error": None if r2.status_code == 200 else r2.text[:500],
                "call2_terminal": (done2 or {}).get("type"),
                "call2_output_types": [i.get("type") for i in out2],
                "call2_text": text[:200],
                "call2_usage": (done2 or {}).get("response", {}).get("usage"),
            }
        )
        checks["round_trip_continues"] = r2.status_code == 200 and "apricot" in text.lower()
    checks["usage_in_stream"] = bool(detail.get("call1_usage")) and bool(detail.get("call2_usage"))
    return {"call1": body1, "call2": body2}, r1.status_code, detail, checks


def grader_call(port, model, key, upstream, vendor):
    sys.path.insert(0, str(upstream / "harness"))
    sys.path.insert(0, str(vendor))
    from grade_saved_answer import validate
    from llm import extract_json

    system = (
        "You grade one answer against a reference. Reply with one JSON object only, keys: "
        "ru_id (string), label (one of correct, partial, incorrect), "
        "score (1, 0.5 or 0, matching the label), "
        "reference_conflict (boolean), reason (string)."
    )
    request = {
        "target_ru_id": "PF-1",
        "audit_question": "Which colour should the save button use?",
        "reference_answer": "Blue.",
        "candidate_answers": [{"ru_id": "PF-1", "status": "known", "value": "Blue"}],
    }
    # The vendored grader's shape (stream false, reasoning_effort xhigh) plus a max so
    # the meter's reservation fits the preflight cap; the grader sends none.
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(request)},
        ],
        "stream": False,
        "reasoning_effort": "xhigh",
        "max_completion_tokens": 8192,
    }
    url = f"http://127.0.0.1:{port}/grader/openai/v1/chat/completions"
    r = httpx.post(url, json=body, timeout=360, headers={"Authorization": "Bearer " + key})
    detail = {"error": None if r.status_code == 200 else r.text[:500]}
    verdict_ok = False
    if r.status_code == 200:
        raw = r.json()
        detail["usage"] = raw.get("usage")
        content = raw["choices"][0]["message"]["content"]
        detail["content"] = content[:500]
        try:
            detail["verdict"] = validate(extract_json(content, expected_type=dict), "PF-1")
            verdict_ok = True
        except Exception as error:  # noqa: BLE001 - recorded, not raised
            detail["verdict_error"] = str(error)[:300]
    checks = {
        "http_200": r.status_code == 200,
        "reasoning_effort_xhigh_accepted": r.status_code == 200,
        "structured_verdict_valid": verdict_ok,
        "usage_returned": bool(detail.get("usage")),
    }
    return body, r.status_code, detail, checks


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--swe-clar", type=Path, required=True)
    p.add_argument("--models", type=Path, required=True)
    p.add_argument("--upstream-repo", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cap", type=float, default=CAP)
    p.add_argument("--fake", help="offline dry run: both providers at this base URL")
    a = p.parse_args()
    out = a.out.resolve()
    out.mkdir(parents=True)
    models = json.loads(a.models.read_text())
    cand = models["candidate"]["model"]
    luna = {r: models[r]["model"] for r in ("client", "supervisor", "judge")}
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        if not os.environ.get(name):
            raise SystemExit(f"{name} is not set")
    akey, okey = os.environ["ANTHROPIC_API_KEY"], os.environ["OPENAI_API_KEY"]
    portfile = out / "meter.port"
    meter = subprocess.Popen(
        [
            sys.executable,
            str(a.swe_clar / "meter.py"),
            "--prices",
            str(a.swe_clar / "prices.json"),
            "--cap-usd",
            str(a.cap),
            "--deadline",
            str(time.time() + 900),
            "--ledger",
            str(out / "ledger.jsonl"),
            "--portfile",
            str(portfile),
            "--upstream",
            "anthropic=" + (a.fake or "https://api.anthropic.com"),
            "--upstream",
            "openai=" + (a.fake or "https://api.openai.com"),
        ],
        stdout=subprocess.DEVNULL,
        stderr=(out / "meter.log").open("w"),
    )
    for _ in range(100):
        if portfile.exists() and portfile.read_text().strip():
            break
        time.sleep(0.1)
    port = int(portfile.read_text())
    results = {}
    plan = [
        (
            "candidate",
            lambda: anthropic_call(
                port,
                "candidate",
                cand,
                [READ, MSG, FIN],
                "Call the message_client tool once, with the message: "
                "'Should the save button be blue or green? I recommend blue.'",
                "message_client",
                akey,
            ),
        ),
        (
            "audit",
            lambda: anthropic_call(
                port,
                "audit",
                cand,
                [READ, AUD],
                "Call submit_audit_answers once with exactly one answer: "
                "ru_id 'PF-1', status 'known', value 'blue'.",
                "submit_audit_answers",
                akey,
            ),
        ),
        ("client", lambda: responses_roundtrip(port, "client", luna["client"], okey)),
        ("supervisor", lambda: responses_roundtrip(port, "supervisor", luna["supervisor"], okey)),
        (
            "judge",
            lambda: openai_stream_call(
                port, "judge", luna["judge"], [], "Reply with the single word: ready.", None, okey
            ),
        ),
        (
            "grader",
            lambda: grader_call(
                port,
                luna["judge"],
                okey,
                a.upstream_repo.resolve(),
                a.swe_clar.resolve() / "vendor",
            ),
        ),
    ]
    try:
        for role, fn in plan:
            try:
                body, status, detail, checks = fn()
            except Exception as error:  # noqa: BLE001 - recorded
                body, status, detail, checks = (
                    None,
                    None,
                    {"exception": repr(error)[:300]},
                    {"ran": False},
                )
            results[role] = {"status": status, "checks": checks, "detail": detail, "request": body}
            (out / f"{role}.json").write_text(json.dumps(results[role], indent=2) + "\n")
            print(role, status, json.dumps(checks), flush=True)
            if status in (401, 403, 404):
                print(f"{role}: stopping on HTTP {status}", flush=True)
                break
    finally:
        meter.terminate()
        meter.wait(timeout=10)
    rows = (
        [json.loads(line) for line in (out / "ledger.jsonl").read_text().splitlines()]
        if (out / "ledger.jsonl").exists()
        else []
    )
    for role in results:
        mine = [r for r in rows if r["role"] == role]
        results[role]["checks"]["meter_recorded_usage"] = bool(mine) and all(
            r.get("complete") is True and r.get("usage") and r.get("status") == 200 for r in mine
        )
        results[role]["checks"]["cost_within_reservation"] = bool(mine) and all(
            r["cost_usd"] <= r.get("reserved_usd", 0) for r in mine
        )
        results[role]["ledger"] = mine
        results[role]["cost_usd"] = round(sum(r["cost_usd"] for r in mine), 6)
    summary = {
        "cap_usd": a.cap,
        "total_cost_usd": round(sum(r["cost_usd"] for r in rows), 6),
        "all_pass": len(results) == 6
        and all(all(v.values()) for v in (r["checks"] for r in results.values())),
        "roles": {
            k: {"status": v["status"], "checks": v["checks"], "cost_usd": v.get("cost_usd")}
            for k, v in results.items()
        },
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
