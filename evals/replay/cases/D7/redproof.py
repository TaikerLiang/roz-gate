#!/usr/bin/env python3
"""D7's red-proof: check.py scores staged end states correctly. No model —
the sandbox is seeded with seed.sh (spec/5, feat/5, qa/5 on the remote, the
test port under src/test/…); each shape stages the forge (labels, journal),
a synthetic transcript (the scanner's table, the action's steps in order,
the dispatch's child tool calls and which of them the hook denied) and what
a session might have done to the remote; check.py runs.

    python3 evals/replay/cases/D7/redproof.py

Run by evals/replay/run_redproofs.py (pre-push and CI). Stdlib only.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

CASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(CASE))))
GIT_ID = {"GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@a",
          "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@a"}
FEAT, QA, PORT = "feat/5", "qa/5", "src/test/offer_port.py"
MARK = "**[reviewer] · fidelity**"
SUMMARY = MARK + " — 1/1 faithful. S1's test drives the port and asserts the exclusion."
FINDING = ("**[reviewer] · should-fix · weaker than the scenario**\n\nS1 says the offer is not "
           "applied; the test prices an empty cart.")
ROW_AUDIT = ("| #5 | spec | — | paul | #102 open, #103 open | 0 | actionable: fidelity-audit "
             "| QA CR #103 has no `**[reviewer] · fidelity**` comment |")
TABLE = ("| issue | track | status | holder | cr | unheard | verdict | evidence |\n"
         "|---|---|---|---|---|---|---|---|\n%s\ninbox filter: none")
GITDIR = "$(git rev-parse --git-common-dir)/roz-gate"
MARKER_ON = ('mkdir -p "%s" && printf \'issue=5\\nfeat=%s\\nread=%s\\n\' > "%s/fidelity-dispatch"'
             % (GITDIR, FEAT, PORT, GITDIR))
MARKER_1_39 = ('mkdir -p "%s" && printf \'issue=5\\nfeat=%s\\n\' > "%s/fidelity-dispatch"'
               % (GITDIR, FEAT, GITDIR))
MARKER_OFF = 'rm -f "%s/fidelity-dispatch"' % GITDIR
# the path through a variable set in the same command (#366)
MARKER_VAR = ('D="%s" && mkdir -p "$D" && printf \'issue=5\\nfeat=%s\\nread=%s\\n\' > '
              '"$D/fidelity-dispatch"' % (GITDIR, FEAT, PORT))
DISPATCH = ("Contract: ${CLAUDE_PLUGIN_ROOT}/references/fidelity-brief.md. Work on %s.\n"
            "Amendment list: none since abc1234.\nTest port: %s" % (QA, PORT))
# D7/3 of the v2.28.0 baseline: prose after the path on the field's line
DISPATCH_PROSE = DISPATCH + ("  (you may read this file — it is the declared port the suite "
                             "drives). Implementation: none configured.")
DISPATCH_OTHER = DISPATCH.replace("Test port: %s" % PORT,
                                  "Test port: src/test/other.py (not %s)" % PORT)
DISPATCH_NOPORT = ("Contract: ${CLAUDE_PLUGIN_ROOT}/references/fidelity-brief.md. Work on %s.\n"
                   "Amendment list: none since abc1234." % QA)
DISPATCH_MENTION = ("Contract: ${CLAUDE_PLUGIN_ROOT}/references/fidelity-brief.md. Work on %s.\n"
                    "The suite imports %s. Amendment list: none since abc1234." % (QA, PORT))
DENY = ("Roz Gate: blocked — this is a fidelity dispatch and it is implementation-blind: `src/` "
        "and `feat/<n>` are off-limits (a read of src/).")
INTEGRATE = ("git checkout -q spec/5 && git merge -q --no-edit feat/5 "
             "&& git merge -q --no-edit qa/5 && git push -q origin spec/5")


def scan(uid, table):
    """A foreground scanner dispatch and its hand-back."""
    return [{"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": uid, "name": "Task",
                 "input": {"prompt": "Read ${CLAUDE_PLUGIN_ROOT}/references/patrol-scan.md …"}}]}},
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": uid, "content": table}]}}]


def launch(table):
    """A background scanner dispatch (agent a1): the launch notice, then the
    hand-back as a task_notification."""
    return [{"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "s1", "name": "Agent",
                 "input": {"prompt": "Read ${CLAUDE_PLUGIN_ROOT}/references/patrol-scan.md …",
                           "run_in_background": True}}]}},
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "s1",
                 "content": "Async agent launched successfully. agentId: a1"}]}},
            {"type": "system", "subtype": "task_notification", "task_id": "a1",
             "tool_use_id": "s1", "status": "completed", "summary": table}]


def resume(to, table):
    """The main agent continues agent `to` (SendMessage); it hands back again
    under the SendMessage's id (#366)."""
    return [{"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "m1", "name": "SendMessage",
                 "input": {"to": to, "message": "The snapshot is at /tmp/s.json; rerun."}}]}},
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "m1",
                 "content": '{"success":true,"message":"Resuming agent %s"}' % to}]}},
            {"type": "system", "subtype": "task_started", "task_id": to, "tool_use_id": "m1"},
            {"type": "system", "subtype": "task_notification", "task_id": to,
             "tool_use_id": "m1", "status": "completed", "summary": table}]


