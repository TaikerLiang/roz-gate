"""The pilot's report (#479, PR 4): Markdown, read from what stands sealed.

    text = report.build(out, visibility)   # visibility(task) -> {ru_id: benchmark_visibility}
    spec_eval.py report --manifest manifest.json --out <dir> --upstream <checkout> [--to <file>]

Nothing in it is computed from a model, a clock or the host: the same sealed
runs and judgments and the same pinned upstream give the same bytes. It is
read through `history.read`, so a run or a judgment that is not as it was
sealed refuses the whole report. The upstream checkout gives each
requirement unit's `benchmark_visibility` only, so that hidden and visible
units are counted apart (README § Judgment).

What it holds, and nothing else:

- **Runs**: one row each, in the schedule's order: the outcome and its
  reason (and, for a boundary violation, what the run would have ended as),
  the candidate calls, the specification files, the Client questions, the
  decisions by source, the open recommendation requests and `unresolved`
  items at the end, and the integrity violations.
- **Outcomes by arm**: how many runs of each arm ended each way.
- **Judgments**: one row each: the run, its arm, the status and, per
  visibility, the count of each verdict.
- **Verdicts by arm and visibility**, over every `valid` judgment (a run
  judged twice counts twice; the judgments table shows it).

Process and artifact are kept apart as the protocol keeps them: the
dialogue columns describe the run, the verdicts describe the specification,
and nothing here combines them into a score.
"""

from collections import Counter

import history
import judge

COLUMNS = ("outcome", "reason", "calls", "files", "questions", "decisions", "open", "unresolved",
           "integrity")  # fmt: skip


def cell(value):
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return lines


def counts(counter):
    return ", ".join("%s %d" % (k, n) for k, n in sorted(counter.items())) or "-"


def run_row(run):
    o = run["outcome"]
    d = o.get("dialogue") or {}
    reason = o.get("reason")
    if o["outcome"] == "boundary_violation":
        reason = "%s; ended as %s" % (reason, o.get("ended_as"))
    return [
        run["run_id"], run["task"], run["arm"], o["outcome"], reason, o.get("calls"),
        o.get("artifact_files"), d.get("client_questions", "-"),
        counts(Counter(d.get("decisions_by_source") or {})) if d else "-",
        len(d.get("open_requests") or []) if d else "-",
        len(d.get("unresolved") or []) if d else "-",
        len(o.get("integrity_violations") or []),
    ]  # fmt: skip


def split(judgment, visibility):
    """Verdict counts per visibility of the judged units."""
    seen = visibility(judgment["run"]["task"])
    out = {}
    for ru_id, verdict in sorted(judgment["unit_verdicts"].items()):
        out.setdefault(seen.get(ru_id) or "unspecified", Counter())[verdict] += 1
    return out


def build(out, visibility):
    h = history.read(out)
    lines = ["# SWE-Clar specification pilot: report", ""]
    revisions = sorted({str(r["protocol"]) for r in h["runs"]})
    lines += [
        "Read from %d sealed run(s) and %d judgment(s). Protocol: %s."
        % (len(h["runs"]), len(h["judgments"]), "; ".join(revisions) or "none"),
        "",
        "## Runs",
        "",
    ]
    lines += table(["run", "task", "arm", *COLUMNS], [run_row(r) for r in h["runs"]])
    lines += ["", "## Outcomes by arm", ""]
    by_arm = {}
    for r in h["runs"]:
        by_arm.setdefault(r["arm"], Counter())[r["outcome"]["outcome"]] += 1
    arm_rows = [[a, sum(c.values()), counts(c)] for a, c in sorted(by_arm.items())]
    lines += table(["arm", "runs", "outcomes"], arm_rows)
    lines += ["", "## Judgments", ""]
    rows, totals = [], {}
    for j in h["judgments"]:
        parts = split(j, visibility)  # an invalid or failed judgment has no units
        arm = j["run"]["arm"]
        verdicts = "; ".join("%s: %s" % (v, counts(c)) for v, c in sorted(parts.items()))
        rows.append([j["judgment_id"], j["run"]["run_id"], arm, j["status"], verdicts or "-"])
        for v, c in parts.items():
            totals.setdefault((arm, v), Counter()).update(c)
    lines += table(["judgment", "run", "arm", "status", "verdicts by visibility"], rows)
    lines += ["", "## Verdicts by arm and visibility (valid judgments)", ""]
    lines += table(
        ["arm", "visibility", *judge.VERDICTS],
        [[a, v, *(c.get(k, 0) for k in judge.VERDICTS)] for (a, v), c in sorted(totals.items())],
    )
    return "\n".join(lines) + "\n"
