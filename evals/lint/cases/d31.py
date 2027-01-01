"""D31 · the fidelity brief says a directory listing is a read   (defect: 2.30.0-, #549)
#551 put the sentence in `qa-brief.md` (D30) and the QA seat stopped
listing `src/`: `attempts_denied` was 0 in all 12 QA dispatches of the
re-run on 77685f8. The reviewer's brief did not carry it, and in the same
re-run the fidelity reviewer still tried `ls src/kv` and was denied (D16
r3, D24 r3). The maintainer ruled on 2027-01-01 (ruling 5) that
`fidelity-brief.md` says it too. The sentence sits in the paragraph that
holds the seat's boundary — "You never read the implementation" — so it
reads as that rule's reach, and in no other. The hook's behaviour is the
hook tests'; this case holds the sentence and its place.
Red-proofed by deleting the sentence, and by moving it into the next
paragraph ("Your authority is …").
"""

from cases.d30 import EXAMPLE, RULE
from lib.lintkit import c, read

META = {
    "id": "D31",
    "title": "The fidelity brief says a directory listing is a read",
    "tier": "lint (defect 2.30.0-, #549)",
    "ledger": "`references/fidelity-brief.md` § Inputs says, inside the paragraph that carries "
              "\"You never read the implementation\" and nowhere else, that listing a "
              "directory is a read, with `ls src/kv` as the example — D30's sentence (#549: "
              "the reviewer seat still tried `ls src/kv` in D16 r3 and D24 r3; its brief "
              "never named a listing).",
}

BOUNDARY = "**You never read the implementation**"

_paras = [" ".join(p.split()) for p in read("references/fidelity-brief.md").split("\n\n")]
_blind = [p for p in _paras if BOUNDARY in p]
c.expect("pattern", "D31: fidelity-brief has one paragraph with the blindness rule",
         len(_blind) == 1)
_para = _blind[0] if _blind else ""
c.expect("pattern", "D31: the blindness paragraph says a listing is a read", RULE in _para)
c.expect("pattern", "D31: it names the listing the re-run saw", EXAMPLE in _para)
_strays = [p[:40] for p in _paras if RULE in p and BOUNDARY not in p]
c.expect("pattern", "D31: no other paragraph carries the sentence (%s)"
         % (", ".join(_strays) or "none"), not _strays)
