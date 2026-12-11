"""L25 · usage telemetry stays passive                                 (#428)
`bin/roz-usage` reads Claude Code's session transcripts after the fact,
when a person runs it. The maintainer's ruling (2026-12-12) keeps it out of
the workflow: no hook, no agent instruction, no prose change, nothing that
runs unless a person runs it. The workflow is unchanged with telemetry or
without it only while nothing the agent loads or the harness runs names the
tool:
- no agent-loaded prose names it: every `.md` / `.json` under `commands/`,
  `references/`, `agents/`, `templates/` and `skills/`;
- no hook names it: `hooks/hooks.json` and every file under `hooks/` but the
  tests;
- the tool and its documentation exist: `bin/roz-usage`, and
  `docs/usage-telemetry.md` naming it.
What green does not prove: that the tool's numbers are right —
`hooks/tests/test_roz_usage.py` holds that.
Red-proofed by naming `roz-usage` in `hooks/hooks.json` and in
`commands/patrol.md`.
"""

import os

from lib.lintkit import R, c, dir_files, read

META = {
    "id": "L25",
    "title": "usage telemetry stays passive",
    "tier": "lint (#428)",
    "ledger": "no file under `commands/`, `references/`, `agents/`, `templates/` or `skills/`, "
              "and nothing under `hooks/` but its tests, names `roz-usage`; `bin/roz-usage` "
              "and `docs/usage-telemetry.md` exist (#428: telemetry is read after the fact, "
              "never part of the workflow — the maintainer's ruling, 2026-12-12).",
}

TOOL = "roz-usage"

_prose = [os.path.relpath(p, R) for p in dir_files("commands", "references", "agents",
                                                   "templates", "skills")]
_hits = [rel for rel in _prose if TOOL in read(rel)]
c.expect("pattern", "L25: no agent-loaded prose names roz-usage (%s)" % (", ".join(_hits)
                                                                        or "none"), not _hits)

_hooks = []
for _base, _dirs, _names in os.walk(os.path.join(R, "hooks")):
    _dirs[:] = [d for d in _dirs if d not in ("tests", "__pycache__", "node_modules")]
    for _n in sorted(_names):
        _rel = os.path.relpath(os.path.join(_base, _n), R)
        try:
            if TOOL in read(_rel):
                _hooks.append(_rel)
        except UnicodeDecodeError:
            continue
c.expect("pattern", "L25: no hook names roz-usage (%s)" % (", ".join(_hooks) or "none"),
         not _hooks)

c.expect("pattern", "L25: bin/roz-usage exists", os.path.isfile(os.path.join(R, "bin", TOOL)))
c.expect("pattern", "L25: docs/usage-telemetry.md names bin/roz-usage",
         os.path.isfile(os.path.join(R, "docs", "usage-telemetry.md"))
         and "bin/roz-usage" in read("docs/usage-telemetry.md"))
