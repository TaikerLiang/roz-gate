"""E19 · the fold dispatch always carries the contract         (defect: 2.30.0-, #549)
`spec-brief.md` § Folding an answer listed what the re-spawned seat gets:
the issue body, `spec.md` "(and `technical-spec.md` if relevant)", the
question and the answer. "If relevant" left the contract's presence to the
main agent's reading of each question; a fold that lands without it cannot
be checked against the `G<k>`/`C<k>` clauses it may move. The autopsy of
the 2026-12-31 haiku55 sweep (E11) proposed dropping the condition and the
maintainer approved it on 2027-01-01: the contract rides every fold,
whichever seat folds. `commands/spec-answers.md` and `commands/spec.md`
point at the section and carry no list of their own; this case keeps the
condition from coming back on any of the three.
Red-proofed by deleting the bold clause, and by restoring
"`technical-spec.md` if relevant".
"""

from lib.lintkit import c, read, section

META = {
    "id": "E19",
    "title": "The fold dispatch always carries the contract",
    "tier": "lint (defect 2.30.0-, #549)",
    "ledger": "`references/spec-brief.md` § Folding an answer gives the re-spawned seat "
              "`spec.md` and `technical-spec.md` and says the contract rides every fold; "
              "neither it nor `commands/spec-answers.md` nor `commands/spec.md` makes "
              "`technical-spec.md` conditional (#549: \"if relevant\" left the contract's "
              "presence to the main agent's reading).",
}

BRIEF = "references/spec-brief.md"
FILES = (BRIEF, "commands/spec-answers.md", "commands/spec.md")


def flat(text):
    return " ".join(text.split())


_fold = flat(section(read(BRIEF), r"^## Folding an answer", r"^## "))
c.expect("pattern", "E19: the fold dispatch lists spec.md and technical-spec.md",
         "`<specs_dir>/<n>/spec.md` and `technical-spec.md`" in _fold)
c.expect("pattern", "E19: § Folding an answer says the contract rides every fold",
         "**the contract rides every fold**" in _fold)
_cond = [f for f in FILES if "`technical-spec.md` if relevant" in flat(read(f))]
c.expect("pattern", "E19: no fold surface makes the contract conditional (%s)"
         % (", ".join(_cond) or "none"), not _cond)
