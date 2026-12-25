"""C47 · The QA CR's description carries no transient status      (defect: 2.27.0-, #501)
ConsoleAPI #79: the QA CR !351 opened as a draft with the description
"Draft: QA finding Q6 … is open on the spec CR". Q6 was folded and its
thread resolved; CR-READY flips the draft flag only, so a ready QA CR keeps
telling its reader a blocking question is open. B2.6 said nothing about the
description, and neither adapter can edit one. Ruled 2026-12-25 (delegated):
B2.6 keeps status out of the description — the flag and the spec CR's
threads are the state — and no new op. The sentence's claim that CR-READY
leaves the description as written holds only while both adapters' CR-READY
rows set the flag alone, so this case reads them too.
"""

from lib.lintkit import c, must_not_match, read, section

META = {
    "id": "C47",
    "title": "The QA CR's description carries no transient status",
    "tier": "lint (#501)",
    "ledger": "B2.6, the step that opens the QA CR, states that its description carries no "
              "transient status and holds the suite's files, `test-spec.md`, the scenario→test "
              "map and the `Test port:` line; both adapters' CR-READY rows set the draft flag "
              "alone (#501: a ready QA CR kept a description naming a question already folded "
              "— ConsoleAPI !351).",
}

_B26 = section(read("references/next-stage-path-b2.md"), r"^### B2\.6 ", r"^### B2\.7 ")
c.expect("pattern", "C47: B2.6 keeps transient status out of the QA CR description",
         "**The description carries no transient status**" in _B26)
c.expect("pattern", "C47: B2.6 names the flag and the threads as the state",
         "the draft flag and the spec CR's threads\n  are the state" in _B26)
c.expect("pattern", "C47: B2.6 names what the description holds",
         "the suite's\n  files, `test-spec.md`, the scenario→test map and the `Test port:` line"
         in _B26)
for _f in ("references/forge-github.md", "references/forge-gitlab.md"):
    _row = "\n".join(ln for ln in read(_f).splitlines() if ln.startswith("| CR-READY |"))
    c.expect("pattern", "C47: %s has one CR-READY row" % _f, _row.count("\n") == 0 and bool(_row))
    must_not_match("C47: %s — CR-READY sets the flag alone (no body write)" % _f,
                   r"(?i)--body|--description|\bdescription\b|\bbody\b", _row)
