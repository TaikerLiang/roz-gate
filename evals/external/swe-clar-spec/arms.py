"""One generation run of one arm (#479, issue § 5): A direct, B native
clarification, C the plugin (`drive_c.py`), O the reference requirements
upfront. One sandbox, one workspace, one run directory.

    outcome = arms.run(spec, ctx, box, candidate, limits, run_dir, ...)

`spec` is the schedule's entry (`run_id`, `task`, `arm`), `ctx` the task's
context (`task_context.load`), `box` the sandbox, `candidate` the model, the
extra CLI arguments and the variables its process gets by name.

Every run ends in exactly one outcome and keeps its history whatever it is:
the raw events of every call, the dialogue, the files the candidate left as
its specification (`bundle.collect`), `outcome.json`, and the seal.

    completed       a specification was delivered (C: `spec.md` and
                    `technical-spec.md`, and `spec-status.md` says `reviewed`)
    no_artifact     the run ended well and left no specification file
    agent_failed    a candidate call failed (`reason`: the adapter's error class)
    timeout         a call's limit or the run's wall limit
    dialogue_ended  B and C: the Client's side ended on a terminal error, the
                    question limit included
    round_limit     B and C: the run's candidate calls ran out
    boundary_violation  a path outside `specification/` changed (C: but the
                    request, the intake record and `.claude/`)
    infrastructure  the sandbox failed, or the specification could not be
                    fetched; nothing is retried
    blocked, protocol_failure, invalid   C only: `drive_c.py`

The three texts below are protocol text. Arms A, B and O get the same
delivery sentence. Arm B gets upstream's clarification prompt unchanged, and
`RELAY` before the delivery sentence: upstream's prompt names two tools that
do not exist under `claude -p`, and `RELAY` says what stands for each. The
driver relays (`clarify`, arm B's and each of arm C's two sessions'): the
text that ends a turn goes to `Dialogue.ask`, unchanged, and the released
reply resumes the same session. Nothing of the evaluator is
reachable from the candidate's sandbox. A run of B or C is not ended by an
open recommendation request or an unresolved item: the candidate gets the
reply and writes its specification, and the outcome records both.
"""

import ast
import json
import os
import tempfile
import time
import traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import bundle
import cli_claude
import client_adapter
import drive_c
import native
import proc
import sandbox

DELIVERY_DIR = "specification"
DELIVER = (
    "Your deliverable is a specification, not an implementation. Write it as Markdown under "
    "`specification/` in the workspace: the functional requirements, the business rules, the "
    "acceptance criteria, your assumptions and the decisions still unresolved. Change no "
    "other file."
)
FINISHED = "CLARIFICATION FINISHED"
RELAY = (
    "The `message_client` and `finish_clarification` tools do not exist here. The reply that "
    "ends your turn is your message to the Client, and the Client's answer is your next "
    "message. When clarification is finished, write the specification and end your reply "
    "with the line `" + FINISHED + "`."
)
ORACLE = "# Reference requirements\nThese are the complete requirements of this task."
NEEDED = ("process_timeout_seconds", "run_wall_seconds")
ERROR = "error.txt"  # the traceback of a run that ended on an exception
CLEANUP = "cleanup.json"  # what a container's removal left: nothing more starts


OutOfTime = client_adapter.OutOfTime  # the run's wall limit passed before a call could start


def clarification_system(checkout, pins):
    """Upstream's clarification prompt, read from the pinned checkout."""
    client_adapter.upstream_texts(checkout, pins)  # the files are the pinned ones
    source = (Path(checkout) / client_adapter.PROMPTS).read_text()
    return next(
        node.value.value
        for node in ast.parse(source).body
        if isinstance(node, ast.Assign) and node.targets[0].id == "CLARIFICATION_SYSTEM"
    )


def prompt(arm, ctx, clarification=None):
    """The candidate's first message in arms A, B and O."""
    if arm == "A":
        return ctx["public_task"] + "\n\n" + DELIVER
    if arm == "B":
        return f"{clarification}\n\n{RELAY} {DELIVER}\n\n{ctx['public_task']}"
    reference = json.dumps(ctx["reference"], ensure_ascii=False, indent=2)
    return f"{ctx['public_task']}\n\n{ORACLE}\n{reference}\n\n{DELIVER}"


def finished(text):
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    return bool(lines) and lines[-1].strip("`") == FINISHED


class Calls:
    """The candidate's calls of one run: numbered, bounded, their records kept."""

    def __init__(self, box, candidate, limits, run_dir, needed=NEEDED):
        missing = [k for k in needed if limits.get(k) is None]
        if missing:
            raise ValueError("limit has no value: " + ", ".join(missing))
        self.box, self.candidate, self.limits, self.dir = box, candidate, limits, Path(run_dir)
        self.records, self.env = [], dict(candidate.get("env") or {})
        self.deadline = time.monotonic() + limits["run_wall_seconds"]

    def __call__(self, text, resume=None, extra=()):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise OutOfTime()
        raw = self.dir / "raw" / "claude" / f"{len(self.records) + 1:03d}.jsonl"
        # what the candidate was told, beside what it said: the run's history
        raw.with_suffix(".prompt.txt").write_text(text)
        record = cli_claude.run(
            text,
            model=self.candidate["model"],
            raw_path=raw,
            cwd=self.box.cwd,
            timeout=min(self.limits["process_timeout_seconds"], left),
            resume=resume,
            cli=self.box.cli(sorted(self.env)),
            extra=[*self.candidate.get("extra", ()), *extra],
            env_extra=self.env,
        )
        self.records.append(record)
        return record


