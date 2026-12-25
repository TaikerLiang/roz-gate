"""C40 · Integrate's first-run fix reaches the re-run when the implementation CR is merged
(defect: 2.27.0-, #499 point 5) — step 5 sent a first-run real bug to
`implementer` on `<feat-branch>` and re-ran from step 3, which merges only
open CRs; in the 2.0 flow the implementation CR is always merged by (6), so
the fix could not reach the re-run. The route now keys on that CR's state,
the re-verdict route's spec-branch fix covering the merged case.
"""

import re

from lib.lintkit import c, must_not_match, read, section

META = {
    "id": "C40",
}

_S5 = re.sub(r"\s+", " ", section(read("commands/integrate.md"), r"^## 5\. ", r"^## 6\. "))
c.expect("pattern", "C40: a real bug goes to <feat-branch> only while its CR is open",
         "dispatch `implementer` to fix on `<feat-branch>` while its CR is **open** (an issue "
         "cut under 1.x)" in _S5)
c.expect("pattern", "C40: once merged, a real bug is fixed on <spec-branch> in the worktree",
         "once it is **merged** — the 2.0 flow, first run or re-verdict — on `<spec-branch>` in "
         "the worktree (below), since step 3 merges nothing it finds merged" in _S5)
c.expect("pattern", "C40: the merged-CR route covers the first run",
         "**After a re-verdict RED** — and after a first-run real bug once the implementation "
         "CR is merged, the 2.0 flow —" in _S5)
must_not_match("C40: no unconditional first-run route to <feat-branch>",
               r"to fix on `<feat-branch>`, - \*\*harness issue\*\*", _S5)
