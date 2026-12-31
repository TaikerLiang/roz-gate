"""A13 · a login on `review_ignore_logins` opens no address-review on a
spec-track CR (#547, ruling of 2027-01-01) — replay A13 proves the scanner's
row; the static layer: every place that counts open review or fidelity
threads on the implementation CR or the QA CR leaves an ignored-only thread
out — the scanner's row, the address-review action on both tracks, tip, the
review-clean definition, and the two commands the scanner's verdict sends the
issue to (B2.1's landing test, integrate § 1), which would otherwise stop on
the thread the scanner left out.
"""

import re

from lib.lintkit import c, read, section, src

META = {
    "id": "A13",
}


def flat(path):
    return re.sub(r"\s+", " ", read(path))


_scan = read("references/patrol-scan.md")
_test = re.sub(r"\s+", " ", section(_scan, r"^### The ignored-login test", r"^## The table"))
_row = next(ln for ln in _scan.splitlines() if ln.startswith("| no `status:`, `track: spec` |"))
c.expect("pattern", "A13: the brief's `track: spec` row counts threads with ignored entries "
         "left out",
         "**Threads on these two CRs** — open review threads, open fidelity threads, in this "
         "row's every test — are counted with ignored entries left out (the ignored-login test, "
         "below): a thread whose every comment is ignored is not one" in _row)
c.expect("pattern", "A13: the brief's test names the four rows, both spec-track CRs included",
         "The four rows that point here" in _test
         and "`track: spec` in flight (its implementation CR and its QA CR)" in _test)
c.expect("pattern", "A13: an ignored-only thread is neither a review nor a fidelity thread",
         "it is not an open review thread or an open fidelity thread" in _test
         and "no QA CR from integrating" in _test)
c.expect("pattern", "A13: the spec CR's thread test in that row does not read the list",
         "neither does the `track: spec` row's test of the spec CR's threads" in _test)
_pat = flat("commands/patrol.md")
c.expect("pattern", "A13: address-review hands the seat no ignored comment, on either track",
         "an ignored comment is not handed to the seat and gets no fix and no reply, and a "
         "thread made only of them is not an open review thread or an open fidelity thread, "
         "here or in step 3" in _pat)
for _name, _lit in (
        ("implementation CR", "open review threads (a thread made only of comments "
                              "`review_ignore_logins` ignores is not one, here and in "
                              "review-clean)"),
        ("QA CR", "open fidelity threads (a thread made only of comments `review_ignore_logins` "
                  "ignores is not one, here and in thread-clean)")):
    src("A13: tip's %s row leaves an ignored-only thread out" % _name, "commands/tip.md", _lit)
PTR = "is not one — `references/patrol-scan.md` § The ignored-login test)"
c.expect("pattern", "A13: workflow (5) — review-clean's thread count leaves it out",
         "zero review threads are open (a thread made only of comments the config block's "
         "`review_ignore_logins` ignores " + PTR in flat("references/workflow.md"))
c.expect("pattern", "A13: B2.1's landing test leaves it out",
         "zero open review threads (a thread made only of comments `review_ignore_logins` "
         "ignores " + PTR in flat("references/next-stage-path-b2.md"))
c.expect("pattern", "A13: integrate § 1 leaves it out, for both CRs",
         "**no open review threads** (here and for the QA CR below, a thread made only of "
         "comments the config block's `review_ignore_logins` ignores " + PTR
         in flat("commands/integrate.md"))
