"""C39 · An amendment that moves the built code reaches implementer before QA resumes
(defect: 2.27.0-, #499) — since 2.0.0 the implementation CR merges before
QA starts, so a `[qa]` answer that moved the code (ConsoleAPI #79 Q6: port
work) reached the QA suite and never the code: the mid-flight re-entry
resumed only `qa`, and patrol dispatches `implementer` only for threads on
an open implementation CR. B2.9 gains the implementation catch-up; the
replay case measures the run, these anchors hold every surface that
states the rule.
#527 (C39 r3/r4): two runs went from the catch-up's commit to the qa
dispatch with no reviewer. Ruled 2026-12-28: step 3 names the review check,
and the commit sentence hands on to it, question or none.
"""

import re

from lib.lintkit import c, must_not_match, read, section

META = {
    "id": "C39",
}


def flat(text):
    return re.sub(r"\s+", " ", text)


_B2 = flat(section(read("references/next-stage-path-b2.md"), r"^### B2\.9 ", r"^#{1,3} (?!B2\.9)"))
for _name, _lit in (
    ("step 3 runs the catch-up and its review check first (#527)", "3. **The implementation "
     "catch-up, then the amended tip into QA.** First the catch-up **and its review check** "
     "(below, #499)"),
    ("the review check follows the commit, question or none (#527)", "a clean worktree commits "
     "nothing. Then the review check, question or none."),
    ("the catch-up has its own paragraph", "**The implementation catch-up** (#499) — step 3's "
     "first move."),
    ("an open implementation CR (1.x) skips it", "An implementation CR still open (an issue cut "
     "under 1.x) skips it"),
    ("the three classes, moving first", "*implementation-moving* — it changes what a rule, a "
     "scenario or a `C<k>` clause requires of the built code, or it names port work"),
    ("contract-only includes the spec brought to the build", "*contract-only* — wording, or the "
     "spec brought to the as-built contract; *QA-only*"),
    ("doubt classifies as moving", "In doubt → implementation-moving"),
    ("implementer works on the spec branch", "**Dispatch `implementer`** on `<spec-branch>` in "
     "its worktree"),
    ("the seat may report conformance", "or reports *conforms*"),
    ("its as-built corrections reach qa's deviations from the remote diff",
     "every `C<k>` clause `git diff <amendment base> origin/<spec-branch> -- "
     "<specs_dir>/<n>/technical-spec.md` changes, under `Since the merge (technical-spec.md):` "
     "— read from the remote at every resume"),
    ("the review keys on the spec head and a clean count", "`reviewed-sha:` equal to "
     "`origin/<spec-branch>`'s head with `blocking 0`"),
    ("a killed run's pushed catch-up is still reviewed", "(a killed run's pushed catch-up "
     "counts)"),
    ("the record goes on the spec CR, top-level", "It posts **one top-level** CR-COMMENT on the "
     "spec CR"),
    ("a blocking finding stops before qa", "`blocking` above 0 → outcome (iii), before `qa` "
     "resumes"),
    ("the blocking STOP's resume line", "**To resume:** push the fix to `<spec-branch>`, then "
     "clear `status: blocked`"),
    ("(ii) reuses the catch-up's spec worktree", "(`spec-answers` keeps its own), else the "
     "catch-up's"),
):
    c.expect("pattern", "C39: B2.9 — %s" % _name, _lit in _B2)

_MID = flat(section(read("commands/spec-answers.md"), r"^- \*\*Mid-flight re-entry\*\*",
                    r"^- \*\*Pre-QA re-entry\*\*"))
c.expect("pattern", "C39: spec-answers' mid-flight bullet names the catch-up",
         "reaches `implementer` on `<spec-branch>`, in this run's worktree, before `qa` resumes "
         "— B2.9's **implementation catch-up** (#499" in _MID)
_RQ = flat(section(read("commands/patrol.md"), r"^### The resume-qa action",
                   r"^### The async-intake action"))
c.expect("pattern", "C39: patrol's resume-qa dispatches implementer only through the catch-up",
         "it dispatches `implementer` only through B2.9's **implementation catch-up** (#499)"
         in _RQ)
must_not_match("C39: resume-qa no longer refuses implementer outright",
               r"never folds or dispatches `implementer`", _RQ)
_WF = flat(read("references/workflow.md"))
c.expect("pattern", "C39: workflow's mid-flight paragraph names the catch-up",
         "B2.9's **implementation catch-up** (#499)" in _WF)
c.expect("pattern", "C39: workflow's owner table names the catch-up",
         "(B2.9 — the implementation catch-up first, when an amendment moves the built code)"
         in _WF)
