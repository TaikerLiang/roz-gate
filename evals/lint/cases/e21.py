"""E21 · a thread made only of a listed login's comments does not hold the
spec gate (#547, second ruling of 2027-01-01) — replay E21 proves the report;
the static layer: each place a command acts on "every spec-CR thread
resolved" leaves an ignored-only thread out and never resolves it —
spec-answers § 7, the scanner's resume-qa clause, B2.9's ready outcome, tip.
"""

import re

from lib.lintkit import c, read, section, src

META = {
    "id": "E21",
}


def flat(text):
    return re.sub(r"\s+", " ", text)


_sa7 = flat(section(read("commands/spec-answers.md"), r"^## 7\. ", r"^## 8\. "))
c.expect("pattern", "E21: spec-answers § 7 leaves an ignored-only thread out, before the test",
         0 <= _sa7.find("a thread made only of ignored entries (§ 3) is left out of this count")
         < _sa7.find("If **every** thread is resolved"))
c.expect("pattern", "E21: spec-answers § 7 does not resolve it",
         "stays as it is: it is not resolved here, by you or by a seat" in _sa7)
_scan = read("references/patrol-scan.md")
_row = next(ln for ln in _scan.splitlines() if ln.startswith("| no `status:`, `track: spec` |"))
c.expect("pattern", "E21: the scanner's resume-qa clause leaves it out",
         "not the `[qa]` ones alone; a thread whose every comment is ignored is left out, the "
         "ignored-login test, below)" in _row)
_test = flat(section(_scan, r"^### The ignored-login test", r"^## The table"))
c.expect("pattern", "E21: the brief's test covers the spec CR and resolves nothing",
         "its implementation CR, its QA CR and its spec CR" in _test
         and "it is left out of \"every spec-CR thread resolved\". You resolve nothing, so it "
             "stays unresolved" in _test)
c.expect("pattern", "E21: the brief no longer says the spec CR's test skips the list",
         "neither does the `track: spec` row" not in _test)
c.expect("pattern", "E21: B2.9's ready outcome leaves it out",
         "→ CR-READY the QA CR (a spec-CR thread made only of comments `review_ignore_logins` "
         "ignores is left out of that test and stays unresolved — `references/patrol-scan.md` "
         "§ The ignored-login test)" in flat(read("references/next-stage-path-b2.md")))
src("E21: tip's ready-for-dev row leaves it out", "commands/tip.md",
    "every thread resolved (one made only of comments `review_ignore_logins` ignores is left "
    "out), nothing unheard")
src("E21: tip's resume row leaves it out", "commands/tip.md",
    "every spec-CR thread resolved (same exclusion), and a resume owed")
