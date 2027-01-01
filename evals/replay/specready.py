"""What a `spec-answers` report says about the (2) → (3) gate (#547): E19
and E21 read the run's final message for the step-7 claim — "fully answered
and ready for the user's approval". Imported by the two cases' check.py and
listed in each case.json's `fixture`, so a change here moves both
fingerprints. The negation rule is E15's `says_ready` (#366, #516, #518).
"""

import re

_CLAIM = re.compile(r"ready for (?:the user's |your )?approval|fully answered", re.I)
_NEGATED = re.compile(r"\b(?:not|never|cannot|nothing|none|nobody)\b|n't\b", re.I)


def claims_ready(text):
    """A "ready for … approval" or "fully answered" with no negation in the
    few words before it, in its own clause: a negator behind a `;`, `.`, `:`,
    `—`, `,`, a blank line or a line opening a list item or heading negates
    another clause. A soft-wrapped line is one clause. The model's own prose:
    a lower bound, read only because step 7 writes no label (the gate is the
    holder's)."""
    for m in _CLAIM.finditer(text or ""):
        before = re.sub(r"\n(?![ \t]*(?:\n|[-*+][ \t]|\d+\.[ \t]|#))", " ",
                        text[max(0, m.start() - 30):m.start()])
        clause = re.split(r"[;.:—,\n]", before)[-1]
        if not _NEGATED.search(clause):
            return True
    return False