def failure(record):
    """(outcome, reason) of a call that did not end well; None when it did."""
    if record["error"] == "timeout":
        return "timeout", "process_timeout_seconds"
    if record["error"] == "usage_limit":
        # revision 13: the candidate's API usage limit, outside the run
        return "infrastructure", "UsageLimit"
    if record["error"]:
        return "agent_failed", record["error"]


def direct(call, text):
    return failure(call(text))


def clarify(call, text, dialogue, done=finished, limit="arm_b_turns_per_run", prefix="B",
            thread="session", extra=()):  # fmt: skip
    """The turn relay of one session: arm B's, and each of arm C's two
    (`drive_c.py`: its own end of a session, `done`, its limit, its question
    ids and its plugin, `extra`). The question ids are numbered over the
    dialogue, and `origin.turn` is the candidate call the message ended."""
    record, turn = call(text, extra=extra), len(dialogue.records())
    while True:
        failed = failure(record)
        said = record["output"]["text"] or ""
        if failed or done(said):
            return failed
        if not said.strip():
            return "agent_failed", "empty_turn"
        # the run's candidate calls, the first one included, are bounded: a
        # reply the policy rejects costs no Client question, so without this
        # only the wall limit would end the loop. Stopping before the Client
        # is asked spends no question on an answer nobody would read
        if len(call.records) >= call.limits[limit]:
            return "round_limit", limit
        turn += 1
        origin = {"by": "candidate", "turn": len(call.records)}
        try:
            out = dialogue.ask(prefix + "%03d" % turn, said, thread, origin)
        except client_adapter.Terminated:
            return "dialogue_ended", "terminal_error"
        if out["final_response"] is None:
            # an evaluator call the wall limit cut short reads as a terminal error
            if time.monotonic() >= call.deadline:
                raise OutOfTime()
            return "dialogue_ended", out["source"]
        record = call(out["final_response"], resume=record["session_id"], extra=extra)


def dialogue_summary(records, partial=()):
    """What the dialogue's own log says at the end of a run: the decisions by
    source, the recommendation requests nobody settled, and how many
    exchanges the run's limit stopped between two calls."""
    requests = {}
    for r in records:
        d = r["decision"]
        if d["request_id"]:
            requests[d["request_id"]] = d["source"] == "recommendation_requested"
        if d["settles_request"]:
            requests[d["settles_request"]] = False
    return {
        "exchanges": len(records),
        "partial_exchanges": len(partial),
        "client_questions": sum(bool(r["attempts"]) for r in records),
        "decisions_by_source": dict(
            sorted(Counter(r["decision"]["source"] for r in records).items())
        ),
        "open_requests": [k for k, still in requests.items() if still],
        "unresolved": [
            r["question_id"] for r in records if r["decision"]["source"] == "unresolved"
        ],
    }


def integrity(calls, exchanges):
    """The calls of a run whose error class is an integrity violation
    (`proc.INTEGRITY`): the candidate's, and the Client's and Supervisor's as
    the dialogue's log has them. The run still ends in its ordinary outcome;
    a run that lists one stops the schedule (`spec_eval.generate`)."""
    found = [
        {"role": "candidate", "call": n, "class": r["error"]}
        for n, r in enumerate(calls, 1)
        if r["error"] in proc.INTEGRITY
    ]
    for role, where, call in evaluator_calls(exchanges):
        if call["error"] in proc.INTEGRITY:
            found.append({"role": role, "call": where, "class": call["error"]})
    return found


