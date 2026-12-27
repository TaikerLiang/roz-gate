"""C33 · the forge-free commands run no forge and carry no copy of their briefs  (#488)
#479's arm C reached stage (1) and (2) through a simulated forge — a seeded
issue, a fake `gh`, a holder applying labels, six patrol passes a task.
`/roz-gate:intake` and `/roz-gate:spec` run the same stages in the
conversation and write local files. Forge-free is readable in the source:
no CAPITALIZED forge op, no label, no forge adapter. One source of
instructions (ruling (a)): they cite `references/intake-brief.md` and
`references/spec-brief.md` and carry no run of their text. And the review
of the plan: `/roz-gate:spec` binds the brief's forge terms as context only,
a record is `confirmed` or `incomplete: <why>`, and `reviewed` is no gate
approval. E16–E18 measure the behaviour.
"""

import re

from lib.lintkit import c, read

META = {
    "id": "C33",
    "title": "The forge-free commands run no forge and carry no copy of their briefs",
    "tier": "lint (#488)",
    "ledger": "`commands/intake.md` and `commands/spec.md` name no CAPITALIZED forge op, no "
              "`status:` / `track:` label and no `forge-<forge>.md`, and cite "
              "`references/intake-brief.md` / `references/spec-brief.md` without carrying a "
              "ten-word run of either; `spec.md` binds the brief's issue body, gate holder, "
              "specs dir and thread answer to the request and story, the counterpart, the "
              "output dir and the next message, refuses a record that is not `confirmed`, and "
              "says `reviewed` is no gate approval (#488: #479's arm C simulated a forge to "
              "reach stages (1) and (2)); `intake.md` records a decision the counterpart states "
              "unasked with provenance `counterpart`, not `assumed` (#516, E17 r1).",
}

INTAKE, SPEC = "commands/intake.md", "commands/spec.md"
ADAPTERS = ("references/forge-github.md", "references/forge-gitlab.md")
SHINGLE = 10


def flat(text):
    return " ".join(text.split())


def shingles(text):
    words = flat(text).split()
    return {" ".join(words[i:i + SHINGLE]) for i in range(len(words) - SHINGLE + 1)}


_ops = set()
for _a in ADAPTERS:
    _ops |= set(re.findall(r"\b[A-Z]{2,}(?:-[A-Z]{2,})+\b", read(_a)))
_ops.discard("CAPITALIZED-OP")
_cmds = {INTAKE: read(INTAKE), SPEC: read(SPEC)}

for _f, _t in _cmds.items():
    _named = sorted(op for op in _ops if re.search(r"\b%s\b" % re.escape(op), _t))
    c.expect("pattern", "C33: %s names no CAPITALIZED forge op (found: %s)"
             % (_f, ", ".join(_named) or "none"), not _named)
    c.expect("pattern", "C33: %s names no `status:` / `track:` label and no gate label" % _f,
             re.search(r"status: |track: |ready-for-(?:spec|dev)|in-spec-review", _t) is None)
    c.expect("pattern", "C33: %s reads no forge adapter, no config block and no forge CLI" % _f,
             re.search(r"forge-<forge>\.md|forge-git(?:hub|lab)\.md|roz-forge|Roz Gate config"
                       r"|\b(?:gh|glab) |git (?:push|commit|worktree)", _t) is None)
    c.expect("pattern", "C33: %s says it reads no config block and no forge adapter" % _f,
             "reads no config block and no forge adapter" in flat(_t))
    c.expect("pattern", "C33: %s ends a turn on each question it asks" % _f,
             "that reply ends your turn" in flat(_t).lower())

for _f, _brief in ((INTAKE, "references/intake-brief.md"), (SPEC, "references/spec-brief.md")):
    c.expect("pattern", "C33: %s cites %s" % (_f, _brief),
             "${CLAUDE_PLUGIN_ROOT}/%s" % _brief in _cmds[_f])
    _copied = shingles(_cmds[_f]) & shingles(read(_brief))
    c.expect("pattern", "C33: %s carries no %d-word run of %s (found: %s)"
             % (_f, SHINGLE, _brief, sorted(_copied)[:1] or "none"), not _copied)

_s = flat(_cmds[SPEC])
for _sec in ("§ Writing the spec", "§ Folding an answer", "**Sweep first**"):
    c.expect("pattern", "C33: spec.md cites the brief's %s" % _sec, _sec in _s)
for _term, _binding in (("**the issue body**", "the request, verbatim, plus the selected story"),
                        ("**the gate holder**", "the conversation counterpart"),
                        ("**`<specs_dir>/<n>/`**", "the output dir"),
                        ("**the user's answer**", "the counterpart's next message")):
    c.expect("pattern", "C33: spec.md binds %s → %s" % (_term, _binding),
             re.search(re.escape(_term) + r"[^→]{0,40}→ [^;]{0,80}" + re.escape(_binding), _s)
             is not None)
c.expect("pattern", "C33: spec.md — the bindings are context, no forge operation",
         "none of them is a forge operation, and this command runs none" in _s)
c.expect("pattern", "C33: spec.md refuses a record that is not `confirmed`",
         "`## Status` is anything but `confirmed`" in _s)
c.expect("pattern", "C33: spec.md — `reviewed` once the round completed, else `draft: <why>`",
         "`## Status` `reviewed` — the round completed" in _s and "`draft: <why>`" in _s)
c.expect("pattern", "C33: spec.md — `reviewed` is no gate approval",
         "it is no gate approval" in _s)
c.expect("pattern", "C33: spec.md — a question a fold raises is recorded, not asked",
         "recorded, not asked" in _s)
_i = flat(_cmds[INTAKE])
c.expect("pattern", "C33: intake.md writes `confirmed` only on confirmation",
         "**On confirmation**, write the record" in _i and "`## Status` — `confirmed`" in _i)
# #516 (E17 r1): a duration the counterpart volunteered was filed `assumed`;
# the provenance rule covered only a relayed `Q<j>`
c.expect("pattern", "C33: intake.md — a decision the counterpart states unasked is "
         "`counterpart` (#516)",
         "A decision the counterpart states without being asked — beside another answer, or "
         "unprompted — is theirs: an entry numbered on after the asked ones, its provenance "
         "`counterpart`, even when the proposal also lists it as an assumption; `assumed` is "
         "for what the counterpart did not say." in _i)
c.expect("pattern", "C33: intake.md — nothing written while it waits; an early exit is "
         "`incomplete: <why>`",
         "nothing is written while it waits" in _i and "`incomplete: <why>`" in _i)
