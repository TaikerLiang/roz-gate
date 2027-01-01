"""E22 · a swept question that duplicates an item is merged into it   (defect: 2.30.0-, #549)
`spec-brief.md`'s **Sweep first** paragraph moves a question out of another
spec document into `spec.md`'s `## Open Questions`, "tagged with the raising
role". It did not say what to do when another seat had already raised the
same question. In the re-run on 77685f8 (E2 r3) the implementer's §9
clock-source question was merged into em's `**[em] · Q6**` and the
implementer's tag was gone: the seat that raised it no longer owned an
item, and nothing on the page said the item carried two seats' question.
The maintainer ruled on 2027-01-01 (ruling 6): the duplicate is merged into
the existing item, the item keeps both role tags — the two-tag title A3
already allows ("combine if more than one") — and the user is asked once.
The behaviour is replay E2's, whose checker accepts the two-tag item; this
case holds the sentence and the title form, in the sweep paragraph.
Red-proofed by deleting the sentence, and by writing the title form with
one tag (`**[em] · Q<k> · <label>**`).
"""

from lib.lintkit import c, read

META = {
    "id": "E22",
    "title": "A swept question that duplicates an item is merged into it",
    "tier": "lint (defect 2.30.0-, #549)",
    "ledger": "`references/spec-brief.md`'s **Sweep first** paragraph says a swept question "
              "that duplicates an item another seat already raised is merged into that item, "
              "gives the two-tag title form `**[em][implementer] · Q<k> · <label>**`, and "
              "says the user is asked once (#549: E2 r3 merged the implementer's question "
              "into `[em] · Q6` and dropped its tag; the brief named no duplicate).",
}

_paras = [" ".join(p.split()) for p in read("references/spec-brief.md").split("\n\n")]
_sweep = [p for p in _paras if p.startswith("**Sweep first:**")]
c.expect("pattern", "E22: spec-brief has one **Sweep first:** paragraph", len(_sweep) == 1)
_para = _sweep[0] if _sweep else ""
c.expect("pattern", "E22: the sweep paragraph merges a duplicate into the existing item",
         "**A swept question that duplicates an item another seat already raised is merged "
         "into that item**" in _para)
c.expect("pattern", "E22: the merged item's title keeps both role tags",
         "both role tags (`**[em][implementer] · Q<k> · <label>**`)" in _para)
c.expect("pattern", "E22: the user is asked once", "the user is asked once" in _para)
