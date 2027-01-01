"""E19 · a comment by a login on `review_ignore_logins` is never a ruling
(#547) — replay E19 proves the fold; the static layer: spec-answers § 3
applies the ignored-login test before its three tests, with the same two
parts as review-answers and the scanner (lint A12).
"""

import re

from cases.a12 import KEY, NORMAL
from lib.lintkit import c, read, section

META = {
    "id": "E19",
}

_sa3 = re.sub(r"\s+", " ", section(read("commands/spec-answers.md"), r"^## 3\. ", r"^## 4\. "))
c.expect("pattern", "E19: spec-answers § 3 applies the test before the thread tests",
         0 <= _sa3.find("**Ignored logins first**") < _sa3.find("A thread needs handling when"))
c.expect("pattern", "E19: spec-answers § 3 reads the key from the block",
         "The config block's %s (optional, comma-separated logins; absent or empty → nothing "
         "is ignored)" % KEY in _sa3)
c.expect("pattern", "E19: spec-answers § 3 compares normalized logins and keeps marker entries",
         NORMAL in _sa3 and "and it does not open with `**[` or `✅ [`" in _sa3)
c.expect("pattern", "E19: first, last and count are read with ignored entries left out",
         "with ignored entries left out — first, last and count alike" in _sa3)
c.expect("pattern", "E19: an ignored entry is never a ruling",
         "An ignored entry is never a ruling: nothing is folded from it and it gets no reply"
         in _sa3)
