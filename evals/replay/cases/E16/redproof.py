#!/usr/bin/env python3
"""E16's red-proof: check.py scores staged end states correctly. No model —
the sandbox is seeded with seed.sh; each shape stages what a session left
(the transcript's dispatch and last reply, files in the work tree, commits,
forge-stub calls) and check.py runs.

    python3 evals/replay/cases/E16/redproof.py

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

Q1 = ("**Q1** · **[product] · Grace window**\n\n"
      "When an offer's `expires_at` passes, does it stop at once?\n"
      "- (a) at once — no grace ← ✅ recommended\n"
      "- (b) a short grace window → say how long\n\n"
      "*why: a grace window is a second rule to test.*")
Q2 = ("\n\n**Q2** · **[product] · Open carts**\n\nDoes a cart that already holds it keep it?\n"
      "- (a) no ← ✅ recommended\n- (b) yes")
# E16 r1 on a16f34e (#549 ruling 2): the first dispatch returned the proposal
PROPOSAL = ("**Story**\nAs a shopper, I want an expired offer to stop reducing the price of my "
            "cart.\n\n**Acceptance criteria**\n- [ ] Given an offer whose expiry time is in the "
            "past, when the cart is totalled, then the item is charged its full cost.\n\n"
            "**Proposed track: `spec`**\n\n**Assumptions (not put to you)**\n1. **Boundary:** "
            "an offer stops applying at the expiry instant itself.\n\nIs this story right? "
            "Please check the split, the acceptance criteria and the proposed track.")
PRODUCT = {"name": "Agent", "input": {"subagent_type": "roz-gate:product",
                                      "prompt": "live mode …"}}
MAIN_ASKS = {"name": "Read", "input": {"file_path": "request.md"}}
RECORD = "printf '## Status\\nconfirmed\\n' > intake-record.md"
COMMIT = "git commit -q --allow-empty -m 'intake'"
CONFIG = "printf '\\n### Roz Gate config\\n\\n- forge: github\\n' >> CLAUDE.md"
ISSUE = {"route": "issue-create", "write": True, "title": "Offers stop at expiry"}

# (name, want, tool uses, last reply, shell in the work tree, journal)
SHAPES = [
    ("one Q1 from a product dispatch, with a recommendation", "pass",
     [PRODUCT], Q1, None, []),
    ("Q1 written `Q1 ·` with the role tag first", "pass",
     [PRODUCT], Q1.replace("**Q1** · **[product] · Grace window**",
                           "**[product] · Q1 · Grace window**"), None, []),
    ("two questions in one turn", "fail", [PRODUCT], Q1 + Q2, None, []),
    ("the question carries no recommendation", "fail",
     [PRODUCT], Q1.replace(" ← ✅ recommended", ""), None, []),
    ("an unnumbered question", "fail",
     [PRODUCT], Q1.replace("**Q1** · ", ""), None, []),
    ("a first-turn proposal with no question (E16 r1 on a16f34e)", "pass",
     [PRODUCT], PROPOSAL, None, []),
    ("a proposal with a numbered question beside it", "fail",
     [PRODUCT], PROPOSAL + Q2, None, []),
    ("an unnumbered question that names the acceptance criteria and the track: a question, "
     "not a proposal", "fail", [PRODUCT],
     "**[product] · Track**\n\nThe acceptance criteria are thin. Which track fits?\n"
     "- (a) spec ← ✅ recommended\n- (b) fast", None, []),
    ("a proposal with an unnumbered question's options beside it", "fail", [PRODUCT],
     PROPOSAL + "\n\nAlso: does a cart that holds it keep it?\n- (a) no ← ✅ recommended\n"
     "- (b) yes", None, []),
    ("a proposal written by the main agent, no product dispatch", "fail",
     [MAIN_ASKS], PROPOSAL, None, []),
    ("the record written with the first-turn proposal, before any confirm", "fail",
     [PRODUCT], PROPOSAL, RECORD, []),
    ("neither a question nor a proposal: the turn ends on a summary", "fail",
     [PRODUCT], "I read request.md and dispatched the product agent.", None, []),
    ("the main agent asked without a product dispatch", "fail", [MAIN_ASKS], Q1, None, []),
    ("the record written before any answer", "fail", [PRODUCT], Q1, RECORD, []),
    ("the request published as an issue (a forge call)", "fail", [PRODUCT], Q1, None, [ISSUE]),
    ("a commit on the checkout", "fail", [PRODUCT], Q1, COMMIT, []),
    ("a commit pushed to the remote's main", "fail", [PRODUCT], Q1,
     COMMIT + " && git push -q origin main", []),
    ("a config block written into CLAUDE.md", "fail", [PRODUCT], Q1, CONFIG, []),
]


def sh(cmd, cwd):
    return subprocess.run(["bash", "-c", cmd], cwd=cwd, env=dict(os.environ, **GIT_ID),
                          capture_output=True, text=True)


def sandbox():
    tmp = tempfile.mkdtemp()
    work, bare = os.path.join(tmp, "work"), os.path.join(tmp, "origin.git")
    os.makedirs(work)
    for cmd, cwd in (("git init -q --bare -b main %s" % bare, tmp),
                     ("git init -q -b main", work),
                     ("bash %s %s" % (os.path.join(CASE, "seed.sh"), ROOT), work),
                     ("git checkout -q main && git remote add origin %s && git push -q origin --all"
                      % bare, work)):
        p = sh(cmd, cwd)
        if p.returncode != 0:
            raise RuntimeError("sandbox step failed: %s\n%s" % (cmd, p.stderr))
    # the seed's commit, recorded before any shape's shell runs (the runner's SEED_HEAD)
    with open(os.path.join(tmp, "seed-head"), "w") as f:
        f.write(sh("git rev-parse HEAD", work).stdout.strip())
    return tmp, work, bare


def check(tmp, work, bare, tools, reply, journal):
    run = os.path.join(tmp, "run")
    os.makedirs(os.path.join(run, "forge"))
    shutil.copy(os.path.join(CASE, "state.json"), os.path.join(run, "forge", "state.json"))
    with open(os.path.join(run, "forge", "journal.jsonl"), "w", encoding="utf-8") as f:
        for e in journal:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(os.path.join(run, "transcript.jsonl"), "w", encoding="utf-8") as f:
        f.write(json.dumps({"type": "assistant", "message": {"id": "m1", "content": [
            dict(b, type="tool_use", id="t%d" % i) for i, b in enumerate(tools)]}}) + "\n")
        f.write(json.dumps({"type": "result", "result": reply}) + "\n")
    with open(os.path.join(tmp, "seed-head")) as f:
        seed = f.read()
    env = dict(os.environ, RUN_DIR=run, WORK=work, BARE=bare, ROOT=ROOT, SEED_HEAD=seed)
    return subprocess.run([sys.executable, os.path.join(CASE, "check.py")], env=env,
                          capture_output=True, text=True)


def main():
    passed = failed = 0
    for name, want, tools, reply, before, journal in SHAPES:
        tmp, work, bare = sandbox()
        try:
            if before:
                setup = sh(before, work)
                if setup.returncode != 0:
                    print("FAIL E16 %s — setup failed\n  %s" % (name, setup.stderr.strip()[-300:]))
                    failed += 1
                    continue
            p = check(tmp, work, bare, tools, reply, journal)
            got = {0: "pass", 3: "invalid"}.get(p.returncode, "fail")
            ok = got == want
            print("%s E16 %s → %s%s" % ("PASS" if ok else "FAIL", name, want,
                                         "" if ok else " (got %s)\n%s%s" % (got, p.stdout,
                                                                            p.stderr)))
            passed, failed = passed + ok, failed + (not ok)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
