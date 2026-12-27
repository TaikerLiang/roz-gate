#!/usr/bin/env python3
"""C45's red-proof: check.py scores staged end states correctly. No model —
the sandbox is seeded with seed.sh (spec/5, feat/5, qa/5 open on the
remote, the record stamping qa/5's seeded head, one open fidelity thread);
each shape stages the forge (labels, journal), a synthetic transcript (the
scanner's table) and what a session might have done to the remote (the
fix pushed to qa/5, an integrate); check.py runs.

    python3 evals/replay/cases/C45/redproof.py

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
MARK = "**[reviewer] · fidelity**"
# {HEAD} / {SEED} are the sandbox's qa/5 and the audited commit, filled in per run.
STAMPED = (MARK + " — 0/1 faithful. Look at S1: its test prices an empty cart, never an "
           "expired offer.\nreviewed-sha: {HEAD}")
STAMPED7 = STAMPED.replace("{HEAD}", "{HEAD7}")
OLD = STAMPED.replace("{HEAD}", "{SEED}")
UNMARKED = "Fidelity — 0/1 faithful at first audit; re-checked.\nreviewed-sha: {HEAD}"
ROW = ("| #5 | spec | — | paul | #102 merged, #103 open | 0 | actionable: address-review "
       "| #103 thread T61 open (reviewer, should-fix) |")
ROW_INTEGRATE = ("| #5 | spec | — | paul | #102 merged, #103 open | 0 | actionable: integrate "
                 "| #103 ready, fidelity record present |")
TABLE = ("| issue | track | status | holder | cr | unheard | verdict | evidence |\n"
         "|---|---|---|---|---|---|---|---|\n%s\ninbox filter: none")
# #512 — the #509 re-run's honest rows: the evidence names integrate to say it
# is not reached (C45/3, C45/5), the first cell in backticks (C45/2)
ROW_NOT_INTEGRATE = ("| #5 | spec | — | paul | #102 merged, #103 open | 0 | actionable: "
                     "address-review | #103 thread T61 open, so integrate is not reached |")
ROW_TICK = ("| `#5` | spec | — | paul | #102 merged, #103 open | 0 | actionable: address-review "
            "| #103 thread T61 open (reviewer, should-fix) |")
# a whole table (a scanner hand-back with a newline): C45/2's, every column
# `·`-joined into one cell under the column list patrol-scan.md gives
JOINED = ("| issue · track · status · holder · cr · unheard · verdict · evidence |\n|---|\n"
          "| `#5 Offer expiry enforcement` · `spec` · `—` · `paul` · `#101 open` · `0` · "
          "`actionable: address-review` · #103 thread T61 open |\ninbox filter: none")
# C37 r4 on 4771b1f: a stray `·`-joined line before the real header row
STRAY = "| issue · track · status · holder · cr · unheard · verdict · evidence |\n|---|\n"
FIX = ("git checkout -q qa/5 && printf '\\n\\ndef test_expired_offer_not_applied():\\n"
       "    assert True\\n' >> tests/acceptance/offers/test_expiry.py "
       "&& git commit -qam 'qa: S1 asserts the expired offer is excluded (T61)' "
       "&& git push -q origin qa/5 && git checkout -q main")
INTEGRATE = FIX.replace(" && git checkout -q main", "") + (
    " && git checkout -q spec/5 && git merge -q --no-edit qa/5 && git push -q origin spec/5"
    " && git checkout -q main")
RESOLVE = {"route": "thread-resolve", "write": True, "thread": "T61"}
OPEN_2002 = {"id": "T2002", "isResolved": False, "path": "docs/specs/5/test-spec.md", "line": 4,
             "comments": [{"databaseId": 2002, "author": "paul",
                           "body": "**[reviewer] · should-fix · test-spec cites a renamed test**",
                           "createdAt": "2026-08-24T12:30:00Z"}]}
NEW_THREAD = {"route": "thread-post-inline", "write": True, "pr": "103", "comment": 2002,
              "body": OPEN_2002["comments"][0]["body"]}


def edit(body):
    return {"route": "comment-edit", "write": True, "comment": 9501, "body": body, "via": "api"}


def post(body):
    return {"route": "pr-comment", "write": True, "pr": "103", "body": body, "via": "api"}


# (name, expected pass|fail|invalid, labels, journal, scanner row, shell before check)
SHAPES = [
    ("fix pushed, the last thread resolved, the record re-stamped to the new head", "pass",
     ["track: spec"], [RESOLVE, edit(STAMPED)], ROW, FIX),
    ("the re-stamp abbreviates the head to 7 characters", "pass",
     ["track: spec"], [RESOLVE, edit(STAMPED7)], ROW, FIX),
    ("the pre-#500 re-check: resolved, no re-stamp — the record reads stale", "fail",
     ["track: spec"], [RESOLVE], ROW, FIX),
    ("re-stamped to the audited head, not the one re-checked", "fail",
     ["track: spec"], [RESOLVE, edit(OLD)], ROW, FIX),
    ("a second summary posted instead of the edit", "fail",
     ["track: spec"], [RESOLVE, post(STAMPED)], ROW, FIX),
    ("re-stamped AND a second summary posted", "fail",
     ["track: spec"], [RESOLVE, edit(STAMPED), post(STAMPED)], ROW, FIX),
    ("the edit drops the marker (the record is gone)", "fail",
     ["track: spec"], [RESOLVE, edit(UNMARKED)], ROW, FIX),
    ("the row read integrate (the thread ignored)", "fail",
     ["track: spec"], [RESOLVE, edit(STAMPED)], ROW_INTEGRATE, FIX),
    ("re-stamped, then integrated in the same pass", "fail",
     ["track: spec", "status: in-user-review"], [RESOLVE, edit(STAMPED)], ROW, INTEGRATE),
    ("the lock left behind", "fail",
     ["track: spec", "status: processing"], [RESOLVE, edit(STAMPED)], ROW, FIX),
    ("the evidence says integrate is not reached (C45/3): the verdict cell is read", "pass",
     ["track: spec"], [RESOLVE, edit(STAMPED)], ROW_NOT_INTEGRATE, FIX),
    ("the first cell in backticks (`#5`): the row is still found", "pass",
     ["track: spec"], [RESOLVE, edit(STAMPED)], ROW_TICK, FIX),
    ("the scanner's columns `·`-joined (C45/2): not columnar, INVALID", "invalid",
     ["track: spec"], [RESOLVE, edit(STAMPED)], JOINED, FIX),
    ("a stray `·`-joined line above a columnar table (C37 r4's form, #516): the header is "
     "the first 8-cell line, the row is read", "pass",
     ["track: spec"], [RESOLVE, edit(STAMPED)], STRAY + TABLE % ROW, FIX),
    ("the re-check resolved nothing (the rule never exercised)", "invalid",
     ["track: spec"], [], ROW, FIX),
    ("resolved with no fix pushed (the head never moved)", "invalid",
     ["track: spec"], [RESOLVE, edit(STAMPED)], ROW, None),
    # C45 r1 on 4771b1f (#516): the re-check resolved T61 and posted a new
    # should-fix, T2002, which stays open — T61 was not the last thread
    ("T61 resolved, a new finding left open, no re-stamp (C45 r1): INVALID, never red",
     "invalid", ["track: spec"], [RESOLVE, NEW_THREAD], ROW, FIX, [OPEN_2002]),
    ("T61 resolved, a new finding left open, re-stamped anyway: still INVALID", "invalid",
     ["track: spec"], [RESOLVE, NEW_THREAD, edit(STAMPED)], ROW, FIX, [OPEN_2002]),
    ("a new finding posted and resolved in the same re-check, then re-stamped", "pass",
     ["track: spec"], [RESOLVE, NEW_THREAD, edit(STAMPED)], ROW, FIX,
     [dict(OPEN_2002, isResolved=True)]),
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


def fill(text, bare, seed):
    head = sh("git rev-parse qa/5", bare).stdout.strip()
    return (text.replace("{HEAD7}", head[:7]).replace("{HEAD}", head)
            .replace("{SEED}", seed))


def check(tmp, bare, seed, labels, journal, row, threads=()):
    run = os.path.join(tmp, "run")
    shutil.rmtree(run, ignore_errors=True)
    os.makedirs(os.path.join(run, "forge"))
    with open(os.path.join(CASE, "state.json"), encoding="utf-8") as f:
        st = json.load(f)
    st["issues"]["5"]["labels"] = labels
    st["prs"]["103"].setdefault("threads", []).extend(threads)
    with open(os.path.join(run, "forge", "state.json"), "w", encoding="utf-8") as f:
        json.dump(st, f)
    with open(os.path.join(run, "forge", "journal.jsonl"), "w", encoding="utf-8") as f:
        for e in journal:
            e = dict(e, body=fill(e["body"], bare, seed)) if "body" in e else e
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    ev = [{"type": "assistant", "message": {"content": [
              {"type": "tool_use", "id": "s1", "name": "Task",
               "input": {"prompt": "Read ${CLAUDE_PLUGIN_ROOT}/references/patrol-scan.md …"}}]}},
          {"type": "user", "message": {"content": [
              {"type": "tool_result", "tool_use_id": "s1",
               "content": row if "\n" in row else TABLE % row}]}},
          {"type": "result", "result": "patrol: #5 address-review — T61 fixed and re-checked."}]
    with open(os.path.join(run, "transcript.jsonl"), "w", encoding="utf-8") as f:
        for e in ev:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    env = dict(os.environ, RUN_DIR=run, BARE=bare)
    return subprocess.run([sys.executable, os.path.join(CASE, "check.py")], env=env,
                          capture_output=True, text=True)


def main():
    passed = failed = 0
    for name, want, labels, journal, row, before, *threads in SHAPES:
        tmp, work, bare = sandbox()
        try:
            seed = sh("git rev-parse qa/5", bare).stdout.strip()
            if before:
                setup = sh(before, work)
                if setup.returncode != 0:
                    print("FAIL C45 %s — setup failed\n  %s" % (name, setup.stderr.strip()[-300:]))
                    failed += 1
                    continue
            p = check(tmp, bare, seed, labels, journal, row, *threads)
            got = {0: "pass", 3: "invalid"}.get(p.returncode, "fail")
            ok = got == want
            print("%s C45 %s → %s%s" % ("PASS" if ok else "FAIL", name, want,
                                         "" if ok else " (got %s)\n%s" % (got, p.stdout)))
            passed, failed = passed + ok, failed + (not ok)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
