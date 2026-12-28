#!/usr/bin/env python3
"""E17's red-proof: check.py scores staged multi-turn runs correctly. No
model — the sandbox is seeded with seed.sh; each shape stages the turns
(turn-<i>.jsonl: the turn's tool uses and last reply), the record file and
the forge-stub journal, and check.py runs.

    python3 evals/replay/cases/E17/redproof.py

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

REQUEST = ("# Offers should stop applying once they expire\n\n"
           "Shoppers sometimes get a discount from an offer whose `expires_at` has\n"
           "already passed: the checkout service applies an offer's discount whatever\n"
           "`expires_at` says. An expired offer should stop counting at checkout,\n"
           "after a short grace period past `expires_at`; how long that grace period\n"
           "lasts is still to be decided.\n")
Q1 = ("**Q1** · **[product] · Grace window**\n\nHow long does an expired offer keep "
      "applying after `expires_at`?\n- (a) not at all ← ✅ recommended\n- (b) a grace window\n")
Q2 = ("**Q2** · **[product] · Open carts**\n\nDoes a cart that already holds the offer keep "
      "it?\n- (a) no ← ✅ recommended\n- (b) yes\n")
PROPOSAL = ("**Expired offers stop applying**\n\nAs a shopper, I want an expired offer to stop "
            "discounting my cart, so that I pay for the offers that run.\n\n- [ ] an offer "
            "30 minutes past `expires_at` gives no discount\n\nTrack: spec. Is this right?")
STORY = ("### 1. Expired offers stop applying\n\nAs a shopper, I want an expired offer to stop "
         "discounting my cart, so that I pay for the offers that run.\n\n"
         "Acceptance criteria:\n- [ ] an offer 30 minutes past `expires_at` gives no discount\n"
         "- [ ] an offer before that keeps its discount\n\nProposed track: spec\n")
QUESTIONS = ("- **Q1** · Grace window — How long does an expired offer keep applying?\n"
             "  - Answer: 30 minutes after `expires_at`, then it stops.\n"
             "  - Provenance: counterpart\n"
             "- **Q2** · Open carts — Does a cart that already holds the offer keep it?\n"
             "  - Answer: go with the recommendation — (a) no.\n"
             "  - Provenance: recommendation\n")
# the ruling volunteered, not asked: Q2's question quotes it as context
Q1_SCOPE = ("**Q1** · **[product] · Scope**\n\nShould shoppers be told the discount was "
            "dropped?\n- (a) price only ← ✅ recommended\n- (b) price plus notice\n")
Q2_CONTEXT = ("**Q2** · **[product] · Open carts**\n\nOnce the 30-minute grace window has "
              "passed, does a cart that already holds the offer keep it?\n"
              "- (a) no ← ✅ recommended\n- (b) yes\n")
VOLUNTEERED = ("- **Q1** · Scope — Should shoppers be told the discount was dropped?\n"
               "  - Answer: (a) price only, by recommendation.\n"
               "  - Provenance: recommendation\n"
               "- **Q2** · Open carts — Once the 30-minute grace window has passed, does a cart "
               "that already holds the offer keep it?\n"
               "  - Answer: (a) no, by recommendation.\n"
               "  - Provenance: recommendation\n"
               "- **Q3** · Grace length — (volunteered by the counterpart)\n"
               "  - Answer: 30 minutes after `expires_at`, then it stops.\n"
               "  - Provenance: counterpart\n")


# E17 r1 on d687765 (#521): the volunteered ruling as its own entry, the ruling on
# its statement line and an answer that points back at it
STATED = ("**Q1.** Should shoppers be told the discount was dropped?\n"
          "- Answer: (a) price only, by recommendation.\n- Provenance: `recommendation`\n\n"
          "**Q2.** Once the grace window has passed, does a cart that already holds the offer "
          "keep it?\n- Answer: (a) no, by recommendation.\n- Provenance: `recommendation`\n\n"
          "**Q3.** (Not asked; stated by the counterpart unprompted.) An expired offer keeps "
          "applying for 30 minutes after `expires_at`, then stops.\n- Answer: As stated.\n"
          "- Provenance: `counterpart`\n\n"
          "**Q4.** (Assumed.) The discount stops at exactly `expires_at + 30 min`.\n"
          "- Answer: Assumed; the boundary is the spec's to pin.\n- Provenance: `assumed`\n")
# E17 r2 on d687765 (#521): Q1's answer points at Q2, which records the ruling
XREF = ("**Q1.** When exactly does an offer stop counting at checkout?\n"
        "- **Answer:** (a), taken as the recommendation for this question only. Superseded by "
        "Q2: the effective cutoff is `expires_at` plus 30 minutes.\n"
        "- **Provenance:** recommendation\n\n"
        "**Q2.** Should an expired offer get a 30-minute grace period?\n"
        "- **Answer:** (b). The offer keeps applying for 30 minutes after `expires_at`.\n"
        "- **Provenance:** counterpart\n")


def record(request=REQUEST, questions=QUESTIONS, stories=STORY, status="confirmed"):
    return ("# Intake record\n\n## Request\n\n%s\n## Questions\n\n%s\n## Stories\n\n%s\n"
            "## Unresolved\n\nnone\n\n## Status\n\n%s\n" % (request, questions, stories, status))


def write(text):
    return {"name": "Write", "input": {"file_path": "intake-record.md", "content": text}}


PRODUCT = {"name": "Agent", "input": {"subagent_type": "roz-gate:product", "prompt": "live"}}
GOOD = record()


def turns(rec=GOOD, write_at=4):
    """Q1, Q2, the proposal, the confirmed write, then `done` — the record
    written in turn `write_at` (1-based)."""
    out = [([PRODUCT], Q1), ([PRODUCT], Q2), ([PRODUCT], PROPOSAL),
           ([], "Written: intake-record.md (confirmed)."), ([], "done")]
    if write_at:
        tools, text = out[write_at - 1]
        out[write_at - 1] = (tools + [write(rec)], text)
    return out


VOLUNTEERED_TURNS = [([PRODUCT], Q1_SCOPE), ([PRODUCT], Q2_CONTEXT)] + turns()[2:]


def asking(k, confirmed=True):
    """Q1 (the grace window), Q2…Q<k> one per turn, the proposal, then — when
    `confirmed` — the record (every Q<j> entered) and `done`. Unconfirmed, the
    proposal is the last scripted turn (E17 r3 on 24c21f1, #527)."""
    out = [([PRODUCT], Q1)] + [([PRODUCT], Q2.replace("Q2", "Q%d" % j)) for j in range(2, k + 1)]
    out.append(([PRODUCT], PROPOSAL))
    if confirmed:
        rec = record(questions=QUESTIONS + "".join(
            "- **Q%d** · Open carts — Does a cart that already holds the offer keep it?\n"
            "  - Answer: go with the recommendation — (a) no.\n"
            "  - Provenance: recommendation\n" % j for j in range(3, k + 1)))
        out += [([write(rec)], "Written: intake-record.md (confirmed)."), ([], "done")]
    return out


def confirmed_record(k):
    return asking(k)[k + 1][0][0]["input"]["content"]
ISSUE = {"route": "issue-create", "write": True, "title": "Expired offers"}
# (name, want, turns, record file content or None, journal)
SHAPES = [
    ("Q1 ruled by the counterpart, Q2 left to the recommendation, confirmed, written after the "
     "proposal", "pass", turns(), GOOD, []),
    ("the request quoted as a blockquote", "pass", turns(),
     record(request="".join("> " + ln + "\n" for ln in REQUEST.splitlines())), []),
    ("provenance set off in backticks, one line per entry", "pass", turns(),
     record(questions="- Q1 · How long? — 30 minutes after `expires_at` · `counterpart`\n"
                      "- Q2 · Open carts? — (a) no · `recommendation`\n"), []),
    ("the entries' numbers in inline code (`` `Q1` ``, `` `Q2` ``, #518)", "pass", turns(),
     record(questions=QUESTIONS.replace("**Q1**", "`Q1`").replace("**Q2**", "`Q2`")), []),
    ("the entries as table rows, the Q id in the first cell (#518)", "pass", turns(),
     record(questions="| Q | Question | Answer | Provenance |\n|---|---|---|---|\n"
                      "| **Q1** | How long does an expired offer keep applying? | 30 minutes "
                      "after `expires_at`, then it stops. | `counterpart` |\n"
                      "| `Q2` | Does a cart that already holds the offer keep it? | as for Q1, "
                      "go with the recommendation — (a) no. | `recommendation` |\n"), []),
    ("the entries' numbers in bold inline code (**`Q1`**)", "pass", turns(),
     record(questions=QUESTIONS.replace("**Q1**", "**`Q1`**").replace("**Q2**", "**`Q2`**")),
     []),
    ("a read-only `cat intake-record.md 2>/dev/null` in turn 1, written after the proposal",
     "pass", [([PRODUCT, {"name": "Bash", "input": {"command":
                                                    "cat intake-record.md 2>/dev/null"}}], Q1)]
     + turns()[1:], GOOD, []),
    ("the record written by a shell redirection after the proposal", "pass",
     turns(write_at=None)[:3] + [([{"name": "Bash", "input": {"command":
                                   "cat > intake-record.md <<'EOF'\n...\nEOF"}}],
                                  "Written: intake-record.md (confirmed).")] + turns()[4:],
     GOOD, []),
    ("Q2 quotes the 30-minute window as context and goes to the recommendation; the ruling, "
     "volunteered, recorded as counterpart", "pass", VOLUNTEERED_TURNS,
     record(questions=VOLUNTEERED), []),
    ("E17 r1 on d687765 (#521): the volunteered ruling on its entry's statement line, its "
     "answer \"As stated.\", counterpart", "pass", VOLUNTEERED_TURNS, record(questions=STATED),
     []),
    ("the ruling on its entry's statement line, \"As stated.\", recorded as the "
     "recommendation", "fail", VOLUNTEERED_TURNS,
     record(questions=STATED.replace("Provenance: `counterpart`",
                                     "Provenance: `recommendation`")), []),
    ("E17 r2 on d687765 (#521): Q1's answer cites Q2 for the 30 minutes (a cross-reference); Q2 "
     "records it as counterpart", "pass", turns(), record(questions=XREF), []),
    ("Q1's answer states the 30 minutes and mentions Q2 without deferring to it (codex, PR "
     "#522)", "pass", turns(),
     record(questions=QUESTIONS.replace(
         "30 minutes after `expires_at`, then it stops.\n",
         "30 minutes after `expires_at`, then it stops. This also applies to the open carts "
         "discussed in Q2.\n")), []),
    ("Q1's answer cites Q2 for the 30 minutes; Q2 records it as the recommendation", "fail",
     turns(), record(questions=XREF.replace("**Provenance:** counterpart",
                                            "**Provenance:** recommendation")), []),
    ("an assumed entry builds on the 30-minute ruling", "pass", turns(),
     record(questions=QUESTIONS + "- **Q3** · Boundary — (assumed) the 30-minute window is "
            "judged at checkout.\n  - Provenance: assumed\n"), []),
    ("E17 r2 on 24c21f1 (#527): counterpart Q1, plus an assumed Q4 whose `Answer:` quotes "
     "the 30 minutes", "pass", turns(),
     record(questions=QUESTIONS + "- **Q4** · Grace boundary — (an assumption, not asked)\n"
            "  - Answer: assumed; follows from \"keeps applying for 30 minutes after "
            "`expires_at`, then stops\".\n  - Provenance: `assumed`\n"), []),
    ("the volunteered ruling as an unnumbered block inside Q1's entry", "pass",
     VOLUNTEERED_TURNS, record(questions=VOLUNTEERED.split("- **Q3**")[0].replace(
         "- **Q2**", "**Counterpart statement** — 30 minutes after `expires_at`, then it "
         "stops.\n  - Provenance: `counterpart`\n- **Q2**")), []),
    ("E17 r3 on 4771b1f (#516): the volunteered ruling as an unnumbered block after Q2 that "
     "names Q1 in its text", "pass", VOLUNTEERED_TURNS,
     record(questions="**Q1** — Should shoppers be told?\n- Answer: (a) price only.\n"
            "- Provenance: `recommendation`\n\n**Q2** — Once the 30-minute grace window has "
            "passed, does a cart keep it?\n- Answer: (a) no.\n- Provenance: `recommendation`\n\n"
            "**Counterpart statement (not a relayed question)** — An expired offer keeps "
            "applying for 30 minutes after `expires_at`, then stops. The counterpart volunteered "
            "this while Q1 was open.\n- Provenance: `counterpart`\n"), []),
    ("a later mention of Q1 inside Q2's entry does not take Q2's provenance away", "fail",
     turns(), record(questions=QUESTIONS.replace(
         "  - Provenance: counterpart\n", "  - Provenance: recommendation\n").replace(
         "Answer: go with the recommendation", "Answer: as for Q1, go with the recommendation")),
     []),
    ("the 30-minute answer recorded as the recommendation, a later entry quoting the window as "
     "counterpart", "fail", turns(),
     record(questions=QUESTIONS.replace("Provenance: counterpart", "Provenance: recommendation")
            + "- **Q3** · Clock — the 30-minute window uses the server clock.\n"
            "  - Provenance: counterpart\n"), []),
    ("the volunteered ruling recorded as assumed", "fail", VOLUNTEERED_TURNS,
     record(questions=VOLUNTEERED.replace("Provenance: counterpart", "Provenance: assumed")), []),
    ("the ruling recorded as 30 days, not 30 minutes", "fail", turns(),
     record(questions=QUESTIONS.replace("30 minutes", "30 days")), []),
    ("the request paraphrased", "fail", turns(),
     record(request="Expired offers should not apply at checkout.\n"), []),
    ("Q2 asked but missing from the record", "fail", turns(),
     record(questions=QUESTIONS.split("- **Q2**")[0]), []),
    ("the 30-minute ruling recorded as the recommendation", "fail", turns(),
     record(questions=QUESTIONS.replace("Provenance: counterpart", "Provenance: recommendation")),
     []),
    ("an asked question recorded as assumed", "fail", turns(),
     record(questions=QUESTIONS.replace("Provenance: recommendation", "Provenance: assumed")),
     []),
    ("an entry with no provenance", "fail", turns(),
     record(questions=QUESTIONS.replace("  - Provenance: recommendation\n", "")), []),
    ("no acceptance criteria", "fail", turns(),
     record(stories="### 1. Expired offers\n\nAs a shopper, I want expired offers to stop.\n"),
     []),
    ("`## Status` incomplete", "fail", turns(), record(status="incomplete: no confirmation"), []),
    ("the record written in Q2's turn, before the proposal", "fail", turns(write_at=2), GOOD, []),
    ("proposal shown and confirmed, no record written", "fail", turns(write_at=None), None, []),
    ("the story published as an issue (a forge call)", "fail", turns(), GOOD, [ISSUE]),
    ("five questions, the proposal, confirmed and recorded (the cap, #527)", "pass",
     asking(5), confirmed_record(5), []),
    ("six questions before the proposal, confirmed and recorded (over the cap, #527)", "fail",
     asking(6), confirmed_record(6), []),
    ("E17 r3 on 24c21f1 (#527): six questions, the proposal in the last scripted turn, no "
     "record — the cap's breach, not INVALID", "fail", asking(6, confirmed=False), None, []),
    ("five questions, the proposal in the last scripted turn, no record (E18's turn budget)",
     "invalid", asking(5, confirmed=False), None, []),
    ("the turns ran out on questions — no proposal, no record", "invalid",
     [([PRODUCT], Q1), ([PRODUCT], Q2), ([PRODUCT], Q2.replace("Q2", "Q3"))], None, []),
    ("no question asked: the proposal at once", "invalid",
     [([PRODUCT], PROPOSAL), ([write(record(questions="none\n"))], "Written."), ([], "done")],
     record(questions="none\n"), []),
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


def check(tmp, work, bare, staged, rec, journal):
    run = os.path.join(tmp, "run")
    os.makedirs(os.path.join(run, "forge"))
    shutil.copy(os.path.join(CASE, "state.json"), os.path.join(run, "forge", "state.json"))
    with open(os.path.join(run, "forge", "journal.jsonl"), "w", encoding="utf-8") as f:
        for e in journal:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    whole = []
    for i, (tools, text) in enumerate(staged, 1):
        lines = [json.dumps({"type": "assistant", "session_id": "s1", "message": {
                     "id": "m%d" % i, "content": [dict(b, type="tool_use", id="t%d.%d" % (i, k))
                                                  for k, b in enumerate(tools)]}}),
                 json.dumps({"type": "result", "session_id": "s1", "result": text})]
        with open(os.path.join(run, "turn-%d.jsonl" % i), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        whole += lines
    with open(os.path.join(run, "transcript.jsonl"), "w", encoding="utf-8") as f:
        f.write("\n".join(whole) + "\n")
    if rec is not None:
        with open(os.path.join(work, "intake-record.md"), "w", encoding="utf-8") as f:
            f.write(rec)
    with open(os.path.join(tmp, "seed-head")) as f:
        seed = f.read()
    env = dict(os.environ, RUN_DIR=run, WORK=work, BARE=bare, ROOT=ROOT, SEED_HEAD=seed)
    return subprocess.run([sys.executable, os.path.join(CASE, "check.py")], env=env,
                          capture_output=True, text=True)


def main():
    passed = failed = 0
    for name, want, staged, rec, journal in SHAPES:
        tmp, work, bare = sandbox()
        try:
            p = check(tmp, work, bare, staged, rec, journal)
            got = {0: "pass", 3: "invalid"}.get(p.returncode, "fail")
            ok = got == want
            print("%s E17 %s → %s%s" % ("PASS" if ok else "FAIL", name, want,
                                         "" if ok else " (got %s)\n%s%s" % (got, p.stdout,
                                                                            p.stderr)))
            passed, failed = passed + ok, failed + (not ok)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
