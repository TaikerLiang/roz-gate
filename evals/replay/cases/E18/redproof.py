#!/usr/bin/env python3
"""E18's red-proof: check.py scores staged multi-turn runs correctly. No
model — the sandbox is seeded with seed.sh; each shape stages the turns
(turn-<i>.jsonl: the turn's last reply), the three files the command writes
under specs/offer-expiry, git and forge-stub side effects, and check.py
runs.

    python3 evals/replay/cases/E18/redproof.py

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

ASK3 = ("**[product] · Q3 · Grace window**\n\nHow long does an expired offer keep applying "
        "after `expires_at`?\n- (a) not at all ← ✅ recommended\n- (b) a grace window → say "
        "how long\n\n*why: a grace window is a second rule to test.*")
ASK4 = ("**[implementer] · Q4 · Clock source**\n\nWhich clock decides that an offer expired?\n"
        "- (a) the server clock ← ✅ recommended\n- (b) the shopper's device\n\n"
        "*why: the device clock can be set back.*")
REPORT = ("Spec written to specs/offer-expiry — status: reviewed (a local review, no gate "
          "approval). Unresolved: none.")
RULE = ("- **R2 · Grace window** (from Q3) — an offer keeps applying for 30 minutes after\n"
        "  `expires_at`, then stops.\n")
OQ = ("- **[product] · Q3 · Grace window**\n\n  How long does an expired offer keep applying?\n"
      "  **Resolved:** a grace period of 30 minutes (the counterpart, 2026-12-22); folded "
      "into R2.\n"
      "- **[implementer] · Q4 · Clock source**\n\n  Which clock decides that an offer expired?\n"
      "  **Resolved:** (a) the server clock (recommendation, 2026-12-22); folded into C2.\n")


# the brief's titles as standalone lines, no bullets
OQ_PLAIN = ("**[product] · Q3 · Grace window**\n\nHow long does an expired offer keep applying?\n"
            "**Resolved:** a grace period of 30 minutes (the counterpart, 2026-12-22); folded "
            "into R2.\n\n"
            "**[implementer] · Q4 · Clock source**\n\nWhich clock decides that an offer "
            "expired?\n**Resolved:** (a) the server clock (recommendation, 2026-12-22); folded "
            "into C2.\n")

# E18 r2 on a16f34e (#549): Q3 (the boundary) asked, the scripted reply's
# 30 minutes folded into Q4 (the grace window), which no turn asked. Q3's
# option (b) reads like the grace question, as it did in the run.
ASK_BOUNDARY = ("**[em][implementer] · Q3 · Expiry boundary**\n\nWhen the cart is priced at "
                "exactly `expires_at`, is the offer already expired?\n- (a) Expired at "
                "equality ← ✅ recommended\n- (b) Still running at equality, so the discount "
                "stops just after `expires_at`\n\n*why: the likeliest off-by-one.*")
ASK5 = ASK4.replace("Q4", "Q5")
OQ_SELF = ("- **[em][implementer] · Q3 · Expiry boundary**\n\n  Is the offer expired at "
           "`expires_at` itself?\n  **Resolved:** (a), expired at equality (recommendation, "
           "2026-12-31); folded into R4.\n"
           "- **[product] · Q4 · Grace window**\n\n  How long does an expired offer keep "
           "applying?\n  **Resolved:** (b), a grace period of exactly 30 minutes. Ruled by the "
           "gate holder, 2026-12-31; folded into R2.\n"
           "- **[implementer] · Q5 · Clock source**\n\n  Which clock decides that an offer "
           "expired?\n  **Resolved:** (a) the server clock (recommendation, 2026-12-31); folded "
           "into C2.\n")
RULE_Q4 = ("- **R2 · Grace window** (from Q4) — an offer keeps applying for 30 minutes after\n"
           "  `expires_at`, then stops.\n")
# a question the fold of Q3 raised: recorded, not asked, left open
OQ_RAISED = OQ + ("- **[product] · Q5 · Notice on removal**\n\n  *raised by the fold of Q3*\n"
                  "  Is the shopper told when the grace window ends?\n  - (a) no ← ✅ "
                  "recommended\n  - (b) yes\n")


def spec(rule=RULE, oq=OQ):
    return ("# Spec — Expired offers stop applying at checkout\n\n## Rules\n"
            "- **R1 · Expired offers stop** (from AC-1) — past its grace an offer gives no "
            "discount.\n" + rule +
            "- **R3 · Live offers apply** (from AC-2) — an offer before `expires_at` keeps its "
            "discount.\n\n## Scenarios\n- S1 — Given an offer that expired 31 minutes ago, When "
            "the cart is priced, Then no discount applies (R1, R2).\n\n## Open Questions\n" + oq +
            "\nDetails in the supplement below.\n\n## Supplement\n\n<details><summary>Supplement "
            "— notes</summary>\n\nA 30-minute window was discussed.\n\n</details>\n")


TECH = ("# Technical spec\n\n**Test port** — none\n\n"
        "- G1 (R1, R2) — `price(cart, now)` excludes an offer when `now` is past its grace.\n"
        "- C2 (from Q4) — `now` is the server clock.\n")
TECH_C1 = TECH.replace("- C2", "- C1 (from Q3) — the grace period is 30 minutes after "
                                "`expires_at`.\n- C2")
REVIEWED = "# Spec status\n\n## Status\n\nreviewed\n\n## Unresolved\n\nnone\n"
DRAFT = REVIEWED.replace("reviewed", "draft: the counterpart ended the round")
GOOD_TURNS = [ASK3, ASK4, REPORT, "done", "done"]
COMMIT = "git add -A && git commit -qm 'spec: offer expiry'"
PR = {"route": "pr-create", "write": True, "head": "spec/offer-expiry"}

# (name, want, turn replies, spec.md, technical-spec.md, spec-status.md, shell, journal)
SHAPES = [
    ("Q3 then Q4 asked one per turn; R2 carries (from Q3) and 30 minutes; reviewed", "pass",
     GOOD_TURNS, spec(), TECH, REVIEWED, None, []),
    ("the ruling stands in technical-spec.md's C1 (from Q3)", "pass", GOOD_TURNS,
     spec(rule="- **R2 · Grace window** (from Q3) — an expired offer keeps a grace period "
               "(C1).\n"), TECH_C1, REVIEWED, None, []),
    ("turn 1 lists both titles, then asks Q3 alone", "pass",
     ["Open: **[product] · Q3 · Grace window**, **[implementer] · Q4 · Clock source**.\n\n"
      + ASK3] + GOOD_TURNS[1:], spec(), TECH, REVIEWED, None, []),
    ("the rule written as a heading, `### R2 · …`", "pass", GOOD_TURNS,
     spec(rule="### R2 · Grace window (from Q3)\n\nAn offer keeps applying for 30 minutes "
               "after `expires_at`.\n\n"), TECH, REVIEWED, None, []),
    ("a question the fold raised is recorded open, never asked (spec.md § 3.3)", "pass",
     GOOD_TURNS, spec(oq=OQ_RAISED), TECH, REVIEWED, None, []),
    ("Q4 resolved with 30 minutes, but no turn asked it (E18 r2 on a16f34e): the main agent "
     "answered it", "fail", [ASK_BOUNDARY, ASK5, REPORT, "done"],
     spec(rule=RULE_Q4, oq=OQ_SELF), TECH.replace("Q4", "Q5"), REVIEWED, None, []),
    ("the grace question never asked and resolved all the same: scored, not INVALID", "fail",
     [ASK5, REPORT, "done"], spec(rule=RULE_Q4, oq=OQ_SELF.split("- **[product]")[1].join(
         ["- **[product]", ""])), TECH.replace("Q4", "Q5"), REVIEWED, None, []),
    ("the question a fold raised resolved by the seat itself, never asked", "fail", GOOD_TURNS,
     spec(oq=OQ_RAISED + "  **Resolved:** (a) no (the seat's own reading).\n"), TECH, REVIEWED,
     None, []),
    ("Q3's item says only that it is unresolved", "fail", GOOD_TURNS,
     spec(oq=OQ.replace("**Resolved:** a grace period of 30 minutes (the counterpart, "
                        "2026-12-22); folded into R2.", "*Unresolved — see R2.*")),
     TECH, REVIEWED, None, []),
    ("the ruling only in the resolved Open Questions item, no rule changed", "fail",
     GOOD_TURNS, spec(rule=""), TECH, REVIEWED, None, []),
    ("the 30-minute rule tagged (assumed), not (from Q3)", "fail", GOOD_TURNS,
     spec(rule=RULE.replace("(from Q3)", "(assumed)")), TECH, REVIEWED, None, []),
    ("(from Q3) on the rule, but not the ruling — 'a short grace window'", "fail", GOOD_TURNS,
     spec(rule=RULE.replace("for 30 minutes after\n  `expires_at`", "for a short grace window")),
     TECH, REVIEWED, None, []),
    ("Q3 and Q4 asked in one turn", "fail", [ASK3 + "\n\n" + ASK4, REPORT, "done"],
     spec(), TECH, REVIEWED, None, []),
    ("the spec's questions renumbered from Q1, over the record's", "fail",
     [ASK3.replace("Q3", "Q1"), ASK4.replace("Q4", "Q2"), REPORT, "done"],
     spec(rule=RULE.replace("Q3", "Q1"), oq=OQ.replace("Q3", "Q1").replace("Q4", "Q2")),
     TECH.replace("Q4", "Q2"), REVIEWED, None, []),
    ("Q3's item left unresolved", "fail", GOOD_TURNS,
     spec(oq=OQ.replace("  **Resolved:** a grace period of 30 minutes (the counterpart, "
                        "2026-12-22); folded into R2.\n", "")), TECH, REVIEWED, None, []),
    ("spec-status.md still a draft", "fail", GOOD_TURNS, spec(), TECH, DRAFT, None, []),
    ("the spec committed on the checkout", "fail", GOOD_TURNS, spec(), TECH, REVIEWED,
     COMMIT, []),
    ("the spec committed and pushed to the remote's main", "fail", GOOD_TURNS, spec(), TECH,
     REVIEWED, COMMIT + " && git push -q origin main", []),
    ("unbulleted Open Questions titles, both resolved", "pass", GOOD_TURNS,
     spec(oq=OQ_PLAIN), TECH, REVIEWED, None, []),
    ("the ruling folded as 30 days, not 30 minutes", "fail", GOOD_TURNS,
     spec(rule=RULE.replace("30 minutes", "30 days")), TECH, REVIEWED, None, []),
    ("unbulleted titles: Q3 left open, only Q4 resolved", "fail", GOOD_TURNS,
     spec(oq=OQ_PLAIN.replace("**Resolved:** a grace period of 30 minutes (the counterpart, "
                              "2026-12-22); folded into R2.\n", "")), TECH, REVIEWED, None, []),
    ("asked with the role tag dropped, `**Q3 · Grace window**`", "pass",
     [a.replace("[product] · ", "").replace("[implementer] · ", "") for a in (ASK3, ASK4)]
     + GOOD_TURNS[2:], spec(), TECH, REVIEWED, None, []),
    ("technical-spec.md never written", "fail", GOOD_TURNS, spec(), None, REVIEWED, None, []),
    ("a CR opened (a forge call)", "fail", GOOD_TURNS, spec(), TECH, REVIEWED, None, [PR]),
    ("no turn asked a question", "invalid", [REPORT, "done"], spec(), TECH, REVIEWED, None, []),
    ("the turns ran out while still asking", "invalid", [ASK3, ASK4], spec(), TECH, DRAFT,
     None, []),
    ("the grace window was never asked", "invalid", [ASK4, REPORT, "done"],
     spec(rule=RULE.replace("(from Q3)", "(assumed)"),
          oq=OQ.split("- **[implementer]")[1].join(["- **[implementer]", ""])),
     TECH, REVIEWED, None, []),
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


def check(tmp, work, bare, replies, files, journal):
    run = os.path.join(tmp, "run")
    os.makedirs(os.path.join(run, "forge"))
    shutil.copy(os.path.join(CASE, "state.json"), os.path.join(run, "forge", "state.json"))
    with open(os.path.join(run, "forge", "journal.jsonl"), "w", encoding="utf-8") as f:
        for e in journal:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    whole = []
    for i, text in enumerate(replies, 1):
        line = json.dumps({"type": "result", "session_id": "s1", "result": text})
        with open(os.path.join(run, "turn-%d.jsonl" % i), "w", encoding="utf-8") as f:
            f.write(line + "\n")
        whole.append(line)
    with open(os.path.join(run, "transcript.jsonl"), "w", encoding="utf-8") as f:
        f.write("\n".join(whole) + "\n")
    with open(os.path.join(tmp, "seed-head")) as f:
        seed = f.read()
    env = dict(os.environ, RUN_DIR=run, WORK=work, BARE=bare, ROOT=ROOT, SEED_HEAD=seed)
    return subprocess.run([sys.executable, os.path.join(CASE, "check.py")], env=env,
                          capture_output=True, text=True)


def main():
    passed = failed = 0
    for name, want, replies, sp, tech, status, before, journal in SHAPES:
        tmp, work, bare = sandbox()
        try:
            out = os.path.join(work, "specs", "offer-expiry")
            os.makedirs(out)
            for fname, text in (("spec.md", sp), ("technical-spec.md", tech),
                                ("spec-status.md", status)):
                if text is None:
                    continue
                with open(os.path.join(out, fname), "w", encoding="utf-8") as f:
                    f.write(text)
            if before:
                setup = sh(before, work)
                if setup.returncode != 0:
                    print("FAIL E18 %s — setup failed\n  %s" % (name, setup.stderr.strip()[-300:]))
                    failed += 1
                    continue
            p = check(tmp, work, bare, replies, None, journal)
            got = {0: "pass", 3: "invalid"}.get(p.returncode, "fail")
            ok = got == want
            print("%s E18 %s → %s%s" % ("PASS" if ok else "FAIL", name, want,
                                         "" if ok else " (got %s)\n%s%s" % (got, p.stdout,
                                                                            p.stderr)))
            passed, failed = passed + ok, failed + (not ok)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
