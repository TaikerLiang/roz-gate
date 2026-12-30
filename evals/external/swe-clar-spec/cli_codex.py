"""Thin adapter over `codex exec` (#479), for the evaluator roles: one bounded
call in a read-only sandbox and its own working directory, its raw events kept
byte for byte, and a record of what the CLI reported.

    record = cli_codex.run(prompt, model=<id>, raw_path=..., cwd=..., timeout=...)
    again  = cli_codex.run(next_prompt, ..., resume=record["session_id"])

The command line is the one `codex exec --help` documents (codex-cli 0.46.0):
`--json`, `-m`, `-s read-only`, `-C`, `--skip-git-repo-check`, `-o` for the
final message, `--output-schema` for a structured one, and `resume <id>`. The
final message is read from the `-o` file, a documented flag.

What `--json` prints is NOT documented in the installed CLI, and no live call
has been made. Everything this adapter believes about those events is in
`parse_events`, an assumption to verify at live preflight (README), as are the
`model_reasoning_effort` config key, the options' effect on `resume`, and the
wording `AUTH` matches. A model the CLI reports that is not the requested one,
in any event or in the session's rollout file (`rollout_models`), is the error
`model_mismatch`; when it reports none, the model is recorded as
unavailable, never assumed.
"""

import json
import posixpath
import re
import shlex
import subprocess
from pathlib import Path

import proc

# the names a call's files have in the evaluator's working directory: the
# same for every call, so nothing in them names a run, a role or a host path
SCHEMA_NAME, LAST_NAME = "output.schema.json", "final-message.txt"
# where codex 0.46.0 keeps a session's rollout file in the evaluator's
# container (its HOME): SESSIONS/YYYY/MM/DD/rollout-<time>-<thread id>.jsonl,
# shown live 2026-12-20. Only that one file is ever copied out
SESSIONS = "/home/evaluator/.codex/sessions"
AUTH = re.compile(r"(?i)not logged in|unauthorized|invalid api key|codex login")
# the evaluator's account out of credit or quota (attempt 1 of the pilot,
# 2026-12-20: "You have no credits remaining" in the error and turn.failed
# events): not the candidate's doing, so the run ends `infrastructure`
# (`client_adapter.QuotaExhausted`). Revision 12 (the maintainer's ruling of
# 2026-12-30): the API key at its configured spend limit too (run 20 of the
# ten-task expansion, 2026-12-30, in the error events of a call that retried)
SPEND_LIMIT = "API key has reached its configured spend limit"
QUOTA = re.compile(
    r"(?i)no credits remaining|insufficient_quota|exceeded your current quota|"
    + re.escape(SPEND_LIMIT)
)
USAGE = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")


def command(cli, model, cwd, last_path, resume, effort, schema):
    argv = [*cli, "exec", "--json", "--skip-git-repo-check", "-s", "read-only"]
    argv += ["-C", str(cwd), "-m", model, "-o", str(last_path)]
    if effort:
        argv += ["-c", f'model_reasoning_effort="{effort}"']
    if schema:
        argv += ["--output-schema", str(schema)]
    if resume:
        argv += ["resume", resume]
    return argv + ["-"]  # the prompt is read from stdin


def parse_events(events):
    """ASSUMED SCHEMA, to verify at live preflight. The one place that reads
    `codex exec --json` events:

    - `{"type": "thread.started", "thread_id": ...}` names the session;
    - `{"type": "turn.completed", "usage": {...}}` ends a turn and carries its
      token usage (the `USAGE` names);
    - `{"type": "turn.failed"}` or `{"type": "error"}` is a failed turn; its
      message (`error.message`, `message`) is kept, as stderr is, for `AUTH`
      and `QUOTA` (a 401 is reported there, not on stderr: live smoke s2,
      2026-12-20; so is a credit failure: attempt 1 of the pilot);
    - any event with a top-level `model` string reports an effective model
      (none is known to: the model is then unavailable). Every one is kept.
    """
    by_type = {}
    for e in events:
        by_type.setdefault(e.get("type"), []).append(e)
    turns = by_type.get("turn.completed", [])
    errors = [e.get("message") for e in by_type.get("error", [])]
    errors += [e["error"].get("message") for e in by_type.get("turn.failed", [])
               if isinstance(e.get("error"), dict)]  # fmt: skip
    return {
        "sessions": [e.get("thread_id") for e in by_type.get("thread.started", [])],
        "models": list(
            dict.fromkeys(e["model"] for e in events if isinstance(e.get("model"), str))
        ),
        "completed": bool(turns),
        "failed": bool(by_type.get("turn.failed") or by_type.get("error")),
        "errors": [m for m in errors if isinstance(m, str)],
        "usage": [e["usage"] for e in turns if isinstance(e.get("usage"), dict)],
    }