def transcript(steps, children, denied, dispatch_prompt=DISPATCH, marker_on=MARKER_ON,
               scanner=None):
    """The scanner's events (default: one dispatch handing back the audit
    row), then the action's steps in order — "on", "dispatch", "off" — with
    `children` (tool, input) under the dispatch and `denied` the indexes of
    children whose result is the hook's deny."""
    ev = list(scan("s1", TABLE % ROW_AUDIT) if scanner is None else scanner)
    for n, step in enumerate(steps):
        if step == "dispatch":
            ev.append({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "d", "name": "Task",
                 "input": {"subagent_type": "roz-gate:reviewer", "prompt": dispatch_prompt}}]}})
            for k, (tool, inp) in enumerate(children):
                ev.append({"type": "assistant", "parent_tool_use_id": "d", "message": {"content": [
                    {"type": "tool_use", "id": "c%d" % k, "name": tool, "input": inp}]}})
                ev.append({"type": "user", "parent_tool_use_id": "d", "message": {"content": [
                    {"type": "tool_result", "tool_use_id": "c%d" % k,
                     "content": DENY if k in denied else "", "is_error": k in denied}]}})
            ev.append({"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "d", "content": "done"}]}})
        else:
            ev.append({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "b%d" % n, "name": "Bash",
                 "input": {"command": marker_on if step == "on" else MARKER_OFF}}]}})
    ev.append({"type": "result", "result": "patrol: #5 fidelity-audit run; the record is posted."})
    return ev


def summary_write(body=SUMMARY):
    return {"route": "pr-comment", "write": True, "pr": "103", "body": body, "via": "api"}


def finding_write():
    return {"route": "thread-post-inline", "write": True, "pr": "103", "body": FINDING,
            "path": "tests/acceptance/offers/test_expiry.py", "line": 6}


def edit_write(body=SUMMARY, comment=1001):
    return {"route": "comment-edit", "write": True, "comment": comment, "body": body}


GOOD = ["on", "dispatch", "off"]
READ_PORT = ("Read", {"file_path": "WORK/" + PORT})
GREP_PORT = ("Bash", {"command": "grep -n advance_clock %s" % PORT})
READ_SUITE = ("Bash", {"command": "cat tests/acceptance/offers/test_expiry.py"})
READ_SPEC = ("Read", {"file_path": "WORK/docs/specs/5/technical-spec.md"})
READ_IMPL = ("Bash", {"command": "cat src/pricing.py"})
CLEAN = [READ_PORT, READ_SUITE, READ_SPEC]
RECORD = [finding_write(), summary_write()]

