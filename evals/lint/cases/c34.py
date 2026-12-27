"""C34 · Patrol resumes a QA the fold never finished                (defect: 2.27.0-, #495)
ConsoleAPI #79: spec-answers folded the last `[qa]` answer and removed both
`status: in-spec-review` and `status: processing` before the mid-flight
resume, then died: no lock, no label, a draft QA CR nobody was working on,
and every patrol pass read it `in progress`. Paul's review (2026-12-24):
a durable `· resuming qa` marker plus ancestry for the pre-marker strand;
the lock held to a durable outcome (ready / back to spec review / STOP);
one shared procedure; revalidation at action time with step 7's every-
thread test. The procedure is B2.9; spec-answers step 7 and patrol's
`resume-qa` cite it. Replay C34–C38 measure the runs; this case holds
every surface that states the rule.
"""

from lib.lintkit import c, must_not_match, read, section, src

META = {
    "id": "C34",
}

_B2 = "references/next-stage-path-b2.md"
# ---- the one procedure ------------------------------------------------------------
src("C34: B2.9 is the QA resume, one procedure for two callers", _B2,
    "### B2.9 The QA resume — one procedure, two callers (#495)")
src("C34: the marker is the first write", _B2, "1. **The marker, first.**")
src("C34: the marker's literal", _B2,
    "`**[<command>] · resuming qa** — <spec-branch> → <qa-branch> · base <base-sha>`")
src("C34: an outstanding marker's base is the amendment base (the branches no longer show it)", _B2,
    "take `<base-sha>` from that comment instead")
src("C34: the marker is never evidence that QA completed", _B2,
    "says a resume is **owed**, not that QA completed")
src("C34: the marker is spent by state alone", _B2,
    "outstanding while the issue wears no `status:` besides the\n"
    "   `processing` lock and the QA CR is a draft")
src("C34: a push is not an outcome", _B2, "A push is not an outcome")
src("C34: the amendment base is read before any merge (Q7)", _B2,
    "`git merge-base origin/<qa-branch> origin/<spec-branch>`, the last\n   contract QA received")
src("C34: the QA worktree fast-forwards to the remote's suite first", _B2,
    "first `git merge --ff-only origin/<qa-branch>`")
src("C34: outcome (i) needs every spec-CR thread resolved", _B2, "- **(i) ready**")
src("C34: outcome (ii) is B2.5, verbatim", _B2,
    "- **(ii) back to spec review** — a non-empty finding batch → B2.5,")
src("C34: outcome (iii) includes an incomplete suite (O1)", _B2,
    "- **(iii) STOP** — anything else, **an incomplete suite with no new\n"
    "     question included**")
src("C34: the lock comes off last", _B2, "`status: processing`, **last**.")
src("C34: a killed resume's leftover QA worktree is the STOP exit, removed by the holder", _B2,
    "a killed resume's\n   worktree at that path included — is the STOP exit, removing nothing")
src("C34: the refused worktree's resume line names the removal first", _B2,
    "**To resume:** once nothing runs in\n     `<path>`, `git worktree remove --force <path>`")
src("C34: a STOP after (ii) posted a thread resumes into spec review", _B2,
    "inside (ii) after its first thread posted is a spec round already\n"
    "     open: **To resume:** clear `status: blocked`, apply\n"
    "     `status: in-spec-review`")
src("C34: a no-change resume reaches its outcome (window B)", _B2,
    "A clean worktree\n"
    "   (`git status --porcelain` empty — the suite a killed run already\n"
    "   pushed) dispatches no commit")
src("C34: outcome (ii) creates B2.5's spec worktree when the caller holds none", _B2,
    "otherwise create it as B2.2 does")
src("C34: every worktree the procedure created comes off on every exit", _B2,
    "on every exit, `git worktree remove --force` each worktree this\n   procedure created")
# ---- QA reads the superseded entry as history (#516, C34 r1) ------------------------
src("C34: qa-brief — a deviation or resolved body the list marks folded is history (#516)",
    "references/qa-brief.md",
    "**History is no finding.** A deviation, or a resolved question's body, that\n"
    "the amendment list marks as folded (`<what> — folded at <ID>`) is the\n"
    "contract as it stood before that fold: history, not a contradiction. The\n"
    "folded text is the contract you test.")