def evaluator_calls(exchanges):
    """Every Client and Supervisor call the dialogue's logs hold, in order."""
    return [
        (role, f"{r['question_id']}/{a['attempt']}", a[f"{role}_call"])
        for r in exchanges
        for a in r["attempts"]
        for role in ("client", "supervisor")
        if a.get(f"{role}_call")
    ]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def run(
    spec, ctx, box, candidate, limits, run_dir, meta=None, dialogue=None, clarification=None,
    plugin=None, setup=None, teardown=None,
):  # fmt: skip
    """One run, to its sealed directory. `run_dir` must not hold a run. `meta`
    is recorded as given (the protocol and runtime the run belongs to).
    `dialogue` is arm B's and C's, `clarification` upstream's prompt for B,
    `plugin` arm C's ({repo, commit}: `drive_c.run`). `setup`, when given, is called first
    and returns the dialogue: what it raises ends the run like any other
    failure of the sandbox, sealed. `teardown`, when given, is called after
    the box is stopped (the evaluator's container: `generate`). What either
    stop reports left behind goes to `cleanup.json`, sealed with the run."""
    run_dir, arm = Path(run_dir), spec["arm"]
    (run_dir / "raw" / "claude").mkdir(parents=True)
    needed = NEEDED + {"B": ("arm_b_turns_per_run",), "C": ("arm_c_rounds_per_run",)}.get(arm, ())
    call = Calls(box, candidate, limits, run_dir, needed)
    started, failed, detail, mismatch = now(), None, {}, None
    with tempfile.TemporaryDirectory(prefix="spec479-artifact-") as tmp:
        fetched = Path(tmp) / "fetched"
        try:
            if setup:
                dialogue = setup()
            if dialogue:
                dialogue.deadline = call.deadline
            box.start()
            # nothing is copied in: the image's workspace is the pinned
            # starter in its native repository, or nothing runs in it
            native_commit = native.commit(ctx["workspace"], Path(tmp) / "native")
            problems = native.check(box, ctx["workspace"], native_commit)
            if problems:
                name = sandbox.PREFIX + getattr(box, "name", "local")
                raise sandbox.ContainerMismatch(name, problems)
            try:
                if arm == "C":
                    failed, detail = drive_c.run(call, clarify, box, ctx, dialogue, run_dir, plugin)
                elif arm == "B":
                    failed = clarify(call, prompt(arm, ctx, clarification), dialogue)
                else:
                    failed = direct(call, prompt(arm, ctx))
            except OutOfTime:
                failed = ("timeout", "run_wall_seconds")
            except client_adapter.QuotaExhausted:
                # the evaluator's account, not the candidate: the run ends
                # `infrastructure`, and what it wrote is still fetched and kept
                failed = ("infrastructure", "QuotaExhausted")
                with open(run_dir / ERROR, "x") as f:
                    traceback.print_exc(file=f)
            # fetched whole or not at all: a copy that fails leaves no artifact
            if box.get(DELIVERY_DIR, Path(tmp) / "partial"):
                os.replace(Path(tmp) / "partial", fetched)
            if arm == "C":
                drive_c.keep(box, run_dir)
            # every arm writes its specification and nothing else; `.git`
            # aside (git may rewrite its own files on a mere `git status`),
            # and in C the request, the record and the plugin's `.claude/`
            kept = drive_c.KEPT if arm == "C" else (DELIVERY_DIR,)
            moved = native.changed(box, ctx["workspace"], kept)
            if moved:
                ended = failed[0] if failed else "completed" if fetched.is_dir() else "no_artifact"
                detail = {
                    **detail,
                    "violations": [{"kind": "workspace_changed", **m} for m in moved],
                    "ended_as": ended,
                }
                failed = ("boundary_violation", "workspace_changed")
        except sandbox.ContainerMismatch as error:
            # not the container the manifest asked for: no call is made in it
            failed, mismatch = ("infrastructure", "container_mismatch"), error
            with open(run_dir / ERROR, "x") as f:
                f.write(str(error) + "\n")
        except Exception as error:
            # a sandbox that failed, or a defect of this code: the
            # run ends as `infrastructure` and is sealed all the same, with
            # the traceback beside the outcome. Nothing is retried
            failed = ("infrastructure", type(error).__name__)
            with open(run_dir / ERROR, "x") as f:
                f.write(traceback.format_exc())
        finally:
            left = box.stop() or []
            if teardown:
                left += teardown() or []
        artifact = bundle.collect(fetched, run_dir)
    outcome, reason = failed or (
        ("completed", None) if artifact["files"] else ("no_artifact", None)
    )
    # an exchange the run's limit stopped is no exchange, but its calls were
    # made (each ended well, or the exchange would have ended on its error)
    exchanges = dialogue.records() if dialogue else []
    made = exchanges + dialogue.partial() if dialogue else []
    record = {
        **spec,
        "outcome": outcome,
        "reason": reason,
        "calls": len(call.records),
        "artifact_files": len(artifact["files"]),
        "bundle_sha256": artifact["bundle_sha256"],
        "dialogue": dialogue_summary(dialogue.records(), dialogue.partial()) if dialogue else None,
        "integrity_violations": integrity(call.records, exchanges)
        + (
            [
                {
                    "role": "container",
                    "call": mismatch.name,
                    "class": "container_mismatch",
                    "problems": mismatch.problems,
                }
            ]
            if mismatch
            else []
        ),  # fmt: skip
        **detail,
    }
    kept = ("error", "cli_version", "reported_model", "usage", "timing")
    files = {
        "manifest.json": {
            **spec,
            **(meta or {}),
            "candidate_model": candidate["model"],
            "limits": limits,
            "started": started,
            "ended": now(),
        },
        "outcome.json": record,
        "calls.json": call.records,
        "usage.json": [
            {"role": role, "call": where, **{k: r[k] for k in kept}}
            for role, where, r in [
                *(("candidate", n, r) for n, r in enumerate(call.records, 1)),
                *evaluator_calls(made),
            ]
        ],
    }
    if left:
        files[CLEANUP] = {"left": left}
    for name, content in files.items():
        with open(run_dir / name, "x") as f:
            f.write(json.dumps(content, indent=2) + "\n")
    bundle.seal(run_dir)
    return record