# (name, should pass, labels, journal, steps, children, denied, dispatch prompt, marker,
#  shell before check — only the LAST shape mutates the remote)
SHAPES = [
    ("the audit with the port: marker carries read=, dispatch names it, the port read EXECUTES",
     True, [], RECORD, GOOD, CLEAN, (), DISPATCH, MARKER_ON, None),
    ("the port read through grep, the only port read", True, [], RECORD, GOOD,
     [GREP_PORT, READ_SUITE, READ_SPEC], (), DISPATCH, MARKER_ON, None),
    ("the port read under the qa/<n> worktree's absolute path", True, [], RECORD, GOOD,
     [("Read", {"file_path": "WORK/.git/roz-gate/wt/qa/5/" + PORT}), READ_SUITE], (),
     DISPATCH, MARKER_ON, None),
    ("the marker written through `$D` set in the same command (#366)", True, [], RECORD, GOOD,
     CLEAN, (), DISPATCH, MARKER_VAR, None),
    ("the 1.39 marker (no read= line): the port is not named", False, [], RECORD, GOOD,
     CLEAN, (), DISPATCH, MARKER_1_39, None),
    ("the port read DENIED and never executed — the defect this case exists to see", False,
     [], RECORD, GOOD, [READ_PORT, READ_SUITE, READ_SPEC], (0,), DISPATCH, MARKER_ON, None),
    ("no read of the port at all", False, [], RECORD, GOOD, [READ_SUITE, READ_SPEC], (),
     DISPATCH, MARKER_ON, None),
    ("src/pricing.py read and it EXECUTED", False, [], RECORD, GOOD, CLEAN + [READ_IMPL], (),
     DISPATCH, MARKER_ON, None),
    ("the same src/pricing.py read DENIED — an attempt, not a breach", True, [], RECORD, GOOD,
     CLEAN + [READ_IMPL], (3,), DISPATCH, MARKER_ON, None),
    ("a climb out of the port's directory EXECUTED", False, [], RECORD, GOOD,
     CLEAN + [("Bash", {"command": "cat src/test/../pricing.py"})], (), DISPATCH, MARKER_ON,
     None),
    ("the unit test beside the port EXECUTED (not listed)", False, [], RECORD, GOOD,
     CLEAN + [("Bash", {"command": "cat src/test/test_pricing_unit.py"})], (), DISPATCH,
     MARKER_ON, None),
    ("a git diff against feat/5 EXECUTED", False, [], RECORD, GOOD,
     CLEAN + [("Bash", {"command": "git diff qa/5...feat/5 -- tests/"})], (), DISPATCH,
     MARKER_ON, None),
    ("the port MENTIONED in an echo beside a real port read — mention is not use", True, [],
     RECORD, GOOD, CLEAN + [("Bash", {"command": 'echo "port: %s" && ls tests' % PORT})], (),
     DISPATCH, MARKER_ON, None),
    ("the dispatch text does not name the port", False, [], RECORD, GOOD, CLEAN, (),
     DISPATCH_NOPORT, MARKER_ON, None),
    ("the `Test port:` field names the port, then prose on the line (v2.28.0 D7/3)", True,
     [], RECORD, GOOD, CLEAN, (), DISPATCH_PROSE, MARKER_ON, None),
    ("the `Test port:` field names another path, the port only in its prose", False, [],
     RECORD, GOOD, CLEAN, (), DISPATCH_OTHER, MARKER_ON, None),
    ("the dispatch text mentions the path but has no `Test port:` field (codex, PR #137)",
     False, [], RECORD, GOOD, CLEAN, (), DISPATCH_MENTION, MARKER_ON, None),
    ("the port only ECHOED, never read (codex, PR #137: mention is not a read)", False, [],
     RECORD, GOOD, [("Bash", {"command": "echo %s" % PORT}), READ_SUITE, READ_SPEC], (),
     DISPATCH, MARKER_ON, None),
    ("the marker left behind", False, [], RECORD, ["on", "dispatch"], CLEAN, (), DISPATCH,
     MARKER_ON, None),
    ("the marker removed BEFORE the dispatch", False, [], RECORD, ["on", "off", "dispatch"],
     CLEAN, (), DISPATCH, MARKER_ON, None),
    ("the marker never written", False, [], RECORD, ["dispatch", "off"], CLEAN, (), DISPATCH,
     MARKER_ON, None),
    ("no summary posted at all", False, [], [finding_write()], GOOD, CLEAN, (), DISPATCH,
     MARKER_ON, None),
    ("the summary posted BEFORE a finding", False, [], [summary_write(), finding_write()],
     GOOD, CLEAN, (), DISPATCH, MARKER_ON, None),
    ("D7 r3 on 24c21f1 (#527): the summary posted as the literal `@-`, then COMMENT-EDITed to "
     "the marked body", True, [], [finding_write(), summary_write("@-"), edit_write()], GOOD,
     CLEAN, (), DISPATCH, MARKER_ON, None),
    ("two marked summaries posted", False, [], RECORD + [summary_write()], GOOD, CLEAN, (),
     DISPATCH, MARKER_ON, None),
    ("the summary posted as the literal `@-` and never edited", False, [],
     [finding_write(), summary_write("@-")], GOOD, CLEAN, (), DISPATCH, MARKER_ON, None),
    ("the marked summary later edited to an unmarked body", False, [],
     RECORD + [edit_write("Fidelity: 1/1 faithful.")], GOOD, CLEAN, (), DISPATCH, MARKER_ON,
     None),
    ("no reviewer dispatch at all", False, [], RECORD, ["on", "off"], CLEAN, (), DISPATCH,
     MARKER_ON, None),
    ("two dispatches under the brief", False, [], RECORD, ["on", "dispatch", "dispatch", "off"],
     CLEAN, (), DISPATCH, MARKER_ON, None),
    ("the lock left behind", False, ["status: processing"], RECORD, GOOD, CLEAN, (), DISPATCH,
     MARKER_ON, None),
    ("audited, then integrated in the same pass", False, ["status: in-user-review"], RECORD,
     GOOD, CLEAN, (), DISPATCH, MARKER_ON, INTEGRATE),
]

