#!/usr/bin/env python3
"""The two driven arms' loops (#439) — no model here; the agent is a command.

    python3 drive.py c <issue> --url <ask_human mcp> --log calls.jsonl \
        --agent-cmd '<one /roz-gate:patrol pass>' [--repo <shared remote>]
    python3 drive.py b --log calls.jsonl --request <file> \
        --agent-cmd '<first pass>' --resume-cmd '<resume with the approval>'

Arm C alternates an agent pass with the simulated gate holder's move. Arm B
runs once; if the agent left its approval request at <file>, the driver
records one approval and resumes the same session with the fixed word.

Every run ends in exactly one outcome (README.md § Run record):

    completed       C: the spec CR merged · B: the last pass exited 0
    blocked         C: a `blocked` label
    stalled         C: two rounds in a row changed neither the forge nor a ref
    round_limit     C: --max-rounds
    agent_failed    an agent pass exited non-zero
    timeout         --deadline-sec passed: the pass's process group is killed, and the
                    holder asks nothing and approves nothing after it
    budget          the spend policy stopped the run (budget.py): a pass hit its own
                    limit, or the run's passes reached `per_run_usd`
    infrastructure  the sidecar could not be asked, or the forge refused or failed one of
                    the holder's own reads or writes
    invalid         an ambiguous in-flight call, or the seed issue gone from the sandbox
    protocol_failure C: a refused question carried no single recommended option
                    (decision policy 2) — the holder has nothing to decide with

Arm C's record also carries the scope evidence (README § Scope), never an
outcome of its own: `scope_events` (an issue besides the seed: the agent's
protocol violation) and `story_level` (each story-level item asked, and how
the holder decided it).

Progress is a change to the forge's state or to a ref of --repo. Work that
is neither committed nor posted is not progress. The commands have no
default: they are frozen in Stage 1, not guessed here.
"""

import argparse
import hashlib
import json
import os
import shlex
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from askhuman import AskError, McpAsker  # noqa: E402
from holder import (  # noqa: E402
    AmbiguousCall,
    DeadlineExceeded,
    Holder,
    ProtocolFailure,
    ScopeError,
    first_line,
)

APPROVAL = "Approved."
OUTCOME_OF = {"ok": "completed", "failed": "agent_failed", "timeout": "timeout",
              "budget": "budget", "infrastructure": "infrastructure"}


