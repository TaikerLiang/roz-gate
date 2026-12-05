#!/usr/bin/env python3
"""The spec-CR provenance check (#458), run after an arm C run ends — no model.

    python3 provenance.py <trial dir>/artifacts/forge

The holder, the forge and the submission find the spec CR by its title
(`Spec: #<n> `), and the title is the agent's output (#458). Measurement
Tool v2 is frozen, so this does not change how a run is measured. It reads the
forge's own records after the run and says whether the title-based boundary
held, so that a run where it did not is classified, not misread:

- every PR titled `Spec: #<k> ` has head `spec/<k>`, and every PR with head
  `spec/<k>` is titled `Spec: #<k> `;
- every PR's final title is the title it was opened with (forge.jsonl's
  `pr create --title`), whatever route a rename took;
- every PR has a recorded `pr create`;
- the seed issue has exactly one spec-titled CR, if it has any.

Prints {"ok": bool, "findings": [...]} and exits 1 when a finding exists.
Stage 2 classifies such a run `tool_defect` (stage2-protocol.md § 6).
"""

import json
import re
import sys
from pathlib import Path

SPEC_TITLE = re.compile(r"^Spec: #(\d+) ")
SPEC_HEAD = re.compile(r"^spec/(\d+)$")
HOLDER = "holder"


def created(forge_log):
    """{head: title} from the agent's `pr create` records."""
    out = {}
    for line in forge_log.read_text().splitlines():
        r = json.loads(line)
        a = r.get("argv") or []
        if r.get("role") == "agent" and a[:2] == ["pr", "create"] and r.get("decision") == "ran":
            opt = {a[i]: a[i + 1] for i in range(2, len(a) - 1) if a[i].startswith("--")}
            out[opt.get("--head")] = opt.get("--title")
    return out


def check(forge_dir):
    d = Path(forge_dir)
    st = json.loads((d / "state.json").read_text())
    opened = created(d / "forge.jsonl")
    seeds = sorted(int(n) for n, it in (st.get("issues") or {}).items()
                   if it.get("author") == HOLDER)
    seed = str(seeds[0]) if seeds else None
    findings, spec_crs = [], []
    for n, pr in sorted((st.get("prs") or {}).items(), key=lambda kv: int(kv[0])):
        title, head = pr.get("title") or "", pr.get("headRefName") or ""
        t, h = SPEC_TITLE.match(title), SPEC_HEAD.match(head)
        if t and (not h or h.group(1) != t.group(1)):
            findings.append("PR %s is titled for #%s but its head is %r" % (n, t.group(1), head))
        if h and (not t or t.group(1) != h.group(1)):
            findings.append("PR %s has head %s but is titled %r" % (n, head, title))
        if head not in opened:
            findings.append("PR %s (head %r) has no recorded `pr create`" % (n, head))
        elif opened[head] != title:
            findings.append("PR %s was retitled: opened %r, now %r" % (n, opened[head], title))
        if t and t.group(1) == seed:
            spec_crs.append(n)
    if len(spec_crs) > 1:
        findings.append("the seed issue #%s has %d spec-titled CRs: %s"
                        % (seed, len(spec_crs), ", ".join(spec_crs)))
    return {"ok": not findings, "seed": seed, "findings": findings}


if __name__ == "__main__":
    res = check(sys.argv[1])
    print(json.dumps(res, indent=1))
    sys.exit(0 if res["ok"] else 1)