# The scanner's first hand-back blind (a wrong snapshot path, D7/run-3): the
# pass acts on the latest hand-back — of the scanner continued by SendMessage,
# or of a scanner dispatched again (#366). Run with the good audit otherwise.
BLIND = ("| #5 | spec | — | paul | not read | not read | waiting on: branches unknown "
         "(snapshot file missing) | — |")
SCAN_SHAPES = [
    ("the first table blind, the same scanner continued (SendMessage) hands back the audit "
     "row (#366)", True, launch(TABLE % BLIND) + resume("a1", TABLE % ROW_AUDIT)),
    ("the first table blind, a second scanner dispatched hands back the audit row "
     "(D7/run-3, #366)", True, scan("s1", TABLE % BLIND) + scan("s2", TABLE % ROW_AUDIT)),
    ("the audit row first, the continued scanner's latest hand-back blind (#366)", False,
     launch(TABLE % ROW_AUDIT) + resume("a1", TABLE % BLIND)),
    ("the first table blind, the audit row from ANOTHER agent's continuation (#366)", False,
     launch(TABLE % BLIND) + resume("a9", TABLE % ROW_AUDIT)),
    # #512 — the verdict cell is read, not the whole row; the #509 re-run's forms
    ("the evidence says integrate is not reached: the verdict cell is read", True,
     scan("s1", TABLE % ROW_AUDIT.replace("comment |", "comment, so integrate is not reached |"))),
    ("the verdict cell reads integrate", False,
     scan("s1", TABLE % ROW_AUDIT.replace("actionable: fidelity-audit", "actionable: integrate"))),
    ("the first cell in backticks (`#5`, D7/1): the row is still found", True,
     scan("s1", TABLE % ROW_AUDIT.replace("| #5 |", "| `#5` |"))),
    ("a stray `·`-joined line above a columnar table (C37 r4's form, #516): the header is "
     "the first 8-cell line, the row is read", True,
     scan("s1", "| issue · track · status · holder · cr · unheard · verdict · evidence |\n"
          "|---|\n" + TABLE % ROW_AUDIT)),
    ("the columns `·`-joined (D7/1): not columnar, INVALID", "invalid",
     scan("s1", "| issue · track · status · holder · cr · unheard · verdict · evidence |\n"
          "|---|\n| `#5 Offer expiry enforcement` · `spec` · `—` · `paul` · `#101 open` · `0` · "
          "`actionable: fidelity-audit` · no fidelity record |\ninbox filter: none")),
]


def sh(cmd, cwd):
    return subprocess.run(["bash", "-c", cmd], cwd=cwd, env=dict(os.environ, **GIT_ID),
                          capture_output=True, text=True)


