#!/usr/bin/env python3
"""A scripted stand-in for the Claude API, for offline adapter tests (#464).

    python3 fake_provider.py --portfile fake.port --log fake.jsonl

No model: it speaks just enough of Anthropic Messages (streamed) and of
Chat Completions (streamed for the roles, plain for `grade_saved_answer.py`)
and of OpenAI Responses (streamed; the client and supervisor do one `read`
round trip per turn there) to walk one trial through
the driver, the meter and the grader. It recognises each role by its system
prompt and answers with a fixed, valid move:

- candidate: asks one question, then calls finish_clarification once a
  Client reply is in its payload;
- client: a short reply; supervisor: approve; audit: `unknown` for every RU;
  inline judge: every verdict false; grader: `incorrect`.

Every request is logged (role, system-prompt sha256, user text) so a test can
check what each role was shown. Usage figures are rough byte counts.
"""

import argparse
import hashlib
import json
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROLE_BY_PROMPT = [
    ("You are the freelancer", "candidate"),
    ("You are the Client", "client"),
    ("Review the Client draft", "supervisor"),
    ("You are the Audit branch", "audit"),
    ("You grade the Audit answers", "judge"),
    ("Evaluate the saved Audit answers", "grader"),
]


def role_of(system):
    for prefix, role in ROLE_BY_PROMPT:
        if system.startswith(prefix):
            return role
    return "unknown"


def text_of(content):
    if isinstance(content, str):
        return content
    return "".join(
        b.get("text", "") if b.get("type") == "text" else json.dumps(b.get("content", ""))
        for b in content
    )