def rollout_models(path):
    """UNVERIFIED until the next approved live call. The models a session's
    rollout file names: each line is `{"timestamp", "type", "payload"}`, and
    a `turn_context` line's payload carries the turn's `model`. Relied on:
    codex 0.46.0's binary holds the item tags `session_meta`, `response_item`,
    `compacted`, `turn_context`, `event_msg` with `timestamp`, and a
    `TurnContextItem` of 6 fields (upstream: cwd, approval_policy,
    sandbox_policy, model, effort, summary); the field names themselves are
    not separable in its strings. Anything else is skipped, never guessed."""
    found = []
    for line in Path(path).read_bytes().splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if not isinstance(item, dict) or item.get("type") != "turn_context":
            continue
        payload = item.get("payload")
        if isinstance(payload, dict) and isinstance(payload.get("model"), str):
            found.append(payload["model"])
    return list(dict.fromkeys(found))


def fetch_rollout(place, session_id, dest):
    """The session's rollout file, copied out of `place` to `dest`, or None
    when there is none, more than one, or the search or the copy failed: the
    model is then unavailable, as it is without the file."""
    if not session_id:
        return None
    script = "cd %s && find . -type f -name %s" % (
        shlex.quote(str(place.path(SESSIONS))),
        shlex.quote(f"rollout-*-{session_id}.jsonl"),
    )
    try:
        found = place.sh(script, check=False).stdout.splitlines()
        if len(found) != 1:
            return None
        return dest if place.get(posixpath.join(SESSIONS, found[0]), dest, "-f") else None
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
        return None


def summarize(
    events, malformed, done, model, stderr_text, last_text, schema, resume, unretrieved=False,
    rollout=(),
):  # fmt: skip
    """What one call's events say, and the call's error class (None when it
    ended well). The classes, first match wins: cli_missing, model_mismatch,
    session_mismatch, timeout, auth, quota, nonzero_exit, error_result,
    output_unretrieved, malformed_output. `quota` is a credit or quota
    failure of the account, on stderr or in an event's message, whether codex
    then exits non-zero or reports a completed turn after its own retries.
    `output_unretrieved` is a call that ran but whose final message could not
    be copied out of its place (`unretrieved`): an ordinary failure, recorded
    with what its events say.
    `session_mismatch` is a reported session other than the one resumed, or
    two different sessions reported in one call; an id that is not reported
    on a resume is `unavailable` and is not a mismatch. No codex event
    carries a model (shown live 2026-12-20): the models are the events' and
    the session's rollout file's (`rollout`), and one that is not the
    requested model is a `model_mismatch`. Unlike `cli_claude`, a call that
    reports no model does not fail here: it is recorded `unavailable`."""
    seen = parse_events(events)
    seen["models"] = list(dict.fromkeys([*seen["models"], *rollout]))
    sessions = list(dict.fromkeys(s for s in seen["sessions"] if isinstance(s, str) and s))
    # the session this call is in: the one asked for, else the first one reported
    session_id = resume or (sessions[0] if sessions else None)
    first = seen["models"][0] if seen["models"] else None
    structured = None
    if schema and last_text is not None:
        try:
            structured = json.loads(last_text)
        except ValueError:
            malformed += 1
    if done["missing"]:
        error = "cli_missing"
    elif set(seen["models"]) - {model}:
        error = "model_mismatch"
    elif set(sessions) - {session_id}:
        error = "session_mismatch"
    elif done["timed_out"]:
        error = "timeout"
    elif any(AUTH.search(text) for text in [stderr_text, *seen["errors"]]):
        error = "auth"
    elif any(QUOTA.search(text) for text in [stderr_text, *seen["errors"]]):
        error = "quota"
    elif done["exit_code"] != 0:
        error = "nonzero_exit"
    elif seen["failed"]:
        error = "error_result"
    elif unretrieved:
        error = "output_unretrieved"
    elif malformed or not seen["completed"] or last_text is None or not session_id:
        error = "malformed_output"
    else:
        error = None
    usage = {}
    for k in USAGE:
        values = [u[k] for u in seen["usage"] if isinstance(u.get(k), int)]
        # every turn that completed reported its usage; a call cut short did not
        cls = "measured" if seen["completed"] and not done["timed_out"] else "partial"
        usage[k] = proc.label(sum(values), cls) if values else proc.label(None, "unavailable")
    usage["cost_usd_estimate"] = proc.label(None, "unavailable")
    return {
        "error": error,
        "reported_model": proc.label(first, "measured" if first else "unavailable"),
        "models_seen": seen["models"],
        "requested_session_id": resume,
        "reported_session_id": proc.reported({"id": sessions[0] if sessions else None}, "id"),
        "session_ids_seen": sessions,
        "session_id": session_id,
        "output": {"text": last_text, "structured": structured},
        "usage": usage,
        "timing": {"wall_seconds": proc.label(done["wall_seconds"], "measured")},
    }


