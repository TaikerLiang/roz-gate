"""Thin adapter over `claude -p` (#479): one bounded call, its raw events kept
byte for byte, and a record of what the CLI reported.

    record = cli_claude.run(prompt, model="claude-opus-5-5", raw_path=..., cwd=..., timeout=...)
    again  = cli_claude.run(next_prompt, ..., resume=record["session_id"])

The command line is the one `claude --help` documents (2.1.346): print mode,
`--output-format stream-json --verbose`, an explicit `--model`, and a session
the adapter names (`--session-id`) or continues (`--resume`). `--fallback-model`
is never passed, and a model the CLI reports that is not the requested one, in
any `system/init` event, any message or the result's `modelUsage`, is the
error `model_mismatch` (`models_seen` lists them all): there is no fallback
path and no list of tolerated models. A call whose init events do not all
carry a model identity is the error `model_unreported`. Revision 13 (the
maintainer's ruling of 2026-12-30): a call whose only other model is the
CLI's `<synthetic>` one, its message the API usage-limit error, is the
error `usage_limit`, a limit outside the run (`usage_limited`).

The event fields read here (`system/init`: model, session_id; `assistant`:
message.id, message.model, message.usage; `result`: subtype, is_error, result,
usage, total_cost_usd, duration_ms, duration_api_ms, num_turns,
api_error_status) were seen in saved stream-json of earlier runs.
`structured_output` and the wording `AUTH` matches were not: both are to verify
at live preflight (README).
"""

import re
import uuid
from pathlib import Path

import proc

AUTH = re.compile(r"(?i)invalid api key|not logged in|please run /login|authentication_error")
# the CLI's own stand-in for a model reply it never got (an API error), and
# the error that ended four arm C runs of the ten-task expansion on
# 2026-12-30: the candidate's workspace at its API usage limit
SYNTHETIC = "<synthetic>"
USAGE_LIMIT = "You have reached your specified workspace API usage limits"
USAGE = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)


def command(cli, model, session_id, resume, effort, extra):
    argv = [*cli, "-p", "--output-format", "stream-json", "--verbose", "--model", model]
    if effort:
        argv += ["--effort", effort]
    argv += ["--resume", session_id] if resume else ["--session-id", session_id]
    return argv + list(extra)


def usage(events, result):
    """Token usage and cost, each field labelled. With a `result` event the
    figures are the CLI's totals for the call. Without one (a timeout, a crash)
    they are the sum of the last usage each assistant message reported: a lower
    bound, labelled partial. A field nothing reported is unavailable."""
    if result:
        total = result.get("usage")
        out = {k: proc.reported(total, k) for k in USAGE}
        out["thinking_tokens"] = proc.reported(
            (total or {}).get("output_tokens_details"), "thinking_tokens"
        )
        # the CLI's API-price estimate, not what a subscription was charged
        cost = result.get("total_cost_usd")
        out["cost_usd_estimate"] = proc.label(
            cost, "derived" if cost is not None else "unavailable"
        )
        out["num_turns"] = proc.reported(result, "num_turns")
        return out
    last = {}
    for e in events:
        message = e.get("message")
        if e.get("type") == "assistant" and isinstance(message, dict) and message.get("usage"):
            last[message.get("id")] = message["usage"]
    out = {}
    for k in USAGE:
        seen = [u[k] for u in last.values() if isinstance(u.get(k), int)]
        out[k] = proc.label(sum(seen), "partial") if seen else proc.label(None, "unavailable")
    for k in ("thinking_tokens", "cost_usd_estimate", "num_turns"):
        out[k] = proc.label(None, "unavailable")
    return out


def name(value):
    """A model or session identity as reported: a non-empty string, else None."""
    return value if isinstance(value, str) and value else None


def models_in(events):
    """Every model the events name: the init events', the messages' and the
    result's `modelUsage`'s."""
    inits = [e for e in events if (e.get("type"), e.get("subtype")) == ("system", "init")]
    result = next((e for e in reversed(events) if e.get("type") == "result"), None)
    messages = [e["message"] for e in events if isinstance(e.get("message"), dict)]
    models = {e["model"] for e in inits if name(e.get("model"))}
    models |= {m["model"] for m in messages if name(m.get("model"))}
    usage = (result or {}).get("modelUsage")
    return models | {k for k in usage if name(k)} if isinstance(usage, (dict, list)) else models


