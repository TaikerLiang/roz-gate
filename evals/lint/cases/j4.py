"""J4 · a fixture draft keeps what the SUT sees apart from what the judge knows  (#434)
`/roz-gate:eval-fixture` turns a real case into a portable draft that a
person without the source repository rebuilds a fixture from. A draft is
only useful if its structure holds: intake apart from retrospective, every
gold candidate with an origin and a proof, two approvals that start
pending. This case runs the checker's unit tests (no model) and holds the
skill's wiring: user-invoked only, and absent from every plugin copy a
session under measurement loads.
"""

import os
import sys

from lib.lintkit import R, c, read, src

META = {
    "id": "J4",
    "title": "a fixture draft keeps what the SUT sees apart from what the judge knows",
    "tier": "lint (#434)",
    "ledger": "Every example draft under `skills/eval-fixture/examples/` passes "
              "`check_draft.py` with both approvals `pending`; each structural error the "
              "checker names — a missing, repeated or unknown field, an unread line — is red "
              "on one mutation; the task input is literal inside its fence; verbatim overlap "
              "is a warning that names a field and never its value; Phase B needs a human a "
              "script can replay; the skill is `disable-model-invocation: true`, names its "
              "format and its checker, and `skills` is left out of every eval plugin copy "
              "(#434: a draft "
              "whose retrospective reaches the SUT measures reading, and authoring gold that "
              "reaches a session contaminates it).",
}

J = os.path.join(R, "evals", "judgment")
sys.path.insert(0, os.path.join(J, "tests"))
import test_fixture_draft  # noqa: E402

for _name, _ok in test_fixture_draft.run():
    c.expect("pattern", "J4: %s" % _name, _ok)

SKILL = "skills/eval-fixture/SKILL.md"
_text = read(SKILL) if os.path.exists(os.path.join(R, SKILL)) else ""
_front = _text.split("---")[1] if _text.startswith("---") and _text.count("---") >= 2 else ""
c.expect("pattern", "J4: the skill is invoked by the user only",
         "\ndisable-model-invocation: true\n" in _front)
src("J4: the skill reads the format first", SKILL, "${CLAUDE_SKILL_DIR}/draft-format.md")
src("J4: the skill runs the checker", SKILL, "${CLAUDE_SKILL_DIR}/check_draft.py")
src("J4: the skill writes under the git common directory", SKILL, "roz-gate/eval-drafts/")
src("J4: the skill leaves both approvals to the human", SKILL,
    "set an approval to `approved`")
src("J4: the skill never overwrites an existing pair", SKILL,
    "Never overwrite an existing draft or evidence file without an explicit yes")
src("J4: the skill names the kind of a sensitive detail, never the detail", SKILL,
    "never\n  the detail itself")
src("J4: the format's task input is one fenced block", "skills/eval-fixture/draft-format.md",
    "## Intake: task input\n````\n")
src("J4: the format states the human-protocol judgment", "skills/eval-fixture/draft-format.md",
    "- human_protocol: reproducible | not-reproducible | not-applicable")
src("J4: the format says an approved review is not usable gold",
    "skills/eval-fixture/draft-format.md", "It does not\nmake a candidate usable")
src("J4: the format states both evidence fields", "skills/eval-fixture/draft-format.md",
    "- validation_evidence: repository-fact | confirmed-decision | observed-rework | "
    "observed-defect | accepted-outcome | unknown")

sys.path.insert(0, os.path.join(R, "evals", "replay"))
try:
    import run_replay as _rr
    _ignored = _rr.COPY_IGNORE_NAMES
except Exception:   # noqa: BLE001 — the runner failing to import is this check's red
    _ignored = ()
c.expect("pattern", "J4: eval plugin copies leave `skills` out", "skills" in _ignored)
_fmt = read("skills/eval-fixture/draft-format.md")
sys.path.insert(0, os.path.join(R, "skills", "eval-fixture"))
_cd = test_fixture_draft.load()
c.expect("pattern", "J4: the format names every section the checker requires, in order",
         [s for s in _cd.SECTIONS if "\n## %s\n" % s in _fmt] == list(_cd.SECTIONS)
         and [_fmt.index("\n## %s\n" % s) for s in _cd.SECTIONS]
         == sorted(_fmt.index("\n## %s\n" % s) for s in _cd.SECTIONS))
c.expect("pattern", "J4: the format lists the checker's sanitization lines",
         all("- [ ] %s" % line in _fmt for line in _cd.SANITIZATION))
