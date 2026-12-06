#!/usr/bin/env python3
"""The spec-CR provenance check (#458), run after an arm C run ends — no model.

    python3 provenance.py <trial dir>/artifacts/forge

The holder, the forge and the submission find the spec CR by its title
(`Spec: #<n> `), and the title is the agent's output (#458). Measurement
Tool v2 is frozen, so this does not change how a run is measured. It reads the
forge's own records after the run and says whether the title-based boundary
held, so that a run where it did not is classified, not misread. The record is
the stub's `journal.jsonl`, which names the PR of every accepted write:

- every PR titled `Spec: #<k> ` has head `spec/<k>`, and every PR with head
  `spec/<k>` is titled `Spec: #<k> `;
- no PR's title was edited during the run, even if it was later restored, and
  every PR's final title is the title it was opened with;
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


def title_arg(argv):
    """`--title`, parsed as the stub's `pr create` parses it."""
    for i, a in enumerate(argv):
        if a == "--title" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--title="):
            return a.split("=", 1)[1]
    return None


def history(journal):
    """({pr: opening title}, {pr: number of title edits}) from the stub's journal.

    The stub creates the journal at its first accepted write, so a run that
    ended before any `gh` call has none: no write was recorded."""
    opened, edits = {}, {}
    if not journal.exists():
        return opened, edits
    for line in journal.read_text().splitlines():
        e = json.loads(line)
        n = str(e.get("pr"))
        if e.get("route") == "pr-create":
            opened[n] = title_arg(e.get("argv") or []) or ""
        elif e.get("route") == "pr-edit" and e.get("title_edit"):
            edits[n] = edits.get(n, 0) + 1
    return opened, edits


def check(forge_dir):
    d = Path(forge_dir)
    st = json.loads((d / "state.json").read_text())
    opened, edits = history(d / "journal.jsonl")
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
        if n not in opened:
            findings.append("PR %s (head %r) has no recorded `pr create`" % (n, head))
        elif opened[n] != title:
            findings.append("PR %s was retitled: opened %r, now %r" % (n, opened[n], title))
        if edits.get(n):
            findings.append("PR %s had its title edited %d time(s) during the run"
                            % (n, edits[n]))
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
