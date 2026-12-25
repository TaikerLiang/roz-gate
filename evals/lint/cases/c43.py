"""C43 · a suite that moved after its audit never integrates (defect 2.25.0-, #500)
The `**[reviewer] · fidelity**` record carries `reviewed-sha:` (#469), but
its readers — the scan, integrate step 1, roz-check — tested presence only,
so a suite that changed after its audit (a QA resume on an amended contract,
scenarios QA added) integrated unaudited. On an open QA CR the record must
now be current, as the code-review record already is: a stale one routes to
patrol's `fidelity-audit`, integrate stops on it, and the fidelity re-check
that resolves the last open thread re-stamps it (COMMENT-EDIT). A merged QA
CR's record is still read for presence. Replay C43–C45 prove the behaviours.
"""

from lib.lintkit import must_not_match, read, src

META = {
    "id": 'C43',
}

src("C43: the scan routes an open QA CR's stale record to fidelity-audit",
    "references/patrol-scan.md",
    "its latest record **stale** (`reviewed-sha` ≠ head, the `sha` of `<qa-branch>`'s match")
src("C43: a stale record with open fidelity threads stays address-review's",
    "references/patrol-scan.md",
    "**zero open fidelity threads** (open ones are address-review's — its re-check re-stamps "
    "on the last resolve), and its latest record **stale**")
src("C43: the scan's integrate clause needs the record current on an open QA CR",
    "references/patrol-scan.md",
    "(that `reviewed-sha` current while the QA CR is open, #500) → actionable → "
    "`/roz-gate:integrate <n>`")
src("C43: integrate step 1 requires a current record on an open QA CR", "commands/integrate.md",
    "On an open QA CR the record must also be **current**")
src("C43: integrate stops on a stale record as on a missing one", "commands/integrate.md",
    "A stale\n  record stops the same way (#500)")
src("C43: integrate's harness fix on an open QA CR ends the run for its re-audit",
    "commands/integrate.md", "its push ends the run instead of a re-run")
src("C43: address-review's fidelity re-check re-stamps on the last resolve", "commands/patrol.md",
    "thread it COMMENT-EDITs the latest record so its `reviewed-sha:` is the\n"
    "   head it re-checked")
src("C43: the fidelity-audit action serves a stale record with a new one", "commands/patrol.md",
    "An open QA CR's stale record (`reviewed-sha` ≠ head,\n#500) is served the same way")
src("C43: the brief tells the re-check to re-stamp, never to post a second summary",
    "references/fidelity-brief.md",
    "latest record so its `reviewed-sha:` is the head you re-checked (#500)")
src("C43: B2.7's record covers the head it names", "references/next-stage-path-b2.md",
    "it stale until a re-check re-stamps it or a fresh audit replaces it")
src("C43: B2.8 routes a stale record to fidelity-audit", "references/next-stage-path-b2.md",
    "an open one whose record is stale (#500)")
src("C43: workflow (5q) defines the record's currency", "references/workflow.md",
    "While the QA CR is open the record\n  must be **current**")
src("C43: tip reads the record against the branch's sha", "commands/tip.md",
    "the QA CR is open its `reviewed-sha:` must be the branch's `sha`")
src("C43: roz-check carries the rule", "references/roz-check.md",
    "| `FIDELITY_AUDIT_CURRENT` | the QA CR is `merged`, or the record's `reviewed_sha` is "
    "its `head_sha` or a prefix of it | `FIDELITY_AUDIT_RECORDED` |")
src("C43: state_check implements it after the presence rule", "hooks/state_check.py",
    '("FIDELITY_AUDIT_CURRENT", "FIDELITY_AUDIT_RECORDED", _fidelity_current,')
must_not_match("C43: roz-check no longer reads an open QA CR's record for presence only",
               r"read for presence only", read("references/roz-check.md"))
src("C43: the index (5q) card names the stale record", "docs/index.html",
    "no record, or a stale one")
