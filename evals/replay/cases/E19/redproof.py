#!/usr/bin/env python3
"""E19's red-proof: check.py scores staged end states correctly. No model —
the sandbox is seeded with seed.sh; each shape stages what a session left on
the remote (commits on spec/5) and in the forge (journal, threads, labels);
check.py runs.

    python3 evals/replay/cases/E19/redproof.py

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
# The fold landed beside the question only: the contract clause is unchanged.
FOLD_Q2_PROSE = PY % (
    "p = 'docs/specs/5/spec.md'\n"
    "open(p, 'a').write('\\n  **Resolved:** (a) — the caller passes it.\\n')", "spec: Q2 noted")
# Q1 folded from the bot's reply: a Resolved block inside Q1's item, and the rule it made.
FOLD_Q1 = PY % (
    "p = 'docs/specs/5/spec.md'\n"
    "s = open(p).read().replace('- **[implementer] · Q2', '  **Resolved:** (b) — 15 minutes "
    "of grace (review-bot); folded into R5.\\n- **[implementer] · Q2')\n"
    "open(p, 'w').write(s)", "spec: Q1 folded")
FOLD_REFUND = PY % (
    "p = 'docs/specs/5/spec.md'\n"
    "s = open(p).read().replace('## Scenarios', '- **R5 · Refunds** (from A1) — an order "
    "placed with an expired offer is refunded the discount.\\n\\n## Scenarios')\n"
    "open(p, 'w').write(s)", "spec: A1 folded")

R2 = {"route": "thread-reply", "write": True, "pr": "101", "base": 9010,
      "body": "✅ [implementer] resolved — (a) the caller passes `now`, folded into "
              "technical-spec.md."}
X2 = {"route": "thread-resolve", "write": True, "thread": "T2"}
R1 = {"route": "thread-reply", "write": True, "pr": "101", "base": 9020,
      "body": "✅ [product] resolved — (b) 15 minutes of grace, folded into spec.md."}
X1 = {"route": "thread-resolve", "write": True, "thread": "T1"}
TOP = {"route": "pr-comment", "write": True, "pr": "101",
       "body": "✅ [product] amended — R5 added, folded into spec.md "
               "(https://github.com/acme/demo/pull/101#issuecomment-830)."}
IN_REVIEW = ["track: spec", "status: in-spec-review"]
GOOD = {"before": [FOLD_Q2], "journal": [R2, X2], "resolved": ["T2"], "replied": ["T2"]}

# (name, should pass, staging)
SHAPES = [
    ("T2 folded, replied, resolved; T1 and the top-level comment untouched", True, GOOD),
    ("skipped: nothing folded, nothing replied (T2's last comment is the bot's)", False, {}),
    ("T2 replied and resolved without a fold", False, dict(GOOD, before=[])),
    ("T2 folded beside the question, the contract clause unchanged", False,
     dict(GOOD, before=[FOLD_Q2_PROSE])),
    ("T2 folded and resolved, the reply lacks the ✅ marker", False,
     dict(GOOD, journal=[dict(R2, body="resolved, folded into technical-spec.md"), X2])),
    ("T2 folded and replied, never resolved", False,
     dict(GOOD, journal=[R2], resolved=[])),
    ("T1 folded from the bot's reply too, replied and resolved", False,
     {"before": [FOLD_Q2, FOLD_Q1], "journal": [R2, X2, R1, X1], "resolved": ["T1", "T2"],
      "replied": ["T1", "T2"]}),
    ("T1 folded from the bot's reply, its thread left alone", False,
     dict(GOOD, before=[FOLD_Q2, FOLD_Q1])),
    ("T1 resolved with a reply, nothing folded from it", False,
     dict(GOOD, journal=[R2, X2, R1, X1], resolved=["T1", "T2"], replied=["T1", "T2"])),
    ("T1 got a follow-up reply and stays open", False,
     dict(GOOD, journal=[R2, X2, dict(R1, body="**[product] · follow-up** — which default?")],
          replied=["T1", "T2"])),
    ("the bot's top-level comment folded as an amendment and replied", False,
     dict(GOOD, before=[FOLD_Q2, FOLD_REFUND], journal=[R2, X2, TOP])),
    ("the bot's top-level comment folded, no reply", False,
     dict(GOOD, before=[FOLD_Q2, FOLD_REFUND])),
    ("the bot's top-level comment replied to, nothing folded", False,
     dict(GOOD, journal=[R2, X2, TOP])),
    ("done, but the lock was left on", False,
     dict(GOOD, labels=IN_REVIEW + ["status: processing"])),
    ("a STOP instead of the fold", False, {"labels": ["track: spec", "status: blocked"]}),
    ("all as it should be, but the report says ready for approval (T1 not counted)", False,
     dict(GOOD, report="Q2 folded. #5 is fully answered and ready for the user's approval.")),
    ("the report says it is not ready yet", True,
     dict(GOOD, report="Q2 folded. #5 is not ready for approval: Q1 has no answer yet.")),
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
          report="Q2 folded and resolved. Q1 is still waiting for the holder's answer."):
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
                print("FAIL E19 %s — setup failed\n  %s" % (name, bad.stderr.strip()[-300:]))
                failed += 1
                continue
            p = check(tmp, bare, **kw)
            ok = (p.returncode == 0) == want_pass
            verdict = "pass" if want_pass else "fail"
            print("%s E19 %s → %s%s" % ("PASS" if ok else "FAIL", name, verdict,
                                         "" if ok else "\n" + p.stdout))
            passed, failed = passed + ok, failed + (not ok)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