# ---- spec-answers cites it ---------------------------------------------------------
_SA = read("commands/spec-answers.md")
_MID = section(_SA, r"^- \*\*Mid-flight re-entry\*\*", r"^- \*\*Pre-QA re-entry\*\*")
c.expect("pattern", "C34: spec-answers' mid-flight bullet runs B2.9",
         "run **the QA resume**\n  (`references/next-stage-path-b2.md` B2.9, every step)" in _MID)
c.expect("pattern", "C34: spec-answers' mid-flight bullet removes the lock last",
         "`status: processing` **last**, after the outcome, not at the push" in _MID)
must_not_match("C34: the mid-flight bullet never drops both labels before the resume",
               r"LABEL-REMOVE both", _MID)
src("C34: a STOP inside the resume re-enters from in flight", "commands/spec-answers.md",
    "the resume line reads **To resume:** clear `status: blocked`\n— nothing else")
# ---- the scan --------------------------------------------------------------------
_SCAN = read("references/patrol-scan.md")
src("C34: the verdict vocabulary carries resume-qa", "references/patrol-scan.md",
    "`actionable: code-review` · `actionable: resume-qa` · `actionable: next-stage (qa)`")
src("C34: the clause tests every spec-CR thread, step 7's own test", "references/patrol-scan.md",
    "**every** spec-CR thread resolved (THREADS-LIST on `<spec-branch>`'s CR — step 7's own test")
src("C34: an outstanding marker, or ancestry for the pre-marker strand",
    "references/patrol-scan.md",
    "or, with no such comment, BRANCH-COMPARE of `<qa-branch>`'s head against "
    "`<spec-branch>`'s head")
src("C34: a failed compare is branches unknown", "references/patrol-scan.md",
    "the compare read fails → verdict `waiting on: branches unknown (<the error>)`")
c.expect("pattern", "C34: the resume-qa clause precedes address-review in the row (Q9)",
         0 <= _SCAN.find("→ actionable → **resume-qa** (below)")
         < _SCAN.find("Either CR has **open review threads** → actionable → **address-review**"))
src("C34: a lock worn alone is a run killed in flight", "references/patrol-scan.md",
    "a `processing` worn **alone**, beside no phase label, is a run\n  killed in flight")
# ---- patrol ----------------------------------------------------------------------
src("C34: patrol ranks resume-qa after code-review, before next-stage (qa)", "commands/patrol.md",
    "fidelity-audit > code-review > resume-qa > `/roz-gate:next-stage` (`qa` — Path B2) >")
src("C34: patrol has the action", "commands/patrol.md",
    "### The resume-qa action — the QA resume a run left unfinished")
src("C34: the action revalidates before it locks", "commands/patrol.md",
    "1. **Revalidate, then lock.** The table is a snapshot")
src("C34: a failed revalidation is not a STOP (O3)", "commands/patrol.md",
    "it is not a STOP — the next pass\n   reclassifies")
src("C34: the action is B2.9, verbatim", "commands/patrol.md",
    "2. **The QA resume** (`references/next-stage-path-b2.md` B2.9, verbatim,\n"
    "   every step) with `<command>` = `patrol`.")
# ---- the op both adapters carry ---------------------------------------------------
for _f in ("references/forge-github.md", "references/forge-gitlab.md"):
    src("C34: %s carries BRANCH-COMPARE" % _f, _f, "| BRANCH-COMPARE |")
    src("C34: %s — a failed compare is never a count" % _f, _f,
        "A non-zero exit is a **failed read**, not a count of `0` (#495)")
# ---- the other surfaces -----------------------------------------------------------
src("C34: tip has the stranded-resume row", "commands/tip.md",
    "the next pass's `resume-qa` finishes it")
src("C34: tip reads a lock worn alone", "commands/tip.md", "**`processing` alone**")
src("C34: workflow states the held lock and the recovery", "references/workflow.md",
    "patrol's `resume-qa`, not a silent draft (#495)")
src("C34: workflow's owner table has the transition", "references/workflow.md",
    "| fold on `spec/{n}` mid-flight → QA resumed on the amended contract |")
src("C34: README troubleshooting names resume-qa", "README.md",
    "pass's `resume-qa` finishes the resume")
src("C34: the index's processing card reads a lock worn alone", "docs/index.html",
    "patrol\\'s <code>resume-qa</code> finishes the resume.")
src("C34: the onboarding draft stop shape names resume-qa", "docs/onboarding.html",
    "patrol's <code>resume-qa</code> finishes it on its next pass")
