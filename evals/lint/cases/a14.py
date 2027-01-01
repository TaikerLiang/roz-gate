"""A14 · a marker answer belongs to the item it cites          (defect: 2.30.0-, #556)
`review-answers` § 1 and the scanner's `in-user-review` row test "an item's
latest entry". On a thread the item is the thread; on the top-level-comment
and review-body channels nothing said what an item is. In A12's first
baseline (run-2) the scanner read each top-level comment as its own item:
the holder's question, already answered by a `**[review] · answer**` comment
citing it, was counted unheard. Ruled 2027-01-01: a marker answer that cites
a comment belongs to the same item as the comment it cites. The form of the
citation is unchanged — step 3's rule 3, the URL of the comment answered.
Red-proofed by deleting the sentence from each of the three files, and by
cutting "together with every marker comment that cites its URL" from
`review-answers` and from the row.
"""

import re

from lib.lintkit import c, read, section, src

META = {
    "id": "A14",
    "title": "A marker answer belongs to the item it cites",
    "tier": "lint (defect 2.30.0-, #556)",
    "ledger": "`commands/review-answers.md` § 1 and `references/patrol-scan.md`'s "
              "`in-user-review` row say what an item is: a thread is one; a top-level comment "
              "or a review body is one together with every marker comment that cites its URL, "
              "and its latest entry is the latest of those; `commands/tip.md` says the same of "
              "its own unheard count (#556: the scanner read an answered top-level question as "
              "unheard — each comment its own item).",
}

RULE = ("a top-level comment or a review body is one item together with every marker comment "
        "that cites its URL")
LATEST = "that cites its URL, and its latest entry is the latest of those"

_ra1 = re.sub(r"\s+", " ", section(read("commands/review-answers.md"), r"^## 1\. ", r"^## 2\. "))
c.expect("pattern", "A14: review-answers § 1 says what an item is on each channel",
         "A thread is one item; " + RULE in _ra1)
c.expect("pattern", "A14: review-answers § 1 — the item's latest entry counts the answers "
         "citing it", "(step 3, rule 3), and its latest entry is the latest of those" in _ra1)
c.expect("pattern", "A14: review-answers § 1 names the existing citation form (step 3, rule 3)",
         "cites its URL (step 3, rule 3)" in _ra1
         and "It cites the URL of the comment it answers"
         in re.sub(r"\s+", " ", read("commands/review-answers.md")))
_row = next(ln for ln in read("references/patrol-scan.md").splitlines()
            if ln.startswith("| `status: in-user-review` |"))
c.expect("pattern", "A14: the scanner's `in-user-review` row says what an item is",
         "a thread is one item, and " + RULE in _row)
c.expect("pattern", "A14: the scanner's row — the item's latest entry counts the answers "
         "citing it", LATEST in _row)
src("A14: tip's unheard count puts a citing marker comment in the cited item", "commands/tip.md",
    "a marker comment that cites a comment's URL belongs to that comment's\n  item;")
