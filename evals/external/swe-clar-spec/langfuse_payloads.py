"""Langfuse payload files for the pilot (#479, PR 4): one trace per run and
one per judgment, written to disk and sent nowhere.

    langfuse_payloads.write(out, dest)   # dest/NN-<name>.json, dest/index.json
    spec_eval.py export --out <dir> --to <new dir>

Read from the execution history (`history.read`, so every directory is
verified first and a changed one refuses the whole export) and shaped with
`evals/replay/export_langfuse.py`'s own helpers (`span`, `attr`, `hid`,
`otlp_batches`), unchanged, so a file's `payloads` are the OTLP/HTTP bodies
and its `scores` the score bodies that exporter's `send` would post. This
module has no network code: a send is a separate, approved step. That
exporter is loaded by its path and is not in the protocol freeze (it
imports the replay harness, whose changes have nothing to do with a run
here); `exporter.json` records the sha256 of the copy that made the files.

- A run's trace: the root span is the run (session = the task; tags task,
  arm, outcome; output = its outcome record); a generation per candidate
  call (its prompt, its answer, the reported model, usage, session, error);
  a span per exchange (the candidate's text asked, the released reply as
  output) with a generation per Client and Supervisor call under it; the
  traceback of a run that ended on an exception. Scores: `outcome`,
  `artifact_files`, `calls`.
- A judgment's trace: the root span is the judgment (session = the task,
  linked to its run's trace id), a generation for the judge call. Scores:
  `status` and one count per verdict.

**Text only the evaluator saw never leaves as text**: the Client's drafts,
the Supervisor's reviews, the policy's decision record, the judge's prompt
and output are each replaced by `{"sha256", "length"}` (bytes, UTF-8).

**Times.** A run records its start and end, and each call its measured wall
seconds, not its start time: the spans are laid out one after another from
the run's start by those seconds, and the trace says so
(`timing: laid_out`). Ids derive from the run and judgment ids, so the same
history always gives the same files, byte for byte.
"""

import hashlib
import importlib.util
import json
from datetime import datetime
from pathlib import Path

import history

REPLAY_EXPORTER = Path(__file__).resolve().parent.parent.parent / "replay" / "export_langfuse.py"
LAID_OUT = "laid_out: from the run's start by each call's measured wall seconds"
USAGE = {"input_tokens": "input", "output_tokens": "output"}


