"""What the two CLI adapters share (#479): the child's environment, one bounded
process, the raw event file and the telemetry labels.

Nothing here knows a CLI's flags or its event schema; that is `cli_claude.py`
and `cli_codex.py`.
"""

import json
import os
import signal
import subprocess
import time

# the only variables a child inherits; an adapter's caller names any other
# (a credential variable, a config dir) explicitly, one by one
BASE_ENV = ("PATH", "HOME", "LANG", "TMPDIR")
# the error classes that are integrity violations: the call was not shown to
# be the approved instrument (another model, a model nothing reported, another
# session), or a container is not the one asked for (`sandbox.ContainerMismatch`,
# found before any call). Every other class is an ordinary failure of that call.
INTEGRITY = ("model_mismatch", "model_unreported", "session_mismatch", "container_mismatch")
# seconds a timed-out process group gets between SIGTERM and SIGKILL
GRACE = 5


def child_env(allow=(), extra=None):
    """The child's whole environment: the allow-listed names that are set here,
    plus `extra` as given. Nothing else is inherited."""
    env = {k: os.environ[k] for k in (*BASE_ENV, *allow) if k in os.environ}
    env.update(extra or {})
    return env


def label(value, cls):
    """One telemetry field. `cls` is how the value was obtained: `measured`
    (the CLI or this adapter reported it for the whole call), `derived`
    (computed from measured values, or the CLI's own estimate), `partial`
    (a lower bound: the call ended before its final report) or `unavailable`
    (not reported; the value is then None, never a guess)."""
    return {"value": value, "class": cls}


def reported(source, key):
    """`source[key]` as measured, or unavailable when the CLI did not report it."""
    if isinstance(source, dict) and source.get(key) is not None:
        return label(source[key], "measured")
    return label(None, "unavailable")


def cli_version(cli, env):
    """The CLI's own `--version` line, or None when it is not installed."""
    try:
        done = subprocess.run(
            [*cli, "--version"], env=env, capture_output=True, text=True, timeout=30
        )
    except FileNotFoundError:
        return None
    return done.stdout.strip()


def kill_group(pid, sig):
    try:
        os.killpg(pid, sig)
    except ProcessLookupError:
        pass


def run(argv, env, cwd, prompt, timeout, raw_path, stderr_path):
    """Run one CLI process with `prompt` on stdin. Its stdout goes straight to
    `raw_path` and its stderr to `stderr_path`, so both are the child's bytes,
    untouched; neither file may exist yet. The child leads its own process
    group, and the whole group is killed when the call ends, on time or not.
    A descendant that starts its own session escapes this; the container is
    the bound for that (README)."""
    started = time.monotonic()
    with open(raw_path, "xb") as out, open(stderr_path, "xb") as err:
        try:
            child = subprocess.Popen(
                argv,
                stdin=subprocess.PIPE,
                stdout=out,
                stderr=err,
                env=env,
                cwd=cwd,
                start_new_session=True,
            )
        except FileNotFoundError:
            return {"missing": True, "exit_code": None, "timed_out": False, "wall_seconds": 0.0}
        timed_out = False
        try:
            child.communicate(prompt.encode(), timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_group(child.pid, signal.SIGTERM)
            try:
                child.wait(GRACE)
            except subprocess.TimeoutExpired:
                pass
        finally:
            kill_group(child.pid, signal.SIGKILL)
            child.wait()
    return {
        "missing": False,
        "exit_code": child.returncode,
        "timed_out": timed_out,
        "wall_seconds": round(time.monotonic() - started, 3),
    }


def read_events(raw_path):
    """The JSON objects of a raw event file, in order, and the number of
    non-empty lines that are not one."""
    events, malformed = [], 0
    with open(raw_path, "rb") as f:
        for line in f.read().splitlines():
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except ValueError:
                event = None
            if isinstance(event, dict):
                events.append(event)
            else:
                malformed += 1
    return events, malformed