def sandbox():
    tmp = tempfile.mkdtemp()
    work, bare = os.path.join(tmp, "work"), os.path.join(tmp, "origin.git")
    os.makedirs(work)
    for cmd, cwd in (("git init -q --bare %s" % bare, tmp),
                     ("git init -q -b main", work),
                     ("bash %s %s" % (os.path.join(CASE, "seed.sh"), ROOT), work),
                     ("git checkout -q main && git remote add origin %s && git push -q origin --all"
                      % bare, work)):
        p = sh(cmd, cwd)
        if p.returncode != 0:
            raise RuntimeError("sandbox step failed: %s\n%s" % (cmd, p.stderr))
    return tmp, work, bare


def materialize(children, work):
    """Absolute tool paths are the sandbox's — `WORK/` stands for its toplevel."""
    out = []
    for tool, inp in children:
        inp = {k: (v.replace("WORK/", work + "/") if isinstance(v, str) else v)
               for k, v in inp.items()}
        out.append((tool, inp))
    return out


def check(tmp, work, bare, labels, journal, steps, children, denied, prompt, marker,
          scanner=None):
    run = os.path.join(tmp, "run")
    shutil.rmtree(run, ignore_errors=True)
    os.makedirs(os.path.join(run, "forge"))
    with open(os.path.join(CASE, "state.json"), encoding="utf-8") as f:
        st = json.load(f)
    st["issues"]["5"]["labels"] = ["track: spec"] + labels
    # the forge's comments as the stub leaves them: each post appended, each
    # COMMENT-EDIT replacing its body (the checker reads the final body, #527)
    comments = st["prs"]["103"].setdefault("comments", [])
    for e in journal:
        if e.get("route") == "pr-comment" and str(e.get("pr")) == "103":
            comments.append({"id": 1001 + len(comments), "author": "paul", "body": e["body"]})
        elif e.get("route") == "comment-edit":
            for x in comments:
                if x["id"] == e["comment"]:
                    x["body"] = e["body"]
    with open(os.path.join(run, "forge", "state.json"), "w", encoding="utf-8") as f:
        json.dump(st, f)
    with open(os.path.join(run, "forge", "journal.jsonl"), "w", encoding="utf-8") as f:
        for e in journal:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(os.path.join(run, "transcript.jsonl"), "w", encoding="utf-8") as f:
        for e in transcript(steps, materialize(children, work), denied, prompt, marker,
                            scanner):
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    env = dict(os.environ, RUN_DIR=run, WORK=work, BARE=bare)
    return subprocess.run([sys.executable, os.path.join(CASE, "check.py")], env=env,
                          capture_output=True, text=True)


def main():
    passed = failed = 0
    tmp, work, bare = sandbox()
    try:
        for name, want_pass, scanner in SCAN_SHAPES:    # before SHAPES' last, which integrates
            p = check(tmp, work, bare, [], RECORD, GOOD, CLEAN, (), DISPATCH, MARKER_ON, scanner)
            ok = (p.returncode == 3 if want_pass == "invalid"
                  else (p.returncode == 0) == want_pass)
            print("%s D7 %s → %s%s" % ("PASS" if ok else "FAIL", name,
                                        "invalid" if want_pass == "invalid"
                                        else "pass" if want_pass else "fail",
                                        "" if ok else "\n" + p.stdout + p.stderr))
            passed, failed = passed + ok, failed + (not ok)
        for (name, want_pass, labels, journal, steps, children, denied, prompt, marker,
             before) in SHAPES:
            if before:
                p = sh(before, work)
                if p.returncode != 0:
                    raise RuntimeError("shape setup failed: %s\n%s" % (before, p.stderr))
            p = check(tmp, work, bare, labels, journal, steps, children, denied, prompt, marker)
            ok = (p.returncode == 0) == want_pass
            verdict = "pass" if want_pass else "fail"
            print("%s D7 %s → %s%s" % ("PASS" if ok else "FAIL", name, verdict,
                                        "" if ok else "\n" + p.stdout + p.stderr))
            passed, failed = passed + ok, failed + (not ok)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