def exporter():
    """`evals/replay/export_langfuse.py`, loaded by its path."""
    spec = importlib.util.spec_from_file_location("replay_export_langfuse", REPLAY_EXPORTER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sealed(value):
    """What leaves of a text only the evaluator saw: its sha256 and length."""
    if value is None:
        return None
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
    data = text.encode("utf-8")
    return {"sha256": hashlib.sha256(data).hexdigest(), "length": len(data)}


def plain(field):
    """A labelled telemetry field's value."""
    return field.get("value") if isinstance(field, dict) and "class" in field else field


def judge_model(model):
    """The model the judge reported, else the one asked for."""
    if isinstance(model, dict) and "requested" in model:
        return plain(model.get("reported")) or model["requested"]
    return plain(model)


def ns(iso):
    return int(datetime.fromisoformat(iso).timestamp()) * 10**9


def seconds(call):
    wall = plain(((call or {}).get("timing") or {}).get("wall_seconds"))
    return int(float(wall or 0) * 10**9)


def usage_details(usage):
    out = {}
    for key, field in (usage or {}).items():
        value = plain(field)
        if isinstance(value, int) and not isinstance(value, bool):
            out[USAGE.get(key, key)] = value
    return json.dumps(out, sort_keys=True)


def generation(lf, trace_id, span_id, name, start, call, parent, given, said, model=None):
    end = start + seconds(call)
    error = (call or {}).get("error")
    attrs = [
        ("langfuse.observation.type", "generation"),
        ("langfuse.observation.model.name", model or plain((call or {}).get("reported_model"))),
        ("langfuse.observation.usage_details", usage_details((call or {}).get("usage"))),
        ("langfuse.observation.input", given),
        ("langfuse.observation.output", said),
        ("langfuse.observation.metadata.session_id", (call or {}).get("session_id")),
        ("langfuse.observation.metadata.cli_version", plain((call or {}).get("cli_version"))),
        ("langfuse.observation.metadata.usage", json.dumps((call or {}).get("usage"))),
        ("langfuse.observation.metadata.timing", json.dumps((call or {}).get("timing"))),
    ]
    level = "ERROR" if error else None
    return lf.span(trace_id, span_id, name, start, end, attrs, parent, level, error), end


def run_trace(lf, run):
    trace_id = lf.hid(32, "spec479", "run", run["run_id"])
    root = lf.hid(16, "root", trace_id)
    start = t = ns(run["started"])
    spans = []
    for event in run["events"]:
        if event["kind"] == "candidate_call":
            sid = lf.hid(16, "call", trace_id, event["n"])
            name = "candidate call %d" % event["n"]
            s, t = generation(
                lf, trace_id, sid, name, t, event, root, lf.js(event["prompt"] or ""),
                lf.js(event["response"] or ""),
            )  # fmt: skip
            spans.append(s)
        elif event["kind"] in ("exchange", "partial_exchange"):
            sid = lf.hid(16, event["kind"], trace_id, event["question_id"])
            begun, inner = t, []
            for a in event["attempts"]:
                for role in ("client", "supervisor"):
                    if role not in a:
                        continue
                    gid = lf.hid(16, role, sid, a["attempt"])
                    only = a["evaluator_only"]
                    given = json.dumps({"evaluator_only": sealed(only)})
                    said = json.dumps({k: sealed(v) for k, v in only.items()})
                    name = "%s attempt %d" % (role, a["attempt"])
                    g, t = generation(lf, trace_id, gid, name, t, a[role], sid, given, said)
                    inner.append(g)
            decision = event["decision"] or {}
            spans.append(
                lf.span(
                    trace_id,
                    sid,
                    "%s %s" % (event["kind"], event["question_id"]),
                    begun,
                    t,
                    [
                        ("langfuse.observation.type", "span"),
                        ("langfuse.observation.input", lf.js(event["asked"] or "")),
                        (
                            "langfuse.observation.output",
                            lf.js(decision.get("final_response") or ""),
                        ),
                        ("langfuse.observation.metadata.source", decision.get("source")),
                        ("langfuse.observation.metadata.decision", json.dumps(sealed(decision))),
                        ("langfuse.observation.metadata.origin", json.dumps(event["origin"])),
                        ("langfuse.observation.metadata.ended", json.dumps(event["ended"])),
                        ("langfuse.observation.metadata.placed", event.get("placed")),
                    ],
                    root,
                )  # fmt: skip
            )
            spans += inner
        elif event["kind"] == "error":
            sid = lf.hid(16, "error", trace_id)
            attrs = [("langfuse.observation.type", "event"),
                     ("langfuse.observation.output", lf.js(event["text"]))]  # fmt: skip
            spans.append(lf.span(trace_id, sid, "error", t, t, attrs, root, "ERROR"))
    outcome = run["outcome"]
    end = max(t, ns(run["ended"])) if run.get("ended") else t
    spans.insert(0, lf.span(trace_id, root, run["run_id"], start, end, [
        ("langfuse.trace.name", run["run_id"]),
        ("langfuse.session.id", run["task"]),
        ("langfuse.trace.tags", [run["task"], run["arm"], outcome["outcome"]]),
        ("langfuse.trace.output", lf.js(outcome)),
        ("langfuse.trace.metadata.arm", run["arm"]),
        ("langfuse.trace.metadata.candidate_model", run["candidate_model"]),
        ("langfuse.trace.metadata.protocol", json.dumps(run["protocol"], sort_keys=True)),
        ("langfuse.trace.metadata.judgments", json.dumps(run["judgments"])),
        ("langfuse.trace.metadata.timing", LAID_OUT),
    ]))  # fmt: skip
    scores = [
        score(lf, trace_id, "outcome", outcome["outcome"], "CATEGORICAL", outcome.get("reason")),
        score(lf, trace_id, "artifact_files", outcome.get("artifact_files", 0), "NUMERIC"),
        score(lf, trace_id, "calls", outcome.get("calls", 0), "NUMERIC"),
    ]
    return trace_id, spans, scores


def judgment_trace(lf, judgment):
    trace_id = lf.hid(32, "spec479", "judgment", judgment["judgment_id"])
    root = lf.hid(16, "root", trace_id)
    run = judgment["run"]
    start = ns(judgment["started"])
    call = {k: judgment.get(k) for k in ("usage", "timing", "error", "cli_version")}
    only = judgment["evaluator_only"]
    g, t = generation(
        lf, trace_id, lf.hid(16, "judge", trace_id), "judge", start, call, root,
        json.dumps({"prompt": sealed(only["prompt"])}),
        json.dumps({"output": sealed(only["output"])}),
        model=judge_model(judgment["judge_model"]),
    )  # fmt: skip
    end = max(t, ns(judgment["ended"])) if judgment.get("ended") else t
    name = "judgment %s" % judgment["judgment_id"]
    root_span = lf.span(trace_id, root, name, start, end, [
        ("langfuse.trace.name", name),
        ("langfuse.session.id", run.get("task")),
        ("langfuse.trace.tags", [run.get("task"), "judgment", judgment["status"]]),
        ("langfuse.trace.metadata.run_id", run.get("run_id")),
        ("langfuse.trace.metadata.run_trace_id", lf.hid(32, "spec479", "run", run.get("run_id"))),
        ("langfuse.trace.metadata.explicit", judgment["explicit"]),
        ("langfuse.trace.metadata.problems", json.dumps(judgment["problems"])),
        ("langfuse.trace.metadata.integrity_violation", str(judgment["integrity_violation"])),
        ("langfuse.trace.metadata.timing", LAID_OUT),
    ])  # fmt: skip
    scores = [score(lf, trace_id, "status", judgment["status"], "CATEGORICAL", judgment["error"])]
    scores += [
        score(lf, trace_id, "verdict:%s" % v, n, "NUMERIC") for v, n in judgment["verdicts"].items()
    ]
    return trace_id, [root_span, g], scores


def score(lf, trace_id, name, value, dtype, comment=None):
    return {"id": lf.hid(32, "score", trace_id, name), "traceId": trace_id, "name": name,
            "value": value, "dataType": dtype, "comment": comment or None}  # fmt: skip


def write(out, dest, run=None):
    """The payload files of every run and judgment under `out` (or one run
    and its judgments), in a new directory `dest`. Returns the index."""
    h = history.read(out, run=run)  # refuses before anything is written
    lf = exporter()
    traces = [("run", r["run_id"], run_trace(lf, r)) for r in h["runs"]]
    traces += [("judgment", j["judgment_id"], judgment_trace(lf, j)) for j in h["judgments"]]
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=False)
    index = []
    for n, (kind, ident, (trace_id, spans, scores)) in enumerate(traces, 1):
        name = "%02d-%s-%s.json" % (n, kind, ident)
        body = {"trace_id": trace_id, "payloads": lf.otlp_batches(spans), "scores": scores}
        with open(dest / name, "x") as f:
            f.write(json.dumps(body, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
        index.append({"file": name, "kind": kind, "id": ident, "trace_id": trace_id,
                      "spans": len(spans), "scores": len(scores)})  # fmt: skip
    with open(dest / "index.json", "x") as f:
        f.write(json.dumps(index, indent=1) + "\n")
    copy = hashlib.sha256(REPLAY_EXPORTER.read_bytes()).hexdigest()
    with open(dest / "exporter.json", "x") as f:
        f.write(json.dumps({"evals/replay/export_langfuse.py": copy}, indent=1) + "\n")
    return index