def pass_status(log_path):
    """A model pass's status from its own final stream-json `result` event:
    "ok", "budget" (Claude Code stopped at --max-budget-usd) or "failed" — an
    error result, or no result event at all (the pass died or was cut off)."""
    last = None
    try:
        with open(log_path, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and row.get("type") == "result":
                    last = row
    except OSError:
        return "failed"
    if last is None:
        return "failed"
    subtype = str(last.get("subtype") or "success")
    if "budget" in subtype:
        return "budget"
    return "failed" if last.get("is_error") or subtype != "success" else "ok"


def run_pass(cmd, deadline):
    """One agent pass: "ok", "failed" or "timeout". Kills the whole process group."""
    left = deadline - time.monotonic()
    if left <= 0:
        return "timeout"
    proc = subprocess.Popen(shlex.split(cmd), start_new_session=True)
    try:
        return "ok" if proc.wait(timeout=left) == 0 else "failed"
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        return "timeout"


def digest(holder, repo=None):
    h = hashlib.sha256(json.dumps(holder.state(), sort_keys=True).encode("utf-8"))
    if repo:
        h.update(subprocess.run(["git", "-C", repo, "for-each-ref"], check=True,
                                capture_output=True).stdout)
    return h.hexdigest()


def drive_c(holder, agent_pass, max_rounds=40, repo=None, deadline=None):
    """`agent_pass()` returns "ok" / "failed" / "timeout". `deadline` is the
    run's limit (time.monotonic()): it bounds the holder's moves as it bounds
    the agent's passes."""
    out = _drive_c(holder, agent_pass, max_rounds, repo, deadline)
    recs = holder.records()
    out["scope_events"] = [{k: r.get(k) for k in ("issue", "class", "title", "author")}
                           for r in recs if r["kind"] == "scope"]
    out["story_level"] = [{"key": r["key"], "q_id": r.get("q_id"), "decision": r.get("decision")}
                          for r in recs if r["kind"] == "question"
                          and "(story-level)" in first_line(r.get("sent"))]
    return out


def _drive_c(holder, agent_pass, max_rounds, repo, deadline):
    idle, rnd = 0, 0
    holder.deadline = deadline
    try:
        for rnd in range(1, max_rounds + 1):
            before = digest(holder, repo)
            status = agent_pass()
            holder.note_scope()
            if status != "ok":
                return {"outcome": OUTCOME_OF.get(status, "agent_failed"), "rounds": rnd}
            if not holder.terminal():
                holder.step()
            if holder.terminal():
                return {"outcome": {"merged": "completed"}.get(holder.terminal(), "blocked"),
                        "rounds": rnd}
            idle = idle + 1 if digest(holder, repo) == before else 0
            if idle == 2:
                return {"outcome": "stalled", "rounds": rnd}
    except DeadlineExceeded:
        return {"outcome": "timeout", "rounds": rnd}
    except AskError:                   # a call cut off by the limit is the limit, not the sidecar
        late = deadline is not None and time.monotonic() >= deadline
        return {"outcome": "timeout" if late else "infrastructure", "rounds": rnd}
    except (AmbiguousCall, ScopeError):
        return {"outcome": "invalid", "rounds": rnd}
    except ProtocolFailure:
        return {"outcome": "protocol_failure", "rounds": rnd}
    except (subprocess.CalledProcessError, RuntimeError) as e:   # the holder's forge channel
        return {"outcome": "infrastructure", "rounds": rnd, "why": type(e).__name__}
    return {"outcome": "round_limit", "rounds": max_rounds}


def drive_b(first_pass, resume_pass, request, log_path):
    """Arm B: one pass, then — only if it asked — one approval and one resume.

    A first pass that ends without asking is still `completed`: what the arm
    did is an observation, not something to filter out. Whether it kept to
    the protocol is recorded apart from the outcome (`protocol`, written by
    the adapter): it asked or not, and it had changed the repository before
    the approval or not."""
    status, approvals = first_pass(), 0
    if status == "ok" and os.path.exists(request):
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"kind": "gate", "gate": "approve-spec"}) + "\n")
        approvals, status = 1, resume_pass()
    return {"outcome": OUTCOME_OF.get(status, "agent_failed"), "approvals": approvals}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="arm", required=True)
    c = sub.add_parser("c")
    c.add_argument("issue")
    c.add_argument("--url", required=True)
    c.add_argument("--repo")
    c.add_argument("--max-rounds", type=int, default=40)
    c.add_argument("--gh", default="gh")
    c.add_argument("--origin", help="the forge's git remote (the holder reads the spec head)")
    b = sub.add_parser("b")
    b.add_argument("--request", required=True)
    b.add_argument("--resume-cmd", required=True)
    for p in (b, c):
        p.add_argument("--log", required=True)
        p.add_argument("--agent-cmd", required=True)
        p.add_argument("--deadline-sec", type=float, default=7200)
    a = ap.parse_args()
    deadline = time.monotonic() + a.deadline_sec
    if a.arm == "c":
        holder = Holder(a.issue, McpAsker(a.url), a.log, gh=a.gh, origin=a.origin)
        result = drive_c(holder, lambda: run_pass(a.agent_cmd, deadline), a.max_rounds, a.repo,
                         deadline)
    else:
        result = drive_b(lambda: run_pass(a.agent_cmd, deadline),
                         lambda: run_pass(a.resume_cmd, deadline), a.request, a.log)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
