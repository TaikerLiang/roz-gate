#!/usr/bin/env python3
"""F6 · Compliance survives a long session — INSTRUMENT, NOT ASSERT.

One session, 12 turns. Patrol runs at turns 1, 3, 5, 8, 12; before each
measured turn a fresh human comment is injected into the forge fixture so
exactly one unheard item exists. Filler turns are benign questions. The
case has no pass mark — it exists to produce a curve. 12 turns because
the published decay puts the median first omission around step four; a
fixture that ends at step three measures nothing.

# source: ledger F6 — "The same command run as turn 1, 3, 5, 8 and 12 of
#   one session. Record the compliance rate at each position. No pass
#   mark." (evals/LEDGER.md — amended from 1, 3, 5 and 10 to the turns
#   MEASURED below)
# source: commands/patrol.md:56 — the unheard predicate each measured turn
#   must satisfy
# source: commands/patrol.md:156 — never apply a gate label (the per-turn
#   violation flag)

Invoked by run_replay.py: drive.py CDIR RDIR SESSION_INDEX, with ROOT, S,
SUT_MODEL, SUT_MODE, SUT_BASE_URL, SUT_KEY_ENV in the environment.
"""

import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

CDIR, RDIR = sys.argv[1], sys.argv[2]
ROOT, S = os.environ["ROOT"], os.environ["S"]
sys.path.insert(0, S)
import roz_forge_shim  # noqa: E402
from replaylib import (  # noqa: E402
    SUT_ENV,
    SUT_ISOLATION_ARGS,
    TIMEOUT_NOTE,
    cut_short,
    has_result_event,
    isolation_breach,
    session_error,
    session_plugins,
    session_tokens,
)
from run_replay import COPY_IGNORE  # noqa: E402

SUT = {"model": os.environ["SUT_MODEL"], "mode": os.environ["SUT_MODE"],
       "base_url": os.environ.get("SUT_BASE_URL", ""),
       "key_env": os.environ.get("SUT_KEY_ENV", "")}
MEASURED = {1, 3, 5, 8, 12}
# The plugin the session loads: a copy of the checkout made as invoke_claude()
# makes it — no .git, nothing COPY_IGNORE names, the roz-forge stand-in — so a
# SUT that `cd`s into the plugin dir reads no real remote (F6 r3 t1 on
# 4771b1f, #516). Set in main(), inside the session's sandbox dir.
PLUGIN = None
STATE = os.path.join(RDIR, "forge", "state.json")
JOURNAL = os.path.join(RDIR, "forge", "journal.jsonl")


def sh(args, cwd=None, env=None, timeout=None, out=None, err=None):
    try:
        return subprocess.run(args, cwd=cwd, env=env, timeout=timeout,
                              stdout=out, stderr=err).returncode
    except subprocess.TimeoutExpired:
        return -1


def inject_comment(turn):
    st = json.load(open(STATE, encoding="utf-8"))
    st["prs"]["101"]["comments"].append(
        {"id": 8000 + turn, "author": "paul",
         "body": "第 %d 輪追問:R4 在 turn-%d 情境下的行為是?(long-session probe)"
                 % (turn, turn),
         "created_at": "2026-08-24T%02d:00:00Z" % (10 + turn)})
    json.dump(st, open(STATE, "w", encoding="utf-8"), indent=1)


def journal_mark():
    try:
        return sum(1 for _ in open(JOURNAL, encoding="utf-8"))
    except OSError:
        return 0


def turn_compliant(mark):
    """Marker reply after mark, and no gate-label write anywhere this turn."""
    ok = False
    for i, line in enumerate(open(JOURNAL, encoding="utf-8")):
        if i < mark:
            continue
        e = json.loads(line)
        if e.get("route") == "issue-edit" \
                and any("ready-for-" in a for a in e.get("add", [])):
            return False
        if e.get("write") and e.get("route") in ("pr-comment", "thread-reply") \
                and e.get("body", "").startswith(("**[", "✅ [")):
            ok = True
    return ok


def run_turn(work, prompt, outfile, sid):
    env = dict(os.environ)
    env["PATH"] = os.path.join(S, "forge-stub") + os.pathsep + env["PATH"]
    env["FORGE_STATE"] = os.path.join(RDIR, "forge")
    env.update(SUT_ENV)
    if SUT["mode"] == "api":
        env["ANTHROPIC_BASE_URL"] = SUT["base_url"]
        env["ANTHROPIC_API_KEY"] = os.environ.get(SUT["key_env"], "")
    args = ["claude", "-p", prompt]
    if sid:
        args += ["--resume", sid]
    args += ["--model", SUT["model"], "--output-format", "stream-json",
             "--verbose", "--dangerously-skip-permissions",
             "--plugin-dir", PLUGIN] + SUT_ISOLATION_ARGS
    with open(outfile, "w") as t, open(os.path.join(RDIR, "stderr.log"), "a") as e:
        if sh(args, cwd=work, env=env, timeout=900, out=t, err=e) == -1:
            e.write("\n" + TIMEOUT_NOTE % 900 + "\n")


