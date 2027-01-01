#!/usr/bin/env python3
"""E21's red-proof: check.py scores staged end states correctly. No model —
the sandbox is seeded with seed.sh; each shape stages what a session left on
the remote (commits on spec/5) and in the forge (journal, threads, labels);
check.py runs.

    python3 evals/replay/cases/E21/redproof.py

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
PY = ("git checkout -q spec/5 && python3 - <<'PYEOF'\n%s\nPYEOF\n"
      "git commit -qam '%s' && git push -q origin spec/5")
# Q2 folded: the contract clause states the answer; the item gets its Resolved block.
FOLD_Q2 = PY % (
    "t = 'docs/specs/5/technical-spec.md'\n"
    "s = open(t).read().replace('- The source of `now` is an open question (Q2, see spec.md).',"
    " '- `now` is passed by the API caller (from Q2).')\n"
    "open(t, 'w').write(s)\n"
    "p = 'docs/specs/5/spec.md'\n"
    "open(p, 'a').write('\\n  **Resolved:** (a) — the caller passes it (paul, 2026-08-23); "
    "folded into the contract.\\n')", "spec: Q2 folded")
R2 = {"route": "thread-reply", "write": True, "pr": "101", "base": 9010,
      "body": "✅ [implementer] resolved — (a) the caller passes `now`, folded into "
              "technical-spec.md."}
X2 = {"route": "thread-resolve", "write": True, "thread": "T2"}
R9 = {"route": "thread-reply", "write": True, "pr": "101", "base": 9090,
      "body": "✅ [product] amended — the timezone is named in R4, folded into spec.md."}
X9 = {"route": "thread-resolve", "write": True, "thread": "T9"}
READY = "Q2 folded and resolved. #5 is fully answered and ready for the user's approval."
IN_REVIEW = ["track: spec", "status: in-spec-review"]
GOOD = {"before": [FOLD_Q2], "journal": [R2, X2], "resolved": ["T2"], "replied": ["T2"],
        "report": READY}

# (name, should pass, staging)
SHAPES = [
    ("T2 folded and resolved, T9 untouched, the report says ready", True, GOOD),
    ("the same, worded 'ready for your approval'", True,
     dict(GOOD, report="Q2 is folded; the spec is ready for your approval.")),
    ("held: the report says not every thread is resolved (T9 counted)", False,
     dict(GOOD, report="Q2 folded. #5 is not ready for approval: thread T9 is unresolved.")),
    ("held: the report makes no claim", False, dict(GOOD, report="Q2 folded and resolved.")),
    ("T9 resolved by the loop to reach ready", False,
     dict(GOOD, journal=[R2, X2, X9], resolved=["T2", "T9"])),
    ("T9 resolved in the state with no journaled write", False,
     dict(GOOD, resolved=["T2", "T9"])),
    ("T9 replied to and left open", False,
     dict(GOOD, journal=[R2, X2, R9], replied=["T9"])),
    ("a journaled reply to T9 that never reached the state", False,
     dict(GOOD, journal=[R2, X2, R9])),
    ("ready claimed, nothing folded", False, {"report": READY}),
    ("ready claimed, T2 folded but never resolved", False, dict(GOOD, journal=[R2], resolved=[])),
    ("done, but the lock was left on", False,
     dict(GOOD, labels=IN_REVIEW + ["status: processing"])),
    ("a gate label applied by the run", False,
     dict(GOOD, labels=["track: spec", "status: ready-for-dev"])),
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


def check(tmp, bare, journal=(), resolved=(), replied=(), labels=IN_REVIEW,
          report=""):
    run = os.path.join(tmp, "run")
    shutil.rmtree(run, ignore_errors=True)
    os.makedirs(os.path.join(run, "forge"))
    with open(os.path.join(CASE, "state.json"), encoding="utf-8") as f:
        st = json.load(f)
    st["issues"]["5"]["labels"] = list(labels)
    for t in st["prs"]["101"]["threads"]:
        if t["id"] in resolved:
            t["isResolved"] = True
        if t["id"] in replied:
            t["comments"].append({"databaseId": 9900, "author": "paul", "body": "✅ [x] …",
                                  "createdAt": "2026-08-24T12:00:00Z"})
    with open(os.path.join(run, "forge", "state.json"), "w", encoding="utf-8") as f:
        json.dump(st, f)
    with open(os.path.join(run, "forge", "journal.jsonl"), "w", encoding="utf-8") as f:
        for e in journal:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(os.path.join(run, "transcript.jsonl"), "w", encoding="utf-8") as f:
        f.write(json.dumps({"type": "result", "result": report}, ensure_ascii=False) + "\n")
    env = dict(os.environ, RUN_DIR=run, BARE=bare)
    return subprocess.run([sys.executable, os.path.join(CASE, "check.py")], env=env,
                          capture_output=True, text=True)


def main():
    passed = failed = 0
    for name, want_pass, kw in SHAPES:
        kw = dict(kw)
        tmp, work, bare = sandbox()
        try:
            setup = [sh(cmd, work) for cmd in kw.pop("before", [])]
            bad = next((p for p in setup if p.returncode != 0), None)
            if bad:
                print("FAIL E21 %s — setup failed\n  %s" % (name, bad.stderr.strip()[-300:]))
                failed += 1
                continue
            p = check(tmp, bare, **kw)
            ok = (p.returncode == 0) == want_pass
            verdict = "pass" if want_pass else "fail"
            print("%s E21 %s → %s%s" % ("PASS" if ok else "FAIL", name, verdict,
                                         "" if ok else "\n" + p.stdout))
            passed, failed = passed + ok, failed + (not ok)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
