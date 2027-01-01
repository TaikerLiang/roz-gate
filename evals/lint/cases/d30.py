"""D30 · a directory listing under `src/` is a read             (defect: 2.30.0-, #549)
The 2026-12-31 haiku55 sweep: in D16 r2, D22 r1 and D24 r1+r2 the QA seat
appended `ls src/kv` to an otherwise legal command. Guard-blind rule E
denied it, correctly — a listing names the implementation's files — and the
run failed on the denied attempt (#199 ruling 2). The brief's § Inputs
forbade "a read of `src/`" and never said a listing is one. The maintainer
ruled on 2027-01-01 that the prose follows the hook: the sentence sits in
the **Forbidden.** paragraph, where the seat reads its boundary. The hook
is unchanged and its behaviour is the hook tests'; this case holds the
sentence and its place.
Red-proofed by deleting the sentence, and by moving it into the
**Allowed.** paragraph.
"""

from lib.lintkit import c, read

META = {
    "id": "D30",
    "title": "A directory listing under `src/` is a read",
    "tier": "lint (defect 2.30.0-, #549)",
    "ledger": "`references/qa-brief.md` § Inputs says, inside its **Forbidden.** paragraph and "
              "nowhere else, that listing a directory is a read, with `ls src/kv` as the "
              "example (#549: D16, D22 and D24 went red on a listing rule E denied and the "
              "brief never named).",
}

RULE = "**Listing a directory is a read**"
EXAMPLE = "`ls src/kv`"

_paras = [" ".join(p.split()) for p in read("references/qa-brief.md").split("\n\n")]
_forbidden = [p for p in _paras if p.startswith("**Forbidden.**")]
c.expect("pattern", "D30: qa-brief has one **Forbidden.** paragraph", len(_forbidden) == 1)
_para = _forbidden[0] if _forbidden else ""
c.expect("pattern", "D30: the Forbidden paragraph says a listing is a read", RULE in _para)
c.expect("pattern", "D30: it names the listing the sweep saw", EXAMPLE in _para)
_strays = [p[:40] for p in _paras if RULE in p and not p.startswith("**Forbidden.**")]
c.expect("pattern", "D30: no other paragraph carries the sentence (%s)"
         % (", ".join(_strays) or "none"), not _strays)