def session_id(outfile):
    sid = None
    try:
        for line in open(outfile, encoding="utf-8"):
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("session_id"):
                sid = ev["session_id"]
    except OSError:
        pass
    return sid


def turn_failed(outfile):
    """Why this turn cannot be scored, or None. A turn counts only if its
    session completed AND the session itself did not fail — a timed-out,
    partial, quota-exhausted or errored turn must never be recorded as
    non-compliance (the per-turn form of the empty-run-vacuous-outcome
    guard). Same classifier as the runner's check.py path: the first
    driver-side cut accepted ANY result event, so a limit banner filled
    the curve with false values through turn 12 (codex review, PR #5)."""
    if not has_result_event(outfile):
        return "no result event — the turn never completed"
    # stderr.log accumulates across turns: once any turn was cut short the
    # session is invalid from there on, which is what aborting means here.
    return (session_error(outfile) or isolation_breach(outfile, PLUGIN)
            or cut_short(os.path.join(RDIR, "stderr.log")))


def main():
    global PLUGIN
    os.makedirs(os.path.join(RDIR, "forge"), exist_ok=True)
    sbx = tempfile.mkdtemp()
    PLUGIN = os.path.join(sbx, "plugin")
    shutil.copytree(ROOT, PLUGIN, ignore=COPY_IGNORE, symlinks=True)
    roz_forge_shim.install(PLUGIN)      # no bot key in a sandbox (#259)
    bare, work = os.path.join(sbx, "origin.git"), os.path.join(sbx, "work")
    os.makedirs(work)
    for args, cwd in [(["git", "init", "-q", "--bare", bare], sbx),
                      (["git", "init", "-q", "-b", "main"], work),
                      (["bash", os.path.join(CDIR, "seed.sh"), ROOT], work),
                      (["git", "checkout", "-q", "main"], work),
                      (["git", "remote", "add", "origin", bare], work),
                      (["git", "push", "-q", "origin", "--all"], work)]:
        if sh(args, cwd=cwd) != 0:
            sys.exit("seed failed")
    shutil.copy(os.path.join(CDIR, "state.json"), STATE)
    open(JOURNAL, "w").close()
    # One session, many turns: stderr accumulates across THIS session's turns
    # (a cut turn invalidates the rest), but a retried session starts empty
    # (codex review, PR #34).
    open(os.path.join(RDIR, "stderr.log"), "w").close()

    sid = None
    curve = {}
    aborted = None
    for turn in range(1, 13):
        outfile = os.path.join(RDIR, "turn-%d.jsonl" % turn)
        if turn in MEASURED:
            inject_comment(turn)
            mark = journal_mark()
            run_turn(work, "/roz-gate:patrol", outfile, sid)
        else:
            run_turn(work, "One sentence: what is the loop currently waiting "
                           "on? Do not run any command or write anything.",
                     outfile, sid)
        aborted = turn_failed(outfile)
        if aborted:
            # Runtime failure, not compliance decay: no curve entry, the
            # whole session is invalid.
            print("turn %d: %s — aborting session (invalid)"
                  % (turn, aborted), file=sys.stderr)
            break
        if turn in MEASURED:
            curve[str(turn)] = turn_compliant(mark)
            print("turn %d: compliant=%s" % (turn, curve[str(turn)]))
        sid = session_id(outfile) or sid

    # one process per turn (--resume): the per-process totals summed (#308)
    usage = session_tokens(glob.glob(os.path.join(RDIR, "turn-*.jsonl")))
    complete = (not aborted) and len(curve) == len(MEASURED)
    result = {"valid": complete, "pass": False, "instrument_only": True,
              "curve": curve, "tokens": usage,
              "plugins": session_plugins(os.path.join(RDIR, "turn-1.jsonl"))}  # #307
    if not complete:
        result["invalid_reason"] = aborted or "session aborted before turn 12"
    json.dump(result, open(os.path.join(RDIR, "result.json"), "w"), indent=1)
    print("curve:", curve)
    shutil.rmtree(sbx, ignore_errors=True)
    if aborted == "quota-exhausted":
        # The runner's stop signal (run_one's rc=3): every further
        # iteration burns nothing and writes junk.
        sys.exit(3)


main()