def usage_limited(events, model):
    """Revision 13: whether the only model the events name besides `model`
    is `SYNTHETIC`, and every synthetic message says `USAGE_LIMIT`. A real
    other model, or any other synthetic message, is never this: it stays
    `model_mismatch`."""
    if models_in(events) - {model} != {SYNTHETIC}:
        return False
    said = []
    for e in events:
        message = e.get("message")
        if not isinstance(message, dict) or message.get("model") != SYNTHETIC:
            continue
        content = message.get("content")
        blocks = content if isinstance(content, list) else [content]
        texts = [b.get("text") if isinstance(b, dict) else b for b in blocks]
        said.append(any(isinstance(t, str) and USAGE_LIMIT in t for t in texts))
    return bool(said) and all(said)


def summarize(events, malformed, done, model, session_id, stderr_text):
    """What one call's events say, and the call's error class (None when it
    ended well). The classes, first match wins: cli_missing, model_mismatch,
    session_mismatch, usage_limit (revision 13), timeout, auth, nonzero_exit,
    malformed_output, model_unreported, error_result.

    `model_mismatch` is a reported identity that conflicts with the requested
    one. `session_mismatch` is any event naming a session other than
    `session_id`, the one asked for; an id that is not reported is
    `unavailable` and is not a mismatch. `model_unreported` is a call that
    otherwise ended well with no init event, or an init event with no model
    identity: not a conflict, the reported model is `unavailable`, and the
    call still fails."""
    inits = [e for e in events if (e.get("type"), e.get("subtype")) == ("system", "init")]
    init = inits[0] if inits else {}
    result = next((e for e in reversed(events) if e.get("type") == "result"), None)
    text = result.get("result") if result else None
    # every place the events name a model; one that is not the requested is
    # a mismatch, but for the CLI's synthetic usage-limit message (revision 13)
    identified = bool(inits) and all(name(e.get("model")) for e in inits)
    models = models_in(events)
    limited = usage_limited(events, model)
    sessions = list(dict.fromkeys(e["session_id"] for e in events if name(e.get("session_id"))))
    if done["missing"]:
        error = "cli_missing"
    elif models - {model} and not limited:
        error = "model_mismatch"
    elif set(sessions) - {session_id}:
        error = "session_mismatch"
    elif limited:
        error = "usage_limit"
    elif done["timed_out"]:
        error = "timeout"
    elif (result or {}).get("api_error_status") in (401, 403) or AUTH.search(
        stderr_text + (text if result and result.get("is_error") and text else "")
    ):
        error = "auth"
    elif done["exit_code"] != 0:
        error = "nonzero_exit"
    elif malformed or not result:
        error = "malformed_output"
    elif not identified:
        error = "model_unreported"
    elif result.get("is_error") or result.get("subtype") != "success":
        error = "error_result"
    else:
        error = None
    return {
        "error": error,
        "reported_model": proc.reported({"model": name(init.get("model"))}, "model"),
        "models_seen": sorted(models),
        "requested_session_id": session_id,
        "reported_session_id": proc.reported({"id": sessions[0] if sessions else None}, "id"),
        "session_ids_seen": sessions,
        # the id to continue with: only ever the one asked for
        "session_id": session_id,
        "output": {
            "text": text,
            "structured": result.get("structured_output") if result else None,
            "result_subtype": result.get("subtype") if result else None,
        },
        "usage": usage(events, result),
        "timing": {
            "wall_seconds": proc.label(done["wall_seconds"], "measured"),
            "duration_ms": proc.reported(result, "duration_ms"),
            "duration_api_ms": proc.reported(result, "duration_api_ms"),
        },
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
    cli=("claude",),
    extra=(),
    env_allow=(),
    env_extra=None,
):
    """One `claude -p` call. `resume` is the session to continue; without it a
    new session is created under an id chosen here. `env_allow` names the
    variables the child may inherit beyond `proc.BASE_ENV` (the credential
    variable); `extra` is appended to the command line as given. Returns the
    record; the raw events are at `raw_path`, stderr beside it."""
    raw_path = Path(raw_path)
    stderr_path = raw_path.with_suffix(".stderr")
    env = proc.child_env(env_allow, env_extra)
    session_id = resume or str(uuid.uuid4())
    argv = command(cli, model, session_id, bool(resume), effort, extra)
    version = proc.cli_version(cli, env)
    done = proc.run(argv, env, cwd, prompt, timeout, raw_path, stderr_path)
    events, malformed = proc.read_events(raw_path)
    stderr_text = stderr_path.read_text(errors="replace")
    record = summarize(events, malformed, done, model, session_id, stderr_text)
    return {
        "cli": "claude",
        "cli_version": version,
        "argv": argv,
        "requested_model": model,
        "resumed": bool(resume),
        "exit_code": done["exit_code"],
        "raw_events": str(raw_path),
        "stderr": str(stderr_path),
        "malformed_lines": malformed,
        **record,
    }