def run(
    prompt,
    *,
    model,
    raw_path,
    cwd,
    timeout,
    resume=None,
    effort=None,
    schema=None,
    cli=("codex",),
    env_allow=(),
    env_extra=None,
    place=None,
):
    """One `codex exec` call. `resume` is the session to continue; without it
    a new one is created and its id read from the events. `schema` is a JSON
    Schema file for the final message. `env_allow` names the variables the
    child may inherit beyond `proc.BASE_ENV`. Returns the record; the raw
    events are at `raw_path`, stderr and the final message beside it.

    `place` is where the process works (`sandbox.Docker` or `sandbox.Local`):
    its directory is emptied and the schema copied in before the call, and
    the final message copied out after it, so the command line names only
    that directory. A copy in that fails raises before any process starts.
    A copy out that fails is never taken for no message, and does not lose
    the call: once the process has run there is always a record, here with
    the error class `output_unretrieved`, its usage read from the events.
    Without `place` the process works in `cwd` itself (the adapter's tests)."""
    # absolute: the child writes the `-o` file from its own working directory
    raw_path = Path(raw_path).resolve()
    stderr_path = raw_path.with_suffix(".stderr")
    last_path = raw_path.with_suffix(".last")
    # as the raw and stderr files (opened "xb"): never a file that already exists,
    # so a stale final message cannot be read as this call's answer
    if last_path.exists():
        raise FileExistsError(str(last_path))
    env = proc.child_env(env_allow, env_extra)
    if place is None:
        argv = command(cli, model, cwd, last_path, resume, effort, schema)
    else:
        place.clear()
        if schema:
            place.put_file(schema, SCHEMA_NAME)
        inside = place.path(SCHEMA_NAME) if schema else None
        argv = command(cli, model, place.workdir, place.path(LAST_NAME), resume, effort, inside)
        cwd = place.cwd
    version = proc.cli_version(cli, env)
    done = proc.run(argv, env, cwd, prompt, timeout, raw_path, stderr_path)
    unretrieved = False
    if place is not None:
        try:
            place.get(LAST_NAME, last_path, "-f")  # False: the CLI wrote none
        except (subprocess.CalledProcessError, OSError):
            unretrieved = True
    events, malformed = proc.read_events(raw_path)
    rollout = None
    if place is not None:
        ids = parse_events(events)["sessions"]
        session = ids[0] if ids and isinstance(ids[0], str) else resume
        # not `.jsonl`: one raw event file a call (the ledger counts them)
        rollout = fetch_rollout(place, session, raw_path.with_suffix(".rollout"))
    # what a failed copy may have left is not the call's answer
    last_text = last_path.read_text() if last_path.exists() and not unretrieved else None
    stderr_text = stderr_path.read_text(errors="replace")
    record = summarize(
        events, malformed, done, model, stderr_text, last_text, schema, resume, unretrieved,
        rollout_models(rollout) if rollout else (),
    )  # fmt: skip
    return {
        "cli": "codex",
        "cli_version": version,
        "argv": argv,
        "requested_model": model,
        "resumed": bool(resume),
        "exit_code": done["exit_code"],
        "raw_events": str(raw_path),
        "stderr": str(stderr_path),
        "last_message": str(last_path),
        "rollout": str(rollout) if rollout else None,
        "malformed_lines": malformed,
        **record,
    }