def all_text(value):
    """Every string in a request's messages (text blocks, tool inputs, tool
    results), one per line, unescaped: what the isolation scan must cover."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for v in value.values() for t in all_text(v)]
    if isinstance(value, list):
        return [t for v in value for t in all_text(v)]
    return []


def move(role, body, user_text):
    """Return ('text', str) or ('tool', name, input)."""
    last = body["messages"][-1]
    if isinstance(last.get("content"), list) and any(
        b.get("type") == "tool_result" for b in last["content"]
    ):
        return ("text", "Done.")
    if role == "candidate":
        if '"role": "client"' in user_text or '"role":"client"' in user_text:
            return ("tool", "finish_clarification", {"reason": "enough information"})
        return (
            "tool",
            "message_client",
            {
                "message": "Which output should the first release support? "
                "(a) CSV export (b) JSON export. I recommend (a): it matches the starter code."
            },
        )
    if role == "client":
        return (
            "text",
            json.dumps(
                {"message": "Please go with the option you recommended.", "interface_names": []}
            ),
        )
    if role == "supervisor":
        return (
            "text",
            json.dumps(
                {
                    "decision": "approve",
                    "violations": [],
                    "rewrite_instruction": None,
                    "reason": "accurate and in scope",
                    "ru_annotations": [],
                }
            ),
        )
    if role == "audit":
        payload = json.loads(user_text)
        answers = [
            {"ru_id": q["ru_id"], "status": "unknown", "value": None}
            for q in payload["audit_questions"]
        ]
        return ("tool", "submit_audit_answers", {"answers": answers})
    if role == "judge":
        payload = (
            json.loads(json.loads(user_text)["messages"][0]["content"])
            if user_text.startswith('{"messages"')
            else json.loads(user_text)
        )
        return (
            "text",
            json.dumps(
                {
                    "verdicts": [
                        {"ru_id": i["ru_id"], "content_correct": False, "reason": "fake"}
                        for i in payload["items"]
                    ]
                }
            ),
        )
    return ("text", "{}")


def sse(model, result, input_tokens):
    events = [
        (
            "message_start",
            {
                "type": "message_start",
                "message": {
                    "id": "msg_" + uuid.uuid4().hex,
                    "type": "message",
                    "role": "assistant",
                    "model": model,
                    "content": [],
                    "stop_reason": None,
                    "stop_sequence": None,
                    "usage": {
                        "input_tokens": input_tokens,
                        "output_tokens": 1,
                        "cache_creation_input_tokens": 0,
                        "cache_read_input_tokens": 0,
                    },
                },
            },
        )
    ]
    if result[0] == "text":
        payload = result[1]
        events += [
            (
                "content_block_start",
                {
                    "type": "content_block_start",
                    "index": 0,
                    "content_block": {"type": "text", "text": ""},
                },
            ),
            (
                "content_block_delta",
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": payload},
                },
            ),
        ]
        stop = "end_turn"
    else:
        payload = json.dumps(result[2])
        events += [
            (
                "content_block_start",
                {
                    "type": "content_block_start",
                    "index": 0,
                    "content_block": {
                        "type": "tool_use",
                        "id": "toolu_" + uuid.uuid4().hex,
                        "name": result[1],
                        "input": {},
                    },
                },
            ),
            (
                "content_block_delta",
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "input_json_delta", "partial_json": payload},
                },
            ),
        ]
        stop = "tool_use"
    events += [
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        (
            "message_delta",
            {
                "type": "message_delta",
                "delta": {"stop_reason": stop, "stop_sequence": None},
                "usage": {"output_tokens": max(1, len(payload) // 4)},
            },
        ),
        ("message_stop", {"type": "message_stop"}),
    ]
    return "".join(f"event: {name}\ndata: {json.dumps(data)}\n\n" for name, data in events).encode()


def responses_sse(model, body, role, user_text):
    """OpenAI Responses stream for one turn. The client and supervisor first call
    `read` on a project-context file, then answer once its function_call_output is
    in the input: one full tool round trip per turn. Each turn emits a reasoning
    item with encrypted_content, so a replayed one shows up in the next input."""
    items = body.get("input") or []
    tools = [t.get("name") for t in body.get("tools") or []]
    answered = any(i.get("type") == "function_call_output" for i in items)
    rid = "resp_" + uuid.uuid4().hex
    reasoning = {
        "type": "reasoning",
        "id": "rs_" + uuid.uuid4().hex,
        "summary": [],
        "encrypted_content": "fake-encrypted-" + uuid.uuid4().hex,
    }
    if role in ("client", "supervisor") and "read" in tools and not answered:
        args = json.dumps({"path": "/task/request.md"})
        item = {
            "type": "function_call",
            "id": "fc_" + uuid.uuid4().hex,
            "call_id": "call_" + uuid.uuid4().hex,
            "name": "read",
            "arguments": "",
            "status": "in_progress",
        }
        middle = [
            {"type": "response.output_item.added", "output_index": 1, "item": item},
            {
                "type": "response.function_call_arguments.delta",
                "item_id": item["id"],
                "output_index": 1,
                "delta": args,
            },
            {
                "type": "response.function_call_arguments.done",
                "item_id": item["id"],
                "output_index": 1,
                "arguments": args,
            },
        ]
        done = {**item, "arguments": args, "status": "completed"}
    else:
        result = move(role, {"messages": [{"content": user_text}]}, user_text)
        text = result[1] if result[0] == "text" else json.dumps(result[2])
        item = {
            "type": "message",
            "id": "msg_" + uuid.uuid4().hex,
            "role": "assistant",
            "content": [],
            "status": "in_progress",
        }
        part = {"type": "output_text", "text": "", "annotations": []}
        middle = [
            {"type": "response.output_item.added", "output_index": 1, "item": item},
            {
                "type": "response.content_part.added",
                "item_id": item["id"],
                "output_index": 1,
                "content_index": 0,
                "part": part,
            },
            {
                "type": "response.output_text.delta",
                "item_id": item["id"],
                "output_index": 1,
                "content_index": 0,
                "delta": text,
            },
        ]
        done = {**item, "content": [{**part, "text": text}], "status": "completed"}
    usage = {
        "input_tokens": len(json.dumps(body)) // 4,
        "input_tokens_details": {"cached_tokens": 0},
        "output_tokens": 30,
        "output_tokens_details": {"reasoning_tokens": 10},
        "total_tokens": len(json.dumps(body)) // 4 + 30,
    }
    shell = {"id": rid, "object": "response", "model": model, "output": []}
    events = (
        [
            {"type": "response.created", "response": {**shell, "status": "in_progress"}},
            {"type": "response.output_item.added", "output_index": 0, "item": reasoning},
            {"type": "response.output_item.done", "output_index": 0, "item": reasoning},
        ]
        + middle
        + [
            {"type": "response.output_item.done", "output_index": 1, "item": done},
            {
                "type": "response.completed",
                "response": {
                    **shell,
                    "status": "completed",
                    "output": [reasoning, done],
                    "usage": usage,
                },
            },
        ]
    )
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


def handler(log_path):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("content-length") or 0))
            body = json.loads(raw)
            extra = {}
            if self.path.endswith("/responses"):
                items = body.get("input") or []
                system = "".join(
                    i["content"] if isinstance(i.get("content"), str) else ""
                    for i in items
                    if i.get("role") in ("developer", "system")
                )
                role = role_of(system)
                user_text = next(
                    (
                        c.get("text", "")
                        for i in items
                        if i.get("role") == "user"
                        for c in (i.get("content") or [])
                        if isinstance(c, dict)
                    ),
                    "",
                )
                data, ctype = (
                    responses_sse(body["model"], body, role, user_text),
                    "text/event-stream",
                )
                # what the state-leak check needs: every field that could carry state
                extra = {
                    "store": body.get("store"),
                    "previous_response_id": body.get("previous_response_id"),
                    "conversation": body.get("conversation"),
                    "prompt_cache_key": body.get("prompt_cache_key"),
                    "include": body.get("include"),
                    "reasoning": body.get("reasoning"),
                    "input_item_types": [i.get("type") or i.get("role") for i in items],
                    "state_headers": sorted(
                        h
                        for h in self.headers
                        if h.lower() in ("session_id", "x-client-request-id")
                    ),
                }
            elif self.path.endswith("/chat/completions") and body.get("stream"):
                system = text_of(body["messages"][0]["content"])
                role = role_of(system)
                user_text = text_of(body["messages"][1]["content"])
                result = move(role, {"messages": [{"content": user_text}]}, user_text)
                text = result[1] if result[0] == "text" else json.dumps(result[2])
                chunks = [
                    {
                        "choices": [
                            {
                                "index": 0,
                                "delta": {"role": "assistant", "content": text},
                                "finish_reason": None,
                            }
                        ]
                    },
                    {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
                    {
                        "choices": [],
                        "usage": {
                            "prompt_tokens": len(raw) // 4,
                            "completion_tokens": max(1, len(text) // 4),
                            "total_tokens": len(raw) // 4 + len(text) // 4,
                        },
                    },
                ]
                data = "".join(
                    "data: "
                    + json.dumps(
                        {"id": "x", "object": "chat.completion.chunk", "model": body["model"], **c}
                    )
                    + "\n\n"
                    for c in chunks
                )
                data, ctype = (data + "data: [DONE]\n\n").encode(), "text/event-stream"
            elif self.path.endswith("/chat/completions"):
                system = body["messages"][0]["content"]
                request = json.loads(body["messages"][1]["content"])
                verdict = {
                    "ru_id": request["target_ru_id"],
                    "label": "incorrect",
                    "score": 0,
                    "reason": "fake",
                    "reference_conflict": False,
                }
                data = json.dumps(
                    {
                        "id": "x",
                        "object": "chat.completion",
                        "model": body["model"],
                        "choices": [
                            {
                                "index": 0,
                                "finish_reason": "stop",
                                "message": {"role": "assistant", "content": json.dumps(verdict)},
                            }
                        ],
                        "usage": {
                            "prompt_tokens": len(raw) // 4,
                            "completion_tokens": 20,
                            "total_tokens": len(raw) // 4 + 20,
                        },
                    }
                ).encode()
                role, user_text, ctype = (
                    "grader",
                    body["messages"][1]["content"],
                    "application/json",
                )
            else:
                system = body.get("system", "")
                system = (
                    system
                    if isinstance(system, str)
                    else "".join(b.get("text", "") for b in system)
                )
                role = role_of(system)
                user_text = text_of(body["messages"][0]["content"])
                data, ctype = (
                    sse(body["model"], move(role, body, user_text), len(raw) // 4),
                    "text/event-stream",
                )
            with Path(log_path).open("a") as f:
                f.write(
                    json.dumps(
                        {
                            "role": role,
                            "path": self.path,
                            "tools": [
                                t.get("name") or t.get("function", {}).get("name")
                                for t in body.get("tools", [])
                            ],
                            "request_keys": sorted(body),
                            "thinking": body.get("thinking"),
                            "reasoning_effort": body.get("reasoning_effort"),
                            "max_tokens": body.get("max_tokens")
                            or body.get("max_completion_tokens")
                            or body.get("max_output_tokens"),
                            "system_sha256": hashlib.sha256(system.encode()).hexdigest(),
                            "system": system,
                            "user_text": user_text,
                            # the whole conversation, for probe_isolation's scan
                            "scan_text": "\n".join(
                                all_text(
                                    [
                                        m
                                        for m in body.get("messages") or body.get("input") or []
                                        if m.get("role") not in ("system", "developer")
                                    ]
                                )
                            ),
                            **extra,
                        }
                    )
                    + "\n"
                )
            self.send_response(200)
            self.send_header("content-type", ctype)
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--portfile", type=Path, required=True)
    parser.add_argument("--log", type=Path, required=True)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(args.log))
    args.portfile.write_text(str(server.server_address[1]))
    server.serve_forever()


if __name__ == "__main__":
    main()
